from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.config import Settings
from app.llm.gemini_client import LLMError, call_gemini_json


class StructuredProfile(BaseModel):
    academic_stage: str = ""
    grade: str = ""
    board: str = ""
    academic_focus: list[str] = Field(default_factory=list)
    intended_majors: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    hobbies: list[str] = Field(default_factory=list)
    sports: list[str] = Field(default_factory=list)
    leadership_activities: list[str] = Field(default_factory=list)
    academic_strengths: list[str] = Field(default_factory=list)
    weak_subjects: list[str] = Field(default_factory=list)
    achievements_summary: list[str] = Field(default_factory=list)
    target_fields: list[str] = Field(default_factory=list)
    target_countries: list[str] = Field(default_factory=list)
    target_intake_year: int | None = None
    budget_band: str = ""
    scholarship_need: str = ""
    test_status: dict[str, str] = Field(default_factory=dict)
    hours_per_week_available: int | None = None
    region: str = ""
    signature_themes: list[str] = Field(default_factory=list)
    profile_completeness_score: int = 0
    is_thin_input: bool = False
    assumed_fields: list[str] = Field(default_factory=list)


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
    grade (string, e.g. "9", "10", "11", "12"),
    board (string, e.g. "CBSE", "ICSE", "IB", "IGCSE", "A-level", "State"),
    academic_focus (array of strings),
    intended_majors (array of strings),
    interests (array of strings),
    hobbies (array of strings),
    sports (array of strings),
    leadership_activities (array of strings),
    academic_strengths (array of strings),
    weak_subjects (array of strings),
    achievements_summary (array of strings),
    target_fields (array of strings),
    target_countries (array of strings),
    target_intake_year (integer or null),
    budget_band (string),
    scholarship_need (string),
    test_status (object mapping exam names like SAT/ACT/IELTS/AP to status string),
    hours_per_week_available (integer or null),
    region (string, e.g. "India"),
    signature_themes (array of 3 to 5 distinctive cross-cutting threads connecting the student's interests/activities, e.g. "football + economics + MUN"),
    assumed_fields (array of field names that were conservatively inferred because missing)
  }
- needs_follow_up: boolean (true ONLY if career/academic goals are vague or missing specifics AND follow_up_answers have not already clarified them)
- follow_up_questions: array of at most 3 concise clarifying questions (empty array if needs_follow_up is false)

Rules:
- Always produce 3-5 concrete signature_themes connecting multiple facets of the student's profile.
- Infer missing values conservatively and list inferred field names in assumed_fields.
- Never include any personal identifiers.
- Never invent deadlines, fees, URLs, links, or statistics.
- Output valid JSON only."""


def compute_profile_completeness(sanitized_payload: dict[str, Any]) -> int:
    """Compute a 0-100 profile completeness score from anonymized profile fields."""
    score = 0
    if str(sanitized_payload.get("class") or "").strip():
        score += 10
    if str(sanitized_payload.get("board") or "").strip():
        score += 10
    marks = sanitized_payload.get("marks") or {}
    if isinstance(marks, dict) and len(marks) > 0:
        score += 15
    hobbies = sanitized_payload.get("hobbies") or []
    if isinstance(hobbies, list) and len(hobbies) >= 2:
        score += 15
    elif isinstance(hobbies, list) and len(hobbies) == 1:
        score += 8
    achievements = sanitized_payload.get("achievements") or []
    if isinstance(achievements, list) and len(achievements) > 0:
        score += 15
    goals = sanitized_payload.get("goals") or {}
    if isinstance(goals, dict):
        if str(goals.get("primary_goal") or "").strip():
            score += 10
        if str(goals.get("target_major") or "").strip() or goals.get("intended_majors"):
            score += 10
    countries = sanitized_payload.get("countries") or []
    if isinstance(countries, list) and len(countries) > 0:
        score += 10
    if str(sanitized_payload.get("budget") or "").strip():
        score += 5
    return min(100, score)


def run_profiler(sanitized_payload: dict[str, Any], settings: Settings) -> ProfilerOutput:
    """Run the Profiler agent and validate its structured output with Pydantic."""
    completeness = compute_profile_completeness(sanitized_payload)
    has_followups = bool(sanitized_payload.get("follow_up_answers"))
    is_thin = completeness < 50 and not has_followups

    raw = call_gemini_json(
        system_prompt=_PROFILER_SYSTEM_PROMPT,
        user_payload=sanitized_payload,
        settings=settings,
        prefer_strong=True,
    )
    try:
        out = ProfilerOutput.model_validate(raw)
    except Exception as exc:
        raise LLMError("Profiler returned invalid structured output") from exc

    out.structured_profile.profile_completeness_score = completeness
    out.structured_profile.is_thin_input = is_thin
    if is_thin and not out.needs_follow_up:
        out.needs_follow_up = True
        if not out.follow_up_questions:
            out.follow_up_questions = [
                "Which 2–3 intended college majors or career fields excite you most right now?",
                "What extracurricular activities, clubs, or hobbies do you spend the most time on each week?",
                "Which target countries and annual budget/scholarship range are you considering?",
            ]
    return out
