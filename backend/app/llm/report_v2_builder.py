from __future__ import annotations

import logging
from datetime import date
from typing import Any, Callable

import psycopg
from psycopg.rows import dict_row

from app.config import Settings
from app.llm.deadlines import enrich_and_sort_opportunities
from app.llm.gemini_client import call_gemini_json
from app.llm.profiler import ProfilerOutput
from app.llm.timeline_builder import build_timeline_section
from app.llm.v2_critic import run_coherence_pass, score_p_sections
from app.llm.v2_ideation import generate_all_p_sections
from app.report_v2_schema import SECTION_ORDER, ReportV2, ReportV2Section
from app.seed_v2 import CONTENT_BLOCKS_SEED, CURATED_RESOURCES_SEED, ensure_v2_seeds

logger = logging.getLogger("pb.report_v2_builder")


def load_content_blocks(conn: psycopg.Connection[Any] | None) -> dict[str, dict[str, Any]]:
    """Load active static content blocks from pb_content_blocks, falling back to seeds."""
    blocks: dict[str, dict[str, Any]] = {
        b["key"]: {"title": b["title"], "body": b["body"], "metadata": b.get("metadata") or {}}
        for b in CONTENT_BLOCKS_SEED
    }
    if conn is None:
        return blocks
    try:
        ensure_v2_seeds(conn)
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (key) key, title, body, metadata
                FROM pb_content_blocks
                WHERE is_active = true AND locale = 'en'
                ORDER BY key, version DESC
                """
            )
            for row in cur.fetchall():
                blocks[row["key"]] = {
                    "title": row["title"],
                    "body": row["body"],
                    "metadata": row["metadata"] or {},
                }
    except Exception as exc:
        logger.warning("Falling back to default content blocks: %s", exc)
    return blocks


def load_curated_candidates(
    conn: psycopg.Connection[Any] | None,
    *,
    target_fields: list[str] | None = None,
) -> dict[str, list[str]]:
    """Load curated candidate names grouped by section_kind, prioritized by field_tags."""
    fields_low = {f.strip().lower() for f in (target_fields or []) if str(f).strip()}
    grouped: dict[str, list[tuple[int, str]]] = {}
    rows: list[dict[str, Any]] = CURATED_RESOURCES_SEED

    if conn is not None:
        try:
            ensure_v2_seeds(conn)
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT section_kind, name, field_tags
                    FROM pb_curated_resources
                    WHERE is_active = true
                    ORDER BY section_kind, name
                    """
                )
                db_rows = cur.fetchall()
                if db_rows:
                    rows = db_rows
        except Exception as exc:
            logger.warning("Using in-memory curated resources seed: %s", exc)

    for r in rows:
        kind = str(r.get("section_kind") or "")
        name = str(r.get("name") or "").strip()
        if not kind or not name:
            continue
        tags = {str(t).strip().lower() for t in (r.get("field_tags") or [])}
        score = 0 if ("all" in tags or tags.intersection(fields_low)) else 1
        grouped.setdefault(kind, []).append((score, name))

    out: dict[str, list[str]] = {}
    for kind, pairs in grouped.items():
        pairs.sort(key=lambda p: (p[0], p[1]))
        out[kind] = [p[1] for p in pairs]
    return out


def _internship_additional_notes(
    internships: list[dict[str, Any]],
    settings: Settings,
    llm_fn: Any = None,
) -> list[dict[str, str]]:
    """Generate one concise personalized note per verified internship from verified facts only."""
    if not internships:
        return []
    caller = llm_fn or call_gemini_json
    try:
        raw = caller(
            system_prompt=(
                "Write one concise 'Additional Note' (1-2 sentences, second person 'you') per verified internship. "
                "Use ONLY facts already present in the input items. Never invent deadlines, fees, or URLs. "
                'Return JSON: {"notes": [{"name": "...", "note": "...", "source_url": "..."}]}'
            ),
            user_payload={
                "internships": [
                    {
                        "name": it.get("name"),
                        "summary": it.get("summary"),
                        "deadline": it.get("deadline"),
                        "eligibility": it.get("eligibility"),
                        "source_url": it.get("source_url"),
                    }
                    for it in internships
                ]
            },
            settings=settings,
        )
        notes = raw.get("notes") if isinstance(raw, dict) else None
        if isinstance(notes, list):
            return [
                {
                    "name": str(n.get("name") or ""),
                    "note": str(n.get("note") or ""),
                    "source_url": str(n.get("source_url") or ""),
                }
                for n in notes
                if isinstance(n, dict) and n.get("note")
            ]
    except Exception:
        pass
    return [
        {
            "name": str(it.get("name") or ""),
            "note": str(it.get("relevance_reason") or it.get("summary") or ""),
            "source_url": str(it.get("source_url") or ""),
        }
        for it in internships
    ]


def build_report_v2(
    *,
    conn: psycopg.Connection[Any] | None,
    sanitized_profile: dict[str, Any],
    profiler_output: ProfilerOutput,
    field_overview: dict[str, Any],
    profile_analysis: dict[str, Any],
    verified_by_cat: dict[str, list[dict[str, Any]]],
    colleges: list[dict[str, Any]],
    roadmap: list[dict[str, Any]],
    settings: Settings,
    student_first_name: str = "Student",
    ngo_certificate_enabled: bool = True,
    counsellor_contact: dict[str, str] | None = None,
    today: date | None = None,
    on_step: Callable[[str], None] | None = None,
    llm_fn: Any = None,
) -> ReportV2:
    """Assemble the full 26-section ReportV2 payload in manual PDF order."""
    ref_today = today or date.today()
    blocks = load_content_blocks(conn)

    if on_step:
        on_step("Generating personalized strategy & ideation sections")

    p_sections = generate_all_p_sections(
        sanitized_profile=sanitized_profile,
        profiler_output=profiler_output,
        settings=settings,
        student_name=student_first_name,
        llm_fn=llm_fn,
    )

    if on_step:
        on_step("Running quality critic & cross-section coherence check")

    quality_scores = score_p_sections(
        p_sections=p_sections,
        profiler_output=profiler_output,
        sanitized_profile=sanitized_profile,
        settings=settings,
        llm_fn=llm_fn,
    )
    failing = [k for k, sc in quality_scores.items() if not sc.get("passed", True)]
    if failing:
        regen = generate_all_p_sections(
            sanitized_profile={
                **sanitized_profile,
                "_critic_feedback": {k: quality_scores[k].get("feedback", "") for k in failing},
            },
            profiler_output=profiler_output,
            settings=settings,
            student_name=student_first_name,
            llm_fn=llm_fn,
            only_keys=failing,
        )
        for k in failing:
            if k in regen:
                p_sections[k] = regen[k]
        quality_scores = score_p_sections(
            p_sections=p_sections,
            profiler_output=profiler_output,
            sanitized_profile=sanitized_profile,
            settings=settings,
            llm_fn=llm_fn,
        )

    run_coherence_pass(
        p_sections=p_sections,
        profiler_output=profiler_output,
        settings=settings,
        llm_fn=llm_fn,
    )

    if on_step:
        on_step("Building grade-aware timeline")

    all_verified_flat: list[dict[str, Any]] = []
    for lst in verified_by_cat.values():
        all_verified_flat.extend(lst)

    timeline_payload = build_timeline_section(
        profiler_output=profiler_output,
        sanitized_profile=sanitized_profile,
        verified_opportunities=all_verified_flat,
        settings=settings,
        today=ref_today,
        llm_fn=llm_fn,
    )
    timeline_payload["roadmap_steps"] = roadmap

    sp = profiler_output.structured_profile
    fit_kwargs = {
        "target_fields": sp.intended_majors or sp.target_fields,
        "countries": sp.target_countries or sanitized_profile.get("countries") or [],
        "budget_band": sp.budget_band or str(sanitized_profile.get("budget") or ""),
        "scholarship_need": sp.scholarship_need,
    }
    internships = enrich_and_sort_opportunities(
        verified_by_cat.get("internships") or [], today=ref_today, hide_closed=False, filter_unaffordable=True, **fit_kwargs
    )
    summer_programs = enrich_and_sort_opportunities(
        verified_by_cat.get("summer_programs") or [], today=ref_today, hide_closed=True, filter_unaffordable=True, **fit_kwargs
    )
    competitions = enrich_and_sort_opportunities(
        verified_by_cat.get("competitions") or [], today=ref_today, hide_closed=False, **fit_kwargs
    )
    projects_and_research = verified_by_cat.get("projects_and_research") or []
    journals_and_platforms = verified_by_cat.get("journals_and_platforms") or []
    online_courses = verified_by_cat.get("online_courses") or []
    portfolio_resources = verified_by_cat.get("portfolio_resources") or []
    recommended_online = verified_by_cat.get("recommended_online_programs") or []

    internship_notes = _internship_additional_notes(internships, settings, llm_fn=llm_fn)

    sp = profiler_output.structured_profile
    grade_str = sp.grade or str(sanitized_profile.get("class") or "High School")
    fields_str = ", ".join(sp.intended_majors or sp.target_fields or ["Interdisciplinary"])
    is_senior = any(g in grade_str for g in ("11", "12", "XI", "XII"))

    grade_12_block = blocks.get("grade_12_process", {})
    grade_12_payload = {
        "title": grade_12_block.get("title", "Grade 12: Complete Application Process"),
        "body": grade_12_block.get("body", ""),
        "mode": "full" if is_senior else "preview",
        "preview_heading": (
            ""
            if is_senior
            else (grade_12_block.get("metadata") or {}).get(
                "early_grade_note", "What Is Coming in Grade 12"
            )
        ),
    }

    ec_payload = dict(p_sections.get("extracurriculars_leadership") or {})
    if ngo_certificate_enabled:
        ec_payload["ngo_certificate_note"] = blocks.get("ngo_certificate_note", {}).get("body", "")

    section_payloads: dict[str, dict[str, Any]] = {
        "cover": {
            "title": blocks["cover"]["title"],
            "subtitle": blocks["cover"]["body"],
            "student_first_name": student_first_name or "Student",
            "grade": grade_str,
            "intended_field": fields_str,
            "date": ref_today.isoformat(),
            "footer": (blocks["cover"].get("metadata") or {}).get("footer", "EduQuest: Reimagining Education"),
        },
        "eduquest_intro": {
            "title": blocks["eduquest_intro"]["title"],
            "body": blocks["eduquest_intro"]["body"],
            "triangle": (blocks["eduquest_intro"].get("metadata") or {}).get("triangle", {}),
        },
        "field_overview_and_analysis": {
            "field_overview": field_overview,
            "profile_analysis": profile_analysis,
        },
        "focus_a": {
            "headings": blocks["focus_a_headings"].get("metadata") or {},
            **(p_sections.get("focus_a") or {}),
        },
        "focus_b": {
            "headings": blocks["focus_b_headings"].get("metadata") or {},
            "board": sp.board or str(sanitized_profile.get("board") or ""),
            **(p_sections.get("focus_b") or {}),
        },
        "focus_c": {
            "headings": blocks["focus_c_headings"].get("metadata") or {},
            **(p_sections.get("focus_c") or {}),
        },
        "grade_12_process": grade_12_payload,
        "academic_roadmap_timeline": timeline_payload,
        "academic_strengths_narrative": p_sections.get("academic_strengths_narrative") or {},
        "extracurriculars_leadership": ec_payload,
        "internships_explainer": {
            "title": blocks["internships_explainer"]["title"],
            "body": blocks["internships_explainer"]["body"],
        },
        "internships_table": {
            "items": internships,
            "additional_notes": internship_notes,
            "empty_reason": "" if internships else "No verified internships returned for this query. Try regenerating or ask your counsellor.",
        },
        "community_self_driven": {
            "title": blocks["community_self_driven"]["title"],
            "body": blocks["community_self_driven"]["body"],
            "formats": (blocks["community_self_driven"].get("metadata") or {}).get("formats", []),
        },
        "project_ideas": p_sections.get("project_ideas") or {"rows": []},
        "publicize_tips": {
            "title": blocks["publicize_tips"]["title"],
            "body": blocks["publicize_tips"]["body"],
            "verified_journals": journals_and_platforms or projects_and_research,
        },
        "research_topics": {
            "intro": blocks["research_articles_intro"]["body"],
            "rows": (p_sections.get("research_topics") or {}).get("rows", []),
            "platforms": journals_and_platforms or projects_and_research,
        },
        "article_ideas": {
            "where_to_publish": journals_and_platforms or projects_and_research,
            "rows": (p_sections.get("article_ideas") or {}).get("rows", []),
        },
        "how_to_research": {
            "title": blocks["how_to_research"]["title"],
            "body": blocks["how_to_research"]["body"],
            "journals": journals_and_platforms or projects_and_research,
            "suggested_strategy": (p_sections.get("how_to_research_strategy") or {}).get("bullets", []),
        },
        "portfolio_links": {
            "items": portfolio_resources,
            "empty_reason": "" if portfolio_resources else "No verified portfolio resources returned yet. Try again or ask your counsellor.",
        },
        "beginner_courses": {
            "items": online_courses,
            "empty_reason": "" if online_courses else "No verified beginner online courses returned yet. Try again or ask your counsellor.",
        },
        "summer_programs": {
            "items": summer_programs,
            "empty_reason": "" if summer_programs else "No open or expected summer programs verified yet. Try again or ask your counsellor.",
        },
        "passion_projects": p_sections.get("passion_projects") or {"rows": []},
        "competitions": {
            "items": competitions,
            "empty_reason": "" if competitions else "No verified competitions returned yet. Try again or ask your counsellor.",
        },
        "recommended_online_programs": {
            "items": recommended_online,
            "empty_reason": "" if recommended_online else "No verified online programs returned yet. Try again or ask your counsellor.",
        },
        "colleges_and_scholarships": {
            "items": colleges,
            "tiers": {
                "dream": [c for c in colleges if c.get("tier") == "dream"],
                "target": [c for c in colleges if c.get("tier") == "target"],
                "safe": [c for c in colleges if c.get("tier") == "safe"],
            },
            "empty_reason": "" if colleges else "No verified college recommendations returned yet. Try again or ask your counsellor.",
        },
        "closing": {
            "title": blocks["closing"]["title"],
            "body": blocks["closing"]["body"],
            "counsellor_contact": counsellor_contact,
            "footer": (blocks["closing"].get("metadata") or {}).get("footer", "EduQuest: Reimagining Education"),
        },
    }

    sections_map: dict[str, ReportV2Section] = {}
    for idx, (sec_id, sec_title, sec_class) in enumerate(SECTION_ORDER):
        payload = section_payloads.get(sec_id, {})
        q_score = quality_scores.get(sec_id, {})
        is_failed = isinstance(payload, dict) and bool(payload.get("_failed"))
        sec_status = "failed" if is_failed else "completed"
        err_reason = (
            str(payload.get("_error") or "Section generation failed")
            if is_failed
            else (payload.get("empty_reason") or None)
        )
        sections_map[sec_id] = ReportV2Section(
            section_id=sec_id,
            title=sec_title,
            section_class=sec_class,
            status=sec_status,
            payload={} if is_failed else payload,
            quality_score=q_score,
            sort_order=idx,
            error_reason=err_reason,
        )

    return ReportV2(
        schema_version=2,
        generated_on=ref_today.isoformat(),
        sections=sections_map,
        field_overview=field_overview,
        profile_analysis=profile_analysis,
        competitions=competitions,
        internships=internships,
        summer_programs=summer_programs,
        projects_and_research=projects_and_research or journals_and_platforms,
        colleges=colleges,
        roadmap=roadmap,
    )


def persist_report_v2_sections(
    conn: psycopg.Connection[Any],
    *,
    report_id: str,
    report_v2: ReportV2,
) -> None:
    """Persist each section into pb_report_sections, preserving counsellor-edited sections."""
    with conn.cursor() as cur:
        for sec_id, sec in report_v2.sections.items():
            cur.execute(
                """
                INSERT INTO pb_report_sections (
                    report_id, section_id, section_class, status, payload, quality_score, sort_order
                )
                VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (report_id, section_id) DO UPDATE SET
                    status = CASE WHEN pb_report_sections.edited_by_counsellor THEN pb_report_sections.status ELSE EXCLUDED.status END,
                    payload = CASE WHEN pb_report_sections.edited_by_counsellor THEN pb_report_sections.payload ELSE EXCLUDED.payload END,
                    quality_score = EXCLUDED.quality_score,
                    sort_order = EXCLUDED.sort_order,
                    updated_at = now()
                """,
                (
                    report_id,
                    sec_id,
                    sec.section_class,
                    sec.status,
                    psycopg.types.json.Jsonb(sec.payload),
                    psycopg.types.json.Jsonb(sec.quality_score),
                    sec.sort_order,
                ),
            )
