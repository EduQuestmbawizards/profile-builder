import threading
import time
from collections import defaultdict
from typing import Annotated, Any

import httpx
import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.config import Settings, get_settings
from app.db import get_db
from app.email_service import send_guardian_consent_email
from app.schemas import BootstrapRequest, InstantSignupRequest, UserMeResponse
from app.security import (
    AuthClaims,
    PbUser,
    generate_consent_token,
    get_auth_claims,
    get_current_pb_user,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

_signup_rate_lock = threading.Lock()
_signup_attempts: dict[str, list[float]] = defaultdict(list)


def reset_signup_rate_limiter() -> None:
    """Clear signup rate-limit buckets (used in tests)."""
    with _signup_rate_lock:
        _signup_attempts.clear()


def _enforce_signup_rate_limit(client_key: str, settings: Settings) -> None:
    now = time.monotonic()
    cutoff = now - settings.signup_rate_limit_window_seconds
    with _signup_rate_lock:
        recent = [ts for ts in _signup_attempts[client_key] if ts > cutoff]
        if len(recent) >= settings.signup_rate_limit_max_requests:
            _signup_attempts[client_key] = recent
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many signup attempts. Please wait before trying again.",
            )
        recent.append(now)
        _signup_attempts[client_key] = recent


def _fetch_user_me(conn: psycopg.Connection[Any], user_id: str) -> UserMeResponse | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.id::text, u.role::text, u.name, u.email,
                   u.counsellor_status::text, u.is_minor, u.consent_status::text,
                   u.is_active,
                   cs.counsellor_id::text AS counsellor_id,
                   cu.name AS counsellor_name
            FROM pb_users u
            LEFT JOIN pb_counsellor_students cs ON cs.student_id = u.id
            LEFT JOIN pb_users cu ON cu.id = cs.counsellor_id
            WHERE u.id = %s
            LIMIT 1
            """,
            (user_id,),
        )
        row = cur.fetchone()
    if not row:
        return None
    return UserMeResponse(**row)


def _validate_role_and_minor(
    *,
    requested_role: str,
    email: str,
    is_minor: bool,
    guardian_name: str | None,
    guardian_email: str | None,
) -> tuple[str | None, bool, str]:
    role = requested_role.strip().lower()
    if role == "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role cannot be self-assigned",
        )
    if role not in ("student", "counsellor"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Role must be 'student' or 'counsellor'",
        )

    if role == "counsellor":
        return "pending", False, "not_required"

    if is_minor:
        if not guardian_name or not guardian_name.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Guardian name is required for minor students",
            )
        if not guardian_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Guardian email is required for minor students",
            )
        if guardian_email.strip().lower() == email.strip().lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Guardian email must be different from the student's email",
            )
        return None, True, "pending"

    return None, False, "not_required"


def _create_pb_user_records(
    conn: psycopg.Connection[Any],
    *,
    user_id: str,
    email: str,
    name: str,
    requested_role: str,
    counsellor_status: str | None,
    is_minor: bool,
    consent_status: str,
    guardian_name: str | None,
    guardian_email: str | None,
    invite_code: str | None,
    settings: Settings,
) -> None:
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO pb_users (
                        id, role, name, email, counsellor_status, is_minor, consent_status
                    )
                    VALUES (%s, %s::pb_user_role, %s, %s, %s::pb_counsellor_status, %s, %s::pb_consent_status)
                    """,
                    (
                        user_id,
                        requested_role,
                        name.strip(),
                        email.strip().lower(),
                        counsellor_status,
                        is_minor,
                        consent_status,
                    ),
                )

                if requested_role == "student" and invite_code and invite_code.strip():
                    cur.execute(
                        "SELECT pb_redeem_invite_code(%s, %s::uuid)",
                        (invite_code.strip().upper(), user_id),
                    )

                if requested_role == "student" and is_minor:
                    raw_token, token_hash = generate_consent_token()
                    cur.execute(
                        """
                        INSERT INTO pb_consent_records (
                            student_id, guardian_name, guardian_email,
                            token_hash, token_expires_at
                        )
                        VALUES (
                            %s, %s, %s, %s,
                            now() + (%s || ' hours')::interval
                        )
                        """,
                        (
                            user_id,
                            guardian_name.strip(),
                            guardian_email.strip().lower(),
                            token_hash,
                            settings.consent_token_ttl_hours,
                        ),
                    )
                    send_guardian_consent_email(
                        guardian_email=guardian_email.strip().lower(),
                        guardian_name=guardian_name.strip(),
                        student_name=name.strip(),
                        raw_token=raw_token,
                        settings=settings,
                    )
    except HTTPException:
        raise
    except psycopg.Error as exc:
        msg = str(exc).splitlines()[0]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg,
        ) from exc


def create_supabase_auth_user(email: str, password: str, settings: Settings) -> str:
    """
    Create a user via Supabase Auth Admin API with email_confirm=True.
    If the email already exists in auth.users, never alters password or confirmation; raises 409.
    """
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supabase Admin API is not configured",
        )

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users"
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "Content-Type": "application/json",
    }
    res = httpx.post(
        url,
        headers=headers,
        json={"email": email, "password": password, "email_confirm": True},
        timeout=15.0,
    )

    if res.status_code in (200, 201):
        data = res.json()
        user_id = data.get("id")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Supabase Admin API did not return a user ID",
            )
        return str(user_id)

    body_text = res.text.lower()
    if res.status_code == 422 or "already" in body_text or "exists" in body_text:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please log in with your existing password.",
        )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unable to create authentication account",
    )


def delete_supabase_auth_user(user_id: str, settings: Settings) -> None:
    """Rollback helper: delete a freshly created auth.users record if pb_users creation fails."""
    if not settings.supabase_url or not settings.supabase_service_role_key:
        return
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users/{user_id}"
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }
    try:
        httpx.delete(url, headers=headers, timeout=10.0)
    except Exception:
        pass


@router.post("/signup", response_model=UserMeResponse, status_code=status.HTTP_201_CREATED)
def instant_signup(
    payload: InstantSignupRequest,
    request: Request,
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserMeResponse:
    """
    Instant signup via Supabase Admin API (email_confirm=True) + pb_users creation.
    Rate-limited; rejects role=admin; never modifies existing auth.users accounts.
    """
    client_host = request.client.host if request.client else "unknown"
    _enforce_signup_rate_limit(client_host, settings)

    requested_role = payload.role.strip().lower()
    email = payload.email.strip().lower()
    counsellor_status, is_minor, consent_status = _validate_role_and_minor(
        requested_role=requested_role,
        email=email,
        is_minor=payload.is_minor,
        guardian_name=payload.guardian_name,
        guardian_email=payload.guardian_email,
    )

    new_user_id = create_supabase_auth_user(email, payload.password, settings)

    try:
        _create_pb_user_records(
            conn,
            user_id=new_user_id,
            email=email,
            name=payload.name,
            requested_role=requested_role,
            counsellor_status=counsellor_status,
            is_minor=is_minor,
            consent_status=consent_status,
            guardian_name=payload.guardian_name,
            guardian_email=payload.guardian_email,
            invite_code=payload.invite_code,
            settings=settings,
        )
    except Exception:
        delete_supabase_auth_user(new_user_id, settings)
        raise

    created = _fetch_user_me(conn, new_user_id)
    if created is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load newly created user",
        )
    return created


@router.post("/bootstrap", response_model=UserMeResponse)
def bootstrap_user(
    payload: BootstrapRequest,
    claims: Annotated[AuthClaims, Depends(get_auth_claims)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserMeResponse:
    """
    Create the pb_users row on first login.
    Idempotent: if pb_users already exists, never modifies role, is_minor,
    counsellor_status, or consent_status (and rejects revoked users).
    """
    requested_role = payload.role.strip().lower()
    counsellor_status, is_minor, consent_status = _validate_role_and_minor(
        requested_role=requested_role,
        email=claims.email,
        is_minor=payload.is_minor,
        guardian_name=payload.guardian_name,
        guardian_email=payload.guardian_email,
    )

    existing = _fetch_user_me(conn, claims.user_id)
    if existing is not None:
        if not existing.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account access has been revoked",
            )
        return existing

    _create_pb_user_records(
        conn,
        user_id=claims.user_id,
        email=claims.email,
        name=payload.name,
        requested_role=requested_role,
        counsellor_status=counsellor_status,
        is_minor=is_minor,
        consent_status=consent_status,
        guardian_name=payload.guardian_name,
        guardian_email=payload.guardian_email,
        invite_code=payload.invite_code,
        settings=settings,
    )

    created = _fetch_user_me(conn, claims.user_id)
    if created is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load bootstrapped user",
        )
    return created


@router.get("/me", response_model=UserMeResponse)
def get_me(
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> UserMeResponse:
    """Return the authenticated active user's pb_users record and counsellor link."""
    me = _fetch_user_me(conn, user.id)
    if me is None or not me.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active in this application",
        )
    return me


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_own_pb_account(
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> None:
    """
    Delete ONLY this user's pb_ rows (cascading from pb_users).
    NEVER deletes or modifies auth.users (shared with another app).
    """
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("DELETE FROM pb_users WHERE id = %s", (user.id,))
