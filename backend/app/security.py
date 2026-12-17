import hashlib
import secrets
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any

import jwt
from jwt import PyJWKClient
import psycopg
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.db import get_db

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthClaims:
    """Verified JWT claims from Supabase Auth."""

    user_id: str
    email: str


@dataclass(frozen=True)
class PbUser:
    """Authenticated user record from pb_users."""

    id: str
    role: str
    name: str
    email: str
    counsellor_status: str | None
    is_minor: bool
    consent_status: str
    is_active: bool


def hash_consent_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a consent verification token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_consent_token() -> tuple[str, str]:
    """Generate a cryptographically random token and its SHA-256 hash."""
    raw_token = secrets.token_urlsafe(32)
    return raw_token, hash_consent_token(raw_token)


ALLOWED_JWT_ALGORITHMS = ["ES256", "RS256"]


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def decode_supabase_jwt(token: str, settings: Settings) -> AuthClaims:
    """Verify and decode an asymmetric Supabase Auth JWT against the project's JWKS."""
    if not settings.supabase_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_URL is not configured for JWKS verification",
        )

    base_url = settings.supabase_url.rstrip("/")
    jwks_url = f"{base_url}/auth/v1/.well-known/jwks.json"
    expected_issuer = f"{base_url}/auth/v1"

    try:
        signing_key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token)
        payload: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=ALLOWED_JWT_ALGORITHMS,
            audience="authenticated",
            issuer=expected_issuer,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc

    user_id = payload.get("sub")
    email = payload.get("email") or ""
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
        )
    return AuthClaims(user_id=str(user_id), email=str(email))


def get_auth_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthClaims:
    """Extract and verify bearer JWT claims."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials",
        )
    return decode_supabase_jwt(credentials.credentials, settings)


def get_current_pb_user(
    claims: Annotated[AuthClaims, Depends(get_auth_claims)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> PbUser:
    """Load the pb_users row for the authenticated user. Denies access if missing or revoked."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, role::text, name, email,
                   counsellor_status::text, is_minor, consent_status::text, is_active
            FROM pb_users
            WHERE id = %s
            """,
            (claims.user_id,),
        )
        row = cur.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not registered in this application",
        )
    if not row["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account access has been revoked",
        )

    return PbUser(
        id=row["id"],
        role=row["role"],
        name=row["name"],
        email=row["email"],
        counsellor_status=row["counsellor_status"],
        is_minor=bool(row["is_minor"]),
        consent_status=row["consent_status"],
        is_active=bool(row["is_active"]),
    )


def require_verified_student(
    user: Annotated[PbUser, Depends(get_current_pb_user)],
) -> PbUser:
    """Require an authenticated student whose guardian consent is not pending."""
    if user.role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student role required",
        )
    if user.consent_status == "pending":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guardian consent verification is required before accessing student features",
        )
    return user


def require_approved_counsellor(
    user: Annotated[PbUser, Depends(get_current_pb_user)],
) -> PbUser:
    """Require an authenticated counsellor with approved status."""
    if user.role != "counsellor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Counsellor role required",
        )
    if user.counsellor_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Counsellor account is pending admin approval",
        )
    return user


def require_admin(
    user: Annotated[PbUser, Depends(get_current_pb_user)],
) -> PbUser:
    """Require an active authenticated admin user."""
    if user.role != "admin" or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return user
