import uuid

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import validate_startup_config
from tests.conftest import create_auth_user, make_jwt


def test_startup_fail_closed_in_non_dev_mode_when_keys_or_model_missing():
    # Missing OpenAI key
    try:
        validate_startup_config(
            Settings(
                app_env="production",
                llm_provider="openai",
                openai_api_key="",
                openai_model="gpt-4o-mini",
                tavily_api_key="t",
                firecrawl_api_key="f",
            )
        )
        raise AssertionError("Expected RuntimeError for missing OPENAI_API_KEY")
    except RuntimeError:
        pass

    # Missing model name
    try:
        validate_startup_config(
            Settings(
                app_env="production",
                llm_provider="openai",
                openai_api_key="sk-x",
                openai_model="",
                tavily_api_key="t",
                firecrawl_api_key="f",
            )
        )
        raise AssertionError("Expected RuntimeError for missing OPENAI_MODEL")
    except RuntimeError:
        pass

    # Missing Tavily or Firecrawl key
    try:
        validate_startup_config(
            Settings(
                app_env="production",
                llm_provider="openai",
                openai_api_key="sk-x",
                openai_model="gpt-4o-mini",
                tavily_api_key="",
                firecrawl_api_key="f",
            )
        )
        raise AssertionError("Expected RuntimeError for missing TAVILY_API_KEY")
    except RuntimeError:
        pass

    # All present -> succeeds
    validate_startup_config(
        Settings(
            app_env="production",
            llm_provider="openai",
            openai_api_key="sk-x",
            openai_model="gpt-4o-mini",
            tavily_api_key="t",
            firecrawl_api_key="f",
        )
    )

    # Development mode allows empty keys
    validate_startup_config(Settings(app_env="development"))


def test_no_hardcoded_default_model_name_in_settings(monkeypatch):
    for var in ("GEMINI_MODEL", "OPENAI_MODEL", "OPENAI_EMBEDDING_MODEL"):
        monkeypatch.delenv(var, raising=False)
    s = Settings(_env_file=None)
    assert s.gemini_model == ""
    assert s.openai_model == ""
    assert s.openai_embedding_model == ""


def test_rate_limit_counts_only_completed_jobs_not_failed(
    db_conn, client: TestClient, monkeypatch
):
    s_id = str(uuid.uuid4())
    create_auth_user(db_conn, s_id, "rl_comp@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'rl_comp@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "RL User"}, headers=headers)
    client.put(
        f"/api/students/{s_id}/profile",
        json={
            "class_name": "Grade 11",
            "board": "CBSE",
            "marks": {"Math": "95"},
            "hobbies": ["Debate"],
            "achievements": ["Debate"],
            "goals": {"primary_goal": "Management"},
            "countries": ["India"],
            "budget": "Under $20k/year",
            "onboarding_step": 6,
            "is_complete": True,
        },
        headers=headers,
    )

    # Insert 5 recent FAILED jobs — must NOT trigger cooldown or hourly cap
    with db_conn.cursor() as cur:
        for _ in range(5):
            cur.execute(
                """
                INSERT INTO pb_report_jobs (student_id, triggered_by, status, error_message)
                VALUES (%s, %s, 'failed', 'Failed earlier')
                """,
                (s_id, s_id),
            )
    db_conn.commit()

    monkeypatch.setattr(
        "app.llm.profiler.call_gemini_json",
        lambda **kw: {"structured_profile": {"academic_stage": "11"}, "needs_follow_up": False, "follow_up_questions": []},
    )
    monkeypatch.setattr(
        "app.llm.report_writer.call_gemini_json",
        lambda system_prompt, **kw: (
            {"title": "Field Overview", "theory": "T", "scope": "S", "careers": ["C"]}
            if "Field Overview" in system_prompt
            else {"title": "Profile Analysis", "strengths": ["S"], "gaps": ["G"], "summary": "OK"}
        ),
    )

    # Should succeed because failed jobs do not count!
    r_ok = client.post(f"/api/students/{s_id}/reports/generate?mode=basic", headers=headers)
    assert r_ok.status_code == 200
    assert '"type": "done"' in r_ok.text

    # Now a completed job exists -> immediate second request hits 429 cooldown
    r_429 = client.post(f"/api/students/{s_id}/reports/generate?mode=basic", headers=headers)
    assert r_429.status_code == 429
