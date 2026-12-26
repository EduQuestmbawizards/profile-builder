from typing import Any, Callable

from pydantic import BaseModel, Field

from app.config import Settings
from app.llm.gemini_client import LLMError, call_gemini_json
from app.llm.profiler import ProfilerOutput


class FieldOverviewSection(BaseModel):
    title: str = "Field Overview"
    theory: str
    scope: str
    careers: list[str] = Field(default_factory=list)


class ProfileAnalysisSection(BaseModel):
    title: str = "Profile Analysis"
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    summary: str = ""


class BasicReportSections(BaseModel):
    field_overview: FieldOverviewSection
    profile_analysis: ProfileAnalysisSection


_FIELD_OVERVIEW_PROMPT = """You are writing ONLY the Field Overview section of a student's college-profile report.
Return a JSON object with exact keys:
- title: "Field Overview"
- theory: string explaining the core academic field(s) and foundational concepts
- scope: string explaining long-term academic and industry scope
- careers: array of strings listing relevant career paths

STRICT RULES (Phase 2):
- Address the student directly as "you" (second person), NEVER in the third person as "the student".
- Do NOT state any application deadlines, dates, fees, tuition costs, URLs/links, or numeric statistics/percentages.
- No admission guarantees.
- Output valid JSON only."""

_PROFILE_ANALYSIS_PROMPT = """You are writing ONLY the Profile Analysis section of a student's college-profile report.
Return a JSON object with exact keys:
- title: "Profile Analysis"
- strengths: array of strings highlighting the student's academic and extracurricular strengths
- gaps: array of strings identifying concrete areas to strengthen
- summary: string summarizing overall readiness and focus areas

STRICT RULES (Phase 2):
- Address the student directly as "you" (second person), NEVER in the third person as "the student".
- Do NOT state any application deadlines, dates, fees, tuition costs, URLs/links, or numeric statistics/percentages.
- No admission guarantees.
- Output valid JSON only."""


def run_basic_report_writer(
    *,
    sanitized_payload: dict[str, Any],
    profiler_output: ProfilerOutput,
    settings: Settings,
    on_step: Callable[[str], None] | None = None,
) -> BasicReportSections:
    """Generate only Field Overview and Profile Analysis (no web search)."""
    writer_input = {
        "profile": sanitized_payload,
        "structured_profile": profiler_output.structured_profile.model_dump(),
    }

    if on_step:
        on_step("Writing Field overview")
    raw_overview = call_gemini_json(
        system_prompt=_FIELD_OVERVIEW_PROMPT,
        user_payload=writer_input,
        settings=settings,
        prefer_strong=True,
    )

    if on_step:
        on_step("Writing Profile analysis")
    raw_analysis = call_gemini_json(
        system_prompt=_PROFILE_ANALYSIS_PROMPT,
        user_payload=writer_input,
        settings=settings,
        prefer_strong=True,
    )

    try:
        return BasicReportSections(
            field_overview=FieldOverviewSection.model_validate(raw_overview),
            profile_analysis=ProfileAnalysisSection.model_validate(raw_analysis),
        )
    except Exception as exc:
        raise LLMError("Report writer returned invalid structured output") from exc
