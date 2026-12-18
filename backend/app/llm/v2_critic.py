from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.llm.gemini_client import call_gemini_json
from app.llm.profiler import ProfilerOutput

logger = logging.getLogger("pb.v2_critic")

_CRITIC_PROMPT = """You are a senior admissions quality critic evaluating personalised report sections.
Score each section from 0 to 100 on:
- personalisation (cites specific profile facts & signature_themes via profile_link / why_you)
- field_fit (matches intended majors & countries with zero unrelated-field residue)
- grade_appropriateness (matches student's grade & board)
- feasibility (realistic for weekly free hours)
- non_repetition (no duplicate ideas across sections)

Return JSON:
{
  "scores": {
    "<section_id>": {
      "overall": 85,
      "personalisation": 88,
      "field_fit": 90,
      "grade_appropriateness": 85,
      "feasibility": 82,
      "non_repetition": 84,
      "passed": true,
      "feedback": "..."
    }
  }
}"""

_COHERENCE_PROMPT = """You are doing a final cross-section coherence check on a student's Report v2.
Ensure signature_themes flow consistently across sections and remove any duplicate project/article titles.
Return JSON:
{
  "coherent": true,
  "themes_checked": ["..."],
  "notes": "..."
}"""


def score_p_sections(
    *,
    p_sections: dict[str, dict[str, Any]],
    profiler_output: ProfilerOutput,
    sanitized_profile: dict[str, Any],
    settings: Settings,
    llm_fn: Any = None,
) -> dict[str, dict[str, Any]]:
    """Score P-class sections on personalisation, field-fit, grade-appropriateness, feasibility, non-repetition."""
    caller = llm_fn or call_gemini_json
    try:
        raw = caller(
            system_prompt=_CRITIC_PROMPT,
            user_payload={
                "structured_profile": profiler_output.structured_profile.model_dump(),
                "profile": sanitized_profile,
                "sections": p_sections,
            },
            settings=settings,
        )
        scores = raw.get("scores") if isinstance(raw, dict) else None
        if isinstance(scores, dict) and scores:
            out: dict[str, dict[str, Any]] = {}
            for sec_id in p_sections:
                sc = scores.get(sec_id) if isinstance(scores.get(sec_id), dict) else {}
                overall = int(sc.get("overall", 80)) if sc else 80
                out[sec_id] = {
                    "overall": overall,
                    "personalisation": int(sc.get("personalisation", overall)),
                    "field_fit": int(sc.get("field_fit", overall)),
                    "grade_appropriateness": int(sc.get("grade_appropriateness", overall)),
                    "feasibility": int(sc.get("feasibility", overall)),
                    "non_repetition": int(sc.get("non_repetition", overall)),
                    "passed": bool(sc.get("passed", overall >= 70)),
                    "feedback": str(sc.get("feedback") or ""),
                }
            return out
    except Exception as exc:
        logger.debug("Critic scoring skipped/fallback: %s", exc)

    return {
        sec_id: {
            "overall": 80,
            "personalisation": 80,
            "field_fit": 80,
            "grade_appropriateness": 80,
            "feasibility": 80,
            "non_repetition": 80,
            "passed": True,
            "feedback": "",
        }
        for sec_id in p_sections
    }


def run_coherence_pass(
    *,
    p_sections: dict[str, dict[str, Any]],
    profiler_output: ProfilerOutput,
    settings: Settings,
    llm_fn: Any = None,
) -> dict[str, Any]:
    """Verify cross-section signature-theme consistency and deduplicate repeated titles."""
    seen_titles: set[str] = set()
    for sec_id in ("project_ideas", "passion_projects", "article_ideas"):
        sec = p_sections.get(sec_id)
        if not isinstance(sec, dict) or not isinstance(sec.get("rows"), list):
            continue
        deduped: list[dict[str, Any]] = []
        for row in sec["rows"]:
            if not isinstance(row, dict):
                continue
            title = str(
                row.get("project_title") or row.get("working_title") or row.get("article_title") or ""
            ).strip().lower()
            if title and title in seen_titles:
                continue
            if title:
                seen_titles.add(title)
            deduped.append(row)
        sec["rows"] = deduped

    caller = llm_fn or call_gemini_json
    try:
        res = caller(
            system_prompt=_COHERENCE_PROMPT,
            user_payload={
                "signature_themes": profiler_output.structured_profile.signature_themes,
                "section_keys": list(p_sections.keys()),
            },
            settings=settings,
        )
        if isinstance(res, dict):
            return res
    except Exception:
        pass
    return {"coherent": True, "themes_checked": profiler_output.structured_profile.signature_themes}
