import json
import uuid
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.dev_recorder import run_budget_context
from app.llm.gemini_client import LLMError, call_gemini_json
from app.llm.researcher import firecrawl_scrape, tavily_search
from tests.conftest import create_auth_user, make_jwt


def test_dev_api_mode_record_and_replay_zero_live_calls_and_no_secrets_in_filename(
    tmp_path: Path, monkeypatch
):
    class FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self.content = json.dumps(payload).encode("utf-8")
            self._payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError("HTTP error")

        def json(self):
            return self._payload

    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    live_calls = 0

    def fake_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        nonlocal live_calls
        live_calls += 1
        if "openai.com" in url:
            return FakeResp(200, {"choices": [{"message": {"content": '{"ok": true}'}}]})
        if "tavily.com" in url:
            return FakeResp(200, {"results": [{"url": "https://example.edu/comp", "title": "Comp", "content": "..."}]})
        if "firecrawl.dev" in url:
            return FakeResp(200, {"success": True, "data": {"markdown": "Competition 2027"}})
        raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", fake_post)
    monkeypatch.setattr("app.llm.researcher.httpx.post", fake_post)

    rec_settings = Settings(
        dev_api_mode="record",
        dev_recordings_dir=str(tmp_path),
        llm_provider="openai",
        openai_api_key="sk-secret-key-should-not-appear",
        openai_model="gpt-4o-mini",
        tavily_api_key="tvly-secret-should-not-appear",
        firecrawl_api_key="fc-secret-should-not-appear",
    )

    assert call_gemini_json(system_prompt="s", user_payload={"student_name": "Aarav"}, settings=rec_settings) == {"ok": True}
    assert len(tavily_search("comp 2027", rec_settings)) == 1
    assert firecrawl_scrape("https://example.edu/comp", rec_settings)[0] is True
    assert live_calls == 3

    files = list(tmp_path.iterdir())
    assert len(files) == 3
    for f in files:
        assert "secret" not in f.name
        assert "aarav" not in f.name.lower()
        assert "sk-" not in f.read_text(encoding="utf-8")

    # Replay mode: zero HTTP calls allowed
    def fail_if_called(*a, **kw):
        raise AssertionError("Live HTTP call made in replay mode!")

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", fail_if_called)
    monkeypatch.setattr("app.llm.researcher.httpx.post", fail_if_called)

    replay_settings = Settings(
        dev_api_mode="replay",
        dev_recordings_dir=str(tmp_path),
        llm_provider="openai",
        openai_model="gpt-4o-mini",
    )
    assert call_gemini_json(system_prompt="s", user_payload={"student_name": "Aarav"}, settings=replay_settings) == {"ok": True}
    assert len(tavily_search("comp 2027", replay_settings)) == 1
    assert firecrawl_scrape("https://example.edu/comp", replay_settings)[0] is True

    # Missing recording fails clearly with zero HTTP calls
    try:
        call_gemini_json(system_prompt="unrecorded", user_payload={}, settings=replay_settings)
        raise AssertionError("Expected LLMError for missing recording")
    except LLMError as exc:
        assert "missing recording" in str(exc)


def test_per_run_call_caps_stop_run_before_cost_grows(tmp_path: Path, monkeypatch):
    class FakeResp:
        def __init__(self, payload: dict):
            self.status_code = 200
            self.content = json.dumps(payload).encode("utf-8")
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    def fake_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        if "openai.com" in url:
            return FakeResp({"choices": [{"message": {"content": '{"ok": true}'}}]})
        if "tavily.com" in url:
            return FakeResp({"results": []})
        return FakeResp({"success": True, "data": {"markdown": "ok"}})

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", fake_post)
    monkeypatch.setattr("app.llm.researcher.httpx.post", fake_post)

    settings = Settings(
        dev_api_mode="off",
        llm_provider="openai",
        openai_api_key="sk-test",
        openai_model="gpt-4o-mini",
        tavily_api_key="tvly-test",
        firecrawl_api_key="fc-test",
        max_tavily_calls_per_run=1,
        max_firecrawl_calls_per_run=1,
        max_llm_calls_per_run=1,
    )

    with run_budget_context(settings):
        call_gemini_json(system_prompt="s", user_payload={}, settings=settings)
        try:
            call_gemini_json(system_prompt="s2", user_payload={}, settings=settings)
            raise AssertionError("Expected LLM cap error")
        except LLMError as exc:
            assert "Per-run LLM cap" in str(exc)

        tavily_search("q1", settings)
        try:
            tavily_search("q2", settings)
            raise AssertionError("Expected Tavily cap error")
        except LLMError as exc:
            assert "Per-run Tavily cap" in str(exc)

        firecrawl_scrape("https://example.edu/1", settings)
        try:
            firecrawl_scrape("https://example.edu/2", settings)
            raise AssertionError("Expected Firecrawl cap error")
        except LLMError as exc:
            assert "Per-run Firecrawl cap" in str(exc)


def test_generate_mode_section_updates_only_requested_section(
    db_conn, client: TestClient, monkeypatch
):
    s_id = str(uuid.uuid4())
    create_auth_user(db_conn, s_id, "sec_mode@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'sec_mode@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "SecUser"}, headers=headers)
    client.put(
        f"/api/students/{s_id}/profile",
        json={
            "class_name": "Grade 11",
            "board": "CBSE",
            "marks": {"Math": "95"},
            "hobbies": ["Debate"],
            "achievements": ["Debate Winner"],
            "goals": {"primary_goal": "Management", "target_major": "Management"},
            "countries": ["India"],
            "budget": "Under $20k/year",
            "onboarding_step": 6,
            "is_complete": True,
        },
        headers=headers,
    )

    # Seed existing report v1 with custom field_overview
    client.post(
        f"/api/students/{s_id}/reports",
        json={
            "sections": {
                "field_overview": {"title": "Keep Me Overview", "theory": "T", "scope": "S", "careers": ["C"]},
                "profile_analysis": {"title": "Keep Me Analysis", "strengths": [], "gaps": [], "summary": ""},
                "competitions": [],
            }
        },
        headers=headers,
    )

    future = (date.today() + timedelta(days=30)).isoformat()
    monkeypatch.setattr(
        "app.llm.profiler.call_gemini_json",
        lambda **kw: {"structured_profile": {"academic_stage": "Grade 11"}, "needs_follow_up": False, "follow_up_questions": []},
    )
    monkeypatch.setattr("app.llm.dossier_researcher.is_safe_public_url", lambda u: True)
    monkeypatch.setattr("app.llm.memory_cache.get_embedding", lambda text, settings: [0.1] * 1536)

    seen_tavily_queries: list[str] = []

    def fake_tavily(query, settings, deadline_monotonic=None):
        seen_tavily_queries.append(query)
        return [{"url": "https://debate.example.edu/2027", "title": "Debate", "content": "..."}]

    monkeypatch.setattr("app.llm.dossier_researcher.tavily_search", fake_tavily)
    monkeypatch.setattr(
        "app.llm.dossier_researcher.firecrawl_scrape",
        lambda url, settings, deadline_monotonic=None: (
            True,
            f"Global Debate 2027 for Grade 11 in India. Deadline {future}.",
        ),
    )

    def fake_llm(system_prompt, user_payload, settings, timeout_override=None, **_kw):
        if "Suggest 5 to 8" in system_prompt:
            return {"names": ["Global Debate 2027"]}
        if "research extraction agent" in system_prompt.lower():
            return {
                "what_it_is": {"value": "Debate cup", "source_url": "https://debate.example.edu/2027"},
                "organizer": {"value": "Debate Org", "source_url": "https://debate.example.edu/2027"},
                "format": {"value": "Team debate", "source_url": "https://debate.example.edu/2027"},
                "official_url": "https://debate.example.edu/2027",
                "past_editions": [],
                "next_edition": {"status": "announced", "window": future, "source_url": "https://debate.example.edu/2027"},
                "deadline": {"value": future, "source_url": "https://debate.example.edu/2027"},
                "fee": {"value": "Not found, check official page", "source_url": "https://debate.example.edu/2027"},
                "eligibility": {
                    "status": "stated",
                    "summary": "Grade 11 in India",
                    "eligible_grades": [11],
                    "eligible_countries": ["India"],
                    "source_url": "https://debate.example.edu/2027",
                },
                "relevance_reason": "Fits Debate.",
                "profile_building_value": "Builds speaking skills.",
            }
        if "Field Overview" in system_prompt:
            return {"title": "New Overview Should Not Overwrite", "theory": "X", "scope": "Y", "careers": []}
        if "Profile Analysis" in system_prompt:
            return {"title": "New Analysis Should Not Overwrite", "strengths": [], "gaps": [], "summary": ""}
        return {"colleges": [], "roadmap": []}

    monkeypatch.setattr("app.llm.dossier_researcher.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.report_writer.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.graph.call_gemini_json", fake_llm)

    res = client.post(
        f"/api/students/{s_id}/reports/generate?mode=section&name=competitions",
        headers=headers,
    )
    assert res.status_code == 200
    assert '"type": "done"' in res.text
    # Only competitions queried
    assert len(seen_tavily_queries) == 1
    assert "Global Debate 2027" in seen_tavily_queries[0]

    reports = client.get(f"/api/students/{s_id}/reports", headers=headers).json()
    latest = reports[0]["sections"]
    assert latest["field_overview"]["title"] == "Keep Me Overview"
    assert len(latest["competitions"]) == 1
    assert latest["competitions"][0]["name"] == "Global Debate 2027"
