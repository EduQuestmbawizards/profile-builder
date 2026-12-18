import uuid

from fastapi.testclient import TestClient

from app.llm.graph import _WRITER_SYNTHESIS_PROMPT
from app.llm.report_writer import _FIELD_OVERVIEW_PROMPT, _PROFILE_ANALYSIS_PROMPT
from app.pdf_export import build_report_html
from tests.conftest import create_auth_user, make_jwt


def test_pdf_export_renders_html_and_returns_pdf_bytes_with_auth_checks(
    db_conn, client: TestClient, monkeypatch
):
    s1 = str(uuid.uuid4())
    s2 = str(uuid.uuid4())
    create_auth_user(db_conn, s1, "pdf_s1@example.com")
    create_auth_user(db_conn, s2, "pdf_s2@example.com")
    h1 = {"Authorization": f"Bearer {make_jwt(s1, 'pdf_s1@example.com')}"}
    h2 = {"Authorization": f"Bearer {make_jwt(s2, 'pdf_s2@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "student", "name": "PDF Student"}, headers=h1)
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Other"}, headers=h2)

    rep = client.post(
        f"/api/students/{s1}/reports",
        json={
            "sections": {
                "field_overview": {"title": "Field Overview", "theory": "Management", "scope": "Global", "careers": ["Founder"]},
                "competitions": [{"name": "Wharton <script>alert(1)</script>", "deadline": "2027-02-15", "fee": "Free", "eligibility": "India", "source_url": "https://wharton.upenn.edu", "verified_on": "2026-12-18"}],
            }
        },
        headers=h1,
    ).json()
    rep_id = rep["id"]

    # HTML escapes XSS
    rendered_html = build_report_html(rep, student_name="PDF Student")
    assert "<script>alert(1)</script>" not in rendered_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered_html

    monkeypatch.setattr("app.pdf_export.render_report_pdf", lambda report, student_name="You": b"%PDF-1.4\n%mock\n")

    # Other student gets 403
    assert client.get(f"/api/students/{s1}/reports/{rep_id}/pdf", headers=h2).status_code == 403

    res = client.get(f"/api/students/{s1}/reports/{rep_id}/pdf", headers=h1)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-1.4")


def test_delete_account_deletes_pb_rows_only_and_never_auth_users(db_conn, client: TestClient):
    s_id = str(uuid.uuid4())
    create_auth_user(db_conn, s_id, "del_pb@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'del_pb@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Delete Me"}, headers=headers)
    client.post(f"/api/students/{s_id}/roadmap", json={"title": "Task 1"}, headers=headers)

    res = client.delete("/api/auth/account", headers=headers)
    assert res.status_code == 204

    with db_conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pb_users WHERE id = %s", (s_id,))
        assert cur.fetchone() is None
        cur.execute("SELECT 1 FROM pb_roadmap_tasks WHERE student_id = %s", (s_id,))
        assert cur.fetchone() is None
        # auth.users MUST remain untouched
        cur.execute("SELECT 1 FROM auth.users WHERE id = %s", (s_id,))
        assert cur.fetchone() is not None


def test_student_facing_prompts_require_second_person_you():
    for prompt in (_FIELD_OVERVIEW_PROMPT, _PROFILE_ANALYSIS_PROMPT, _WRITER_SYNTHESIS_PROMPT):
        assert 'as "you"' in prompt
        assert 'NEVER in the third person as "the student"' in prompt
