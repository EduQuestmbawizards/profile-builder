from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.config import Settings
from app.llm.gemini_client import LLMError, call_gemini_json


class StructuredProfile(BaseModel):
    academic_stage: str = ""
    board: str = ""
    academic_focus: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    achievements_summary: list[str] = Field(default_factory=list)
    target_fields: list[str] = Field(default_factory=list)
    target_countries: list[str] = Field(default_factory=list)
    budget_band: str = ""


class ProfilerOutput(BaseModel):
    structured_profile: StructuredProfile
    needs_follow_up: bool = False
    follow_up_questions: list[str] = Field(default_factory=list, max_length=3)

    @field_validator("follow_up_questions", mode="before")
    @classmethod
    def clamp_questions(cls, v: Any) -> list[str]:
        if not isinstance(v, list):
            return []
        cleaned = [q.strip() for q in v if isinstance(q, str) and q.strip()]
        return cleaned[:3]


_PROFILER_SYSTEM_PROMPT = """You are the Profiler agent for a college-profile builder.
Convert the student's anonymized profile JSON into a clean structured JSON object with these exact keys:
- structured_profile: {
    academic_stage (string),
    board (string),
    academic_focus (array of strings),
    interests (array of strings),
    achievements_summary (array of strings),
    target_fields (array of strings),
    target_countries (array of strings),
    budget_band (string)
  }
- needs_follow_up: boolean (true ONLY if career/academic goals are vague or missing specifics AND follow_up_answers have not already clarified them)
- follow_up_questions: array of at most 3 concise clarifying questions (empty array if needs_follow_up is false)

Rules:
- Never include any personal identifiers.
- Never invent deadlines, fees, URLs, links, or statistics.
- Output valid JSON only."""


def run_profiler(sanitized_payload: dict[str, Any], settings: Settings) -> ProfilerOutput:
    """Run the Profiler agent and validate its structured output with Pydantic."""
    raw = call_gemini_json(
        system_prompt=_PROFILER_SYSTEM_PROMPT,
        user_payload=sanitized_payload,
        settings=settings,
    )
    try:
        return ProfilerOutput.model_validate(raw)
    except Exception as exc:
        raise LLMError("Profiler returned invalid structured output") from exc
