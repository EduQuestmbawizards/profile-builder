"""Profile-driven helpers: whole-word matching, activity tabs, query rounds."""
from __future__ import annotations

import logging
import re
from typing import Any, Callable

from app.planner_schema import CategoryCheckpoint

logger = logging.getLogger("pb.planner_dynamic")

_ACTIVITY_TOPICS = {
    "Sports Opportunities": ("sport", "sports", "football", "cricket", "basketball", "tennis", "badminton", "swimming", "athletics", "chess"),
    "Debate & MUN": ("debate", "debating", "mun", "model united nations", "public speaking"),
    "Arts & Creative": ("art", "arts", "music", "dance", "theatre", "theater", "painting", "photography", "film"),
    "Volunteering & Service": ("volunteer", "volunteering", "community service", "ngo", "social work"),
}


def has_word(text: str, keys) -> bool:
    return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keys)


def field_tag(field: str) -> str:
    low = (field or "").lower()
    if has_word(low, ("medicine", "biology", "biomedical", "mbbs")):
        return "biology"
    words = re.findall(r"[a-z]+", low)
    return words[0] if words else "general"


def activity_topics(profile: dict[str, Any], limit: int = 3) -> list[str]:
    """Tabs only for things the student actually filled."""
    goals = profile.get("goals") if isinstance(profile.get("goals"), dict) else {}
    blob = " ".join(str(v) for v in (
        profile.get("hobbies"), profile.get("achievements"), goals.get("sports"),
        goals.get("current_activities"), goals.get("leadership_roles"),
    ) if v).lower()
    return [t for t, keys in _ACTIVITY_TOPICS.items() if has_word(blob, keys)][:limit]


def round_queries(kind: str, field: str, country: str, year: int) -> list[str]:
    noun = {"competition": "competition olympiad", "enrichment": "online course enrichment", "summer": "summer programme"}[kind]
    return [
        f"{noun} {field} high school students {country} {year} official",
        f"online international {noun} {field} school students {year} apply",
        f"best {field} {noun} for high school students list {year}",
    ]


def build_activity_tabs(
    *,
    conn,
    profile: dict[str, Any],
    existing: list[dict],
    opp_year: int,
    settings,
    on_step: Callable[[str], None] | None = None,
    budget_per_tab: int = 6,
) -> list[dict]:
    """Keep manual custom tabs, REMOVE auto-created activity tabs whose activity was removed,
    and research active activity tabs with progress & 'Research paused' on quota errors.
    """
    from uuid import uuid4
    from app.llm.planner_graph import _parse_grade_num
    from app.llm.planner_research import is_quota_or_rate_limit_error, research_category_with_budget

    active_topics = activity_topics(profile)
    active_topics_low = {t.lower() for t in active_topics}

    # Keep ALL manually added tabs; remove auto-created activity tabs when student removed that activity
    tabs: list[dict] = []
    for t in (existing or []):
        if t.get("source") == "auto_activity" and str(t.get("topic") or "").lower() not in active_topics_low:
            continue
        tabs.append(t)

    have = {str(t.get("topic", "")).lower() for t in tabs}
    goals = profile.get("goals") if isinstance(profile.get("goals"), dict) else {}
    for topic in active_topics:
        if topic.lower() in have:
            continue
        if on_step:
            on_step(f"Researching activity tab: {topic}")
        try:
            items, cp = research_category_with_budget(
                conn=conn,
                category=topic,
                topic=topic,
                target_field=str(goals.get("target_major") or ""),
                student_country=str(profile.get("citizenship") or ""),
                student_citizenship=str(profile.get("citizenship") or ""),
                target_countries=[str(c) for c in (profile.get("countries") or [])],
                grade_num=_parse_grade_num(profile.get("class")),
                grad_year=profile.get("expected_graduation_year"),
                dob=profile.get("date_of_birth"),
                opp_year=opp_year,
                budget_cap=budget_per_tab,
                settings=settings,
            )
            serialized_items = [i.model_dump(mode="json") for i in items]
            serialized_cp = cp.model_dump(mode="json")
        except Exception as exc:
            is_quota = is_quota_or_rate_limit_error(exc)
            logger.warning("Activity tab research error (%s): %s", topic, exc)
            serialized_items = []
            serialized_cp = CategoryCheckpoint(
                category=topic,
                status="paused" if is_quota else "partial",
                tier_reached=0,
                queries_tried=[],
                items_count=0,
                paused_reason=(
                    f"Research paused due to quota or rate limit: {exc}"
                    if is_quota
                    else f"Activity tab research failed: {exc}. Click 'Search more' to retry."
                ),
            ).model_dump(mode="json")
        tabs.append({
            "id": f"tab-{uuid4().hex[:8]}",
            "title": topic,
            "topic": topic,
            "source": "auto_activity",
            "columns": ["Name", "Organizer", "Eligibility", "Deadline", "Fees", "How to Apply"],
            "items": serialized_items,
            "checkpoint": serialized_cp,
        })
    return tabs
