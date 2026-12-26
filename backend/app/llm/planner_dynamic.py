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

# Only Debate & MUN may combine with target_field; unrelated activity tabs search by the activity itself.
_FIELD_COMBINABLE_TOPICS = {"Debate & MUN"}

_ON_TOPIC_KEYWORDS = {
    "Sports Opportunities": ("sport", "sports", "athlet", "tournament", "championship", "league", "cup", "basketball", "football", "soccer", "cricket", "tennis", "badminton", "swim", "track", "chess", "varsity", "olympic"),
    "Debate & MUN": ("debate", "mun", "model united nations", "speaking", "speech", "rhetoric", "parliamentary", "congress", "diplomacy", "economics"),
    "Arts & Creative": ("art", "arts", "music", "dance", "theatre", "theater", "painting", "drawing", "photo", "film", "design", "creative", "gallery", "conservatory", "choir", "orchestra"),
    "Volunteering & Service": ("volunteer", "service", "community", "ngo", "nonprofit", "charity", "impact", "outreach", "civic", "fellowship", "leadership"),
}


def has_word(text: str, keys) -> bool:
    return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keys)


def field_tag(field: str) -> str:
    low = (field or "").lower()
    if has_word(low, ("medicine", "biology", "biomedical", "mbbs")):
        return "biology"
    words = re.findall(r"[a-z]+", low)
    return words[0] if words else "general"


def _profile_activity_blob(profile: dict[str, Any]) -> str:
    goals = profile.get("goals") if isinstance(profile.get("goals"), dict) else {}
    return " ".join(
        str(v)
        for v in (
            profile.get("hobbies"),
            profile.get("achievements"),
            goals.get("sports"),
            goals.get("current_activities"),
            goals.get("leadership_roles"),
        )
        if v
    ).lower()


def activity_topics(profile: dict[str, Any], limit: int = 3) -> list[str]:
    """Tabs only for things the student actually filled."""
    blob = _profile_activity_blob(profile)
    return [t for t, keys in _ACTIVITY_TOPICS.items() if has_word(blob, keys)][:limit]


def extract_activity_query_term(profile: dict[str, Any], topic: str) -> str:
    """Return the student's actual sport/art/activity words (e.g. 'basketball football') instead of generic topic label."""
    blob = _profile_activity_blob(profile)
    keys = _ACTIVITY_TOPICS.get(topic, ())
    matched = [k for k in keys if has_word(blob, (k,)) and k not in ("sport", "sports", "art", "arts")]
    if matched:
        return " ".join(matched[:3])
    return topic.replace(" Opportunities", "").replace(" & Creative", "").replace(" & Service", "")


def is_on_topic_for_activity(topic: str, item_name: str, item_category: str = "", item_why: str = "") -> bool:
    """Drop off-topic results for unrelated activity tabs (e.g. Economics competitions in Sports Opportunities)."""
    kws = _ON_TOPIC_KEYWORDS.get(topic)
    if not kws:
        return True
    blob = f"{item_name} {item_category} {item_why}".lower()
    return any(k in blob for k in kws)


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
    and research active activity tabs by the activity itself (not target_field, except Debate & MUN).
    """
    from uuid import uuid4
    from app.llm.planner_graph import _parse_grade_num
    from app.llm.planner_research import is_quota_or_rate_limit_error, research_category_with_budget

    active_topics = activity_topics(profile)
    active_topics_low = {t.lower() for t in active_topics}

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

        # Unrelated tabs (Sports, Arts, Volunteering) search by the student's actual activity ONLY — not target_field.
        query_term = extract_activity_query_term(profile, topic)
        scoped_field = str(goals.get("target_major") or "") if topic in _FIELD_COMBINABLE_TOPICS else query_term
        try:
            items, cp = research_category_with_budget(
                conn=conn,
                category=topic,
                topic=query_term,
                target_field=scoped_field,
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
            # Drop off-topic items, non-opportunity pages, and school-specific scholarships/programmes
            from app.llm.planner_graph import (
                _has_gender_restriction,
                _is_non_opportunity_page,
                _is_school_specific_opportunity,
            )
            student_gender = str(profile.get("gender") or goals.get("gender") or "").strip()
            filtered_items = []
            for i in items:
                if not is_on_topic_for_activity(topic, i.name, i.category, i.why_it_matters):
                    continue
                if _is_non_opportunity_page(i.name, i.source_url):
                    continue
                if _is_school_specific_opportunity(i.name, f"{i.eligibility} {i.why_it_matters}"):
                    continue
                if topic not in _FIELD_COMBINABLE_TOPICS:
                    loc_blob = f"{i.country_or_online} {i.location or ''} {i.eligibility} {i.name}".lower()
                    is_allowed_geo = any(g in loc_blob for g in ("india", "online", "virtual", "international", "global", "worldwide"))
                    if not is_allowed_geo and i.eligibility_status == "eligible":
                        i = i.model_copy(update={"eligibility_status": "unknown"})
                if _has_gender_restriction(i.name, i.eligibility) and not student_gender:
                    i = i.model_copy(update={"eligibility_status": "unknown"})
                filtered_items.append(i)
            serialized_items = [i.model_dump(mode="json") for i in filtered_items]
            cp_dict = cp.model_dump(mode="json")
            cp_dict["items_count"] = len(filtered_items)
            serialized_cp = cp_dict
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
