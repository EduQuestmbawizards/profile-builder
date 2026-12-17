import uuid

from fastapi.testclient import TestClient

from app.config import get_settings
from tests.conftest import as_authenticated, create_auth_user, make_jwt


def _uid() -> str:
    return str(uuid.uuid4())


def _create_admin(db_conn, email: str = "admin@example.com") -> tuple[str, dict[str, str]]:
    a_id = _uid()
    create_auth_user(db_conn, a_id, email)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_users (id, role, name, email, is_active)
                VALUES (%s, 'admin', 'Admin User', %s, true)
                """,
                (a_id, email),
            )
    return a_id, {"Authorization": f"Bearer {make_jwt(a_id, email)}"}


def test_non_admin_calling_each_admin_endpoint_gets_403(db_conn, client: TestClient):
    s_id, c_id = _uid(), _uid()
    create_auth_user(db_conn, s_id, "s_nonadmin@example.com")
    create_auth_user(db_conn, c_id, "c_nonadmin@example.com")

    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 's_nonadmin@example.com')}"}
    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'c_nonadmin@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "student", "name": "S"}, headers=s_headers)
    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C"}, headers=c_headers)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))

    endpoints = [
        ("GET", "/api/admin/overview", None),
        ("GET", "/api/admin/users", None),
        ("GET", f"/api/admin/users/{s_id}", None),
        ("POST", f"/api/admin/counsellors/{c_id}/approve", None),
        ("POST", f"/api/admin/counsellors/{c_id}/reject", None),
        ("POST", "/api/admin/assignments", {"student_id": s_id, "counsellor_id": c_id}),
        ("DELETE", "/api/admin/assignments", {"student_id": s_id, "counsellor_id": c_id}),
        ("POST", f"/api/admin/users/{s_id}/revoke", None),
        ("POST", f"/api/admin/users/{s_id}/restore", None),
        ("GET", "/api/admin/audit-logs", None),
    ]

    for headers in (s_headers, c_headers):
        for method, path, body in endpoints:
            res = client.request(method, path, json=body, headers=headers)
            assert res.status_code == 403, f"Expected 403 for {method} {path}, got {res.status_code}"


def test_revoked_user_with_valid_jwt_is_blocked_api_and_rls(db_conn, client: TestClient):
    _, admin_headers = _create_admin(db_conn)
    s_id = _uid()
    create_auth_user(db_conn, s_id, "revoked@example.com")
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 'revoked@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Revoked S"}, headers=s_headers)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("INSERT INTO pb_profiles (student_id, board) VALUES (%s, 'CBSE')", (s_id,))
            cur.execute(
                "INSERT INTO pb_reports (student_id, status, requires_review) VALUES (%s, 'published', false)",
                (s_id,),
            )

    # Active user works
    assert client.get("/api/auth/me", headers=s_headers).status_code == 200
    assert client.get(f"/api/students/{s_id}/profile", headers=s_headers).status_code == 200

    # Admin revokes access
    rev = client.post(f"/api/admin/users/{s_id}/revoke", headers=admin_headers)
    assert rev.status_code == 200

    # FastAPI immediately blocks with still-valid JWT
    assert client.get("/api/auth/me", headers=s_headers).status_code == 403
    assert client.get(f"/api/students/{s_id}/profile", headers=s_headers).status_code == 403
    assert client.get(f"/api/students/{s_id}/reports", headers=s_headers).status_code == 403

    # RLS immediately blocks even own pb_users row, pb_profiles, and pb_reports
    with db_conn.transaction():
        cur = as_authenticated(db_conn, s_id)
        cur.execute("SELECT * FROM pb_users WHERE id = %s", (s_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_profiles WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []

    # Admin restores access -> works again
    rest = client.post(f"/api/admin/users/{s_id}/restore", headers=admin_headers)
    assert rest.status_code == 200
    assert client.get("/api/auth/me", headers=s_headers).status_code == 200


def test_revoked_counsellor_invite_code_is_rejected(db_conn, client: TestClient):
    _, admin_headers = _create_admin(db_conn)
    c_id, s_id = _uid(), _uid()
    create_auth_user(db_conn, c_id, "c_revoked@example.com")
    create_auth_user(db_conn, s_id, "s_join@example.com")
    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'c_revoked@example.com')}"}
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 's_join@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C"}, headers=c_headers)
    assert client.post(f"/api/admin/counsellors/{c_id}/approve", headers=admin_headers).status_code == 200

    code = client.post("/api/counsellor/invite-codes", json={"max_uses": 10}, headers=c_headers).json()["code"]

    # Revoke counsellor
    assert client.post(f"/api/admin/users/{c_id}/revoke", headers=admin_headers).status_code == 200

    # Invite code redemption must fail because counsellor is revoked
    res = client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Joiner", "is_minor": False, "invite_code": code},
        headers=s_headers,
    )
    assert res.status_code == 400
    assert "not active" in res.json()["detail"].lower() or "not approved" in res.json()["detail"].lower()


def test_instant_signup_existing_email_changes_nothing_and_rate_limits(
    db_conn, client: TestClient, monkeypatch
):
    existing_id = _uid()
    create_auth_user(db_conn, existing_id, "existing@example.com")

    class FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        def json(self):
            return self._payload

    def fake_post(url, headers=None, json=None, timeout=None):
        assert json["email_confirm"] is True
        if json["email"] == "existing@example.com":
            return FakeResp(422, {"msg": "User already registered"})
        new_id = _uid()
        create_auth_user(db_conn, new_id, json["email"])
        return FakeResp(201, {"id": new_id, "email": json["email"]})

    monkeypatch.setattr("app.routers.auth.httpx.post", fake_post)

    # Admin role rejected
    admin_attempt = client.post(
        "/api/auth/signup",
        json={
            "role": "admin",
            "name": "Bad Admin",
            "email": "badadmin@example.com",
            "password": "password123",
        },
    )
    assert admin_attempt.status_code == 403

    # Existing email returns 409 and creates no pb_users row
    dup_res = client.post(
        "/api/auth/signup",
        json={
            "role": "student",
            "name": "Existing",
            "email": "existing@example.com",
            "password": "newpassword123",
        },
    )
    assert dup_res.status_code == 409
    with db_conn.cursor() as cur:
        cur.execute("SELECT * FROM pb_users WHERE email = 'existing@example.com'")
        assert cur.fetchall() == []
    db_conn.commit()

    # Fresh email succeeds immediately
    ok_res = client.post(
        "/api/auth/signup",
        json={
            "role": "student",
            "name": "Fresh Student",
            "email": "fresh@example.com",
            "password": "password123",
            "is_minor": False,
        },
    )
    assert ok_res.status_code == 201
    assert ok_res.json()["email"] == "fresh@example.com"
    assert ok_res.json()["is_active"] is True

    # Rate limit triggers after configured max requests
    monkeypatch.setenv("SIGNUP_RATE_LIMIT_MAX_REQUESTS", "2")
    get_settings.cache_clear()
    try:
        r1 = client.post(
            "/api/auth/signup",
            json={
                "role": "student",
                "name": "R1",
                "email": "r1@example.com",
                "password": "password123",
            },
        )
        # Already had 3 prior calls in the window -> immediately rate limited
        assert r1.status_code == 429
    finally:
        monkeypatch.setenv("SIGNUP_RATE_LIMIT_MAX_REQUESTS", "10")
        get_settings.cache_clear()


def test_admin_actions_logged_self_revoke_blocked_and_audit_survives_admin_delete(
    db_conn, client: TestClient
):
    admin_id, admin_headers = _create_admin(db_conn)
    other_app_user_id = _uid()
    create_auth_user(db_conn, other_app_user_id, "otherapp@example.com")  # NO pb_users row

    c_id, s_id = _uid(), _uid()
    create_auth_user(db_conn, c_id, "c_audit@example.com")
    create_auth_user(db_conn, s_id, "s_audit@example.com")
    client.post(
        "/api/auth/bootstrap",
        json={"role": "counsellor", "name": "C Audit"},
        headers={"Authorization": f"Bearer {make_jwt(c_id, 'c_audit@example.com')}"},
    )
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "S Audit", "is_minor": False},
        headers={"Authorization": f"Bearer {make_jwt(s_id, 's_audit@example.com')}"},
    )

    # Admin users list excludes other-app auth.users without pb_users row
    users_res = client.get("/api/admin/users", headers=admin_headers)
    assert users_res.status_code == 200
    listed_emails = {u["email"] for u in users_res.json()["items"]}
    assert "otherapp@example.com" not in listed_emails
    assert {"admin@example.com", "c_audit@example.com", "s_audit@example.com"} <= listed_emails

    # Admin cannot revoke themselves
    assert client.post(f"/api/admin/users/{admin_id}/revoke", headers=admin_headers).status_code == 400

    # Perform all 6 admin actions
    assert client.post(f"/api/admin/counsellors/{c_id}/approve", headers=admin_headers).status_code == 200
    assert (
        client.post(
            "/api/admin/assignments",
            json={"student_id": s_id, "counsellor_id": c_id},
            headers=admin_headers,
        ).status_code
        == 200
    )
    assert (
        client.request(
            "DELETE",
            "/api/admin/assignments",
            json={"student_id": s_id, "counsellor_id": c_id},
            headers=admin_headers,
        ).status_code
        == 200
    )
    assert client.post(f"/api/admin/counsellors/{c_id}/reject", headers=admin_headers).status_code == 200
    assert client.post(f"/api/admin/users/{s_id}/revoke", headers=admin_headers).status_code == 200
    assert client.post(f"/api/admin/users/{s_id}/restore", headers=admin_headers).status_code == 200

    logs_res = client.get("/api/admin/audit-logs", headers=admin_headers)
    assert logs_res.status_code == 200
    actions = [item["action"] for item in logs_res.json()["items"]]
    for expected in (
        "approve_counsellor",
        "assign_student",
        "unassign_student",
        "reject_counsellor",
        "revoke_access",
        "restore_access",
    ):
        assert expected in actions

    # Deleting the admin from auth.users preserves pb_admin_audit_log with admin_id = NULL
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("DELETE FROM auth.users WHERE id = %s", (admin_id,))

    with db_conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS cnt, COUNT(admin_id) AS non_null_admins FROM pb_admin_audit_log")
        row = cur.fetchone()
        assert row["cnt"] == 6
        assert row["non_null_admins"] == 0
