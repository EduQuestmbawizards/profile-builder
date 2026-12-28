from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response, StreamingResponse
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

from app.llm.planner_dynamic import build_activity_tabs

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


class CatalogReviewAction(BaseModel):
    action: str  # "approve" | "reject"
    note: str | None = None


class PlannerApproveBody(BaseModel):
    acknowledge_unverified: bool = False


def _compute_review_summary(content: dict[str, Any]) -> dict[str, int]:
    """Count unverified and unknown-eligibility items across a planner so counsellors see them before approving."""
    items: list[dict[str, Any]] = []
    comps = content.get("competitions") if isinstance(content, dict) else None
    if isinstance(comps, dict) and isinstance(comps.get("groups"), dict):
        for arr in comps["groups"].values():
            if isinstance(arr, list):
                items.extend(x for x in arr if isinstance(x, dict))
    for k in ("enrichment", "summer"):
        arr = content.get(k) if isinstance(content, dict) else None
        if isinstance(arr, list):
            items.extend(x for x in arr if isinstance(x, dict))
    unverified_count = sum(1 for x in items if str(x.get("verification_status") or "") != "verified")
    unknown_eligibility_count = sum(1 for x in items if str(x.get("eligibility_status") or "unknown") == "unknown")
    auto_checked_count = sum(1 for x in items if str(x.get("verification_status") or "") == "auto_checked")
    watchlist_count = sum(1 for x in items if str(x.get("verification_status") or "") == "watchlist")
    return {
        "total_items": len(items),
        "unverified_count": unverified_count,
        "unknown_eligibility_count": unknown_eligibility_count,
        "auto_checked_count": auto_checked_count,
        "watchlist_count": watchlist_count,
    }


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
    out = dict(content or {})

    # Collect all UUID catalog_ids across competitions, enrichment, summer, and custom_tabs
    import uuid as _uuid

    def _is_uuid(val: Any) -> bool:
        try:
            _uuid.UUID(str(val))
            return True
        except Exception:
            return False

    cat_ids: set[str] = set()
    if isinstance(out.get("competitions"), dict) and isinstance(out["competitions"].get("groups"), dict):
        for arr in out["competitions"]["groups"].values():
            for it in arr or []:
                if isinstance(it, dict) and _is_uuid(it.get("catalog_id")):
                    cat_ids.add(str(it["catalog_id"]))
    for key in ("enrichment", "summer"):
        for it in out.get(key) or []:
            if isinstance(it, dict) and _is_uuid(it.get("catalog_id")):
                cat_ids.add(str(it["catalog_id"]))
    for ct in out.get("custom_tabs") or []:
        if isinstance(ct, dict):
            for it in ct.get("items") or []:
                if isinstance(it, dict) and _is_uuid(it.get("catalog_id")):
                    cat_ids.add(str(it["catalog_id"]))

    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM pb_planner_item_states WHERE student_id = %s", (student_id,))
        states = {str(r["catalog_id"]): r for r in cur.fetchall()}
        catalog_rows: dict[str, dict[str, Any]] = {}
        if cat_ids:
            cur.execute(
                """
                SELECT id, verification_status, verification_note, confirmed_fields,
                       eligibility_quote, deadline_quote, source_url, source_type, eligibility
                FROM pb_opportunity_catalog
                WHERE id = ANY(%s::uuid[])
                """,
                (list(cat_ids),),
            )
            catalog_rows = {str(r["id"]): r for r in cur.fetchall()}

    def _merge(it: dict[str, Any]) -> dict[str, Any]:
        cid = str(it.get("catalog_id"))
        merged = dict(it)
        cat = catalog_rows.get(cid)
        if cat:
            vs = str(cat.get("verification_status") or merged.get("verification_status") or "unverified")
            el_text = str(cat.get("eligibility") or merged.get("eligibility") or "")
            has_el = bool(el_text.strip()) and not el_text.strip().lower().startswith(("not verified", "not found", "unknown", "check official"))
            if vs == "verified" and has_el:
                el_status = "eligible" if merged.get("eligibility_status") != "excluded" else "excluded"
                note = cat.get("verification_note") or "Admin verified."
            elif vs == "rejected":
                el_status = "excluded"
                note = cat.get("verification_note") or "Rejected during admin review."
            elif vs == "auto_checked":
                el_status = "unknown"
                note = "Auto-checked, confirm on official page."
            else:
                el_status = "unknown"
                note = cat.get("verification_note") or merged.get("verification_note")
            merged.update(
                {
                    "verification_status": vs,
                    "verification_note": note,
                    "confirmed_fields": list(cat.get("confirmed_fields") or []),
                    "eligibility_quote": cat.get("eligibility_quote"),
                    "deadline_quote": cat.get("deadline_quote"),
                    "source_url": cat.get("source_url") or merged.get("source_url"),
                    "source_type": cat.get("source_type") or merged.get("source_type"),
                    "eligibility_status": el_status,
                }
            )
        st = states.get(cid)
        if st:
            merged.update(
                {
                    "decision": st["decision"],
                    "score_academic": st["score_academic"],
                    "score_eligibility": st["score_eligibility"],
                    "score_affordability": st["score_affordability"],
                    "score_schedule": st["score_schedule"],
                }
            )
        return merged

    if isinstance(out.get("competitions"), dict) and isinstance(out["competitions"].get("groups"), dict):
        new_groups = {g: [_merge(i) for i in arr] for g, arr in out["competitions"]["groups"].items()}
        # Rebuild deadline tracker on read strictly from admin-approved ('verified') non-closed items
        verified_upcoming = [
            it
            for arr in new_groups.values()
            for it in arr
            if it.get("verification_status") == "verified" and not it.get("is_closed") and it.get("deadline_at")
        ]
        by_month: dict[str, list[dict[str, Any]]] = {}
        for it in sorted(verified_upcoming, key=lambda x: str(x.get("deadline_at") or "9999")):
            ym = str(it["deadline_at"])[:7]
            by_month.setdefault(ym, []).append(it)
        tracker = [
            {
                "month": ym,
                "milestone": "; ".join(f"{i.get('deadline_at')}: {i.get('name')}" for i in items),
                "proposed_action": "Confirm organizer requirements prior to submitting.",
            }
            for ym, items in by_month.items()
        ]
        out["competitions"] = {
            **out["competitions"],
            "groups": new_groups,
            "tracker": tracker,
        }
    for key in ("enrichment", "summer"):
        if isinstance(out.get(key), list):
            out[key] = [_merge(i) for i in out[key]]
    if isinstance(out.get("custom_tabs"), list):
        out["custom_tabs"] = [
            {**ct, "items": [_merge(i) for i in (ct.get("items") or [])]}
            if isinstance(ct, dict)
            else ct
            for ct in out["custom_tabs"]
        ]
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
    review_summary = _compute_review_summary(live_content)
    return {
        **row,
        "id": str(row["id"]),
        "student_id": str(row["student_id"]),
        "content": live_content,
        "review_summary": review_summary,
    }


@router.get("/pdf")
def export_planner_pdf(student_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    """Export all 7 tabs of the student's Elite Planner as a branded A4 PDF."""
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
    from app.pdf_export import render_planner_pdf
    pdf_bytes = render_planner_pdf({**row, "content": live_content})
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="eduquest-elite-planner.pdf"'},
    )


@router.get("/html")
def export_planner_html(student_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    """Export all 7 tabs of the student's Elite Planner as a standalone print-ready HTML file."""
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
    from app.pdf_export import build_planner_html
    html_str = build_planner_html({**row, "content": live_content})
    return Response(
        content=html_str.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="eduquest-elite-planner.html"'},
    )


@router.post("/generate")
def generate_student_planner(
    student_id: str,
    tab: str | None = Query(default=None),
    search_more: bool = Query(default=False),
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

                from app.llm.dev_recorder import run_budget_context
                with run_budget_context(settings):
                    yield _sse({"type": "step", "step": "Starting Elite Planner generation"})
                    content = run_planner_pipeline(
                        conn=conn,
                        raw_profile=dict(prof),
                        student_first_name=first_name,
                        student_email=str(u_row["email"] or ""),
                        settings=settings,
                        existing_content=prev_planner["content"] if prev_planner else None,
                        tab_only=tab,
                        search_more=search_more,
                    )
                    preserved_pathways = (
                        prev_planner["pathway_decisions"]
                        if prev_planner and isinstance(prev_planner.get("pathway_decisions"), dict)
                        else {"data_science": "Pending Decision", "ai_ml": "Pending Decision", "flagship": "Pending Decision"}
                    )
                    data = content.model_dump(mode="json")
                    previous = (prev_planner["content"] or {}).get("custom_tabs") if prev_planner else []
                    if tab:
                        data["custom_tabs"] = previous or []
                    else:
                        yield _sse({"type": "step", "step": "Researching your activity tabs"})
                        data["custom_tabs"] = build_activity_tabs(
                            conn=conn,
                            profile=dict(prof),
                            existing=previous or [],
                            opp_year=content.opportunity_year,
                            settings=settings,
                            on_step=lambda msg: logger.info("Activity tab progress: %s", msg),
                        )
                with conn.transaction():
                    cur.execute(
                        """
                        INSERT INTO pb_planners (student_id, status, content, pathway_decisions, verified_at, schema_version)
                        VALUES (%s, 'pending_approval', %s, %s, now(), 1)
                        RETURNING *
                        """,
                        (student_id, Jsonb(data), Jsonb(preserved_pathways)),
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


class PlannerContentPatch(BaseModel):
    content: dict[str, Any]


@router.patch("/content")
def update_planner_content(
    student_id: str,
    body: PlannerContentPatch,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Save manual edits made to the student's Elite Planner content."""
    _assert_student_access(user, student_id)
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE pb_planners
            SET content = %s::jsonb,
                updated_at = now()
            WHERE id = (SELECT id FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1)
            RETURNING *
            """,
            (json.dumps(body.content, default=str), student_id),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="No planner found")
    return {
        **row,
        "id": str(row["id"]),
        "student_id": str(row["student_id"]),
        "content": apply_live_date_statuses(row["content"] or {}),
        "review_summary": _compute_review_summary(row["content"] or {}),
    }


class CustomTabCreateBody(BaseModel):
    topic: str = Field(..., min_length=2, max_length=120)


@router.post("/tabs")
def create_custom_tab(
    student_id: str,
    body: CustomTabCreateBody,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """Add a custom researched tab ('+ Add tab') with sanitized topic & per-category Tavily budget."""
    _assert_student_access(user, student_id)
    from uuid import uuid4
    from app.llm.planner_research import (
        research_category_with_budget,
        sanitize_custom_topic,
        suggest_custom_tab_columns,
    )
    from app.llm.planner_graph import _parse_grade_num

    clean_topic = sanitize_custom_topic(body.topic)
    if len(clean_topic) < 2:
        raise HTTPException(status_code=400, detail="Topic must contain at least 2 valid characters.")

    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id, content FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1", (student_id,))
        planner_row = cur.fetchone()
        if not planner_row:
            raise HTTPException(status_code=404, detail="No planner found")
        cur.execute(
            'SELECT "class", goals, countries, citizenship, expected_graduation_year, date_of_birth FROM pb_profiles WHERE student_id = %s',
            (student_id,),
        )
        prof = cur.fetchone() or {}
        goals = prof.get("goals") if isinstance(prof.get("goals"), dict) else {}
        target_field = str(goals.get("target_major") or goals.get("intended_major") or goals.get("primary_goal") or clean_topic)
        target_countries = prof.get("countries") if isinstance(prof.get("countries"), list) else []
        columns = suggest_custom_tab_columns(clean_topic, settings)
        opp_year = int((planner_row["content"] or {}).get("opportunity_year") or 2027)
        per_tab_budget = max(4, int(settings.max_tavily_calls_per_run) // 10)

        items, checkpoint = research_category_with_budget(
            conn=conn,
            category=clean_topic,
            topic=clean_topic,
            target_field=target_field,
            student_country="",
            student_citizenship=str(prof.get("citizenship") or ""),
            target_countries=[str(c) for c in target_countries],
            grade_num=_parse_grade_num(prof.get("class")),
            grad_year=prof.get("expected_graduation_year"),
            dob=prof.get("date_of_birth"),
            opp_year=opp_year,
            budget_cap=per_tab_budget,
            settings=settings,
        )
        new_tab = {
            "id": f"tab-{uuid4().hex[:8]}",
            "title": clean_topic,
            "topic": clean_topic,
            "columns": columns,
            "items": [it.model_dump(mode="json") for it in items],
            "checkpoint": checkpoint.model_dump(mode="json"),
        }
        content = dict(planner_row["content"] or {})
        tabs = list(content.get("custom_tabs") or [])
        tabs.append(new_tab)
        content["custom_tabs"] = tabs
        cur.execute(
            "UPDATE pb_planners SET content = %s::jsonb, updated_at = now() WHERE id = %s RETURNING *",
            (json.dumps(content, default=str), planner_row["id"]),
        )
        updated = cur.fetchone()
    return {
        **updated,
        "id": str(updated["id"]),
        "student_id": str(updated["student_id"]),
        "content": apply_live_date_statuses(updated["content"] or {}),
        "review_summary": _compute_review_summary(updated["content"] or {}),
    }


@router.post("/tabs/{tab_id}/search-more")
def search_more_custom_tab(
    student_id: str,
    tab_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """Resume/escalate research for an existing custom tab ('Search more')."""
    _assert_student_access(user, student_id)
    from app.llm.planner_research import research_category_with_budget
    from app.llm.planner_graph import _parse_grade_num
    from app.planner_schema import PlannerItemView

    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id, content FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1", (student_id,))
        planner_row = cur.fetchone()
        if not planner_row:
            raise HTTPException(status_code=404, detail="No planner found")
        content = dict(planner_row["content"] or {})
        tabs = list(content.get("custom_tabs") or [])
        idx = next((i for i, t in enumerate(tabs) if t.get("id") == tab_id), None)
        if idx is None:
            raise HTTPException(status_code=404, detail="Custom tab not found")
        tab = dict(tabs[idx])
        cur.execute(
            'SELECT "class", goals, countries, citizenship, expected_graduation_year, date_of_birth FROM pb_profiles WHERE student_id = %s',
            (student_id,),
        )
        prof = cur.fetchone() or {}
        goals = prof.get("goals") if isinstance(prof.get("goals"), dict) else {}
        target_field = str(goals.get("target_major") or goals.get("intended_major") or tab["topic"])
        opp_year = int(content.get("opportunity_year") or 2027)
        existing_items = [PlannerItemView.model_validate(x) for x in (tab.get("items") or [])]
        next_tier = min(5, int((tab.get("checkpoint") or {}).get("tier_reached") or 0) + 1)

        items, checkpoint = research_category_with_budget(
            conn=conn,
            category=tab["title"],
            topic=tab["topic"],
            target_field=target_field,
            student_country="",
            student_citizenship=str(prof.get("citizenship") or ""),
            target_countries=[str(c) for c in (prof.get("countries") or [])],
            grade_num=_parse_grade_num(prof.get("class")),
            grad_year=prof.get("expected_graduation_year"),
            dob=prof.get("date_of_birth"),
            opp_year=opp_year,
            budget_cap=max(4, int(settings.max_tavily_calls_per_run) // 10),
            settings=settings,
            existing_items=existing_items,
            start_tier=next_tier,
            min_target=max(8, len(existing_items) + 4),
        )
        tab["items"] = [it.model_dump(mode="json") for it in items]
        tab["checkpoint"] = checkpoint.model_dump(mode="json")
        tabs[idx] = tab
        content["custom_tabs"] = tabs
        cur.execute(
            "UPDATE pb_planners SET content = %s::jsonb, updated_at = now() WHERE id = %s RETURNING *",
            (json.dumps(content, default=str), planner_row["id"]),
        )
        updated = cur.fetchone()
    return {
        **updated,
        "id": str(updated["id"]),
        "student_id": str(updated["student_id"]),
        "content": apply_live_date_statuses(updated["content"] or {}),
        "review_summary": _compute_review_summary(updated["content"] or {}),
    }


@router.delete("/tabs/{tab_id}")
def delete_custom_tab(
    student_id: str,
    tab_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
):
    _assert_student_access(user, student_id)
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id, content FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1", (student_id,))
        planner_row = cur.fetchone()
        if not planner_row:
            raise HTTPException(status_code=404, detail="No planner found")
        content = dict(planner_row["content"] or {})
        content["custom_tabs"] = [t for t in (content.get("custom_tabs") or []) if t.get("id") != tab_id]
        cur.execute(
            "UPDATE pb_planners SET content = %s::jsonb, updated_at = now() WHERE id = %s RETURNING *",
            (json.dumps(content, default=str), planner_row["id"]),
        )
        updated = cur.fetchone()
    return {
        **updated,
        "id": str(updated["id"]),
        "student_id": str(updated["student_id"]),
        "content": apply_live_date_statuses(updated["content"] or {}),
        "review_summary": _compute_review_summary(updated["content"] or {}),
    }


@admin_catalog_router.get("/usage/tavily")
def admin_get_tavily_usage(user: AuthenticatedUser = Depends(get_current_user)):
    """Show monthly Tavily credit consumption to admins with an 80% warning flag."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    from app.llm.planner_research import get_monthly_tavily_usage
    with get_pool().connection() as conn:
        return get_monthly_tavily_usage(conn)


@admin_catalog_router.post("/reverify")
def admin_reverify_catalog(
    limit: int = Query(default=15, ge=1, le=50),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """Re-verify unverified catalog rows by fetching their official URLs (0 Tavily credits)."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    from app.llm.planner_research import reverify_catalog_rows
    with get_pool().connection() as conn:
        return reverify_catalog_rows(conn, settings, limit=limit)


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
    body: PlannerApproveBody | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
):
    # Only assigned counsellor or admin can record parental approval; students CANNOT self-approve
    if user.role == "student":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Students cannot approve their own planner")
    _assert_student_access(user, student_id)
    ack = bool(body.acknowledge_unverified) if body else False
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT id, content FROM pb_planners WHERE student_id = %s ORDER BY created_at DESC LIMIT 1",
            (student_id,),
        )
        existing = cur.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="No planner found")
        summary = _compute_review_summary(existing["content"] or {})
        if (summary["unverified_count"] > 0 or summary["unknown_eligibility_count"] > 0) and not ack:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Cannot approve without acknowledging review counts: "
                    f"{summary['unverified_count']} unverified/auto-checked item(s), "
                    f"{summary['unknown_eligibility_count']} unknown-eligibility item(s). "
                    f"Pass acknowledge_unverified=true after reviewing."
                ),
            )
        cur.execute(
            """
            UPDATE pb_planners
            SET status = 'published',
                approved_by = %s,
                approved_at = now(),
                updated_at = now()
            WHERE id = %s
            RETURNING id, status, approved_by, approved_at
            """,
            (user.id, existing["id"]),
        )
        row = cur.fetchone()
    return {**row, "review_summary": summary}


_ALLOWED_MSG_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".csv", ".doc", ".docx", ".xlsx"}
_MAX_MSG_FILE_BYTES = 10 * 1024 * 1024  # 10 MB per attachment


def _attachments_root():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "data" / "message_attachments"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_filename(name: str) -> str:
    import re
    base = name.replace("\\", "/").split("/")[-1].strip() or "attachment"
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base)
    return base[:120]


@router.get("/messages")
def list_planner_messages(student_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    _assert_student_access(user, student_id)
    import psycopg
    try:
        with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, student_id, sender_id, sender_name, sender_role, body, attachments, created_at
                FROM pb_planner_messages
                WHERE student_id = %s
                ORDER BY created_at ASC
                """,
                (student_id,),
            )
            rows = cur.fetchall()
    except psycopg.errors.UndefinedTable:
        raise HTTPException(
            status_code=503,
            detail="Messages table is not set up yet. Please run db/pb_migrations/012_pb_planner_messages.sql in Supabase.",
        )
    return [
        {
            "id": str(r["id"]),
            "student_id": str(r["student_id"]),
            "sender_id": str(r["sender_id"]),
            "sender_name": r["sender_name"],
            "sender_role": r["sender_role"],
            "body": r["body"],
            "attachments": r["attachments"] or [],
            "created_at": r["created_at"].isoformat() if r.get("created_at") else None,
        }
        for r in rows
    ]


@router.post("/messages", status_code=201)
async def post_planner_message(
    student_id: str,
    body: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
    user: AuthenticatedUser = Depends(get_current_user),
):
    _assert_student_access(user, student_id)
    import uuid as _uuid
    import psycopg
    from pathlib import Path

    clean_body = (body or "").strip()
    valid_files = [f for f in (files or []) if f and (f.filename or "").strip()]
    if not clean_body and not valid_files:
        raise HTTPException(status_code=400, detail="Please enter a message or attach a file.")

    saved_attachments: list[dict[str, Any]] = []
    student_dir = _attachments_root() / str(student_id)
    if valid_files:
        student_dir.mkdir(parents=True, exist_ok=True)
    for uf in valid_files:
        orig_name = _safe_filename(uf.filename or "attachment")
        ext = Path(orig_name).suffix.lower()
        if ext not in _ALLOWED_MSG_EXTS:
            raise HTTPException(
                status_code=422,
                detail=f"File type '{ext or 'unknown'}' is not allowed. Allowed: {', '.join(sorted(_ALLOWED_MSG_EXTS))}",
            )
        data = await uf.read()
        if len(data) > _MAX_MSG_FILE_BYTES:
            raise HTTPException(status_code=422, detail=f"File '{orig_name}' exceeds 10 MB limit.")
        att_id = str(_uuid.uuid4())
        stored_name = f"{att_id}_{orig_name}"
        (student_dir / stored_name).write_bytes(data)
        saved_attachments.append(
            {
                "id": att_id,
                "filename": orig_name,
                "stored_name": stored_name,
                "content_type": uf.content_type or "application/octet-stream",
                "size_bytes": len(data),
                "url": f"/api/students/{student_id}/planner/messages/attachments/{att_id}",
            }
        )

    sender_name = "Administration" if user.role == "admin" else (user.name or user.email.split("@")[0])
    try:
        with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO pb_planner_messages (student_id, sender_id, sender_name, sender_role, body, attachments)
                VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                RETURNING id, student_id, sender_id, sender_name, sender_role, body, attachments, created_at
                """,
                (student_id, user.id, sender_name, user.role, clean_body, json.dumps(saved_attachments)),
            )
            r = cur.fetchone()
    except psycopg.errors.UndefinedTable:
        raise HTTPException(
            status_code=503,
            detail="Messages table is not set up yet. Please run db/pb_migrations/012_pb_planner_messages.sql in Supabase.",
        )

    return {
        "id": str(r["id"]),
        "student_id": str(r["student_id"]),
        "sender_id": str(r["sender_id"]),
        "sender_name": r["sender_name"],
        "sender_role": r["sender_role"],
        "body": r["body"],
        "attachments": r["attachments"] or [],
        "created_at": r["created_at"].isoformat() if r.get("created_at") else None,
    }


@router.get("/messages/attachments/{att_id}")
def download_message_attachment(
    student_id: str,
    att_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
):
    _assert_student_access(user, student_id)
    import uuid as _uuid
    try:
        _uuid.UUID(att_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid attachment id")

    student_dir = _attachments_root() / str(student_id)
    if not student_dir.exists():
        raise HTTPException(status_code=404, detail="Attachment not found")
    matches = [p for p in student_dir.iterdir() if p.is_file() and p.name.startswith(f"{att_id}_")]
    if not matches:
        raise HTTPException(status_code=404, detail="Attachment not found")
    target = matches[0]
    display_name = target.name[len(att_id) + 1 :] or "attachment"
    return FileResponse(path=str(target), filename=display_name)


@admin_catalog_router.get("")
def admin_list_catalog(
    status_filter: str | None = Query(default=None, alias="status"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        if status_filter == "review_queue":
            cur.execute(
                """
                SELECT * FROM pb_opportunity_catalog
                WHERE verification_status IN ('auto_checked', 'partially_confirmed', 'unverified', 'watchlist')
                ORDER BY updated_at DESC, kind, name
                """
            )
        elif status_filter:
            cur.execute(
                "SELECT * FROM pb_opportunity_catalog WHERE verification_status = %s ORDER BY updated_at DESC, kind, name",
                (status_filter,),
            )
        else:
            cur.execute("SELECT * FROM pb_opportunity_catalog ORDER BY updated_at DESC, kind, name")
        return cur.fetchall()


@admin_catalog_router.post("/{catalog_id}/review")
def admin_review_catalog_item(
    catalog_id: str,
    body: CatalogReviewAction,
    user: AuthenticatedUser = Depends(get_current_user),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    if body.action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="action must be 'approve' or 'reject'")
    new_status = "verified" if body.action == "approve" else "rejected"
    default_note = "Admin approved after manual source check." if body.action == "approve" else "Admin rejected during catalog review."
    with get_pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE pb_opportunity_catalog
            SET verification_status = %s,
                verification_note = %s,
                reviewed_by = %s,
                reviewed_at = now(),
                updated_at = now()
            WHERE id = %s
            RETURNING *
            """,
            (new_status, body.note or default_note, user.id, catalog_id),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Catalog item not found")
    return row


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
