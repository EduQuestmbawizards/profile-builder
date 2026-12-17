import secrets
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, status

from app.db import get_db
from app.schemas import InviteCodeCreateRequest, InviteCodeResponse
from app.security import PbUser, require_approved_counsellor

router = APIRouter(prefix="/api/counsellor", tags=["counsellor"])


@router.post(
    "/invite-codes",
    response_model=InviteCodeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invite_code(
    payload: InviteCodeCreateRequest,
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> InviteCodeResponse:
    """Create a new invite code for an approved counsellor."""
    code = f"PB-{secrets.token_hex(4).upper()}"
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_invite_codes (code, counsellor_id, max_uses, expires_at)
                VALUES (
                    %s, %s, %s,
                    CASE WHEN %s::int IS NULL THEN NULL
                         ELSE now() + (%s || ' days')::interval
                    END
                )
                RETURNING id::text, code, max_uses, uses_count, expires_at, is_active, created_at
                """,
                (
                    code,
                    counsellor.id,
                    payload.max_uses,
                    payload.expires_in_days,
                    payload.expires_in_days,
                ),
            )
            row = cur.fetchone()
    return InviteCodeResponse(**row)


@router.get("/invite-codes", response_model=list[InviteCodeResponse])
def list_invite_codes(
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> list[InviteCodeResponse]:
    """List invite codes owned by the current approved counsellor."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, code, max_uses, uses_count, expires_at, is_active, created_at
            FROM pb_invite_codes
            WHERE counsellor_id = %s
            ORDER BY created_at DESC
            """,
            (counsellor.id,),
        )
        rows = cur.fetchall()
    return [InviteCodeResponse(**r) for r in rows]


@router.get("/students")
def list_assigned_students(
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> list[dict[str, Any]]:
    """List consented students assigned to the current approved counsellor."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.id::text AS id, u.name, u.email, u.consent_status::text, cs.created_at AS linked_at
            FROM pb_counsellor_students cs
            JOIN pb_users u ON u.id = cs.student_id
            WHERE cs.counsellor_id = %s
              AND u.is_active = true
              AND u.role = 'student'
              AND u.consent_status IN ('not_required', 'verified')
            ORDER BY cs.created_at DESC
            """,
            (counsellor.id,),
        )
        return list(cur.fetchall())
