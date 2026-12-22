from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

SectionClass = Literal["S", "P", "V", "T"]
SectionStatus = Literal["pending", "running", "completed", "failed"]

SECTION_ORDER: list[tuple[str, str, SectionClass]] = [
    ("cover", "Cover", "S"),
    ("eduquest_intro", "EduQuest Mentorship & 360° Approach", "S"),
    ("field_overview_and_analysis", "Field Overview & Profile Analysis", "P"),
    ("focus_a", "Focus A: Honing Your Profile", "P"),
    ("focus_b", "Focus B: Academic Roadmap for College Applications", "P"),
    ("focus_c", "Focus C: Academic Build-up", "P"),
    ("grade_12_process", "Grade 12: Complete Application Process", "S"),
    ("academic_roadmap_timeline", "Academic Roadmap & Timeline", "T"),
    ("academic_strengths_narrative", "Academic Strengths Narrative", "P"),
    ("extracurriculars_leadership", "Extracurriculars: Leadership & Service", "P"),
    ("internships_explainer", "Internships / Job Shadowing", "S"),
    ("internships_table", "Internships & Additional Notes", "V"),
    ("community_self_driven", "Community Teaching & Self-Driven Projects", "S"),
    ("project_ideas", "High-Impact Project Ideas", "P"),
    ("publicize_tips", "Tips to Publicize Projects", "S"),
    ("research_topics", "Research Topics & Platforms", "P"),
    ("article_ideas", "High-Impact Article Ideas", "P"),
    ("how_to_research", "How to Conduct Research & Journals", "S"),
    ("portfolio_links", "Portfolio & Showcase Links", "V"),
    ("beginner_courses", "Beginner Online Courses", "V"),
    ("summer_programs", "Pre-College Summer Programs", "V"),
    ("passion_projects", "Passion Project Ideas", "P"),
    ("competitions", "International Online Competitions", "V"),
    ("recommended_online_programs", "Recommended Online Courses/Programs", "V"),
    ("colleges_and_scholarships", "Colleges & Scholarships", "V"),
    ("closing", "Closing", "S"),
]

_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}|"
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)
_FEE_RE = re.compile(r"(?:\$|USD|EUR|GBP|INR|₹|£|€)\s*\d+", re.IGNORECASE)


def contains_forbidden_p_class_artifacts(text: str) -> list[str]:
    """Detect URLs, explicit calendar dates, or monetary fees in P-class ideation text."""
    hits: list[str] = []
    if _URL_RE.search(text or ""):
        hits.append("url")
    if _DATE_RE.search(text or ""):
        hits.append("date")
    if _FEE_RE.search(text or ""):
        hits.append("fee")
    return hits


def validate_p_class_payload(payload: Any, *, student_name: str = "") -> list[str]:
    """Validate that a P-class payload has no URLs, dates, fees, or student name."""
    errors: list[str] = []
    skip_tokens = {"student", "user", "you", "none"}
    name_tokens = [
        t.strip().lower()
        for t in re.split(r"\s+", student_name or "")
        if len(t.strip()) >= 3 and t.strip().lower() not in skip_tokens
    ]

    def _walk(val: Any, path: str) -> None:
        if isinstance(val, str):
            for kind in contains_forbidden_p_class_artifacts(val):
                errors.append(f"{path}: contains {kind}")
            low = val.lower()
            for tok in name_tokens:
                if re.search(rf"\b{re.escape(tok)}\b", low):
                    errors.append(f"{path}: contains student name token")
        elif isinstance(val, list):
            for idx, item in enumerate(val):
                _walk(item, f"{path}[{idx}]")
        elif isinstance(val, dict):
            for k, v in val.items():
                _walk(v, f"{path}.{k}")

    _walk(payload, "payload")
    return errors


_GENERIC_LINK_TERMS = frozenset({"general", "any", "n/a", "none", "student", "generic", "tbd"})


def validate_p_class_grounding(items: list[dict[str, Any]]) -> list[str]:
    """
    Validate that P-class items have non-empty, non-generic `profile_link` and `why_you`,
    and that at most 30% of items in a list lack multi-thread / specific grounding.
    """
    if not items:
        return []
    errors: list[str] = []
    generic_count = 0
    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        plink = str(it.get("profile_link") or "").strip()
        why_you = str(it.get("why_you") or "").strip()
        if not plink or plink.lower() in _GENERIC_LINK_TERMS or len(plink) < 8:
            errors.append(f"items[{idx}]: missing or generic profile_link")
            generic_count += 1
        elif not any(sep in plink.lower() for sep in (";", ",", "|", "+", "/", " and ")):
            # Single-thread only; count toward generic/narrow ratio
            generic_count += 1
        if not why_you or len(why_you) < 10:
            errors.append(f"items[{idx}]: missing or too-short why_you")

    if len(items) >= 3 and (generic_count / len(items)) > 0.30:
        errors.append(
            f"differentiation: {generic_count}/{len(items)} items (>30%) lack multi-thread profile_link"
        )
    return errors


class ReportV2Section(BaseModel):
    section_id: str
    title: str
    section_class: SectionClass
    status: SectionStatus = "completed"
    payload: dict[str, Any] = Field(default_factory=dict)
    quality_score: dict[str, Any] = Field(default_factory=dict)
    edited_by_counsellor: bool = False
    hidden: bool = False
    sort_order: int = 0
    error_reason: str | None = None


class ReportV2(BaseModel):
    schema_version: Literal[2] = 2
    generated_on: str = ""
    sections_order: list[str] = Field(default_factory=lambda: [s[0] for s in SECTION_ORDER])
    sections: dict[str, ReportV2Section] = Field(default_factory=dict)
    # Legacy/summary top-level keys kept for backward compatibility with existing endpoints/UI
    field_overview: dict[str, Any] = Field(default_factory=dict)
    profile_analysis: dict[str, Any] = Field(default_factory=dict)
    competitions: list[dict[str, Any]] = Field(default_factory=list)
    internships: list[dict[str, Any]] = Field(default_factory=list)
    summer_programs: list[dict[str, Any]] = Field(default_factory=list)
    projects_and_research: list[dict[str, Any]] = Field(default_factory=list)
    colleges: list[dict[str, Any]] = Field(default_factory=list)
    roadmap: list[dict[str, Any]] = Field(default_factory=list)
