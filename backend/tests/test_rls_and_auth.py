import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from tests.conftest import as_authenticated, as_service_role, create_auth_user, make_jwt


def _uid() -> str:
    return str(uuid.uuid4())


def test_student_cannot_read_other_student_data_rls_and_api(db_conn, client: TestClient):
    s1_id, s2_id = _uid(), _uid()
    create_auth_user(db_conn, s1_id, "s1@example.com")
    create_auth_user(db_conn, s2_id, "s2@example.com")

    # Bootstrap both as adult students
    r1 = client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Student One", "is_minor": False},
        headers={"Authorization": f"Bearer {make_jwt(s1_id, 's1@example.com')}"},
    )
    r2 = client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Student Two", "is_minor": False},
        headers={"Authorization": f"Bearer {make_jwt(s2_id, 's2@example.com')}"},
    )
    assert r1.status_code == 200
    assert r2.status_code == 200

    # Seed profile, report, roadmap task for Student Two
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO pb_profiles (student_id, class, board) VALUES (%s, '12', 'CBSE')",
                (s2_id,),
            )
            cur.execute(
                "INSERT INTO pb_reports (student_id, status, sections) VALUES (%s, 'published', '{\"summary\":\"secret\"}')",
                (s2_id,),
            )
            cur.execute(
                "INSERT INTO pb_roadmap_tasks (student_id, title) VALUES (%s, 'Apply MIT')",
                (s2_id,),
            )

    # RLS check: Student One authenticated in Postgres sees 0 rows of Student Two
    with db_conn.transaction():
        cur = as_authenticated(db_conn, s1_id)
        cur.execute("SELECT * FROM pb_profiles WHERE student_id = %s", (s2_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s2_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_roadmap_tasks WHERE student_id = %s", (s2_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_users WHERE id = %s", (s2_id,))
        assert cur.fetchall() == []

    # FastAPI check: Student One gets 403 for Student Two's endpoints
    s1_headers = {"Authorization": f"Bearer {make_jwt(s1_id, 's1@example.com')}"}
    assert client.get(f"/api/students/{s2_id}/profile", headers=s1_headers).status_code == 403
    assert client.get(f"/api/students/{s2_id}/reports", headers=s1_headers).status_code == 403

    # Student Two can read their own data via FastAPI
    s2_headers = {"Authorization": f"Bearer {make_jwt(s2_id, 's2@example.com')}"}
    prof = client.get(f"/api/students/{s2_id}/profile", headers=s2_headers)
    assert prof.status_code == 200
    assert prof.json()["board"] == "CBSE"


def test_student_cannot_set_own_role_to_admin_and_bootstrap_idempotent(db_conn, client: TestClient):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "student@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'student@example.com')}"}

    # Bootstrap with role=admin must be rejected
    res_admin = client.post(
        "/api/auth/bootstrap",
        json={"role": "admin", "name": "Hacker"},
        headers=headers,
    )
    assert res_admin.status_code == 403

    # Bootstrap legitimately as student
    res_ok = client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Normal Student", "is_minor": False},
        headers=headers,
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["role"] == "student"

    # Idempotency: calling bootstrap again with counsellor/minor must NOT change stored values
    res_idem = client.post(
        "/api/auth/bootstrap",
        json={"role": "counsellor", "name": "Changed", "is_minor": True},
        headers=headers,
    )
    assert res_idem.status_code == 200
    assert res_idem.json()["role"] == "student"
    assert res_idem.json()["is_minor"] is False
    assert res_idem.json()["counsellor_status"] is None

    # Privilege + RLS check: authenticated user cannot UPDATE own role to admin or INSERT into pb_users
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_conn.transaction():
            cur = as_authenticated(db_conn, s_id)
            cur.execute("UPDATE pb_users SET role = 'admin' WHERE id = %s", (s_id,))

    with db_conn.cursor() as cur:
        cur.execute("SELECT role::text FROM pb_users WHERE id = %s", (s_id,))
        assert cur.fetchone()["role"] == "student"

    new_id = _uid()
    create_auth_user(db_conn, new_id, "rogue@example.com")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_conn.transaction():
            cur = as_authenticated(db_conn, new_id)
            cur.execute(
                "INSERT INTO pb_users (id, role, name, email) VALUES (%s, 'admin', 'Rogue', 'rogue@example.com')",
                (new_id,),
            )


def test_pending_counsellor_denied_access_and_invite_codes_require_approval(db_conn, client: TestClient):
    c_id, s_id = _uid(), _uid()
    create_auth_user(db_conn, c_id, "counsellor@example.com")
    create_auth_user(db_conn, s_id, "student@example.com")
    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'counsellor@example.com')}"}
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 'student@example.com')}"}

    # Counsellor always bootstraps as pending
    c_res = client.post(
        "/api/auth/bootstrap",
        json={"role": "counsellor", "name": "Pending Counsellor"},
        headers=c_headers,
    )
    assert c_res.status_code == 200
    assert c_res.json()["counsellor_status"] == "pending"

    # Pending counsellor cannot create or list invite codes via API
    assert client.post("/api/counsellor/invite-codes", json={}, headers=c_headers).status_code == 403
    assert client.get("/api/counsellor/invite-codes", headers=c_headers).status_code == 403
    assert client.get("/api/counsellor/students", headers=c_headers).status_code == 403

    # Even if a link & profile existed in DB, pending counsellor is blocked by RLS and FastAPI
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Student", "is_minor": False},
        headers=s_headers,
    )
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO pb_counsellor_students (counsellor_id, student_id) VALUES (%s, %s)",
                (c_id, s_id),
            )
            cur.execute(
                "INSERT INTO pb_profiles (student_id, board) VALUES (%s, 'IB')",
                (s_id,),
            )
            cur.execute(
                "INSERT INTO pb_invite_codes (code, counsellor_id) VALUES ('PB-PENDING1', %s)",
                (c_id,),
            )

    with db_conn.transaction():
        cur = as_authenticated(db_conn, c_id)
        cur.execute("SELECT * FROM pb_profiles WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_invite_codes WHERE counsellor_id = %s", (c_id,))
        assert cur.fetchall() == []

    assert client.get(f"/api/students/{s_id}/profile", headers=c_headers).status_code == 403

    # Unapproved counsellor's invite code cannot be redeemed
    s2_id = _uid()
    create_auth_user(db_conn, s2_id, "s2@example.com")
    s2_res = client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "S2", "is_minor": False, "invite_code": "PB-PENDING1"},
        headers={"Authorization": f"Bearer {make_jwt(s2_id, 's2@example.com')}"},
    )
    assert s2_res.status_code == 400
    assert "not approved" in s2_res.json()["detail"].lower()


def test_self_inserted_consent_and_self_linking_denied_by_rls(db_conn, client: TestClient):
    s_id, c_id = _uid(), _uid()
    create_auth_user(db_conn, s_id, "minor@example.com")
    create_auth_user(db_conn, c_id, "counsellor@example.com")

    client.post(
        "/api/auth/bootstrap",
        json={"role": "counsellor", "name": "Approved C"},
        headers={"Authorization": f"Bearer {make_jwt(c_id, 'counsellor@example.com')}"},
    )
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))

    # Minor student cannot use own email as guardian email
    bad_minor = client.post(
        "/api/auth/bootstrap",
        json={
            "role": "student",
            "name": "Minor",
            "is_minor": True,
            "guardian_name": "Self",
            "guardian_email": "minor@example.com",
        },
        headers={"Authorization": f"Bearer {make_jwt(s_id, 'minor@example.com')}"},
    )
    assert bad_minor.status_code == 400

    # Valid minor signup creates pending consent
    ok_minor = client.post(
        "/api/auth/bootstrap",
        json={
            "role": "student",
            "name": "Minor",
            "is_minor": True,
            "guardian_name": "Parent",
            "guardian_email": "parent@example.com",
        },
        headers={"Authorization": f"Bearer {make_jwt(s_id, 'minor@example.com')}"},
    )
    assert ok_minor.status_code == 200
    assert ok_minor.json()["consent_status"] == "pending"

    # Pending minor cannot access own profile via API
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 'minor@example.com')}"}
    assert client.get(f"/api/students/{s_id}/profile", headers=s_headers).status_code == 403

    # RLS: student cannot self-insert into pb_consent_records
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_conn.transaction():
            cur = as_authenticated(db_conn, s_id)
            cur.execute(
                """
                INSERT INTO pb_consent_records (student_id, guardian_name, guardian_email, token_hash, token_expires_at, verified_at)
                VALUES (%s, 'Fake', 'fake@example.com', 'fakehash', now() + interval '1 day', now())
                """,
                (s_id,),
            )

    # RLS: student cannot self-link to a counsellor in pb_counsellor_students
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_conn.transaction():
            cur = as_authenticated(db_conn, s_id)
            cur.execute(
                "INSERT INTO pb_counsellor_students (counsellor_id, student_id) VALUES (%s, %s)",
                (c_id, s_id),
            )


def test_counsellor_managed_student_cannot_read_draft_report_and_notes(db_conn, client: TestClient):
    c_id, s_id = _uid(), _uid()
    create_auth_user(db_conn, c_id, "c@example.com")
    create_auth_user(db_conn, s_id, "s@example.com")
    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'c@example.com')}"}
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 's@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C"}, headers=c_headers)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))

    code_res = client.post("/api/counsellor/invite-codes", json={"max_uses": 5}, headers=c_headers)
    assert code_res.status_code == 201
    code = code_res.json()["code"]

    s_res = client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "S", "is_minor": False, "invite_code": code},
        headers=s_headers,
    )
    assert s_res.status_code == 200
    assert s_res.json()["counsellor_id"] == c_id

    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO pb_reports (student_id, status, sections) VALUES (%s, 'draft', '{\"draft\":true}')",
                (s_id,),
            )
            cur.execute(
                "INSERT INTO pb_reports (student_id, status, sections) VALUES (%s, 'published', '{\"pub\":true}')",
                (s_id,),
            )
            cur.execute(
                "INSERT INTO pb_counsellor_notes (counsellor_id, student_id, body) VALUES (%s, %s, 'Private note')",
                (c_id, s_id),
            )

    # RLS: student sees only published report and zero counsellor notes
    with db_conn.transaction():
        cur = as_authenticated(db_conn, s_id)
        cur.execute("SELECT status::text FROM pb_reports WHERE student_id = %s", (s_id,))
        statuses = [r["status"] for r in cur.fetchall()]
        assert statuses == ["published"]

        cur.execute("SELECT * FROM pb_counsellor_notes WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []

    # FastAPI: student gets only published report, counsellor gets both draft and published
    s_reports = client.get(f"/api/students/{s_id}/reports", headers=s_headers)
    assert s_reports.status_code == 200
    assert [r["status"] for r in s_reports.json()] == ["published"]

    c_reports = client.get(f"/api/students/{s_id}/reports", headers=c_headers)
    assert c_reports.status_code == 200
    assert len(c_reports.json()) == 2


def test_authenticated_user_cannot_call_redeem_invite_code_rpc(db_conn, client: TestClient):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "s@example.com")
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "S", "is_minor": False},
        headers={"Authorization": f"Bearer {make_jwt(s_id, 's@example.com')}"},
    )

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db_conn.transaction():
            cur = as_authenticated(db_conn, s_id)
            cur.execute("SELECT pb_redeem_invite_code('PB-ANYCODE', %s::uuid)", (s_id,))


def test_atomic_invite_code_redemption_respects_max_uses(db_conn, client: TestClient):
    c_id = _uid()
    create_auth_user(db_conn, c_id, "c@example.com")
    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'c@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C"}, headers=c_headers)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))

    code_res = client.post("/api/counsellor/invite-codes", json={"max_uses": 2}, headers=c_headers)
    code = code_res.json()["code"]

    student_ids = [_uid() for _ in range(5)]
    for idx, sid in enumerate(student_ids):
        create_auth_user(db_conn, sid, f"s{idx}@example.com")

    def redeem(idx_and_id):
        idx, sid = idx_and_id
        return client.post(
            "/api/auth/bootstrap",
            json={
                "role": "student",
                "name": f"Student {idx}",
                "is_minor": False,
                "invite_code": code,
            },
            headers={"Authorization": f"Bearer {make_jwt(sid, f's{idx}@example.com')}"},
        ).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(redeem, enumerate(student_ids)))

    assert results.count(200) == 2
    assert results.count(400) == 3

    with db_conn.cursor() as cur:
        cur.execute("SELECT uses_count FROM pb_invite_codes WHERE code = %s", (code,))
        assert cur.fetchone()["uses_count"] == 2


def test_consent_verify_button_single_use_resend_ratelimit_and_prod_fail_closed(
    db_conn, client: TestClient, caplog, monkeypatch
):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "minor2@example.com")
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 'minor2@example.com')}"}

    with caplog.at_level("INFO", logger="pb.email"):
        res = client.post(
            "/api/auth/bootstrap",
            json={
                "role": "student",
                "name": "Minor Two",
                "is_minor": True,
                "guardian_name": "Parent Two",
                "guardian_email": "parent2@example.com",
            },
            headers=s_headers,
        )
    assert res.status_code == 200
    assert "token" not in res.json()

    # Extract raw token from dev log
    log_lines = [r.message for r in caplog.records if "consent/verify?token=" in r.message]
    assert len(log_lines) == 1
    raw_token = log_lines[0].split("token=")[-1].strip()

    # Resend immediately -> 429 rate limited
    resend_fast = client.post("/api/consent/resend", headers=s_headers)
    assert resend_fast.status_code == 429

    # Verify with confirmed=False -> 400
    unconfirmed = client.post("/api/consent/verify", json={"token": raw_token, "confirmed": False})
    assert unconfirmed.status_code == 400

    # Verify with confirmed=True -> 200
    confirmed = client.post("/api/consent/verify", json={"token": raw_token, "confirmed": True})
    assert confirmed.status_code == 200

    # Reusing same token -> 400 (single-use)
    reused = client.post("/api/consent/verify", json={"token": raw_token, "confirmed": True})
    assert reused.status_code == 400

    # Student can now access profile
    assert client.get(f"/api/students/{s_id}/profile", headers=s_headers).status_code == 200

    # Production mode without SMTP fails closed
    s_prod_id = _uid()
    create_auth_user(db_conn, s_prod_id, "minor_prod@example.com")
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    try:
        prod_res = client.post(
            "/api/auth/bootstrap",
            json={
                "role": "student",
                "name": "Minor Prod",
                "is_minor": True,
                "guardian_name": "Parent Prod",
                "guardian_email": "parent_prod@example.com",
            },
            headers={"Authorization": f"Bearer {make_jwt(s_prod_id, 'minor_prod@example.com')}"},
        )
        assert prod_res.status_code == 503
    finally:
        monkeypatch.setenv("APP_ENV", "development")
        get_settings.cache_clear()


def test_user_without_pb_users_row_has_no_access(db_conn, client: TestClient):
    ghost_id = _uid()
    create_auth_user(db_conn, ghost_id, "ghost@example.com")
    ghost_headers = {"Authorization": f"Bearer {make_jwt(ghost_id, 'ghost@example.com')}"}

    assert client.get("/api/auth/me", headers=ghost_headers).status_code == 403

    with db_conn.transaction():
        cur = as_authenticated(db_conn, ghost_id)
        cur.execute("SELECT * FROM pb_opportunities")
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_facts")
        assert cur.fetchall() == []


def test_backend_can_read_and_write_pb_tables_as_service_role(db_conn):
    u_id = _uid()
    create_auth_user(db_conn, u_id, "svc@example.com")

    with db_conn.transaction():
        cur = as_service_role(db_conn)
        cur.execute(
            """
            INSERT INTO pb_users (id, role, name, email)
            VALUES (%s, 'student', 'Service User', 'svc@example.com')
            RETURNING id::text, role::text
            """,
            (u_id,),
        )
        user_row = cur.fetchone()
        assert user_row["id"] == u_id
        assert user_row["role"] == "student"

        cur.execute(
            "INSERT INTO pb_profiles (student_id, board) VALUES (%s, 'ICSE') RETURNING board",
            (u_id,),
        )
        assert cur.fetchone()["board"] == "ICSE"

        cur.execute(
            "INSERT INTO pb_reports (student_id, status, requires_review) VALUES (%s, 'draft', false) RETURNING requires_review",
            (u_id,),
        )
        assert cur.fetchone()["requires_review"] is False


def test_counsellor_cannot_read_unconsented_minor_rls_and_api(db_conn, client: TestClient):
    c_id, s_id = _uid(), _uid()
    create_auth_user(db_conn, c_id, "c_minor@example.com")
    create_auth_user(db_conn, s_id, "minor_unconsented@example.com")
    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'c_minor@example.com')}"}
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 'minor_unconsented@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "Counsellor"}, headers=c_headers)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))

    code = client.post("/api/counsellor/invite-codes", json={"max_uses": 5}, headers=c_headers).json()["code"]

    s_res = client.post(
        "/api/auth/bootstrap",
        json={
            "role": "student",
            "name": "Pending Minor",
            "is_minor": True,
            "guardian_name": "Parent",
            "guardian_email": "parent_unconsented@example.com",
            "invite_code": code,
        },
        headers=s_headers,
    )
    assert s_res.status_code == 200
    assert s_res.json()["consent_status"] == "pending"

    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("INSERT INTO pb_profiles (student_id, board) VALUES (%s, 'CBSE')", (s_id,))
            cur.execute(
                "INSERT INTO pb_reports (student_id, status, requires_review) VALUES (%s, 'draft', true)",
                (s_id,),
            )

    # RLS check: approved counsellor cannot read unconsented minor's pb_users, pb_profiles, or pb_reports
    with db_conn.transaction():
        cur = as_authenticated(db_conn, c_id)
        cur.execute("SELECT * FROM pb_users WHERE id = %s", (s_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_profiles WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []

    # FastAPI check: counsellor blocked from unconsented minor endpoints & list
    assert client.get(f"/api/students/{s_id}/profile", headers=c_headers).status_code == 403
    assert client.get(f"/api/students/{s_id}/reports", headers=c_headers).status_code == 403
    assert client.get("/api/counsellor/students", headers=c_headers).json() == []


def test_student_cannot_read_draft_after_counsellor_link_deleted_rls_and_api(db_conn, client: TestClient):
    c_id, s_id, ind_id = _uid(), _uid(), _uid()
    create_auth_user(db_conn, c_id, "c_del@example.com")
    create_auth_user(db_conn, s_id, "s_del@example.com")
    create_auth_user(db_conn, ind_id, "ind@example.com")

    c_headers = {"Authorization": f"Bearer {make_jwt(c_id, 'c_del@example.com')}"}
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 's_del@example.com')}"}
    ind_headers = {"Authorization": f"Bearer {make_jwt(ind_id, 'ind@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "counsellor", "name": "C"}, headers=c_headers)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET counsellor_status = 'approved' WHERE id = %s", (c_id,))

    code = client.post("/api/counsellor/invite-codes", json={"max_uses": 5}, headers=c_headers).json()["code"]
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Managed Student", "is_minor": False, "invite_code": code},
        headers=s_headers,
    )
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Independent Student", "is_minor": False},
        headers=ind_headers,
    )

    # Create draft via backend for managed student -> requires_review=true
    managed_rep = client.post(
        f"/api/students/{s_id}/reports",
        json={"sections": {"overview": "managed draft"}},
        headers=c_headers,
    )
    assert managed_rep.status_code == 201
    assert managed_rep.json()["requires_review"] is True

    # Create draft via backend for independent student -> requires_review=false
    ind_rep = client.post(
        f"/api/students/{ind_id}/reports",
        json={"sections": {"overview": "ind draft"}},
        headers=ind_headers,
    )
    assert ind_rep.status_code == 201
    assert ind_rep.json()["requires_review"] is False

    # Independent student CAN see their own draft (requires_review=false, no counsellor)
    assert len(client.get(f"/api/students/{ind_id}/reports", headers=ind_headers).json()) == 1

    # Delete the counsellor link for the managed student
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("DELETE FROM pb_counsellor_students WHERE student_id = %s", (s_id,))

    # Even after link deletion, managed student's draft has requires_review=true -> still hidden!
    with db_conn.transaction():
        cur = as_authenticated(db_conn, s_id)
        cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []

    assert client.get(f"/api/students/{s_id}/reports", headers=s_headers).json() == []


def test_deleting_auth_user_cascades_to_pb_users_and_child_rows(db_conn, client: TestClient):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "cascade@example.com")
    s_headers = {"Authorization": f"Bearer {make_jwt(s_id, 'cascade@example.com')}"}

    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Cascade Student", "is_minor": False},
        headers=s_headers,
    )
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("INSERT INTO pb_profiles (student_id, board) VALUES (%s, 'IB')", (s_id,))
            cur.execute("DELETE FROM auth.users WHERE id = %s", (s_id,))

    with db_conn.cursor() as cur:
        cur.execute("SELECT * FROM pb_users WHERE id = %s", (s_id,))
        assert cur.fetchall() == []
        cur.execute("SELECT * FROM pb_profiles WHERE student_id = %s", (s_id,))
        assert cur.fetchall() == []
