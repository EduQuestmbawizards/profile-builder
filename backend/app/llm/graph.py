import logging
import time
from datetime import date
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

logger = logging.getLogger("pb.graph")

from app.config import Settings
from app.db import get_pool
from app.llm.gemini_client import LLMError, call_gemini_json
from app.llm.dossier_researcher import VerifiedDossier, research_dossiers
from app.llm.planner import ResearchCategory
from app.llm.profiler import ProfilerOutput
from app.llm.report_writer import (
    FieldOverviewSection,
    ProfileAnalysisSection,
    run_basic_report_writer,
)
from app.llm.report_v2_builder import build_report_v2, load_curated_candidates
from app.llm.verifier import VerifiedOpportunity


class CollegeRecommendation(BaseModel):
    tier: str  # dream | target | safe
    name: str
    scholarships: list[str] = Field(default_factory=list)
    source_url: str
    verified_on: str
    notes: str = ""


class RoadmapStep(BaseModel):
    month: str
    step: str
    how_to_achieve: str
    source_url: str | None = None
    verified_on: str | None = None
    deadline: str | None = None
    fee: str | None = None


class FullReportSections(BaseModel):
    schema_version: int = 2
    sections_order: list[str] = Field(default_factory=list)
    sections_v2: dict[str, Any] = Field(default_factory=dict)
    field_overview: FieldOverviewSection
    profile_analysis: ProfileAnalysisSection
    competitions: list[VerifiedOpportunity] = Field(default_factory=list)
    internships: list[VerifiedOpportunity] = Field(default_factory=list)
    summer_programs: list[VerifiedOpportunity] = Field(default_factory=list)
    projects_and_research: list[VerifiedOpportunity] = Field(default_factory=list)
    colleges: list[CollegeRecommendation] = Field(default_factory=list)
    roadmap: list[RoadmapStep] = Field(default_factory=list)


class _PipelineState(TypedDict, total=False):
    sanitized_profile: dict[str, Any]
    profiler_output: ProfilerOutput
    pii_names: list[str]
    pii_emails: list[str]
    verified_opportunities: list[VerifiedOpportunity]
    report_sections: FullReportSections


_WRITER_SYNTHESIS_PROMPT = """You are the Writer agent composing the Colleges and Roadmap sections from VERIFIED opportunities ONLY.

STRICT SECTION 8 RULES:
- Address the student directly as "you" (second person), NEVER in the third person as "the student".
- Use ONLY the verified items provided in `verified_opportunities` for any URLs, dates, fees, or opportunity names.
- NEVER invent a deadline, fee, link, statistic, or eligibility rule.
- NEVER state admission guarantees or match percentages/chances.
- NEVER suggest fake certificates, unearned volunteer hours, or ghostwritten research.
- Every college item must carry its exact `source_url` and `verified_on` from `verified_opportunities` (tier: "dream", "target", or "safe"). If no verified college items exist, return an empty list [].
- Build a practical month-wise `roadmap` (each item has `month`, `step`, `how_to_achieve`, and optional `source_url`/`verified_on` if referencing a verified opportunity).

Return JSON:
{
  "colleges": [
    {"tier": "target", "name": "...", "scholarships": ["..."], "source_url": "https://...", "verified_on": "YYYY-MM-DD", "notes": "..."}
  ],
  "roadmap": [
    {"month": "Month 1", "step": "...", "how_to_achieve": "...", "source_url": null, "verified_on": null}
  ]
}"""


def dossier_to_verified_opportunity(d: VerifiedDossier) -> VerifiedOpportunity:
    """Convert a VerifiedDossier into a VerifiedOpportunity carrying full dossier metadata."""
    return VerifiedOpportunity(
        category=d.category,
        name=d.name,
        source_url=d.official_url,
        verified_on=d.verified_on,
        deadline=d.deadline.value,
        fee=d.fee.value,
        eligibility=d.eligibility.summary,
        summary=d.what_it_is.value if d.what_it_is.value != "Not found, check official page" else d.profile_building_value,
        relevance_reason=d.relevance_reason,
        dossier=d.model_dump(),
    )


def _safe_roadmap_deadline(val: str | None) -> str | None:
    if not val:
        return None
    low = val.strip().lower()
    if low in ("not announced / not found", "not found, check official page", "not announced"):
        return None
    if low.startswith("expected"):
        return None
    return val


def _safe_roadmap_fee(val: str | None) -> str | None:
    if not val:
        return None
    low = val.strip().lower()
    if low in ("not announced / not found", "not found, check official page", "not announced"):
        return None
    return val


def run_phase3_langgraph(
    *,
    sanitized_profile: dict[str, Any],
    profiler_output: ProfilerOutput,
    settings: Settings,
    pii_names: list[str] | None = None,
    pii_emails: list[str] | None = None,
    on_step: Callable[[str], None] | None = None,
    today: date | None = None,
    deadline_monotonic: float | None = None,
    section_only: str | None = None,
    resume_state: dict[str, Any] | None = None,
    on_checkpoint: Callable[[dict[str, Any]], None] | None = None,
) -> FullReportSections:
    """Run Planner -> Researcher -> Verifier -> Writer in LangGraph."""
    checkpoint_data: dict[str, Any] = dict(resume_state or {})

    def _check_deadline() -> None:
        if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
            raise TimeoutError("Full report pipeline exceeded timeout")

    def dossier_research_node(state: _PipelineState) -> dict[str, Any]:
        _check_deadline()
        if on_step:
            on_step("Researching verified dossiers")
        t0 = time.monotonic()
        prof = state.get("sanitized_profile") or {}
        profiler_out = state.get("profiler_output")
        target_fields = (
            profiler_out.structured_profile.target_fields
            if profiler_out is not None
            else []
        )
        student_context = {
            "class": prof.get("class") or prof.get("class_name") or "",
            "countries": prof.get("countries") or [],
            "interests": prof.get("interests") or [],
            "goals": prof.get("goals") or "",
            "target_fields": target_fields,
        }
        all_cats: list[ResearchCategory] = [
            "competitions",
            "internships",
            "summer_programs",
            "projects_and_research",
            "colleges",
            "online_courses",
            "journals_and_platforms",
            "portfolio_resources",
            "recommended_online_programs",
        ]
        v2_to_cat: dict[str, ResearchCategory] = {
            "internships_table": "internships",
            "beginner_courses": "online_courses",
            "portfolio_links": "portfolio_resources",
            "colleges_and_scholarships": "colleges",
            "publicize_tips": "journals_and_platforms",
            "research_topics": "projects_and_research",
            "article_ideas": "journals_and_platforms",
            "how_to_research": "journals_and_platforms",
            "summer_programs": "summer_programs",
            "competitions": "competitions",
            "recommended_online_programs": "recommended_online_programs",
        }
        p_only_sections = {
            "focus_a",
            "focus_b",
            "focus_c",
            "academic_strengths_narrative",
            "extracurriculars_leadership",
            "project_ideas",
            "passion_projects",
            "academic_roadmap_timeline",
        }
        if section_only in all_cats:
            cats = [section_only]  # type: ignore[list-item]
        elif section_only in v2_to_cat:
            cats = [v2_to_cat[section_only]]
        elif section_only in p_only_sections:
            cats = []
        else:
            cats = all_cats

        if not cats:
            return {"verified_opportunities": []}

        conn_factory = None
        curated_cands: dict[str, list[str]] | None = None
        try:
            pool = get_pool()
            conn_factory = pool.connection
            with pool.connection() as c:
                curated_cands = load_curated_candidates(c, target_fields=target_fields)
        except Exception:
            conn_factory = None
            curated_cands = load_curated_candidates(None, target_fields=target_fields)

        initial_dossiers: list[VerifiedDossier] = []
        for raw_d in checkpoint_data.get("verified_dossiers") or []:
            if isinstance(raw_d, dict):
                try:
                    initial_dossiers.append(VerifiedDossier.model_validate(raw_d))
                except Exception:
                    pass

        def _ckpt_dossiers(d_list: list[VerifiedDossier]) -> None:
            if on_checkpoint:
                checkpoint_data["verified_dossiers"] = [d.model_dump() for d in d_list]
                on_checkpoint(checkpoint_data)

        dossiers = research_dossiers(
            categories=cats,
            student_context=student_context,
            settings=settings,
            pii_names=state.get("pii_names"),
            pii_emails=state.get("pii_emails"),
            deadline_monotonic=deadline_monotonic,
            on_step=on_step,
            conn_factory=conn_factory,
            today=today,
            curated_candidates=curated_cands,
            initial_dossiers=initial_dossiers,
            on_checkpoint=_ckpt_dossiers if on_checkpoint else None,
        )
        verified = [dossier_to_verified_opportunity(d) for d in dossiers]
        logger.info("Dossier research: verified=%d elapsed_s=%.2f", len(verified), time.monotonic() - t0)
        return {"verified_opportunities": verified}

    def writer_node(state: _PipelineState) -> dict[str, Any]:
        _check_deadline()
        if on_step:
            on_step("Writing full report")
        t0 = time.monotonic()
        saved_basic = checkpoint_data.get("basic")
        if isinstance(saved_basic, dict) and saved_basic.get("field_overview") and saved_basic.get("profile_analysis"):
            basic = type(
                "Basic",
                (),
                {
                    "field_overview": FieldOverviewSection.model_validate(saved_basic["field_overview"]),
                    "profile_analysis": ProfileAnalysisSection.model_validate(saved_basic["profile_analysis"]),
                },
            )()
        else:
            basic = run_basic_report_writer(
                sanitized_payload=state["sanitized_profile"],
                profiler_output=state["profiler_output"],
                settings=settings,
            )
            if on_checkpoint:
                checkpoint_data["basic"] = {
                    "field_overview": basic.field_overview.model_dump(),
                    "profile_analysis": basic.profile_analysis.model_dump(),
                }
                on_checkpoint(checkpoint_data)
        verified = state.get("verified_opportunities", [])
        verified_by_url = {v.source_url: v for v in verified}

        by_cat: dict[str, list[VerifiedOpportunity]] = {
            "competitions": [],
            "internships": [],
            "summer_programs": [],
            "projects_and_research": [],
            "colleges": [],
            "online_courses": [],
            "journals_and_platforms": [],
            "portfolio_resources": [],
            "recommended_online_programs": [],
        }
        for v in verified:
            by_cat.setdefault(v.category, []).append(v)

        synth_raw = call_gemini_json(
            system_prompt=_WRITER_SYNTHESIS_PROMPT,
            user_payload={
                "profile": state["sanitized_profile"],
                "structured_profile": state["profiler_output"].structured_profile.model_dump(),
                "verified_opportunities": [v.model_dump() for v in verified],
            },
            settings=settings,
            prefer_strong=True,
        )

        # Enforce that every college & roadmap URL actually exists in verified_opportunities
        def _norm_url(u: str) -> str:
            return u.strip().rstrip("/").lower()

        verified_by_norm_url = {_norm_url(k): v for k, v in verified_by_url.items()}
        colleges: list[CollegeRecommendation] = []
        seen_college_urls: set[str] = set()
        for c in synth_raw.get("colleges", []):
            if not isinstance(c, dict):
                continue
            src = str(c.get("source_url") or "").strip()
            matched_v = verified_by_url.get(src) or verified_by_norm_url.get(_norm_url(src))
            if matched_v is None:
                continue
            norm_k = _norm_url(matched_v.source_url)
            if norm_k in seen_college_urls:
                continue
            seen_college_urls.add(norm_k)
            tier = str(c.get("tier") or "target").strip().lower()
            if tier not in ("dream", "target", "safe"):
                tier = "target"
            colleges.append(
                CollegeRecommendation(
                    tier=tier,
                    name=str(c.get("name") or matched_v.name).strip(),
                    scholarships=[str(s).strip() for s in (c.get("scholarships") or []) if str(s).strip()],
                    source_url=matched_v.source_url,
                    verified_on=matched_v.verified_on,
                    notes=str(c.get("notes") or "").strip(),
                )
            )
        # Never leave Section 25 empty when verified college dossiers exist
        for cv in by_cat.get("colleges", []):
            norm_k = _norm_url(cv.source_url)
            if norm_k in seen_college_urls:
                continue
            seen_college_urls.add(norm_k)
            colleges.append(
                CollegeRecommendation(
                    tier="target",
                    name=cv.name,
                    scholarships=[],
                    source_url=cv.source_url,
                    verified_on=cv.verified_on,
                    notes=cv.details or cv.relevance_reason or "",
                )
            )

        roadmap: list[RoadmapStep] = []
        for r in synth_raw.get("roadmap", []):
            if not isinstance(r, dict) or not r.get("step"):
                continue
            src = r.get("source_url")
            valid_src = src if isinstance(src, str) and src in verified_by_url else None
            linked = verified_by_url[valid_src] if valid_src else None
            roadmap.append(
                RoadmapStep(
                    month=str(r.get("month") or "Upcoming").strip(),
                    step=str(r.get("step")).strip(),
                    how_to_achieve=str(r.get("how_to_achieve") or "").strip(),
                    source_url=valid_src,
                    verified_on=linked.verified_on if linked else None,
                    deadline=_safe_roadmap_deadline(linked.deadline) if linked else None,
                    fee=_safe_roadmap_fee(linked.fee) if linked else None,
                )
            )

        v2_conn = None
        try:
            with get_pool().connection() as c:
                v2_report = build_report_v2(
                    conn=c,
                    sanitized_profile=state["sanitized_profile"],
                    profiler_output=state["profiler_output"],
                    field_overview=basic.field_overview.model_dump(),
                    profile_analysis=basic.profile_analysis.model_dump(),
                    verified_by_cat={
                        k: [item.model_dump() for item in lst]
                        for k, lst in by_cat.items()
                    },
                    colleges=[c_item.model_dump() for c_item in colleges],
                    roadmap=[r_item.model_dump() for r_item in roadmap],
                    settings=settings,
                    today=today,
                    on_step=on_step,
                    llm_fn=call_gemini_json,
                )
        except Exception:
            v2_report = build_report_v2(
                conn=None,
                sanitized_profile=state["sanitized_profile"],
                profiler_output=state["profiler_output"],
                field_overview=basic.field_overview.model_dump(),
                profile_analysis=basic.profile_analysis.model_dump(),
                verified_by_cat={
                    k: [item.model_dump() for item in lst]
                    for k, lst in by_cat.items()
                },
                colleges=[c_item.model_dump() for c_item in colleges],
                roadmap=[r_item.model_dump() for r_item in roadmap],
                settings=settings,
                today=today,
                on_step=on_step,
                llm_fn=call_gemini_json,
            )

        sections = FullReportSections(
            schema_version=2,
            sections_order=v2_report.sections_order,
            sections_v2={k: v.model_dump() for k, v in v2_report.sections.items()},
            field_overview=basic.field_overview,
            profile_analysis=basic.profile_analysis,
            competitions=by_cat["competitions"],
            internships=by_cat["internships"],
            summer_programs=by_cat["summer_programs"],
            projects_and_research=by_cat["projects_and_research"],
            colleges=colleges,
            roadmap=roadmap,
        )
        logger.info("Funnel writer: elapsed_s=%.2f", time.monotonic() - t0)
        return {"report_sections": sections}

    graph = StateGraph(_PipelineState)
    graph.add_node("dossier_research", dossier_research_node)
    graph.add_node("writer", writer_node)

    graph.add_edge(START, "dossier_research")
    graph.add_edge("dossier_research", "writer")
    graph.add_edge("writer", END)

    compiled = graph.compile()
    result = compiled.invoke(
        {
            "sanitized_profile": sanitized_profile,
            "profiler_output": profiler_output,
            "pii_names": pii_names or [],
            "pii_emails": pii_emails or [],
        }
    )
    sections = result.get("report_sections")
    if not sections:
        raise LLMError("LangGraph pipeline did not produce report sections")
    return sections
