from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import get_pool
from app.llm.gemini_client import LLMError
from app.llm.planner_graph import apply_live_date_statuses, run_planner_pipeline
from app.planner_schema import DecisionValue, strip_tracking_params
from app.security import PbUser as AuthenticatedUser, get_current_pb_user as get_current_user

logger = logging.getLogger("pb.planner")

router = APIRouter(prefix="/api/students/{student_id}/planner", tags=["planner"])
admin_catalog_router = APIRouter(prefix="/api/admin/catalog", tags=["admin-catalog"])


class ItemStateUpdate(BaseModel):
    decision: DecisionValue | None = None
    score_academic: int | None = Field(default=None, ge=1, le=5)
    score_eligibility: int | None = Field(default=None, ge=1, le=5)
    score_affordability: int | None = Field(default=None, ge=1, le=5)
    score_schedule: int | None = Field(default=None, ge=1, le=5)


class PathwayDecisionsUpdate(BaseModel):
    data_science: DecisionValue | None = None
    ai_ml: DecisionValue | None = None
    flagship: DecisionValue | None = None


class CatalogPatch(BaseModel):
    name: str | None = None
    eligibility: str | None = None
    deadline_text: str | None = None
    fees_text: str | None = None
    source_url: str | None = None
    verification_status: str | None = None
    verification_note: str | None = None


def _assert_student_access(user: AuthenticatedUser, student_id: str, *, allow_counsellor: bool = True) -> None:
    if user.role == "admin":
        return
    if user.role == "student":
        if str(user.id) != str(student_id):
            raise HTTPException(status_code=403, detail="Forbidden")
        return
    if allow_counsellor and user.role == "counsellor":
        with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT u.consent_status, u.is_active,
                       EXISTS (
                         SELECT 1 FROM pb_counsellor_students cs
                         WHERE cs.counsellor_id = %s AND cs.student_id = %s
                       ) AS assigned
                FROM pb_users u WHERE u.id = %s AND u.role = 'student'
                """,
                (user.id, student_id, student_id),
            )
            row = cur.fetchone()
        if not row or not row["assigned"] or not row["is_active"] or row["consent_status"] == "pending":
            raise HTTPException(status_code=403, detail="Forbidden")
        return
    raise HTTPException(status_code=403, detail="Forbidden")


def _hydrate_item_states(content: dict[str, Any], student_id: str) -> dict[str, Any]:
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM pb_planner_item_states WHERE student_id = %s", (student_id,))
        states = {str(r["catalog_id"]): r for r in cur.fetchall()}

    def _merge(it: dict[str, Any]) -> dict[str, Any]:
        st = states.get(str(it.get("catalog_id")))
        if not st:
            return it
        return {
            **it,
            "decision": st["decision"],
            "score_academic": st["score_academic"],
            "score_eligibility": st["score_eligibility"],
            "score_affordability": st["score_affordability"],
            "score_schedule": st["score_schedule"],
        }

    out = dict(content or {})
    if isinstance(out.get("competitions"), dict) and isinstance(out["competitions"].get("groups"), dict):
        out["competitions"] = {
            **out["competitions"],
            "groups": {g: [_merge(i) for i in arr] for g, arr in out["competitions"]["groups"].items()},
        }
    for key in ("enrichment", "summer"):
        if isinstance(out.get(key), list):
            out[key] = [_merge(i) for i in out[key]]
    return out


@router.get("")
def get_student_planner(student_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    _assert_student_access(user, student_id)
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT * FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1",
            (student_id,),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="No planner generated yet")
    live_content = apply_live_date_statuses(row["content"] or {})
    live_content = _hydrate_item_states(live_content, student_id)
    return {**row, "id": str(row["id"]), "student_id": str(row["student_id"]), "content": live_content}


@router.post("/generate")
def generate_student_planner(
    student_id: str,
    tab: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    _assert_student_access(user, student_id)

    def event_stream():
        def _sse(obj: dict[str, Any]) -> str:
            return f"data: {json.dumps(obj, ensure_ascii=False, default=str)}\n\n"

        try:
            with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT name, email FROM pb_users WHERE id = %s", (student_id,))
                u_row = cur.fetchone() or {"name": "Student", "email": ""}
                cur.execute("SELECT * FROM pb_profiles WHERE student_id = %s", (student_id,))
                prof = cur.fetchone() or {}
                cur.execute(
                    "SELECT * FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1",
                    (student_id,),
                )
                prev_planner = cur.fetchone()
                first_name = str(u_row["name"] or "Student").strip().split()[0]

                yield _sse({"type": "step", "step": "Starting Elite Planner generation"})
                content = run_planner_pipeline(
                    conn=conn,
                    raw_profile=dict(prof),
                    student_first_name=first_name,
                    student_email=str(u_row["email"] or ""),
                    settings=settings,
                    existing_content=prev_planner["content"] if prev_planner else None,
                    tab_only=tab,
                )
                preserved_pathways = (
                    prev_planner["pathway_decisions"]
                    if prev_planner and isinstance(prev_planner.get("pathway_decisions"), dict)
                    else {"data_science": "Pending Decision", "ai_ml": "Pending Decision", "flagship": "Pending Decision"}
                )
                with conn.transaction():
                    cur.execute(
                        """
                        INSERT INTO pb_planners (student_id, status, content, pathway_decisions, verified_at, schema_version)
                        VALUES (%s, 'pending_approval', %s, %s, now(), 1)
                        RETURNING *
                        """,
                        (student_id, Jsonb(content.model_dump()), Jsonb(preserved_pathways)),
                    )
                    saved = cur.fetchone()
                live = _hydrate_item_states(apply_live_date_statuses(saved["content"]), student_id)
                yield _sse({"type": "done", "planner": {**saved, "id": str(saved["id"]), "student_id": str(saved["student_id"]), "content": live}})
        except LLMError:
            yield _sse({"type": "error", "message": "Planner generation failed. Please retry."})
        except Exception:
            logger.exception("Planner generation failed for student %s", student_id)
            yield _sse({"type": "error", "message": "Planner generation failed. Please retry."})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.patch("/items/{catalog_id}")
def update_planner_item_state(
    student_id: str,
    catalog_id: str,
    body: ItemStateUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
):
    _assert_student_access(user, student_id)
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO pb_planner_item_states (
              student_id, catalog_id, decision, decided_by, decided_at,
              score_academic, score_eligibility, score_affordability, score_schedule, updated_at
            )
            VALUES (%s, %s, COALESCE(%s, 'Pending Decision'), %s, now(), %s, %s, %s, %s, now())
            ON CONFLICT (student_id, catalog_id)
            DO UPDATE SET
              decision = COALESCE(%s, pb_planner_item_states.decision),
              decided_by = %s,
              decided_at = now(),
              score_academic = COALESCE(%s, pb_planner_item_states.score_academic),
              score_eligibility = COALESCE(%s, pb_planner_item_states.score_eligibility),
              score_affordability = COALESCE(%s, pb_planner_item_states.score_affordability),
              score_schedule = COALESCE(%s, pb_planner_item_states.score_schedule),
              updated_at = now()
            RETURNING *
            """,
            (
                student_id, catalog_id, body.decision, user.id,
                body.score_academic, body.score_eligibility, body.score_affordability, body.score_schedule,
                body.decision, user.id,
                body.score_academic, body.score_eligibility, body.score_affordability, body.score_schedule,
            ),
        )
        return cur.fetchone()


@router.patch("/pathways")
def update_pathway_decisions(
    student_id: str,
    body: PathwayDecisionsUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
):
    _assert_student_access(user, student_id)
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE pb_planners
            SET pathway_decisions = COALESCE(pathway_decisions, '{}'::jsonb) || %s::jsonb,
                updated_at = now()
            WHERE id = (SELECT id FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1)
            RETURNING id, pathway_decisions
            """,
            (json.dumps(patch), student_id),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="No planner found")
    return row


@router.patch("/approve")
def approve_student_planner(
    student_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
):
    # Only assigned counsellor or admin can record parental approval; students CANNOT self-approve
    if user.role == "student":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Students cannot approve their own planner")
    _assert_student_access(user, student_id)
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE pb_planners
            SET status = 'published',
                approved_by = %s,
                approved_at = now(),
                updated_at = now()
            WHERE id = (SELECT id FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1)
            RETURNING id, status, approved_by, approved_at
            """,
            (user.id, student_id),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="No planner found")
    return row


@admin_catalog_router.get("")
def admin_list_catalog(user: AuthenticatedUser = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM pb_opportunity_catalog ORDER BY kind, name")
        return cur.fetchall()


@admin_catalog_router.patch("/{catalog_id}")
def admin_update_catalog_item(
    catalog_id: str,
    body: CatalogPatch,
    user: AuthenticatedUser = Depends(get_current_user),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    cleaned_url = strip_tracking_params(body.source_url) if body.source_url is not None else None
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE pb_opportunity_catalog
            SET name = COALESCE(%s, name),
                eligibility = COALESCE(%s, eligibility),
                deadline_text = COALESCE(%s, deadline_text),
                fees_text = COALESCE(%s, fees_text),
                source_url = COALESCE(%s, source_url),
                verification_status = COALESCE(%s, verification_status),
                verification_note = COALESCE(%s, verification_note),
                updated_at = now()
            WHERE id = %s
            RETURNING *
            """,
            (
                body.name, body.eligibility, body.deadline_text, body.fees_text,
                cleaned_url, body.verification_status, body.verification_note, catalog_id,
            ),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Catalog item not found")
    return row
