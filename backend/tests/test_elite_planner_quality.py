"""Tests for Elite Planner research quality rules:
1. Listicles/blogs/aggregators used only for name discovery; official URL resolved or kept in watchlist.
2. Field-level verification (`confirmed_fields`: name + cycle + (eligibility or deadline)).
3. Country, citizenship, age, and grade eligibility filtering; unknown labelled explicitly.
4. Summer programmes go only in Summer, never Enrichment.
"""
from __future__ import annotations

from datetime import date

from app.config import Settings
from app.llm import planner_graph as pg
from app.planner_schema import PlannerItemView


def _settings() -> Settings:
    return Settings(
        dev_api_mode="replay",
        research_max_pages_per_run=25,
        max_research_per_section=6,
        per_page_timeout_seconds=5.0,
    )


def test_listicle_discovery_resolves_official_or_watchlist(monkeypatch):
    def fake_tavily(query: str, _settings):
        if "Alpha Med Olympiad" in query:
            return [{"url": "https://alphamed.org/2027-olympiad", "title": "Alpha Med Olympiad 2027"}]
        if "Beta Health Camp" in query:
            # Only aggregator results available — must stay in watchlist with source_url=None
            return [{"url": "https://www.for9a.com/en/beta-health-camp", "title": "Beta Health Camp"}]
        return [
            {
                "url": "https://www.inspiraadvantage.com/blog/top-15-pre-med-summer-programs",
                "title": "Top 15 Pre-Med Programs",
                "content": "Alpha Med Olympiad and Beta Health Camp",
            }
        ]

    def fake_fetch(url: str, _timeout: float) -> str:
        if "alphamed.org" in url:
            return (
                "Alpha Med Olympiad 2027. Official page. Open to high school students in grades 9-12 "
                "internationally. Application deadline: March 15, 2027."
            )
        return "Listicle blog listing Alpha Med Olympiad and Beta Health Camp."

    def fake_llm(**_kw):
        return {
            "items": [
                {
                    "name": "Alpha Med Olympiad",
                    "organizer": "Alpha Med Foundation",
                    "category": "Medicine",
                    "eligibility": "Grades 9-12, international eligible",
                    "deadline_at": "2027-03-15",
                    "deadline_text": "March 15, 2027",
                    "source_url": "https://www.inspiraadvantage.com/blog/top-15-pre-med-summer-programs",
                },
                {
                    "name": "Beta Health Camp",
                    "organizer": None,
                    "category": "Medicine",
                    "eligibility": "Not verified",
                    "deadline_text": "Not verified",
                    "source_url": "https://www.inspiraadvantage.com/blog/top-15-pre-med-summer-programs",
                },
            ]
        }

    monkeypatch.setattr(pg, "tavily_search", fake_tavily)
    monkeypatch.setattr(pg, "_safe_fetch_text", fake_fetch)
    monkeypatch.setattr(pg, "call_gemini_json", fake_llm)

    found = pg._extract_catalog_candidates(
        kind="competition",
        target_field="medicine",
        settings=_settings(),
    )
    by_name = {c["name"]: c for c in found}

    # Alpha resolved to organizer's official URL, never the listicle
    assert by_name["Alpha Med Olympiad"]["source_url"] == "https://alphamed.org/2027-olympiad"
    assert "inspiraadvantage" not in (by_name["Alpha Med Olympiad"]["source_url"] or "")

    # Beta had no official page -> source_url=None -> verify_node puts it in watchlist
    assert by_name["Beta Health Camp"]["source_url"] is None
    beta_item = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="beta-1",
            kind="competition",
            name="Beta Health Camp",
            category="Medicine",
            source_url="https://www.inspiraadvantage.com/blog/top-15-pre-med-summer-programs",
            verification_status="unverified",
        ),
        date(2026, 12, 26),
    )
    assert beta_item.source_url is None
    assert beta_item.verification_status == "watchlist"
    assert beta_item.source_type == "none"


def test_field_level_confirmation_required_for_verified():
    # Official text confirms name, 2027 cycle, eligibility, and deadline
    full = pg._evaluate_official_confirmation(
        name="Alpha Med Olympiad",
        opp_year=2027,
        eligibility="Grades 9-12, international",
        deadline_at="2027-03-15",
        deadline_text="March 15, 2027",
        official_text="Alpha Med Olympiad 2027. Eligible: high school grades 9-12. Deadline: 2027-03-15.",
    )
    assert {"name", "cycle", "eligibility", "deadline"}.issubset(set(full))

    # Missing cycle year -> cannot be marked verified
    missing_cycle = pg._evaluate_official_confirmation(
        name="Alpha Med Olympiad",
        opp_year=2027,
        eligibility="Grades 9-12",
        deadline_at=None,
        deadline_text="Rolling",
        official_text="Alpha Med Olympiad is open to high school students in grades 9-12. Rolling admissions.",
    )
    assert "name" in missing_cycle
    assert "cycle" not in missing_cycle

    item = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="a-1",
            kind="competition",
            name="Alpha Med Olympiad",
            source_url="https://alphamed.org/olympiad",
            source_type="official",
            verification_status="verified",
            confirmed_fields=missing_cycle,
        ),
        date(2026, 12, 26),
        opp_year=2027,
    )
    assert item.verification_status == "unverified"
    assert item.confirmed_fields == missing_cycle


def test_eligibility_filtering_country_citizenship_age_grade_and_unknown():
    today = date(2026, 12, 26)
    # 1. US citizens only -> excluded for Indian student
    st, reason = pg._evaluate_eligibility(
        eligibility_text="Open to U.S. citizens and permanent residents only.",
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st == "excluded"
    assert "us citizens" in reason.lower()

    # 2. Local residents only -> excluded for Indian student
    st, _ = pg._evaluate_eligibility(
        eligibility_text="Open to high school students.",
        official_text="Applicants must attend Bay Area high school campuses.",
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st == "excluded"

    # 3. Age mismatch -> excluded
    st, _ = pg._evaluate_eligibility(
        eligibility_text="Ages 16-18",
        min_age=16,
        max_age=18,
        age_as_of=date(2027, 6, 1),
        dob=date(2012, 9, 1),  # age 14 on 2027-06-01
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st == "excluded"

    # 4. Grade mismatch -> excluded
    st, _ = pg._evaluate_eligibility(
        eligibility_text="Grade 12 only",
        grades=[12],
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st == "excluded"

    # 5. Missing eligibility -> explicitly marked unknown
    st, msg = pg._evaluate_eligibility(
        eligibility_text="Not verified, check official page",
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st == "unknown"
    assert "unknown" in msg.lower()


def test_summer_programmes_classified_only_in_summer():
    assert pg._classify_kind(
        name="UCLA Neuroscience High School Virtual Summer Program",
        category="Enrichment",
        default_kind="enrichment",
    ) == "summer"
    assert pg._classify_kind(
        name="Eve and Gene Black Summer Medical Career Program",
        category="Medical",
        default_kind="enrichment",
    ) == "summer"
    assert pg._classify_kind(
        name="EDIT ML High School Summer Internship Program",
        category="Research",
        default_kind="enrichment",
    ) == "summer"
    assert pg._classify_kind(
        name="International Medicine & Health Olympiad (IMHO) 2027",
        category="Medicine",
        default_kind="competition",
    ) == "competition"
    assert pg._classify_kind(
        name="Educational Pipeline Program (EPP)",
        category="Academic Enrichment",
        default_kind="enrichment",
    ) == "enrichment"
