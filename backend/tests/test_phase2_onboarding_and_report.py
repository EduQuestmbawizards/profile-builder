import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from tests.conftest import as_authenticated, create_auth_user, make_jwt


def _uid() -> str:
    return str(uuid.uuid4())


def _full_profile_payload(*, free_text_pii: bool = False) -> dict:
    if free_text_pii:
        return {
            "class_name": "Grade 11",
            "board": "CBSE",
            "marks": {"Math": "95 at Delhi Public School", "Physics": "92"},
            "hobbies": ["Robotics with Aarav Sharma", "Chess"],
            "achievements": ["Won science fair at Delhi Public School, contact aarav.sharma@example.com"],
            "goals": {
                "primary_goal": "Aarav Sharma wants CS; guardian Meera Sharma (meera.guardian@example.com) supports",
                "target_major": "Computer Science",
            },
            "countries": ["USA", "India"],
            "budget": "Under $30k/year",
            "onboarding_step": 6,
            "is_complete": True,
        }
    return {
        "class_name": "Grade 11",
        "board": "CBSE",
        "marks": {"Math": "95", "Physics": "92"},
        "hobbies": ["Robotics", "Chess"],
        "achievements": ["Regional Science Fair Finalist"],
        "goals": {"primary_goal": "Study AI and Robotics", "target_major": "Computer Science"},
        "countries": ["USA", "India"],
        "budget": "Under $30k/year",
        "onboarding_step": 6,
        "is_complete": True,
    }


def _mock_gemini_response(payload: dict):
    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(payload)}]}}
                ]
            }

    return FakeResp()


def test_onboarding_draft_save_and_backend_validates_actual_profile_data(
    db_conn, client: TestClient
):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "draft@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'draft@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Draft"}, headers=headers)

    # Client sets is_complete=True and onboarding_step=6, but actual data is missing!
    incomplete = {
        "class_name": "Grade 11",
        "board": "",
        "marks": {},
        "hobbies": [],
        "achievements": [],
        "goals": {},
        "countries": [],
        "budget": "",
        "onboarding_step": 6,
        "is_complete": True,
    }
    put_res = client.put(f"/api/students/{s_id}/profile", json=incomplete, headers=headers)
    assert put_res.status_code == 200
    assert put_res.json()["is_complete"] is True

    # Backend must NOT trust is_complete=True; rejects Profiler and Report generation
    assert client.post(f"/api/students/{s_id}/profiler", json={}, headers=headers).status_code == 400
    assert client.post(f"/api/students/{s_id}/reports/generate", headers=headers).status_code == 400


def test_pii_never_sent_to_llm_including_free_text(db_conn, client: TestClient, monkeypatch):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "aarav.sharma@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'aarav.sharma@example.com')}"}

    client.post(
        "/api/auth/bootstrap",
        json={
            "role": "student",
            "name": "Aarav Sharma",
            "is_minor": True,
            "guardian_name": "Meera Sharma",
            "guardian_email": "meera.guardian@example.com",
        },
        headers=headers,
    )
    # Verify consent in DB so student is active
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET consent_status = 'verified' WHERE id = %s", (s_id,))

    client.put(
        f"/api/students/{s_id}/profile",
        json=_full_profile_payload(free_text_pii=True),
        headers=headers,
    )

    captured_payloads: list[str] = []

    def fake_gemini_post(url, json=None, timeout=None, **_kw):
        serialized = json["contents"][0]["parts"][0]["text"]
        captured_payloads.append(serialized)
        sys_text = json["systemInstruction"]["parts"][0]["text"]
        if "Profiler agent" in sys_text:
            return _mock_gemini_response(
                {
                    "structured_profile": {
                        "academic_stage": "Grade 11",
                        "board": "CBSE",
                        "academic_focus": ["Math", "Physics"],
                        "interests": ["Robotics", "Chess"],
                        "achievements_summary": ["Science fair"],
                        "target_fields": ["Computer Science"],
                        "target_countries": ["USA", "India"],
                        "budget_band": "Under $30k/year",
                    },
                    "needs_follow_up": False,
                    "follow_up_questions": [],
                }
            )
        if "Field Overview" in sys_text:
            return _mock_gemini_response(
                {
                    "title": "Field Overview",
                    "theory": "Computer science foundations.",
                    "scope": "Broad global scope.",
                    "careers": ["Software Engineer"],
                }
            )
        return _mock_gemini_response(
            {
                "title": "Profile Analysis",
                "strengths": ["Strong math"],
                "gaps": ["More projects"],
                "summary": "Solid foundation.",
            }
        )

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", fake_gemini_post)

    prof_res = client.post(
        f"/api/students/{s_id}/profiler",
        json={
            "follow_up_answers": {
                "q1": "Aarav Sharma at Delhi Public School, guardian Meera Sharma (meera.guardian@example.com)"
            }
        },
        headers=headers,
    )
    assert prof_res.status_code == 200

    gen_res = client.post(f"/api/students/{s_id}/reports/generate?mode=basic", headers=headers)
    assert gen_res.status_code == 200

    assert len(captured_payloads) == 3  # Profiler + Field Overview + Profile Analysis
    for raw_text in captured_payloads:
        lower = raw_text.lower()
        assert "aarav" not in lower
        assert "sharma" not in lower
        assert "aarav.sharma@example.com" not in lower
        assert "delhi public school" not in lower
        assert "meera" not in lower
        assert "meera.guardian@example.com" not in lower


def test_profiler_pydantic_validation_and_max_three_followup_questions(
    db_conn, client: TestClient, monkeypatch
):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "vague@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'vague@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Vague"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_full_profile_payload(), headers=headers)

    def fake_post(url, json=None, timeout=None, **_kw):
        return _mock_gemini_response(
            {
                "structured_profile": {"academic_stage": "Grade 11", "board": "CBSE"},
                "needs_follow_up": True,
                "follow_up_questions": ["Q1?", "Q2?", "Q3?", "Q4?", "Q5?"],
            }
        )

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", fake_post)

    res = client.post(f"/api/students/{s_id}/profiler", json={}, headers=headers)
    assert res.status_code == 200
    out = res.json()["profiler_output"]
    assert out["needs_follow_up"] is True
    assert len(out["follow_up_questions"]) == 3


def test_student_cannot_write_pb_profiler_outputs_via_rls(db_conn, client: TestClient):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "no_write@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'no_write@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "NoWrite"}, headers=headers)

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_conn.transaction():
            cur = as_authenticated(db_conn, s_id)
            cur.execute(
                "INSERT INTO pb_profiler_outputs (student_id, profiler_output) VALUES (%s, '{}')",
                (s_id,),
            )

    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO pb_profiler_outputs (student_id, profiler_output) VALUES (%s, '{\"a\":1}')",
                (s_id,),
            )

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_conn.transaction():
            cur = as_authenticated(db_conn, s_id)
            cur.execute(
                "UPDATE pb_profiler_outputs SET profiler_output = '{\"hacked\":true}' WHERE student_id = %s",
                (s_id,),
            )


def test_pb_profiler_outputs_and_pb_report_jobs_rls_isolation(db_conn, client: TestClient):
    revoked_s, minor_s, revoked_c, active_c = _uid(), _uid(), _uid(), _uid()
    for uid, em in [
        (revoked_s, "rev_s@example.com"),
        (minor_s, "min_s@example.com"),
        (revoked_c, "rev_c@example.com"),
        (active_c, "act_c@example.com"),
    ]:
        create_auth_user(db_conn, uid, em)

    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO pb_users (id, role, name, email, is_active) VALUES (%s, 'student', 'Rev S', 'rev_s@example.com', false)",
                (revoked_s,),
            )
            cur.execute(
                "INSERT INTO pb_users (id, role, name, email, is_minor, consent_status, is_active) VALUES (%s, 'student', 'Min S', 'min_s@example.com', true, 'pending', true)",
                (minor_s,),
            )
            cur.execute(
                "INSERT INTO pb_users (id, role, name, email, counsellor_status, is_active) VALUES (%s, 'counsellor', 'Rev C', 'rev_c@example.com', 'approved', false)",
                (revoked_c,),
            )
            cur.execute(
                "INSERT INTO pb_users (id, role, name, email, counsellor_status, is_active) VALUES (%s, 'counsellor', 'Act C', 'act_c@example.com', 'approved', true)",
                (active_c,),
            )
            # Link revoked_c to an active verified student? Link revoked_c to minor_s and active_c to minor_s
            cur.execute(
                "INSERT INTO pb_counsellor_students (counsellor_id, student_id) VALUES (%s, %s), (%s, %s)",
                (revoked_c, revoked_s, active_c, minor_s),
            )
            for sid in (revoked_s, minor_s):
                cur.execute(
                    "INSERT INTO pb_profiler_outputs (student_id, profiler_output) VALUES (%s, '{\"ok\":true}')",
                    (sid,),
                )
                cur.execute(
                    "INSERT INTO pb_report_jobs (student_id, triggered_by, status) VALUES (%s, %s, 'completed')",
                    (sid, sid),
                )

    # 1. Revoked student sees 0 rows
    with db_conn.transaction():
        cur = as_authenticated(db_conn, revoked_s)
        cur.execute("SELECT * FROM pb_profiler_outputs")
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_report_jobs")
        assert cur.fetchall() == []

    # 2. Unconsented minor sees 0 rows
    with db_conn.transaction():
        cur = as_authenticated(db_conn, minor_s)
        cur.execute("SELECT * FROM pb_profiler_outputs")
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_report_jobs")
        assert cur.fetchall() == []

    # 3. Revoked assigned counsellor sees 0 rows
    with db_conn.transaction():
        cur = as_authenticated(db_conn, revoked_c)
        cur.execute("SELECT * FROM pb_profiler_outputs")
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_report_jobs")
        assert cur.fetchall() == []

    # 4. Assigned counsellor of an unconsented minor sees 0 rows
    with db_conn.transaction():
        cur = as_authenticated(db_conn, active_c)
        cur.execute("SELECT * FROM pb_profiler_outputs WHERE student_id = %s", (minor_s,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_report_jobs WHERE student_id = %s", (minor_s,))
        assert cur.fetchall() == []


def test_stale_job_cleaned_and_two_parallel_generate_requests_only_one_runs(
    db_conn, client: TestClient, monkeypatch
):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "parallel@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'parallel@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Parallel"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_full_profile_payload(), headers=headers)

    # Seed a stale running job older than llm_timeout + 30s
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_report_jobs (student_id, triggered_by, status, current_step, updated_at)
                VALUES (%s, %s, 'running', 'Writing Field overview', now() - interval '5 minutes')
                """,
                (s_id, s_id),
            )

    barrier = threading.Event()

    def slow_gemini_post(url, json=None, timeout=None, **_kw):
        sys_text = json["systemInstruction"]["parts"][0]["text"]
        if "Profiler agent" in sys_text:
            barrier.wait(timeout=2.0)
            return _mock_gemini_response(
                {"structured_profile": {"academic_stage": "11"}, "needs_follow_up": False, "follow_up_questions": []}
            )
        if "Field Overview" in sys_text:
            return _mock_gemini_response(
                {"title": "Field Overview", "theory": "T", "scope": "S", "careers": ["C"]}
            )
        return _mock_gemini_response(
            {"title": "Profile Analysis", "strengths": ["S"], "gaps": ["G"], "summary": "Sum"}
        )

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", slow_gemini_post)
    monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "0")
    get_settings.cache_clear()

    def run_gen():
        res = client.post(f"/api/students/{s_id}/reports/generate?mode=basic", headers=headers)
        if res.status_code == 200:
            # Consume stream so job completes after barrier
            _ = res.text
        return res.status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(run_gen)
            time.sleep(0.15)
            f2 = pool.submit(run_gen)
            time.sleep(0.15)
            barrier.set()
            statuses = sorted([f1.result(), f2.result()])

        assert statuses == [200, 409]
    finally:
        monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "30")
        get_settings.cache_clear()


def test_basic_report_requires_review_rate_limit_and_llm_failure_no_partial_report(
    db_conn, client: TestClient, monkeypatch
):
    c_id, s_id = _uid(), _uid()
    create_auth_user(db_conn, c_id, "c_p2@example.com")
    create_auth_user(db_conn, s_id, "s_p2@example.com")
    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'c_p2@example.com')}"}
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 's_p2@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C"}, headers=c_headers)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))
    code = client.post("/api/counsellor/invite-codes", json={"max_uses": 5}, headers=c_headers).json()["code"]
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Managed", "is_minor": False, "invite_code": code},
        headers=s_headers,
    )
    client.put(f"/api/students/{s_id}/profile", json=_full_profile_payload(), headers=s_headers)

    # 1. LLM failure -> generic error, zero pb_reports rows, job marked failed
    def failing_post(url, json=None, timeout=None, **_kw):
        raise httpx.ReadTimeout("raw upstream timeout secret-detail")

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", failing_post)
    fail_res = client.post(f"/api/students/{s_id}/reports/generate", headers=s_headers)
    assert fail_res.status_code == 200  # SSE stream
    assert "raw upstream timeout" not in fail_res.text
    assert "Report generation failed. Please retry." in fail_res.text

    with db_conn.cursor() as cur:
        cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT status::text, error_message FROM pb_report_jobs WHERE student_id = %s", (s_id,))
        job = cur.fetchone()
        assert job["status"] == "failed"
        assert job["error_message"] == "Report generation failed. Please retry."

    # 2. Failed jobs do not count toward rate limits, so immediate retry is allowed
    retry_res = client.post(f"/api/students/{s_id}/reports/generate", headers=s_headers)
    assert retry_res.status_code == 200

    # 3. With cooldown cleared and working LLM -> creates draft report with requires_review=True
    def ok_post(url, json=None, timeout=None, **_kw):
        sys_text = json["systemInstruction"]["parts"][0]["text"]
        if "Profiler agent" in sys_text:
            return _mock_gemini_response(
                {"structured_profile": {"academic_stage": "11"}, "needs_follow_up": False, "follow_up_questions": []}
            )
        if "Field Overview" in sys_text:
            return _mock_gemini_response(
                {"title": "Field Overview", "theory": "T", "scope": "S", "careers": ["C"]}
            )
        return _mock_gemini_response(
            {"title": "Profile Analysis", "strengths": ["S"], "gaps": ["G"], "summary": "Sum"}
        )

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", ok_post)
    monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "0")
    get_settings.cache_clear()
    try:
        ok_res = client.post(f"/api/students/{s_id}/reports/generate?mode=basic", headers=s_headers)
        assert ok_res.status_code == 200
        assert '"type": "done"' in ok_res.text

        # Counsellor sees draft with requires_review=True and only 2 sections; student does not see draft
        c_reps = client.get(f"/api/students/{s_id}/reports", headers=c_headers).json()
        assert len(c_reps) == 1
        assert c_reps[0]["requires_review"] is True
        assert set(c_reps[0]["sections"].keys()) == {"field_overview", "profile_analysis"}
        assert client.get(f"/api/students/{s_id}/reports", headers=s_headers).json() == []
    finally:
        monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "30")
        get_settings.cache_clear()
