from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import Settings
from app.llm.gemini_client import LLMError, call_gemini_json
from app.llm.profiler import ProfilerOutput
from app.llm.sanitizer import _build_name_patterns, redact_text

ResearchCategory = Literal[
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


class PlannedQuery(BaseModel):
    category: ResearchCategory
    query: str = Field(..., min_length=3, max_length=240)


class PlannerOutput(BaseModel):
    queries: list[PlannedQuery] = Field(default_factory=list, max_length=10)


_PLANNER_SYSTEM_PROMPT = """You are the Planner agent for a student college-profile builder.
Given the anonymized structured student profile, generate concise web search queries to find REAL, CURRENT opportunities across:
- competitions
- internships
- summer_programs
- projects_and_research (student research programs, journals, or publication venues)
- colleges (official undergraduate admissions pages, tuition/fee pages, and scholarships in the student's target countries)

Return JSON:
{
  "queries": [
    {"category": "competitions", "query": "..."},
    ...
  ]
}

STRICT RULES:
- Include 1 to 2 queries per category (at most 10 queries total).
- Bias queries toward OFFICIAL program/university pages and the student's exact situation: include their class/grade level, nationality/international eligibility (e.g. Indian or international students), current/upcoming cycle (2026 or 2027), and intent keywords such as "apply", "deadline", "eligibility" (or "admissions", "international", "tuition" for colleges; "submission", "high school" for projects_and_research).
- Avoid blog/listicle keywords ("top 10", "best", "reddit", "quora").
- Queries MUST contain NO personal name, email, school name, or guardian details.
- Output valid JSON only."""


def run_planner(
    *,
    sanitized_profile: dict[str, Any],
    profiler_output: ProfilerOutput,
    settings: Settings,
    pii_names: list[str] | None = None,
    pii_emails: list[str] | None = None,
) -> PlannerOutput:
    """Generate anonymized research queries for the Researcher node."""
    raw = call_gemini_json(
        system_prompt=_PLANNER_SYSTEM_PROMPT,
        user_payload={
            "profile": sanitized_profile,
            "structured_profile": profiler_output.structured_profile.model_dump(),
        },
        settings=settings,
    )
    try:
        parsed = PlannerOutput.model_validate(raw)
    except Exception as exc:
        raise LLMError("Planner returned invalid structured output") from exc

    name_patterns = _build_name_patterns(pii_names or [])
    emails = pii_emails or []
    cleaned_queries = [
        PlannedQuery(
            category=q.category,
            query=redact_text(q.query, name_patterns=name_patterns, exact_emails=emails),
        )
        for q in parsed.queries
    ]
    return PlannerOutput(queries=cleaned_queries)
