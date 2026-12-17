import base64
import hashlib
import hmac
import json
import time
import uuid

import jwt
from fastapi.testclient import TestClient

from tests.conftest import TEST_ISSUER, create_auth_user, make_jwt


def _b64url(data: dict) -> str:
    raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _base_claims(user_id: str, email: str, *, issuer: str = TEST_ISSUER, exp_offset: int = 3600) -> dict:
    now = int(time.time())
    return {
        "sub": user_id,
        "email": email,
        "aud": "authenticated",
        "iss": issuer,
        "role": "authenticated",
        "iat": now,
        "exp": now + exp_offset,
    }


def test_hs256_placeholder_secret_rejected_401(db_conn, client: TestClient):
    u_id = str(uuid.uuid4())
    create_auth_user(db_conn, u_id, "hs_placeholder@example.com")
    token = jwt.encode(
        _base_claims(u_id, "hs_placeholder@example.com"),
        "YOUR_SUPABASE_JWT_SECRET",
        algorithm="HS256",
    )
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_hs256_empty_secret_rejected_401(db_conn, client: TestClient):
    u_id = str(uuid.uuid4())
    create_auth_user(db_conn, u_id, "hs_empty@example.com")
    header = _b64url({"alg": "HS256", "typ": "JWT"})
    payload = _b64url(_base_claims(u_id, "hs_empty@example.com"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = base64.urlsafe_b64encode(
        hmac.new(b"", signing_input, hashlib.sha256).digest()
    ).rstrip(b"=").decode("ascii")
    token = f"{header}.{payload}.{sig}"
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_alg_none_token_rejected_401(db_conn, client: TestClient):
    u_id = str(uuid.uuid4())
    create_auth_user(db_conn, u_id, "alg_none@example.com")
    header = _b64url({"alg": "none", "typ": "JWT"})
    payload = _b64url(_base_claims(u_id, "alg_none@example.com"))
    token = f"{header}.{payload}."
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_wrong_issuer_token_rejected_401(db_conn, client: TestClient):
    u_id = str(uuid.uuid4())
    create_auth_user(db_conn, u_id, "wrong_iss@example.com")
    token = make_jwt(
        u_id,
        "wrong_iss@example.com",
        issuer="https://evil.example.com/auth/v1",
    )
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_expired_token_rejected_401(db_conn, client: TestClient):
    u_id = str(uuid.uuid4())
    create_auth_user(db_conn, u_id, "expired@example.com")
    token = make_jwt(
        u_id,
        "expired@example.com",
        exp_offset_seconds=-60,
    )
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
