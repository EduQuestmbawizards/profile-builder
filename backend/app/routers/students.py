import json
import logging
import queue
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Annotated, Any

import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.config import Settings, get_settings
from app.db import get_db, get_pool
from app.llm.dev_recorder import run_budget_context
from app.llm.gemini_client import LLMError
from app.llm.graph import run_phase3_langgraph
from app.llm.profiler import ProfilerOutput, run_profiler
from app.llm.report_writer import run_basic_report_writer
from app.llm.sanitizer import sanitize_profile_for_llm
from app.schemas import (
    ProfilerRunRequest,
    ProfilerRunResponse,
    StudentProfileResponse,
    StudentProfileUpdateRequest,
    StudentReportCreateRequest,
    StudentReportSummaryResponse,
)
from app.security import PbUser, get_current_pb_user

logger = logging.getLogger("pb.students")
router = APIRouter(prefix="/api/students", tags=["students"])


def _authorize_student_access(
    conn: psycopg.Connection[Any],
    user: PbUser,
    student_id: str,
) -> bool:
    """
    Explicitly verify whether `user` can access `student_id`.
    Returns True if user is an approved active assigned counsellor; False if the student themselves.
    Blocks counsellors from accessing data of revoked students or minors whose consent_status is pending.
    Raises 403 otherwise.
    """
    if user.role == "student":
        if user.id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students can only access their own data",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account access has been revoked",
            )
        if user.consent_status == "pending":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Guardian consent verification is required",
            )
        return False

    if user.role == "counsellor":
        if not user.is_active or user.counsellor_status != "approved":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Counsellor account is not active or pending approval",
            )
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT s.consent_status::text AS consent_status, s.is_active
                FROM pb_counsellor_students cs
                JOIN pb_users s ON s.id = cs.student_id
                WHERE cs.counsellor_id = %s
                  AND cs.student_id = %s
                  AND s.role = 'student'
                """,
                (user.id, student_id),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Student is not assigned to this counsellor",
                )
            if not row["is_active"]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Student account access has been revoked",
                )
            if row["consent_status"] not in ("not_required", "verified"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Student guardian consent is pending",
                )
        return True

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied",
    )


def _validate_profile_data_for_llm(profile: dict[str, Any] | None) -> None:
    """
    Validate actual profile fields before running Profiler or report generation.
    Never trusts pb_profiles.is_complete or onboarding_step.
    """
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please complete your onboarding profile before generating",
        )

    missing: list[str] = []
    if not str(profile.get("class_name") or profile.get("class") or "").strip():
        missing.append("class")
    if not str(profile.get("board") or "").strip():
        missing.append("board")
    marks = profile.get("marks")
    if not isinstance(marks, dict) or len(marks) == 0:
        missing.append("marks")
    hobbies = profile.get("hobbies")
    if not isinstance(hobbies, list) or len([h for h in hobbies if str(h).strip()]) == 0:
        missing.append("hobbies")
    goals = profile.get("goals")
    if not isinstance(goals, dict) or not any(str(v).strip() for v in goals.values() if v is not None):
        missing.append("goals")
    countries = profile.get("countries")
    if not isinstance(countries, list) or len([c for c in countries if str(c).strip()]) == 0:
        missing.append("countries")
    if not str(profile.get("budget") or "").strip():
        missing.append("budget")

    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Profile is incomplete. Missing: {', '.join(missing)}",
        )


def _fetch_profile_and_pii(
    conn: psycopg.Connection[Any],
    student_id: str,
) -> tuple[dict[str, Any] | None, dict[str, str]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT student_id::text, class AS class_name, board, marks,
                   hobbies, achievements, goals, countries, budget,
                   onboarding_step, is_complete
            FROM pb_profiles
            WHERE student_id = %s
            """,
            (student_id,),
        )
        profile = cur.fetchone()

        cur.execute(
            "SELECT name, email FROM pb_users WHERE id = %s",
            (student_id,),
        )
        user_row = cur.fetchone() or {}

        cur.execute(
            """
            SELECT guardian_name, guardian_email
            FROM pb_consent_records
            WHERE student_id = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (student_id,),
        )
        consent_row = cur.fetchone() or {}

    pii = {
        "student_name": str(user_row.get("name") or ""),
        "student_email": str(user_row.get("email") or ""),
        "guardian_name": str(consent_row.get("guardian_name") or ""),
        "guardian_email": str(consent_row.get("guardian_email") or ""),
    }
    return profile, pii


@router.get("/{student_id}/profile", response_model=StudentProfileResponse)
def get_student_profile(
    student_id: str,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> StudentProfileResponse:
    """Get a student's profile (strictly scoped to self or assigned approved counsellor)."""
    _authorize_student_access(conn, user, student_id)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT student_id::text, class AS class_name, board, marks,
                   hobbies, achievements, goals, countries, budget,
                   onboarding_step, is_complete
            FROM pb_profiles
            WHERE student_id = %s
            """,
            (student_id,),
        )
        row = cur.fetchone()

    if not row:
        return StudentProfileResponse(student_id=student_id)
    return StudentProfileResponse(**row)


@router.put("/{student_id}/profile", response_model=StudentProfileResponse)
def upsert_student_profile(
    student_id: str,
    payload: StudentProfileUpdateRequest,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> StudentProfileResponse:
    """Create or update a student's onboarding draft profile."""
    _authorize_student_access(conn, user, student_id)

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_profiles (
                    student_id, class, board, marks, hobbies,
                    achievements, goals, countries, budget,
                    onboarding_step, is_complete
                )
                VALUES (
                    %s, %s, %s, %s::jsonb, %s::jsonb,
                    %s::jsonb, %s::jsonb, %s::jsonb, %s,
                    %s, %s
                )
                ON CONFLICT (student_id) DO UPDATE SET
                    class = EXCLUDED.class,
                    board = EXCLUDED.board,
                    marks = EXCLUDED.marks,
                    hobbies = EXCLUDED.hobbies,
                    achievements = EXCLUDED.achievements,
                    goals = EXCLUDED.goals,
                    countries = EXCLUDED.countries,
                    budget = EXCLUDED.budget,
                    onboarding_step = EXCLUDED.onboarding_step,
                    is_complete = EXCLUDED.is_complete,
                    updated_at = now()
                RETURNING student_id::text, class AS class_name, board, marks,
                          hobbies, achievements, goals, countries, budget,
                          onboarding_step, is_complete
                """,
                (
                    student_id,
                    payload.class_name,
                    payload.board,
                    psycopg.types.json.Jsonb(payload.marks),
                    psycopg.types.json.Jsonb(payload.hobbies),
                    psycopg.types.json.Jsonb(payload.achievements),
                    psycopg.types.json.Jsonb(payload.goals),
                    psycopg.types.json.Jsonb(payload.countries),
                    payload.budget,
                    payload.onboarding_step,
                    payload.is_complete,
                ),
            )
            row = cur.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save profile",
        )
    return StudentProfileResponse(**row)


@router.get("/{student_id}/profiler", response_model=ProfilerRunResponse)
def get_profiler_output(
    student_id: str,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> ProfilerRunResponse:
    """Fetch saved Profiler output for a student."""
    _authorize_student_access(conn, user, student_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT profiler_output, follow_up_answers
            FROM pb_profiler_outputs
            WHERE student_id = %s
            """,
            (student_id,),
        )
        row = cur.fetchone()
    if not row:
        return ProfilerRunResponse(profiler_output={}, follow_up_answers={})
    return ProfilerRunResponse(
        profiler_output=row["profiler_output"],
        follow_up_answers=row["follow_up_answers"],
    )


@router.post("/{student_id}/profiler", response_model=ProfilerRunResponse)
def run_student_profiler(
    student_id: str,
    payload: ProfilerRunRequest,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProfilerRunResponse:
    """Validate actual profile data, sanitize PII, run Profiler agent, and store in pb_profiler_outputs."""
    _authorize_student_access(conn, user, student_id)
    profile, pii = _fetch_profile_and_pii(conn, student_id)
    _validate_profile_data_for_llm(profile)

    sanitized = sanitize_profile_for_llm(
        profile,
        student_name=pii["student_name"],
        student_email=pii["student_email"],
        guardian_name=pii["guardian_name"],
        guardian_email=pii["guardian_email"],
        follow_up_answers=payload.follow_up_answers,
    )

    try:
        profiler_out = run_profiler(sanitized, settings)
    except LLMError as exc:
        logger.exception("Profiler failed for student %s", student_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Profiler could not complete. Please retry.",
        ) from exc

    clean_answers = sanitized.get("follow_up_answers", {})
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_profiler_outputs (student_id, profiler_output, follow_up_answers)
                VALUES (%s, %s::jsonb, %s::jsonb)
                ON CONFLICT (student_id) DO UPDATE SET
                    profiler_output = EXCLUDED.profiler_output,
                    follow_up_answers = EXCLUDED.follow_up_answers,
                    updated_at = now()
                """,
                (
                    student_id,
                    psycopg.types.json.Jsonb(profiler_out.model_dump()),
                    psycopg.types.json.Jsonb(clean_answers),
                ),
            )

    return ProfilerRunResponse(
        profiler_output=profiler_out.model_dump(),
        follow_up_answers=clean_answers,
    )


def _sse_event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _update_job_step(job_id: str, step: str) -> None:
    pool = get_pool()
    with pool.connection() as c:
        with c.transaction():
            with c.cursor() as cur:
                cur.execute(
                    """
                    UPDATE pb_report_jobs
                    SET current_step = %s, updated_at = now()
                    WHERE id = %s AND status = 'running'
                    """,
                    (step, job_id),
                )


def _fail_job(job_id: str, generic_message: str) -> None:
    pool = get_pool()
    with pool.connection() as c:
        with c.transaction():
            with c.cursor() as cur:
                cur.execute(
                    """
                    UPDATE pb_report_jobs
                    SET status = 'failed',
                        error_message = %s,
                        updated_at = now()
                    WHERE id = %s
                    """,
                    (generic_message, job_id),
                )


_VALID_SECTION_NAMES = frozenset(
    {
        "field_overview",
        "profile_analysis",
        "competitions",
        "internships",
        "summer_programs",
        "projects_and_research",
        "colleges",
        "roadmap",
    }
)


@router.post("/{student_id}/reports/generate")
def generate_basic_report(
    student_id: str,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    mode: str = Query(default="full", pattern="^(basic|full|section)$"),
    name: str | None = Query(default=None),
):
    """
    Generate a report (mode=basic | full | section) with live SSE progress.
    Enforces single running job per student, stale job cleanup, per-user rate limit,
    PII sanitization, requires_review, per-run API caps, and generic error handling.
    """
    if mode == "section":
        if not name or name not in _VALID_SECTION_NAMES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid or missing section name for mode=section",
            )

    _authorize_student_access(conn, user, student_id)
    profile, pii = _fetch_profile_and_pii(conn, student_id)
    _validate_profile_data_for_llm(profile)

    stale_seconds = (
        settings.full_report_timeout_seconds + 60
        if mode in ("full", "section")
        else settings.llm_timeout_seconds + 30
    )
    job_id: str

    # End any implicit read-only transaction from dependency/auth checks so the
    # transaction below is top-level and commits immediately before streaming.
    conn.rollback()

    try:
        with conn.transaction():
            with conn.cursor() as cur:
                # Serialize concurrent start attempts for the same student
                cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (student_id,))

                # Mark any stale running job as failed before checking/inserting
                cur.execute(
                    """
                    UPDATE pb_report_jobs
                    SET status = 'failed',
                        error_message = 'Report generation timed out. Please retry.',
                        updated_at = now()
                    WHERE student_id = %s
                      AND status = 'running'
                      AND updated_at < now() - (%s || ' seconds')::interval
                    """,
                    (student_id, stale_seconds),
                )

                # Per-user rate limiting
                cur.execute(
                    """
                    SELECT
                        COUNT(*) FILTER (WHERE created_at > now() - interval '1 hour') AS hourly_count,
                        EXISTS (
                            SELECT 1 FROM pb_report_jobs
                            WHERE triggered_by = %s
                              AND created_at > now() - (%s || ' seconds')::interval
                        ) AS in_cooldown
                    FROM pb_report_jobs
                    WHERE triggered_by = %s
                    """,
                    (user.id, settings.report_rate_limit_cooldown_seconds, user.id),
                )
                limits = cur.fetchone()
                if limits["in_cooldown"] or limits["hourly_count"] >= settings.report_rate_limit_hourly_max:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded for report generation. Please wait before retrying.",
                    )

                cur.execute(
                    """
                    INSERT INTO pb_report_jobs (student_id, triggered_by, status, current_step)
                    VALUES (%s, %s, 'running', 'Sanitizing profile')
                    RETURNING id::text
                    """,
                    (student_id, user.id),
                )
                job_id = cur.fetchone()["id"]
    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A report is already being generated for this student",
        ) from exc

    def event_stream():
        budget_cm = run_budget_context(settings)
        budget_cm.__enter__()
        try:
            yield _sse_event({"type": "step", "step": "Sanitizing profile"})

            pool = get_pool()
            with pool.connection() as c:
                with c.cursor(row_factory=dict_row) as cur:
                    cur.execute(
                        "SELECT profiler_output, follow_up_answers FROM pb_profiler_outputs WHERE student_id = %s",
                        (student_id,),
                    )
                    existing_prof = cur.fetchone()

            follow_up_answers = (
                existing_prof["follow_up_answers"] if existing_prof else {}
            )
            sanitized = sanitize_profile_for_llm(
                profile,
                student_name=pii["student_name"],
                student_email=pii["student_email"],
                guardian_name=pii["guardian_name"],
                guardian_email=pii["guardian_email"],
                follow_up_answers=follow_up_answers,
            )

            if existing_prof and existing_prof.get("profiler_output"):
                profiler_out = ProfilerOutput.model_validate(existing_prof["profiler_output"])
            else:
                _update_job_step(job_id, "Running Profiler agent")
                yield _sse_event({"type": "step", "step": "Running Profiler agent"})
                profiler_out = run_profiler(sanitized, settings)
                with pool.connection() as c:
                    with c.transaction():
                        with c.cursor() as cur:
                            cur.execute(
                                """
                                INSERT INTO pb_profiler_outputs (student_id, profiler_output, follow_up_answers)
                                VALUES (%s, %s::jsonb, %s::jsonb)
                                ON CONFLICT (student_id) DO UPDATE SET
                                    profiler_output = EXCLUDED.profiler_output,
                                    updated_at = now()
                                """,
                                (
                                    student_id,
                                    psycopg.types.json.Jsonb(profiler_out.model_dump()),
                                    psycopg.types.json.Jsonb(follow_up_answers),
                                ),
                            )

            def _record_step(step_name: str) -> None:
                _update_job_step(job_id, step_name)

            if mode == "basic" or (mode == "section" and name in ("field_overview", "profile_analysis")):
                _update_job_step(job_id, "Writing Field overview")
                yield _sse_event({"type": "step", "step": "Writing Field overview"})

                sections = run_basic_report_writer(
                    sanitized_payload=sanitized,
                    profiler_output=profiler_out,
                    settings=settings,
                    on_step=_record_step,
                )
                yield _sse_event({"type": "step", "step": "Writing Profile analysis"})
            else:
                step_queue: queue.Queue[str] = queue.Queue()

                def _stream_step(step_name: str) -> None:
                    _update_job_step(job_id, step_name)
                    step_queue.put(step_name)

                pipeline_timeout = float(settings.full_report_timeout_seconds)
                deadline_mono = time.monotonic() + pipeline_timeout
                executor = ThreadPoolExecutor(max_workers=1)
                future = executor.submit(
                    run_phase3_langgraph,
                    sanitized_profile=sanitized,
                    profiler_output=profiler_out,
                    settings=settings,
                    pii_names=[pii["student_name"], pii["guardian_name"]],
                    pii_emails=[pii["student_email"], pii["guardian_email"]],
                    on_step=_stream_step,
                    deadline_monotonic=deadline_mono,
                    section_only=name if mode == "section" else None,
                )
                try:
                    while not future.done():
                        if time.monotonic() > deadline_mono:
                            executor.shutdown(wait=False, cancel_futures=True)
                            raise TimeoutError("Full report pipeline timed out")
                        try:
                            step_msg = step_queue.get(timeout=0.1)
                            yield _sse_event({"type": "step", "step": step_msg})
                        except queue.Empty:
                            continue

                    while not step_queue.empty():
                        yield _sse_event({"type": "step", "step": step_queue.get_nowait()})

                    sections = future.result(timeout=0)
                except FuturesTimeoutError as exc:
                    executor.shutdown(wait=False, cancel_futures=True)
                    raise TimeoutError("Full report pipeline timed out") from exc
                else:
                    executor.shutdown(wait=False)

            _update_job_step(job_id, "Saving report")
            yield _sse_event({"type": "step", "step": "Saving report"})

            sections_dict = sections.model_dump()
            if mode == "section" and name:
                with pool.connection() as c:
                    with c.cursor(row_factory=dict_row) as cur:
                        cur.execute(
                            "SELECT sections FROM pb_reports WHERE student_id = %s ORDER BY version DESC LIMIT 1",
                            (student_id,),
                        )
                        latest_row = cur.fetchone()
                if latest_row and isinstance(latest_row.get("sections"), dict):
                    merged = dict(latest_row["sections"])
                    merged[name] = sections_dict.get(name)
                    sections_dict = merged

            with pool.connection() as c:
                with c.transaction():
                    with c.cursor(row_factory=dict_row) as cur:
                        # Compare-and-set: verify our job is still 'running' before saving any report
                        cur.execute(
                            """
                            UPDATE pb_report_jobs
                            SET status = 'completed',
                                current_step = 'Completed',
                                updated_at = now()
                            WHERE id = %s AND status = 'running'
                            RETURNING id::text
                            """,
                            (job_id,),
                        )
                        if not cur.fetchone():
                            raise RuntimeError("Job is no longer running; discarding report")

                        cur.execute(
                            "SELECT EXISTS (SELECT 1 FROM pb_counsellor_students WHERE student_id = %s) AS is_managed",
                            (student_id,),
                        )
                        is_managed_row = cur.fetchone()
                        requires_review = bool(is_managed_row["is_managed"]) if is_managed_row else False

                        cur.execute(
                            "SELECT COALESCE(MAX(version), 0) + 1 AS next_version FROM pb_reports WHERE student_id = %s",
                            (student_id,),
                        )
                        version_row = cur.fetchone()
                        next_version = int(version_row["next_version"]) if version_row else 1

                        cur.execute(
                            """
                            INSERT INTO pb_reports (student_id, status, requires_review, sections, version)
                            VALUES (%s, 'draft', %s, %s::jsonb, %s)
                            RETURNING id::text, student_id::text, status::text, requires_review,
                                      sections, version, created_at
                            """,
                            (
                                student_id,
                                requires_review,
                                psycopg.types.json.Jsonb(sections_dict),
                                next_version,
                            ),
                        )
                        report_row = cur.fetchone()
                        if not report_row:
                            raise RuntimeError("Failed to save report")

                        cur.execute(
                            "UPDATE pb_report_jobs SET report_id = %s WHERE id = %s",
                            (report_row["id"], job_id),
                        )

            report_payload = StudentReportSummaryResponse(**report_row).model_dump(mode="json")
            yield _sse_event({"type": "done", "report": report_payload})
        except Exception:
            logger.exception("Report generation failed for student %s (job %s)", student_id, job_id)
            generic_msg = "Report generation failed. Please retry."
            _fail_job(job_id, generic_msg)
            yield _sse_event({"type": "error", "message": generic_msg})
        finally:
            budget_cm.__exit__(None, None, None)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post(
    "/{student_id}/reports",
    response_model=StudentReportSummaryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_student_report(
    student_id: str,
    payload: StudentReportCreateRequest,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> StudentReportSummaryResponse:
    """
    Create a draft report for a student.
    Sets requires_review=true for counsellor-managed students and false only for independent students.
    """
    _authorize_student_access(conn, user, student_id)

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "SELECT EXISTS (SELECT 1 FROM pb_counsellor_students WHERE student_id = %s) AS is_managed",
                (student_id,),
            )
            is_managed_row = cur.fetchone()
            requires_review = bool(is_managed_row["is_managed"]) if is_managed_row else False

            cur.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_version FROM pb_reports WHERE student_id = %s",
                (student_id,),
            )
            version_row = cur.fetchone()
            next_version = int(version_row["next_version"]) if version_row else 1

            cur.execute(
                """
                INSERT INTO pb_reports (student_id, status, requires_review, sections, version)
                VALUES (%s, 'draft', %s, %s::jsonb, %s)
                RETURNING id::text, student_id::text, status::text, requires_review, sections, version, created_at
                """,
                (student_id, requires_review, psycopg.types.json.Jsonb(payload.sections), next_version),
            )
            row = cur.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create report",
        )
    return StudentReportSummaryResponse(**row)


@router.get("/{student_id}/reports", response_model=list[StudentReportSummaryResponse])
def get_student_reports(
    student_id: str,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> list[StudentReportSummaryResponse]:
    """
    Get a student's reports.
    A student may see a draft only if requires_review=false AND they have no counsellor.
    """
    is_counsellor = _authorize_student_access(conn, user, student_id)

    with conn.cursor() as cur:
        if not is_counsellor:
            cur.execute(
                """
                SELECT id::text, student_id::text, status::text, requires_review, sections, version, created_at
                FROM pb_reports
                WHERE student_id = %s
                  AND (
                      status = 'published'
                      OR (
                          requires_review = false
                          AND NOT EXISTS (
                              SELECT 1 FROM pb_counsellor_students WHERE student_id = %s
                          )
                      )
                  )
                ORDER BY version DESC, created_at DESC
                """,
                (student_id, student_id),
            )
        else:
            cur.execute(
                """
                SELECT id::text, student_id::text, status::text, requires_review, sections, version, created_at
                FROM pb_reports
                WHERE student_id = %s
                ORDER BY version DESC, created_at DESC
                """,
                (student_id,),
            )
        rows = cur.fetchall()

    return [StudentReportSummaryResponse(**r) for r in rows]


@router.get("/{student_id}/reports/{report_id}", response_model=StudentReportSummaryResponse)
def get_student_report_detail(
    student_id: str,
    report_id: str,
    user: Annotated[PbUser, Depends(get_current_pb_user)],
    conn: Annotated[psycopg.Connection[Any], Depends(get_db)],
) -> StudentReportSummaryResponse:
    """Get a single report, enforcing requires_review / published rules for students."""
    is_counsellor = _authorize_student_access(conn, user, student_id)

    with conn.cursor() as cur:
        if not is_counsellor:
            cur.execute(
                """
                SELECT id::text, student_id::text, status::text, requires_review, sections, version, created_at
                FROM pb_reports
                WHERE id = %s AND student_id = %s
                  AND (
                      status = 'published'
                      OR (
                          requires_review = false
                          AND NOT EXISTS (
                              SELECT 1 FROM pb_counsellor_students WHERE student_id = %s
                          )
                      )
                  )
                """,
                (report_id, student_id, student_id),
            )
        else:
            cur.execute(
                """
                SELECT id::text, student_id::text, status::text, requires_review, sections, version, created_at
                FROM pb_reports
                WHERE id = %s AND student_id = %s
                """,
                (report_id, student_id),
            )
        row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return StudentReportSummaryResponse(**row)
