from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.db import get_db
from app.schemas import (
    AdminActionResponse,
    AdminAssignStudentRequest,
    AdminAuditLogItem,
    AdminAuditLogListResponse,
    AdminConsentRecordItem,
    AdminLinkedUserItem,
    AdminOverviewResponse,
    AdminRoadmapTaskItem,
    AdminUserDetailResponse,
    AdminUserListResponse,
    AdminUserRow,
    StudentProfileResponse,
    StudentReportSummaryResponse,
)
from app.security import PbUser, require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _log_admin_action(
    cur: psycopg.Cursor[Any],
    *,
    admin_id: str,
    target_user_id: str | None,
    action: str,
    details: dict[str, Any] | None = None,
) -> None:
    cur.execute(
        """
        INSERT INTO pb_admin_audit_log (admin_id, target_user_id, action, details)
        VALUES (%s, %s, %s, %s::jsonb)
        """,
        (
            admin_id,
            target_user_id,
            action,
            psycopg.types.json.Jsonb(details or {}),
        ),
    )


@router.get("/overview", response_model=AdminOverviewResponse)
def get_admin_overview(
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminOverviewResponse:
    """Return aggregate counts strictly from pb_ tables."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE role = 'student') AS total_students,
                COUNT(*) FILTER (WHERE role = 'counsellor') AS total_counsellors,
                COUNT(*) FILTER (WHERE role = 'counsellor' AND counsellor_status = 'pending') AS pending_counsellor_approvals,
                COUNT(*) FILTER (WHERE role = 'student' AND consent_status = 'pending') AS pending_consents
            FROM pb_users
            """
        )
        counts = cur.fetchone()
        cur.execute("SELECT COUNT(*) AS total_reports FROM pb_reports")
        rep = cur.fetchone()

    return AdminOverviewResponse(
        total_students=int(counts["total_students"]),
        total_counsellors=int(counts["total_counsellors"]),
        pending_counsellor_approvals=int(counts["pending_counsellor_approvals"]),
        pending_consents=int(counts["pending_consents"]),
        total_reports=int(rep["total_reports"]),
    )


@router.get("/users", response_model=AdminUserListResponse)
def list_pb_users(
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
    search: str = Query(default="", max_length=120),
    role: str = Query(default="", max_length=32),
    status_filter: str = Query(default="", alias="status", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AdminUserListResponse:
    """List only pb_users rows with search, role/status filtering, and pagination."""
    conditions: list[str] = ["1=1"]
    params: list[Any] = []

    if search.strip():
        like = f"%{search.strip()}%"
        conditions.append("(name ILIKE %s OR email ILIKE %s)")
        params.extend([like, like])

    if role.strip():
        conditions.append("role::text = %s")
        params.append(role.strip().lower())

    st = status_filter.strip().lower()
    if st == "active":
        conditions.append("is_active = true")
    elif st == "revoked":
        conditions.append("is_active = false")
    elif st in ("pending", "approved", "rejected"):
        conditions.append("counsellor_status::text = %s")
        params.append(st)
    elif st in ("consent_pending", "consent_verified"):
        conditions.append("consent_status::text = %s")
        params.append(st.replace("consent_", ""))

    where_sql = " AND ".join(conditions)
    offset = (page - 1) * page_size

    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS total FROM pb_users WHERE {where_sql}", params)
        total = int(cur.fetchone()["total"])

        cur.execute(
            f"""
            SELECT id::text, role::text, name, email,
                   counsellor_status::text, is_minor, consent_status::text,
                   is_active, created_at
            FROM pb_users
            WHERE {where_sql}
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, offset],
        )
        rows = cur.fetchall()

    return AdminUserListResponse(
        items=[AdminUserRow(**r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse)
def get_pb_user_detail(
    user_id: str,
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminUserDetailResponse:
    """Return full pb_ user detail (never queries auth.users or other app tables)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, role::text, name, email,
                   counsellor_status::text, is_minor, consent_status::text,
                   is_active, created_at
            FROM pb_users
            WHERE id = %s
            """,
            (user_id,),
        )
        user_row = cur.fetchone()
        if not user_row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        user_obj = AdminUserRow(**user_row)
        profile: StudentProfileResponse | None = None
        reports: list[StudentReportSummaryResponse] = []
        roadmap_tasks: list[AdminRoadmapTaskItem] = []
        consent_records: list[AdminConsentRecordItem] = []
        linked_counsellor: AdminLinkedUserItem | None = None
        assigned_students: list[AdminLinkedUserItem] = []

        if user_obj.role == "student":
            cur.execute(
                """
                SELECT student_id::text, class AS class_name, board, marks,
                       hobbies, achievements, goals, countries, budget
                FROM pb_profiles
                WHERE student_id = %s
                """,
                (user_id,),
            )
            prof_row = cur.fetchone()
            if prof_row:
                profile = StudentProfileResponse(**prof_row)

            cur.execute(
                """
                SELECT id::text, student_id::text, status::text, requires_review,
                       sections, version, created_at
                FROM pb_reports
                WHERE student_id = %s
                ORDER BY version DESC, created_at DESC
                """,
                (user_id,),
            )
            reports = [StudentReportSummaryResponse(**r) for r in cur.fetchall()]

            cur.execute(
                """
                SELECT id::text, title, due_date::text, status::text
                FROM pb_roadmap_tasks
                WHERE student_id = %s
                ORDER BY due_date ASC NULLS LAST, created_at DESC
                """,
                (user_id,),
            )
            roadmap_tasks = [AdminRoadmapTaskItem(**t) for t in cur.fetchall()]

            cur.execute(
                """
                SELECT id::text, guardian_name, guardian_email, verified_at, token_expires_at, created_at
                FROM pb_consent_records
                WHERE student_id = %s
                ORDER BY created_at DESC
                """,
                (user_id,),
            )
            consent_records = [AdminConsentRecordItem(**c) for c in cur.fetchall()]

            cur.execute(
                """
                SELECT u.id::text, u.name, u.email, u.is_active,
                       u.counsellor_status::text
                FROM pb_counsellor_students cs
                JOIN pb_users u ON u.id = cs.counsellor_id
                WHERE cs.student_id = %s
                LIMIT 1
                """,
                (user_id,),
            )
            c_row = cur.fetchone()
            if c_row:
                linked_counsellor = AdminLinkedUserItem(**c_row)

        elif user_obj.role == "counsellor":
            cur.execute(
                """
                SELECT u.id::text, u.name, u.email, u.is_active,
                       u.consent_status::text
                FROM pb_counsellor_students cs
                JOIN pb_users u ON u.id = cs.student_id
                WHERE cs.counsellor_id = %s
                ORDER BY cs.created_at DESC
                """,
                (user_id,),
            )
            assigned_students = [AdminLinkedUserItem(**s) for s in cur.fetchall()]

    return AdminUserDetailResponse(
        user=user_obj,
        profile=profile,
        reports=reports,
        roadmap_tasks=roadmap_tasks,
        consent_records=consent_records,
        linked_counsellor=linked_counsellor,
        assigned_students=assigned_students,
    )


def _set_counsellor_status(
    conn: psycopg.Connection[Any],
    *,
    admin: PbUser,
    counsellor_id: str,
    new_status: str,
    action_name: str,
) -> AdminActionResponse:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, role::text FROM pb_users WHERE id = %s FOR UPDATE",
                (counsellor_id,),
            )
            target = cur.fetchone()
            if not target:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
            if target["role"] != "counsellor":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Target user is not a counsellor",
                )

            cur.execute(
                """
                UPDATE pb_users
                SET counsellor_status = %s::pb_counsellor_status, updated_at = now()
                WHERE id = %s
                """,
                (new_status, counsellor_id),
            )
            _log_admin_action(
                cur,
                admin_id=admin.id,
                target_user_id=counsellor_id,
                action=action_name,
                details={"counsellor_status": new_status},
            )

    return AdminActionResponse(status=new_status, message=f"Counsellor {new_status}")


@router.post("/counsellors/{counsellor_id}/approve", response_model=AdminActionResponse)
def approve_counsellor(
    counsellor_id: str,
    admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminActionResponse:
    return _set_counsellor_status(
        conn,
        admin=admin,
        counsellor_id=counsellor_id,
        new_status="approved",
        action_name="approve_counsellor",
    )


@router.post("/counsellors/{counsellor_id}/reject", response_model=AdminActionResponse)
def reject_counsellor(
    counsellor_id: str,
    admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminActionResponse:
    return _set_counsellor_status(
        conn,
        admin=admin,
        counsellor_id=counsellor_id,
        new_status="rejected",
        action_name="reject_counsellor",
    )


@router.post("/assignments", response_model=AdminActionResponse)
def assign_student_to_counsellor(
    payload: AdminAssignStudentRequest,
    admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminActionResponse:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, role::text, is_active FROM pb_users WHERE id = %s",
                (payload.student_id,),
            )
            student = cur.fetchone()
            if not student or student["role"] != "student":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Valid student_id is required",
                )

            cur.execute(
                "SELECT id::text, role::text, counsellor_status::text, is_active FROM pb_users WHERE id = %s",
                (payload.counsellor_id,),
            )
            counsellor = cur.fetchone()
            if (
                not counsellor
                or counsellor["role"] != "counsellor"
                or counsellor["counsellor_status"] != "approved"
                or not counsellor["is_active"]
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Target counsellor must be active and approved",
                )

            cur.execute(
                """
                INSERT INTO pb_counsellor_students (counsellor_id, student_id)
                VALUES (%s, %s)
                ON CONFLICT (counsellor_id, student_id) DO NOTHING
                """,
                (payload.counsellor_id, payload.student_id),
            )
            _log_admin_action(
                cur,
                admin_id=admin.id,
                target_user_id=payload.student_id,
                action="assign_student",
                details={"counsellor_id": payload.counsellor_id},
            )

    return AdminActionResponse(status="assigned", message="Student assigned to counsellor")


@router.delete("/assignments", response_model=AdminActionResponse)
def unassign_student_from_counsellor(
    payload: AdminAssignStudentRequest,
    admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminActionResponse:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM pb_counsellor_students
                WHERE counsellor_id = %s AND student_id = %s
                """,
                (payload.counsellor_id, payload.student_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Assignment not found",
                )
            _log_admin_action(
                cur,
                admin_id=admin.id,
                target_user_id=payload.student_id,
                action="unassign_student",
                details={"counsellor_id": payload.counsellor_id},
            )

    return AdminActionResponse(status="unassigned", message="Student unassigned from counsellor")


@router.post("/users/{user_id}/revoke", response_model=AdminActionResponse)
def revoke_user_access(
    user_id: str,
    admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminActionResponse:
    """Revoke app access via pb_users.is_active=false. Never touches auth.users."""
    if user_id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot revoke their own access",
        )

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id::text FROM pb_users WHERE id = %s FOR UPDATE",
                (user_id,),
            )
            if not cur.fetchone():
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

            cur.execute(
                "UPDATE pb_users SET is_active = false, updated_at = now() WHERE id = %s",
                (user_id,),
            )
            _log_admin_action(
                cur,
                admin_id=admin.id,
                target_user_id=user_id,
                action="revoke_access",
            )

    return AdminActionResponse(status="revoked", message="User access revoked")


@router.post("/users/{user_id}/restore", response_model=AdminActionResponse)
def restore_user_access(
    user_id: str,
    admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> AdminActionResponse:
    """Restore app access via pb_users.is_active=true."""
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id::text FROM pb_users WHERE id = %s FOR UPDATE",
                (user_id,),
            )
            if not cur.fetchone():
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

            cur.execute(
                "UPDATE pb_users SET is_active = true, updated_at = now() WHERE id = %s",
                (user_id,),
            )
            _log_admin_action(
                cur,
                admin_id=admin.id,
                target_user_id=user_id,
                action="restore_access",
            )

    return AdminActionResponse(status="restored", message="User access restored")


@router.get("/audit-logs", response_model=AdminAuditLogListResponse)
def list_audit_logs(
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> AdminAuditLogListResponse:
    offset = (page - 1) * page_size
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS total FROM pb_admin_audit_log")
        total = int(cur.fetchone()["total"])

        cur.execute(
            """
            SELECT l.id::text, l.admin_id::text, a.name AS admin_name,
                   l.target_user_id::text, t.name AS target_name,
                   l.action, l.details, l.created_at
            FROM pb_admin_audit_log l
            LEFT JOIN pb_users a ON a.id = l.admin_id
            LEFT JOIN pb_users t ON t.id = l.target_user_id
            ORDER BY l.created_at DESC
            LIMIT %s OFFSET %s
            """,
            (page_size, offset),
        )
        rows = cur.fetchall()

    return AdminAuditLogListResponse(
        items=[AdminAuditLogItem(**r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/content-blocks")
def list_content_blocks(
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, Any]:
    from app.seed_v2 import ensure_v2_seeds

    ensure_v2_seeds(conn)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (key) id::text, key, version, locale, title, body, metadata, editable_by_admin, is_active, updated_at
            FROM pb_content_blocks
            ORDER BY key, version DESC
            """
        )
        return {"items": cur.fetchall()}


@router.put("/content-blocks/{key}")
def upsert_content_block(
    key: str,
    payload: dict[str, Any],
    admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    body = str(payload.get("body") or "")
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_v FROM pb_content_blocks WHERE key = %s AND locale = 'en'",
                (key,),
            )
            next_v = int(cur.fetchone()["next_v"])
            cur.execute(
                """
                INSERT INTO pb_content_blocks (key, version, locale, title, body, metadata, updated_by, is_active)
                VALUES (%s, %s, 'en', %s, %s, %s::jsonb, %s, true)
                RETURNING id::text, key, version, title, body, metadata, updated_at
                """,
                (key, next_v, title, body, psycopg.types.json.Jsonb(metadata), admin.id),
            )
            return cur.fetchone()


@router.get("/curated-resources")
def list_curated_resources(
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, Any]:
    from app.seed_v2 import ensure_v2_seeds

    ensure_v2_seeds(conn)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, section_kind, name, url, provider_or_organizer,
                   field_tags, grade_bands, country_tags, notes, is_active, updated_at
            FROM pb_curated_resources
            ORDER BY section_kind, name
            """
        )
        return {"items": cur.fetchall()}


@router.post("/curated-resources", status_code=status.HTTP_201_CREATED)
def create_curated_resource(
    payload: dict[str, Any],
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, Any]:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_curated_resources (
                    section_kind, name, url, provider_or_organizer,
                    field_tags, grade_bands, country_tags, notes, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, true)
                RETURNING id::text, section_kind, name, url, provider_or_organizer,
                          field_tags, grade_bands, country_tags, notes, is_active
                """,
                (
                    str(payload.get("section_kind") or "competitions"),
                    str(payload.get("name") or "").strip(),
                    str(payload.get("url") or "").strip(),
                    str(payload.get("provider_or_organizer") or "").strip(),
                    [str(x) for x in (payload.get("field_tags") or [])],
                    [str(x) for x in (payload.get("grade_bands") or ["9-12"])],
                    [str(x) for x in (payload.get("country_tags") or ["International"])],
                    str(payload.get("notes") or ""),
                ),
            )
            return cur.fetchone()


@router.delete("/curated-resources/{resource_id}")
def delete_curated_resource(
    resource_id: str,
    _admin: Annotated[PbUser, Depends(require_admin)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> dict[str, str]:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("DELETE FROM pb_curated_resources WHERE id = %s", (resource_id,))
    return {"status": "deleted"}
