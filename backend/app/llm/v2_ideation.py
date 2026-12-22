from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from app.config import Settings
from app.llm.gemini_client import LLMError, call_gemini_json
from app.llm.profiler import ProfilerOutput
from app.report_v2_schema import validate_p_class_grounding, validate_p_class_payload

logger = logging.getLogger("pb.v2_ideation")

_P_RULES = """STRICT RULES:
- Address the student directly as "you" (second person), NEVER "the student".
- Reuse the student's `signature_themes` so every idea reinforces a cohesive personal narrative.
- Tailor EVERYTHING specifically to the student's actual intended_majors, target_fields, board, grade, hobbies, sports, weak_subjects, and hours_per_week_available. Never mention unrelated fields.
- Every generated item/row MUST include:
  * `profile_link`: cite the specific profile facts it builds on (e.g. "interest: stock markets; activity: MUN; strength: maths") combining at least 2 profile threads where possible. Never use generic phrases.
  * `why_you`: one clear sentence explaining why this fits you ("Why this fits you").
- Do NOT produce generic internet-top-10 suggestions.
- This is an IDEATION section: DO NOT include any URLs/links, DO NOT state any calendar dates or deadlines, and DO NOT state any monetary fees or prices.
- Never include any personal name, email, school name, or guardian details.
- Output valid JSON only."""


_FOCUS_A_PROMPT = f"""You are writing Focus A: Honing Your Profile.
Return JSON with exact keys:
- a1_early_preview: {{"summary": "...", "two_year_pillars": ["..."], "major_options_abroad_and_india": ["..."]}}
- a2_solidify_extracurricular: {{"strongest_activity": "...", "how_to_boost": ["..."], "competition_directions": ["..."]}}
- a3_new_verticals: {{"promising_verticals": ["..."], "community_service_ideas": ["..."]}}
{_P_RULES}"""

_FOCUS_B_PROMPT = f"""You are writing Focus B: Academic Roadmap for College Applications.
Be board-aware: if the student is CBSE, ICSE, IB, IGCSE, or A-Level, suggest APs or board-equivalent rigor accordingly.
Return JSON with exact keys:
- b1_sat_act_primer: {{"action_plan": ["..."], "focus_areas_before_starting": ["..."]}}
- b2_ap_or_equivalent: {{"recommended_subjects": ["..."], "workload_balance": "...", "benefits": "..."}}
- b3_extracurricular_binder: {{"sections_to_include": ["..."], "documentation_tips": ["..."]}}
{_P_RULES}"""

_FOCUS_C_PROMPT = f"""You are writing Focus C: Academic Build-up.
Make c3_high_school_transition specific to the student's actual grade transition (e.g. Grade 10 to 11, or Grade 11 to 12).
Return JSON with exact keys:
- c1_focusing_grades: {{"priority_subjects": ["..."], "action_steps": ["..."]}}
- c2_external_academic_growth: {{"online_learning_directions": ["..."], "summer_and_research_directions": ["..."], "external_testing": ["..."]}}
- c3_high_school_transition: {{"transition_label": "...", "challenges_and_solutions": ["..."]}}
{_P_RULES}"""

_NARRATIVES_PROMPT = f"""You are writing two personalized narrative sections: Academic Strengths Narrative and Extracurriculars: Leadership & Service.
Tailor both to the student's intended major and admission expectations.
Return JSON with exact keys:
- academic_strengths_narrative: {{"rigor_expectation": "...", "olympiads_guidance": "...", "testing_guidance": "..."}}
- extracurriculars_leadership: {{"summary": "...", "school_initiatives": ["..."], "club_and_simulation_ideas": ["..."], "tutoring_and_service_ideas": ["..."]}}
{_P_RULES}"""

_PROJECT_IDEAS_PROMPT = f"""You are generating High-Impact Project Ideas (5 to 7 rows) derived from the student's interests, hobbies, sports, signature_themes, and intended major.
Each row must include concise, concrete `first_steps`, `expected_output`, `time_estimate` fitting `hours_per_week_available`, `difficulty` suited to grade, `profile_link`, and `why_you`.
Return JSON with exact key:
- rows: [
    {{"project_title": "...", "description": "...", "first_steps": "...", "expected_output": "...", "time_estimate": "...", "difficulty": "...", "impact_outcome": "...", "how_to_publicize": "...", "profile_link": "...", "why_you": "..."}}
  ] (5 to 7 items)
{_P_RULES}"""

_RESEARCH_TOPICS_PROMPT = f"""You are generating Research Topics tailored to the student's intended major, signature_themes, and interests (6 to 8 rows).
Each row must include `first_steps`, `expected_output`, `time_estimate`, `difficulty`, `profile_link`, and `why_you`.
Return JSON with exact key:
- rows: [
    {{"research_area": "...", "suggested_topics": ["...", "..."], "first_steps": "...", "expected_output": "...", "time_estimate": "...", "difficulty": "...", "why_it_stands_out": "...", "profile_link": "...", "why_you": "..."}}
  ] (6 to 8 items)
{_P_RULES}"""

_ARTICLE_IDEAS_PROMPT = f"""You are generating High-Impact Article Ideas tailored to the student's profile and signature_themes (8 to 10 rows).
Each `working_title` must be in first person, with a clear `angle`, a `target_venue` chosen from verified student journals/platforms when provided, `profile_link`, and `why_you`.
Return JSON with exact key:
- rows: [
    {{"theme": "...", "working_title": "...", "article_title": "...", "angle": "...", "target_venue": "...", "what_it_showcases": "...", "profile_link": "...", "why_you": "..."}}
  ] (8 to 10 items)
{_P_RULES}"""

_PASSION_AND_STRATEGY_PROMPT = f"""You are generating Passion Project Ideas (8 to 10 rows) and Suggested Research Strategy (3 to 5 items).
Return JSON with exact keys:
- passion_projects: [
    {{"theme": "...", "project_title": "...", "description": "...", "first_steps": "...", "time_estimate": "...", "public_impact": "...", "profile_link": "...", "why_you": "..."}}
  ] (8 to 10 items)
- suggested_strategy: [
    {{"strategy": "...", "profile_link": "...", "why_you": "..."}}
  ] (3 to 5 items)
{_P_RULES}"""


def _run_validated_p_call(
    *,
    key: str,
    prompt: str,
    user_payload: dict[str, Any],
    settings: Settings,
    student_name: str = "",
    llm_fn: Any = None,
) -> dict[str, Any]:
    caller = llm_fn or call_gemini_json
    t_override = 120.0 if (llm_fn is None or llm_fn is call_gemini_json) else None
    kw = {"timeout_override": t_override} if t_override is not None else {}
    raw = caller(system_prompt=prompt, user_payload=user_payload, settings=settings, **kw)
    errors = validate_p_class_payload(raw, student_name=student_name)
    rows = raw.get("rows") if isinstance(raw, dict) else None
    if isinstance(rows, list) and rows:
        errors.extend(validate_p_class_grounding(rows))
    pp = raw.get("passion_projects") if isinstance(raw, dict) else None
    if isinstance(pp, list) and pp:
        errors.extend(validate_p_class_grounding(pp))
    if errors:
        logger.warning("P-class validation issues for %s (%s); retrying once", key, errors[:3])
        retry_payload = {
            **user_payload,
            "_validation_feedback": (
                "Fix these issues: remove all URLs, calendar dates, fees, and personal names; "
                "ensure every item has a multi-thread profile_link and specific why_you."
            ),
        }
        raw = caller(system_prompt=prompt, user_payload=retry_payload, settings=settings, **kw)
    return raw


_GROUP_FOCUS_AND_NARRATIVES_PROMPT = f"""You are writing Focus A (Honing Your Profile), Focus B (Academic Roadmap — board-aware for CBSE/ICSE/IB/IGCSE/A-Level/AP), Focus C (Academic Build-up, matching actual grade transition), Academic Strengths Narrative, and Extracurriculars: Leadership & Service.
Return JSON with exact top-level keys:
- focus_a: {{"a1_early_preview": {{"summary": "...", "two_year_pillars": ["..."], "major_options_abroad_and_india": ["..."]}}, "a2_solidify_extracurricular": {{"strongest_activity": "...", "how_to_boost": ["..."], "competition_directions": ["..."]}}, "a3_new_verticals": {{"promising_verticals": ["..."], "community_service_ideas": ["..."]}}}}
- focus_b: {{"b1_sat_act_primer": {{"action_plan": ["..."], "focus_areas_before_starting": ["..."]}}, "b2_ap_or_equivalent": {{"recommended_subjects": ["..."], "workload_balance": "...", "benefits": "..."}}, "b3_extracurricular_binder": {{"sections_to_include": ["..."], "documentation_tips": ["..."]}}}}
- focus_c: {{"c1_focusing_grades": {{"priority_subjects": ["..."], "action_steps": ["..."]}}, "c2_external_academic_growth": {{"online_learning_directions": ["..."], "summer_and_research_directions": ["..."], "external_testing": ["..."]}}, "c3_high_school_transition": {{"transition_label": "...", "challenges_and_solutions": ["..."]}}}}
- academic_strengths_narrative: {{"rigor_expectation": "...", "olympiads_guidance": "...", "testing_guidance": "..."}}
- extracurriculars_leadership: {{"summary": "...", "school_initiatives": ["..."], "club_and_simulation_ideas": ["..."], "tutoring_and_service_ideas": ["..."]}}
{_P_RULES}"""

_GROUP_PROJECTS_AND_PASSION_PROMPT = f"""You are generating High-Impact Project Ideas (5 to 7 rows), Passion Project Ideas (5 to 7 rows, distinct from Project Ideas), and Suggested Research Strategy (3 to 5 items).
Every project row must include `first_steps`, `expected_output`, `time_estimate` fitting `hours_per_week_available`, `difficulty` suited to grade, `profile_link` (citing 2+ profile threads), and `why_you`.
Return JSON with exact top-level keys:
- project_ideas: {{"rows": [{{"project_title": "...", "description": "...", "first_steps": "...", "expected_output": "...", "time_estimate": "...", "difficulty": "...", "impact_outcome": "...", "how_to_publicize": "...", "profile_link": "...", "why_you": "..."}}]}}
- passion_projects: {{"rows": [{{"theme": "...", "project_title": "...", "description": "...", "first_steps": "...", "time_estimate": "...", "public_impact": "...", "profile_link": "...", "why_you": "..."}}]}}
- suggested_strategy: [{{"strategy": "...", "profile_link": "...", "why_you": "..."}}]
{_P_RULES}"""

_GROUP_RESEARCH_AND_ARTICLES_PROMPT = f"""You are generating Research Topics (5 to 7 rows) and High-Impact Article Ideas (5 to 7 rows, first-person `working_title`, `angle`, `target_venue`).
Every row must include `profile_link` (citing 2+ profile threads) and `why_you`.
Return JSON with exact top-level keys:
- research_topics: {{"rows": [{{"research_area": "...", "suggested_topics": ["...", "..."], "first_steps": "...", "expected_output": "...", "time_estimate": "...", "difficulty": "...", "why_it_stands_out": "...", "profile_link": "...", "why_you": "..."}}]}}
- article_ideas: {{"rows": [{{"theme": "...", "working_title": "...", "article_title": "...", "angle": "...", "target_venue": "...", "what_it_showcases": "...", "profile_link": "...", "why_you": "..."}}]}}
{_P_RULES}"""


def generate_all_p_sections(
    *,
    sanitized_profile: dict[str, Any],
    profiler_output: ProfilerOutput,
    settings: Settings,
    student_name: str = "",
    llm_fn: Any = None,
    only_keys: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Run P-class ideation in 3 grouped parallel calls (or targeted calls on regeneration)."""
    user_payload = {
        "profile": sanitized_profile,
        "structured_profile": profiler_output.structured_profile.model_dump(),
    }

    if only_keys is None:
        grouped_tasks = [
            ("group_focus", _GROUP_FOCUS_AND_NARRATIVES_PROMPT),
            ("group_projects", _GROUP_PROJECTS_AND_PASSION_PROMPT),
            ("group_research", _GROUP_RESEARCH_AND_ARTICLES_PROMPT),
        ]
        grouped_res: dict[str, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = {
                pool.submit(
                    _run_validated_p_call,
                    key=k,
                    prompt=p,
                    user_payload=user_payload,
                    settings=settings,
                    student_name=student_name,
                    llm_fn=llm_fn,
                ): k
                for k, p in grouped_tasks
            }
            for fut in as_completed(futs):
                k = futs[fut]
                try:
                    grouped_res[k] = fut.result()
                except Exception as exc:
                    logger.warning("P-class group %s failed (isolated): %s", k, exc)
                    grouped_res[k] = {"_failed": True, "_error": "Section generation failed. Please retry."}

        if all(isinstance(v, dict) and v.get("_failed") for v in grouped_res.values()):
            raise LLMError("All ideation generators failed")

        gf = grouped_res.get("group_focus") or {}
        gp = grouped_res.get("group_projects") or {}
        gr = grouped_res.get("group_research") or {}

        def _g(src: dict[str, Any], key: str, default: dict[str, Any]) -> dict[str, Any]:
            if src.get("_failed"):
                return {"_failed": True, "_error": src.get("_error", "Section generation failed")}
            val = src.get(key)
            return val if isinstance(val, dict) else default

        # Support both grouped response and single-prompt mock fallback in tests
        proj_rows = (gp.get("project_ideas") or {}).get("rows") if isinstance(gp.get("project_ideas"), dict) else gp.get("rows")
        pass_rows = (gp.get("passion_projects") or {}).get("rows") if isinstance(gp.get("passion_projects"), dict) else gp.get("passion_projects")
        res_rows = (gr.get("research_topics") or {}).get("rows") if isinstance(gr.get("research_topics"), dict) else gr.get("rows")
        art_rows = (gr.get("article_ideas") or {}).get("rows") if isinstance(gr.get("article_ideas"), dict) else gr.get("rows")

        return {
            "focus_a": _g(gf, "focus_a", gf),
            "focus_b": _g(gf, "focus_b", gf),
            "focus_c": _g(gf, "focus_c", gf),
            "academic_strengths_narrative": _g(gf, "academic_strengths_narrative", gf),
            "extracurriculars_leadership": _g(gf, "extracurriculars_leadership", gf),
            "project_ideas": {"_failed": True, "_error": gp.get("_error", "Failed")} if gp.get("_failed") else {"rows": proj_rows or []},
            "passion_projects": {"_failed": True, "_error": gp.get("_error", "Failed")} if gp.get("_failed") else {"rows": pass_rows or []},
            "how_to_research_strategy": {"_failed": True, "_error": gp.get("_error", "Failed")} if gp.get("_failed") else {"bullets": gp.get("suggested_strategy") or []},
            "research_topics": {"_failed": True, "_error": gr.get("_error", "Failed")} if gr.get("_failed") else {"rows": res_rows or []},
            "article_ideas": {"_failed": True, "_error": gr.get("_error", "Failed")} if gr.get("_failed") else {"rows": art_rows or []},
        }

    all_tasks = [
        ("focus_a", _FOCUS_A_PROMPT),
        ("focus_b", _FOCUS_B_PROMPT),
        ("focus_c", _FOCUS_C_PROMPT),
        ("narratives", _NARRATIVES_PROMPT),
        ("project_ideas", _PROJECT_IDEAS_PROMPT),
        ("research_topics", _RESEARCH_TOPICS_PROMPT),
        ("article_ideas", _ARTICLE_IDEAS_PROMPT),
        ("passion_and_strategy", _PASSION_AND_STRATEGY_PROMPT),
    ]
    key_map = {
        "academic_strengths_narrative": "narratives",
        "extracurriculars_leadership": "narratives",
        "how_to_research_strategy": "passion_and_strategy",
        "passion_projects": "passion_and_strategy",
    }
    wanted = {key_map.get(k, k) for k in only_keys}
    tasks = [(k, p) for k, p in all_tasks if k in wanted]

    results: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max(1, min(len(tasks), 8))) as pool:
        futs = {
            pool.submit(
                _run_validated_p_call,
                key=k,
                prompt=p,
                user_payload=user_payload,
                settings=settings,
                student_name=student_name,
                llm_fn=llm_fn,
            ): k
            for k, p in tasks
        }
        for fut in as_completed(futs):
            k = futs[fut]
            try:
                results[k] = fut.result()
            except Exception as exc:
                logger.warning("P-class generator %s failed (isolated): %s", k, exc)
                results[k] = {"_failed": True, "_error": "Section generation failed. Please retry."}

    if all(isinstance(v, dict) and v.get("_failed") for v in results.values()):
        raise LLMError("All ideation generators failed")

    narratives = results.get("narratives") or {}
    passion_strat = results.get("passion_and_strategy") or {}

    def _or_failed(key: str, data: dict[str, Any]) -> dict[str, Any]:
        src = results.get(key) or {}
        if src.get("_failed"):
            return {"_failed": True, "_error": src.get("_error", "Section generation failed")}
        return data

    return {
        "focus_a": _or_failed("focus_a", results.get("focus_a") or {}),
        "focus_b": _or_failed("focus_b", results.get("focus_b") or {}),
        "focus_c": _or_failed("focus_c", results.get("focus_c") or {}),
        "academic_strengths_narrative": _or_failed(
            "narratives", narratives.get("academic_strengths_narrative") or {}
        ),
        "extracurriculars_leadership": _or_failed(
            "narratives", narratives.get("extracurriculars_leadership") or {}
        ),
        "project_ideas": _or_failed(
            "project_ideas", {"rows": (results.get("project_ideas") or {}).get("rows") or []}
        ),
        "research_topics": _or_failed(
            "research_topics", {"rows": (results.get("research_topics") or {}).get("rows") or []}
        ),
        "article_ideas": _or_failed(
            "article_ideas", {"rows": (results.get("article_ideas") or {}).get("rows") or []}
        ),
        "how_to_research_strategy": _or_failed(
            "passion_and_strategy", {"bullets": passion_strat.get("suggested_strategy") or []}
        ),
        "passion_projects": _or_failed(
            "passion_and_strategy", {"rows": passion_strat.get("passion_projects") or []}
        ),
    }
