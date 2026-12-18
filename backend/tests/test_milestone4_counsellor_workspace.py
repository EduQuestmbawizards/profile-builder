import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.conftest import create_auth_user, make_jwt


def test_counsellor_workspace_edit_publish_notes_and_deadlines_isolation(
    db_conn, client: TestClient
):
    c_id = str(uuid.uuid4())
    s_ok = str(uuid.uuid4())
    s_minor = str(uuid.uuid4())
    s_revoked = str(uuid.uuid4())
    s_other = str(uuid.uuid4())

    for uid, em in [
        (c_id, "c_ws@example.com"),
        (s_ok, "s_ok@example.com"),
        (s_minor, "s_minor@example.com"),
        (s_revoked, "s_revoked@example.com"),
        (s_other, "s_other@example.com"),
    ]:
        create_auth_user(db_conn, uid, em)

    hc = {"Authorization": f"Bearer {make_jwt(c_id, 'c_ws@example.com')}"}
    hs_ok = {"Authorization": f"Bearer {make_jwt(s_ok, 's_ok@example.com')}"}
    hs_minor = {"Authorization": f"Bearer {make_jwt(s_minor, 's_minor@example.com')}"}
    hs_revoked = {"Authorization": f"Bearer {make_jwt(s_revoked, 's_revoked@example.com')}"}
    hs_other = {"Authorization": f"Bearer {make_jwt(s_other, 's_other@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "Counsellor A"}, headers=hc)
    with db_conn.cursor() as cur:
        cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))
    db_conn.commit()

    invite = client.post("/api/counsellor/invite-codes", json={"max_uses": 10}, headers=hc).json()["code"]

    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Consented Student", "invite_code": invite},
        headers=hs_ok,
    )
    client.post(
        "/api/auth/bootstrap",
        json={
            "role": "student",
            "name": "Unconsented Minor",
            "is_minor": True,
            "guardian_name": "Parent",
            "guardian_email": "parent@example.com",
            "invite_code": invite,
        },
        headers=hs_minor,
    )
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Revoked Student", "invite_code": invite},
        headers=hs_revoked,
    )
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Other Student"}, headers=hs_other)

    with db_conn.cursor() as cur:
        cur.execute("UPDATE pb_users SET is_active = false WHERE id = %s", (s_revoked,))
    db_conn.commit()

    # Counsellor blocked for unconsented minor, revoked student, and unassigned student
    assert client.get(f"/api/counsellor/students/{s_minor}", headers=hc).status_code == 403
    assert client.get(f"/api/counsellor/students/{s_revoked}", headers=hc).status_code == 403
    assert client.get(f"/api/counsellor/students/{s_other}", headers=hc).status_code == 403

    # Consented student creates a draft report (requires_review=true because counsellor-managed)
    future = (date.today() + timedelta(days=20)).isoformat()
    rep = client.post(
        f"/api/students/{s_ok}/reports",
        json={
            "sections": {
                "competitions": [
                    {"name": "Comp 1", "deadline": future, "fee": "Free", "eligibility": "India", "source_url": "https://a.edu", "verified_on": "2026-12-18"},
                    {"name": "Comp 2", "deadline": future, "fee": "Free", "eligibility": "India", "source_url": "https://b.edu", "verified_on": "2026-12-18"},
                ]
            }
        },
        headers=hs_ok,
    ).json()
    rep_id = rep["id"]
    assert rep["requires_review"] is True
    assert rep["status"] == "draft"

    # Student CANNOT see draft report via API
    assert client.get(f"/api/students/{s_ok}/reports", headers=hs_ok).json() == []
    assert client.get(f"/api/students/{s_ok}/reports/{rep_id}", headers=hs_ok).status_code == 404

    # Counsellor adds private note; student cannot access counsellor endpoints or see notes via RLS
    note = client.post(
        f"/api/counsellor/students/{s_ok}/notes",
        json={"body": "Private observation: needs stronger essay."},
        headers=hc,
    )
    assert note.status_code == 201
    note_id = note.json()["id"]
    assert client.get(f"/api/counsellor/students/{s_ok}/notes", headers=hs_ok).status_code == 403

    with db_conn.cursor() as cur:
        cur.execute("SET LOCAL ROLE authenticated")
        cur.execute("SELECT set_config('request.jwt.claim.sub', %s, true)", (s_ok,))
        cur.execute("SELECT * FROM pb_counsellor_notes WHERE student_id = %s", (s_ok,))
        assert cur.fetchall() == []
    db_conn.rollback()

    # Counsellor edits report (removes Comp 2) and publishes it
    edited = client.put(
        f"/api/counsellor/students/{s_ok}/reports/{rep_id}",
        json={
            "sections": {
                "competitions": [
                    {"name": "Comp 1", "deadline": future, "fee": "Free", "eligibility": "India", "source_url": "https://a.edu", "verified_on": "2026-12-18"}
                ]
            }
        },
        headers=hc,
    )
    assert edited.status_code == 200
    assert len(edited.json()["sections"]["competitions"]) == 1

    pub = client.post(f"/api/counsellor/students/{s_ok}/reports/{rep_id}/publish", headers=hc)
    assert pub.status_code == 200
    assert pub.json()["status"] == "published"

    # Now student CAN see published report (without private notes)
    visible = client.get(f"/api/students/{s_ok}/reports", headers=hs_ok).json()
    assert len(visible) == 1
    assert visible[0]["id"] == rep_id

    # Upcoming deadlines across assigned students
    client.post(
        f"/api/students/{s_ok}/roadmap",
        json={"title": "Submit Comp 1", "due_date": future, "status": "todo"},
        headers=hs_ok,
    )
    dl = client.get("/api/counsellor/deadlines", headers=hc)
    assert dl.status_code == 200
    titles = [d["title"] for d in dl.json()]
    assert "Submit Comp 1" in titles
    assert "Comp 1" in titles

    # Counsellor deletes own note
    assert client.delete(f"/api/counsellor/students/{s_ok}/notes/{note_id}", headers=hc).status_code == 204

    # Revoked counsellor blocked immediately
    with db_conn.cursor() as cur:
        cur.execute("UPDATE pb_users SET is_active = false WHERE id = %s", (c_id,))
    db_conn.commit()
    assert client.get(f"/api/counsellor/students/{s_ok}", headers=hc).status_code == 403
    assert client.get("/api/counsellor/deadlines", headers=hc).status_code == 403
