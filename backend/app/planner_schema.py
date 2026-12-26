from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import BaseModel, Field

DecisionValue = Literal["Pending Decision", "Watchlist", "Approved by Family", "Deferred"]
CatalogKind = Literal["competition", "enrichment", "summer"]
SourceType = Literal["official", "third_party", "none"]
VerificationStatus = Literal[
    "verified",
    "auto_checked",
    "partially_confirmed",
    "previous_cycle",
    "unverified",
    "watchlist",
    "rejected",
    "closed",
]
PlannerStatus = Literal["generating", "draft", "pending_approval", "published"]

_TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid", "ref_")

_FIRST_PERSON_AI_RE = re.compile(
    r"\b("
    r"yes,?\s+i\s+would\s+recommend|"
    r"i\s+would\s+avoid|"
    r"i\s+would\s+recommend|"
    r"i\s+strongly\s+recommend|"
    r"as\s+an\s+ai|"
    r"in\s+my\s+opinion"
    r")\b",
    re.IGNORECASE,
)


def strip_tracking_params(url: str | None) -> str | None:
    """Remove utm_* and common tracking query parameters while keeping functional params."""
    if not url or not str(url).strip():
        return None
    raw = str(url).strip()
    try:
        parsed = urlparse(raw)
        if parsed.scheme not in ("http", "https"):
            return None
        kept = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if not k.lower().startswith(_TRACKING_PARAM_PREFIXES)
        ]
        cleaned = parsed._replace(query=urlencode(kept, doseq=True))
        return urlunparse(cleaned)
    except Exception:
        return None


def find_first_person_ai_phrases(data: Any) -> list[str]:
    """Scan nested strings for forbidden first-person AI chat phrases."""
    hits: list[str] = []

    def _walk(val: Any) -> None:
        if isinstance(val, str):
            for m in _FIRST_PERSON_AI_RE.finditer(val):
                hits.append(m.group(0))
        elif isinstance(val, list):
            for item in val:
                _walk(item)
        elif isinstance(val, dict):
            for v in val.values():
                _walk(v)

    _walk(data)
    return hits


def compute_live_date_status(
    *,
    deadline_at: date | str | None,
    deadline_text: str | None = None,
    current_status: str = "unverified",
    today: date | None = None,
) -> dict[str, Any]:
    """Compute open/closed status dynamically on read/export so stale saved rows never appear upcoming."""
    ref = today or date.today()
    parsed_date: date | None = None
    if isinstance(deadline_at, date) and not isinstance(deadline_at, datetime):
        parsed_date = deadline_at
    elif isinstance(deadline_at, datetime):
        parsed_date = deadline_at.date()
    elif isinstance(deadline_at, str) and deadline_at.strip():
        try:
            parsed_date = date.fromisoformat(deadline_at.strip()[:10])
        except ValueError:
            parsed_date = None

    if parsed_date is not None:
        if parsed_date < ref:
            return {
                "is_closed": True,
                "live_status": "closed",
                "display_label": "Closed",
                "days_left": (parsed_date - ref).days,
            }
        days_left = (parsed_date - ref).days
        return {
            "is_closed": False,
            "live_status": "closing_soon" if days_left <= 30 else "open",
            "display_label": f"Closing soon ({days_left}d)" if days_left <= 30 else "Open",
            "days_left": days_left,
        }

    low = (deadline_text or "").lower()
    if "closed" in low or "last cycle" in low:
        return {"is_closed": True, "live_status": "closed", "display_label": "Last cycle / Closed", "days_left": None}
    if "rolling" in low:
        return {"is_closed": False, "live_status": "rolling", "display_label": "Rolling", "days_left": None}
    return {
        "is_closed": False,
        "live_status": current_status or "unverified",
        "display_label": "Not verified, check official page",
        "days_left": None,
    }


def compute_age_years(dob: date, as_of: date | None = None) -> int:
    ref = as_of or date.today()
    years = ref.year - dob.year
    if (ref.month, ref.day) < (dob.month, dob.day):
        years -= 1
    return years


class StrengthCard(BaseModel):
    category: str
    bullets: list[str] = Field(default_factory=list)
    is_empty: bool = False
    suggestion: str | None = ""


class GapCard(BaseModel):
    number: int
    title: str
    body: str


class StrategicOpportunity(BaseModel):
    formula: str
    spike_title: str
    takeaway_quote: str
    closing: str


class OverviewTab(BaseModel):
    strengths: list[StrengthCard] = Field(default_factory=list)
    gap_intro: str = ""
    gaps: list[GapCard] = Field(default_factory=list)
    strategic_opportunity: StrategicOpportunity


class TrackerRow(BaseModel):
    month: str
    milestone: str
    proposed_action: str


class PlannerItemView(BaseModel):
    catalog_id: str
    kind: CatalogKind
    name: str
    organizer: str | None = None
    category: str = "general"
    provider_type: str | None = None
    location: str | None = None
    country_or_online: str = "Check official page"
    eligibility: str = "Check official page"
    age_grade_text: str = "Check official page"
    opens_at: str | None = None
    deadline_at: str | None = None
    deadline_text: str = "Check official page"
    event_timeline: str = "Check official page"
    programme_dates: str = "Check official page"
    fees_text: str = "Check official page"
    financial_aid: str = "Check official page"
    team_or_individual: str = "Check official page"
    how_to_apply: str = "Check official page"
    why_it_matters: str = ""
    why_it_fits: str = ""
    fit_note: str = ""
    profile_value: int | None = Field(default=None, ge=1, le=5)
    source_url: str | None = None
    source_type: SourceType = "none"
    verification_status: VerificationStatus = "unverified"
    verification_note: str | None = None
    confirmed_fields: list[str] = Field(default_factory=list)
    eligibility_quote: str | None = None
    deadline_quote: str | None = None
    eligibility_status: Literal["eligible", "excluded", "unknown"] = "unknown"
    checked_at: str | None = None
    live_status: str = "unverified"
    is_closed: bool = False
    decision: DecisionValue = "Pending Decision"
    score_academic: int | None = Field(default=None, ge=1, le=5)
    score_eligibility: int | None = Field(default=None, ge=1, le=5)
    score_affordability: int | None = Field(default=None, ge=1, le=5)
    score_schedule: int | None = Field(default=None, ge=1, le=5)


class CompetitionsTab(BaseModel):
    audit_note: str = ""
    groups: dict[str, list[PlannerItemView]] = Field(default_factory=dict)
    tracker: list[TrackerRow] = Field(default_factory=list)
    deadline_clusters: list[str] = Field(default_factory=list)
    possible_clashes: list[str] = Field(default_factory=list)


class PathwayProject(BaseModel):
    title: str
    level: str = ""
    research_question: str
    methods_or_variables: list[str] = Field(default_factory=list)
    datasets_or_tools: list[str] = Field(default_factory=list)
    demonstrates: str
    steps: list[str] = Field(default_factory=list)


class StartingRoadmap(BaseModel):
    first_30_days: list[str] = Field(default_factory=list)
    months_3: list[str] = Field(default_factory=list)
    months_12: list[str] = Field(default_factory=list)


class StrengthBridgeRow(BaseModel):
    existing_strength: str
    adds: str
    resulting_profile: str


class PlatformRoleRow(BaseModel):
    platform: str
    role: str


class ComparisonRow(BaseModel):
    dimension: str
    data_science: str
    ai_ml: str


class DataScienceTab(BaseModel):
    title: str
    why_builds_profile: list[str] = Field(default_factory=list)
    current_and_future_landscape: list[str] = Field(default_factory=list)
    benefits_for_student: list[str] = Field(default_factory=list)
    core_field_skills: list[str] = Field(default_factory=list)
    progression_flow: list[str] = Field(default_factory=list)
    future_facing_bullets: list[str] = Field(default_factory=list)
    weak_statement: str
    strong_statement: str
    strength_bridge: list[StrengthBridgeRow] = Field(default_factory=list)
    profile_a: str
    profile_b: list[str] = Field(default_factory=list)
    projects: list[PathwayProject] = Field(default_factory=list)
    platforms: list[PlatformRoleRow] = Field(default_factory=list)
    starting_roadmap: StartingRoadmap | None = None
    narrative_quote: str
    closing_message: str = ""
    positioning_flow: list[str] = Field(default_factory=list)


class AiMlTab(BaseModel):
    title: str
    why_makes_sense: list[str] = Field(default_factory=list)
    current_and_future_landscape: list[str] = Field(default_factory=list)
    benefits_for_student: list[str] = Field(default_factory=list)
    core_field_skills: list[str] = Field(default_factory=list)
    application_bullets: list[str] = Field(default_factory=list)
    strength_bridge: list[StrengthBridgeRow] = Field(default_factory=list)
    weak_framing: str
    strong_framing: str
    projects: list[PathwayProject] = Field(default_factory=list)
    platforms: list[PlatformRoleRow] = Field(default_factory=list)
    comparison: list[ComparisonRow] = Field(default_factory=list)
    starting_roadmap: StartingRoadmap | None = None
    pathway_flow: list[str] = Field(default_factory=list)
    narrative_quote: str
    closing_message: str = ""
    recommended_positioning: str


class FlagshipTab(BaseModel):
    recommendation: str
    option_1_title: str
    option_1_body: str
    option_2_title: str
    option_2_body: str
    stage_two_flow: list[str] = Field(default_factory=list)
    spike_mapping: list[str] = Field(default_factory=list)
    narrative_quote: str
    outcomes_checklist: list[str] = Field(default_factory=list)


class PathwayDecisions(BaseModel):
    data_science: DecisionValue = "Pending Decision"
    ai_ml: DecisionValue = "Pending Decision"
    flagship: DecisionValue = "Pending Decision"


class CategoryCheckpoint(BaseModel):
    category: str
    status: Literal["pending", "running", "done", "partial", "paused"] = "pending"
    tier_reached: int = 0
    queries_tried: list[str] = Field(default_factory=list)
    items_count: int = 0
    paused_reason: str | None = None


class CustomTab(BaseModel):
    id: str
    title: str
    topic: str
    columns: list[str] = Field(default_factory=list)
    items: list[PlannerItemView] = Field(default_factory=list)
    checkpoint: CategoryCheckpoint | None = None


class PlannerContent(BaseModel):
    student_first_name: str
    student_class: str
    expected_graduation_year: int | None = None
    roadmap_title: str
    opportunity_year: int
    pathway_formula: str
    overview: OverviewTab
    competitions: CompetitionsTab
    enrichment: list[PlannerItemView] = Field(default_factory=list)
    summer: list[PlannerItemView] = Field(default_factory=list)
    summer_timeline: list[TrackerRow] = Field(default_factory=list)
    custom_tabs: list[CustomTab] = Field(default_factory=list)
    research_checkpoints: dict[str, CategoryCheckpoint] = Field(default_factory=dict)
    subjects_needed: list[dict[str, str]] = Field(default_factory=list)
    data_science: DataScienceTab
    ai_ml: AiMlTab
    flagship: FlagshipTab
    last_verified_at: str | None = None
