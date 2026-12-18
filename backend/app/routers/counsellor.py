import secrets
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status

from app.db import get_db
from app.schemas import (
    CounsellorNoteCreateRequest,
    CounsellorNoteResponse,
    CounsellorReportUpdateRequest,
    InviteCodeCreateRequest,
    InviteCodeResponse,
    UpcomingDeadlineItem,
)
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


def _authorize_assigned_student(
    conn: psycopg.Connection[Any],
    counsellor: PbUser,
    student_id: str,
) -> dict[str, Any]:
    """Verify counsellor is assigned to an active, consented student."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.id::text AS id, u.name, u.email, u.is_minor,
                   u.consent_status::text AS consent_status,
                   u.is_active
            FROM pb_counsellor_students cs
            JOIN pb_users u ON u.id = cs.student_id
            WHERE cs.counsellor_id = %s
              AND cs.student_id = %s
              AND u.role = 'student'
              AND u.is_active = true
              AND u.consent_status IN ('not_required', 'verified')
            """,
            (counsellor.id, student_id),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(
            status_code=403,
            detail="Not authorized to access this student (unassigned, unconsented minor, or revoked)",
        )
    return dict(row)


@router.get("/students/{student_id}")
def get_counsellor_student_detail(
    student_id: str,
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, Any]:
    """Get assigned student's profile, reports, roadmap, and counsellor's private notes."""
    student = _authorize_assigned_student(conn, counsellor, student_id)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM pb_profiles WHERE student_id = %s",
            (student_id,),
        )
        profile = cur.fetchone()
        cur.execute(
            """
            SELECT id::text, student_id::text, status::text, requires_review,
                   sections, version, updated_at, created_at
            FROM pb_reports
            WHERE student_id = %s
            ORDER BY version DESC, created_at DESC
            """,
            (student_id,),
        )
        reports = list(cur.fetchall())
        cur.execute(
            """
            SELECT id::text, student_id::text, title, due_date, status::text AS status,
                   created_at, updated_at
            FROM pb_roadmap_tasks
            WHERE student_id = %s
            ORDER BY due_date ASC NULLS LAST, created_at ASC
            """,
            (student_id,),
        )
        roadmap = list(cur.fetchall())
        cur.execute(
            """
            SELECT id::text, counsellor_id::text, student_id::text, body, created_at, updated_at
            FROM pb_counsellor_notes
            WHERE counsellor_id = %s AND student_id = %s
            ORDER BY created_at DESC
            """,
            (counsellor.id, student_id),
        )
        notes = list(cur.fetchall())

    return {
        "student": student,
        "profile": profile,
        "reports": reports,
        "roadmap": roadmap,
        "notes": notes,
    }


@router.put("/students/{student_id}/reports/{report_id}")
def edit_student_report(
    student_id: str,
    report_id: str,
    payload: CounsellorReportUpdateRequest,
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, Any]:
    """Edit or remove items/sections in an assigned student's report."""
    _authorize_assigned_student(conn, counsellor, student_id)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE pb_reports
                SET sections = %s::jsonb, updated_at = now()
                WHERE id = %s AND student_id = %s
                RETURNING id::text, student_id::text, status::text, requires_review,
                          sections, version, updated_at, created_at
                """,
                (psycopg.types.json.Jsonb(payload.sections), report_id, student_id),
            )
            row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    return dict(row)


@router.post("/students/{student_id}/reports/{report_id}/publish")
def publish_student_report(
    student_id: str,
    report_id: str,
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, Any]:
    """Publish a draft report so the assigned student can view it."""
    _authorize_assigned_student(conn, counsellor, student_id)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE pb_reports
                SET status = 'published',
                    updated_at = now()
                WHERE id = %s AND student_id = %s
                RETURNING id::text, student_id::text, status::text, requires_review,
                          sections, version, updated_at, created_at
                """,
                (report_id, student_id),
            )
            row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    return dict(row)


@router.get("/students/{student_id}/notes", response_model=list[CounsellorNoteResponse])
def list_private_notes(
    student_id: str,
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> list[CounsellorNoteResponse]:
    """List counsellor's private notes for an assigned student."""
    _authorize_assigned_student(conn, counsellor, student_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, counsellor_id::text, student_id::text, body, created_at, updated_at
            FROM pb_counsellor_notes
            WHERE counsellor_id = %s AND student_id = %s
            ORDER BY created_at DESC
            """,
            (counsellor.id, student_id),
        )
        rows = cur.fetchall()
    return [CounsellorNoteResponse(**r) for r in rows]


@router.post(
    "/students/{student_id}/notes",
    response_model=CounsellorNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_private_note(
    student_id: str,
    payload: CounsellorNoteCreateRequest,
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> CounsellorNoteResponse:
    """Create a private counsellor note (never visible to students)."""
    _authorize_assigned_student(conn, counsellor, student_id)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_counsellor_notes (counsellor_id, student_id, body)
                VALUES (%s, %s, %s)
                RETURNING id::text, counsellor_id::text, student_id::text, body, created_at, updated_at
                """,
                (counsellor.id, student_id, payload.body.strip()),
            )
            row = cur.fetchone()
    return CounsellorNoteResponse(**row)


@router.delete("/students/{student_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_private_note(
    student_id: str,
    note_id: str,
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> None:
    """Delete a private counsellor note."""
    _authorize_assigned_student(conn, counsellor, student_id)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM pb_counsellor_notes WHERE id = %s AND counsellor_id = %s AND student_id = %s RETURNING id",
                (note_id, counsellor.id, student_id),
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Note not found")


@router.get("/deadlines", response_model=list[UpcomingDeadlineItem])
def list_upcoming_deadlines(
    counsellor: Annotated[PbUser, Depends(require_approved_counsellor)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> list[UpcomingDeadlineItem]:
    """List upcoming roadmap and verified report deadlines across assigned consented students."""
    import re
    from datetime import date

    today_str = date.today().isoformat()
    deadlines: list[UpcomingDeadlineItem] = []

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.id::text AS student_id, u.name AS student_name,
                   t.title, t.due_date, t.status::text AS status
            FROM pb_counsellor_students cs
            JOIN pb_users u ON u.id = cs.student_id
            JOIN pb_roadmap_tasks t ON t.student_id = u.id
            WHERE cs.counsellor_id = %s
              AND u.is_active = true
              AND u.role = 'student'
              AND u.consent_status IN ('not_required', 'verified')
              AND t.due_date IS NOT NULL
              AND t.status != 'done'
            ORDER BY t.due_date ASC
            """,
            (counsellor.id,),
        )
        for r in cur.fetchall():
            due_iso = r["due_date"].isoformat()
            if due_iso >= today_str:
                deadlines.append(
                    UpcomingDeadlineItem(
                        student_id=r["student_id"],
                        student_name=r["student_name"],
                        source="roadmap",
                        title=r["title"],
                        due_date=due_iso,
                        status=r["status"],
                    )
                )

        cur.execute(
            """
            SELECT DISTINCT ON (u.id) u.id::text AS student_id, u.name AS student_name, r.sections
            FROM pb_counsellor_students cs
            JOIN pb_users u ON u.id = cs.student_id
            JOIN pb_reports r ON r.student_id = u.id
            WHERE cs.counsellor_id = %s
              AND u.is_active = true
              AND u.role = 'student'
              AND u.consent_status IN ('not_required', 'verified')
            ORDER BY u.id, r.version DESC, r.created_at DESC
            """,
            (counsellor.id,),
        )
        for r in cur.fetchall():
            sections = r.get("sections") or {}
            for cat in ("competitions", "internships", "summer_programs", "projects_and_research"):
                for item in sections.get(cat) or []:
                    if not isinstance(item, dict):
                        continue
                    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", str(item.get("deadline") or ""))
                    if m and m.group(1) >= today_str:
                        deadlines.append(
                            UpcomingDeadlineItem(
                                student_id=r["student_id"],
                                student_name=r["student_name"],
                                source="report",
                                title=str(item.get("name") or "Opportunity"),
                                due_date=m.group(1),
                                status="upcoming",
                            )
                        )

    deadlines.sort(key=lambda d: d.due_date)
    return deadlines
