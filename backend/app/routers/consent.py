from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings, get_settings
from app.db import get_db
from app.email_service import send_guardian_consent_email
from app.schemas import ConsentStatusResponse, ConsentVerifyRequest
from app.security import (
    PbUser,
    generate_consent_token,
    get_current_pb_user,
    hash_consent_token,
)

router = APIRouter(prefix="/api/consent", tags=["consent"])


@router.post("/verify", response_model=ConsentStatusResponse)
def verify_guardian_consent(
    payload: ConsentVerifyRequest,
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> ConsentStatusResponse:
    """
    Confirm guardian consent via a single-use token.
    Requires explicit confirmed=True from a user button click.
    """
    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation is required to grant guardian consent",
        )

    token_hash = hash_consent_token(payload.token.strip())

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text, student_id::text, verified_at,
                       (token_expires_at <= now()) AS is_expired
                FROM pb_consent_records
                WHERE token_hash = %s
                FOR UPDATE
                """,
                (token_hash,),
            )
            record = cur.fetchone()

            if not record:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid guardian consent token",
                )
            if record["verified_at"] is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This consent link has already been used",
                )
            if record["is_expired"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This consent link has expired",
                )

            cur.execute(
                "UPDATE pb_consent_records SET verified_at = now() WHERE id = %s",
                (record["id"],),
            )
            cur.execute(
                """
                UPDATE pb_users
                SET consent_status = 'verified', updated_at = now()
                WHERE id = %s AND role = 'student'
                """,
                (record["student_id"],),
            )

    return ConsentStatusResponse(
        status="verified",
        message="Guardian consent has been verified. The student account is now active.",
    )


@router.post("/resend", response_model=ConsentStatusResponse)
def resend_guardian_consent(
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConsentStatusResponse:
    """
    Re-send a guardian consent verification link for a pending minor student.
    Rate-limited by cooldown window and hourly cap. Never returns the token.
    """
    if user.role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only student accounts can request guardian consent",
        )
    if user.consent_status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Guardian consent is not pending for this account",
        )

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE created_at > now() - interval '1 hour') AS hourly_count,
                    EXISTS (
                        SELECT 1 FROM pb_consent_records
                        WHERE student_id = %s
                          AND created_at > now() - (%s || ' seconds')::interval
                    ) AS in_cooldown
                FROM pb_consent_records
                WHERE student_id = %s
                """,
                (user.id, settings.consent_resend_cooldown_seconds, user.id),
            )
            limits = cur.fetchone()
            if limits["in_cooldown"] or limits["hourly_count"] >= settings.consent_resend_hourly_limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many consent email requests. Please wait before trying again.",
                )

            cur.execute(
                """
                SELECT guardian_name, guardian_email
                FROM pb_consent_records
                WHERE student_id = %s
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (user.id,),
            )
            latest = cur.fetchone()
            if not latest:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No guardian record found for this account",
                )

            # Expire previous unverified tokens for this student
            cur.execute(
                """
                UPDATE pb_consent_records
                SET token_expires_at = now()
                WHERE student_id = %s AND verified_at IS NULL
                """,
                (user.id,),
            )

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
                    user.id,
                    latest["guardian_name"],
                    latest["guardian_email"],
                    token_hash,
                    settings.consent_token_ttl_hours,
                ),
            )

            send_guardian_consent_email(
                guardian_email=latest["guardian_email"],
                guardian_name=latest["guardian_name"],
                student_name=user.name,
                raw_token=raw_token,
                settings=settings,
            )

    return ConsentStatusResponse(
        status="sent",
        message="A new guardian consent verification email has been sent.",
    )
