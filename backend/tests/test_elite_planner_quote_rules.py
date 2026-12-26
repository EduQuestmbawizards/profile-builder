from __future__ import annotations

import psycopg
import pytest

from app.config import Settings
from app.llm import planner_dynamic as pd
from app.llm import planner_graph as pg
from app.llm import planner_research as pr
from app.planner_schema import CategoryCheckpoint, PlannerItemView


def test_quote_verification_strict_rules():
    page = (
        "Home | About | Contact | Privacy Policy | Register Now "
        "Global Youth Science Challenge 2027. "
        "Open to high school students in grades 9-12 worldwide, including India. "
        "Final submission deadline is March 15, 2027. "
        "Top teams are eligible to answer judges' questions live during the finals."
    )

    # Valid verbatim quotes confirm all 4 fields
    ok = pg._evaluate_official_confirmation(
        name="Global Youth Science Challenge",
        opp_year=2027,
        eligibility="Grades 9-12 worldwide",
        deadline_at="2027-03-15",
        deadline_text="March 15, 2027",
        official_text=page,
        eligibility_quote="Open to high school students in grades 9-12 worldwide, including India.",
        deadline_quote="Final submission deadline is March 15, 2027.",
    )
    assert set(ok) == {"name", "cycle", "eligibility", "deadline"}

    # Missing quotes -> neither eligibility nor deadline confirmed
    no_quotes = pg._evaluate_official_confirmation(
        name="Global Youth Science Challenge",
        opp_year=2027,
        eligibility="Grades 9-12 worldwide",
        deadline_at="2027-03-15",
        deadline_text="March 15, 2027",
        official_text=page,
    )
    assert "eligibility" not in no_quotes
    assert "deadline" not in no_quotes

    # Non-admission phrase & nav menu quote rejected
    bad_eq = pg._evaluate_official_confirmation(
        name="Global Youth Science Challenge",
        opp_year=2027,
        eligibility="Grades 9-12",
        deadline_at="2027-03-15",
        deadline_text="March 15, 2027",
        official_text=page,
        eligibility_quote="Top teams are eligible to answer judges' questions live during the finals.",
        deadline_quote="Home | About | Contact | Privacy Policy",
    )
    assert "eligibility" not in bad_eq
    assert "deadline" not in bad_eq

    # Partial date (no day/year) rejected for deadline
    partial_dq = pg._evaluate_official_confirmation(
        name="Global Youth Science Challenge",
        opp_year=2027,
        eligibility="Grades 9-12",
        deadline_at="2027-03-15",
        deadline_text="March 2027",
        official_text="Global Youth Science Challenge 2027. Deadline is March 2027.",
        deadline_quote="Deadline is March 2027.",
    )
    assert "deadline" not in partial_dq


def test_eligibility_matches_student_and_gender_unknown():
    # Gender-specific rule with unknown gender -> 'unknown'
    status_unk, reason_unk = pg._evaluate_eligibility(
        eligibility_text="Open to female high school students in India, grades 9-12.",
        grade_num=11,
        country="India",
        citizenship="Indian",
        gender="",
    )
    assert status_unk == "unknown"
    assert "gender" in reason_unk.lower() or "check" in reason_unk.lower() or "women" in reason_unk.lower() or "female" in reason_unk.lower()

    # Non-India US-only restriction excludes Indian student
    status_ex, _ = pg._evaluate_eligibility(
        eligibility_text="Open only to U.S. citizens and permanent residents in grades 10-12.",
        grade_num=11,
        country="India",
        citizenship="Indian",
        gender="female",
    )
    assert status_ex == "excluded"


def test_reset_and_reevaluate_auto_checked_preserves_admin_decisions(db_url: str, monkeypatch):
    monkeypatch.setattr(pr, "reverify_catalog_rows", lambda conn, settings, limit=50, opp_year=2027: {"checked": 1, "updated": 1, "errors": []})
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO pb_opportunity_catalog (
                kind, name, organizer, category, cycle_year, source_url, verification_status, confirmed_fields
            ) VALUES
            ('competition', 'Auto Test Contest', 'Org A', 'Field', 2027, 'https://orga.org/contest', 'auto_checked', ARRAY['name','cycle','eligibility','deadline']),
            ('competition', 'Admin Verified Contest', 'Org B', 'Field', 2027, 'https://orgb.org/contest', 'verified', ARRAY['name','cycle','eligibility','deadline']),
            ('competition', 'Admin Rejected Contest', 'Org C', 'Field', 2027, 'https://orgc.org/contest', 'rejected', ARRAY['name'])
            ON CONFLICT (kind, lower(name), COALESCE(cycle_year, 0)) DO NOTHING
            """
        )
        res = pr.reset_and_reevaluate_auto_checked(conn, Settings(dev_api_mode="replay"), limit=10, opp_year=2027)
        assert res["reset_count"] >= 1

        rows = conn.execute(
            """
            SELECT name, verification_status, confirmed_fields
            FROM pb_opportunity_catalog
            WHERE name IN ('Auto Test Contest', 'Admin Verified Contest', 'Admin Rejected Contest')
            """
        ).fetchall()
        by_name = {r[0]: (r[1], r[2]) for r in rows}
        assert by_name["Auto Test Contest"][0] == "unverified"
        assert by_name["Auto Test Contest"][1] == []
        assert by_name["Admin Verified Contest"][0] == "verified"
        assert set(by_name["Admin Verified Contest"][1]) == {"name", "cycle", "eligibility", "deadline"}
        assert by_name["Admin Rejected Contest"][0] == "rejected"


def test_non_opportunity_pages_excluded():
    assert pg._is_non_opportunity_page("Mensa IQ Test FAQ", "https://mensa.org/iq-test/faq") is True
    assert pg._is_non_opportunity_page("Frequently Asked Questions", "https://example.org/faq") is True
    assert pg._is_non_opportunity_page("Global Youth Basketball Championship", "https://fiba.basketball/youth-2027") is False


def test_activity_tab_filters_school_geo_and_gender(monkeypatch):
    fake_items = [
        PlannerItemView(
            catalog_id="s1",
            kind="competition",
            name="Springfield High School Basketball Endowed Scholarship",
            category="Sports",
            eligibility="Open to Springfield High seniors enrolled at our school",
            country_or_online="USA",
            why_it_matters="Varsity basketball scholarship",
            source_url="https://springfield.edu/basketball-scholarship",
            eligibility_status="eligible",
        ),
        PlannerItemView(
            catalog_id="s2",
            kind="competition",
            name="Mensa IQ Test FAQ",
            category="Sports",
            eligibility="General basketball FAQ page",
            country_or_online="Online",
            why_it_matters="Basketball trivia test FAQ",
            source_url="https://mensa.org/basketball-faq",
            eligibility_status="eligible",
        ),
        PlannerItemView(
            catalog_id="s3",
            kind="competition",
            name="Texas Youth Basketball Cup",
            category="Sports",
            eligibility="High school basketball teams in Texas",
            country_or_online="USA",
            why_it_matters="Competitive youth basketball cup",
            source_url="https://texasball.org/cup",
            eligibility_status="eligible",
        ),
        PlannerItemView(
            catalog_id="s4",
            kind="competition",
            name="All India Girls Basketball Championship",
            category="Sports",
            eligibility="Open to female high school basketball players in India",
            country_or_online="India",
            why_it_matters="National girls basketball championship",
            source_url="https://basketballfederationindia.org/girls-2027",
            eligibility_status="eligible",
        ),
    ]

    def fake_research(**kwargs):
        cp = CategoryCheckpoint(category=kwargs.get("category", "Sports Opportunities"), status="done", items_count=len(fake_items))
        return fake_items, cp

    monkeypatch.setattr("app.llm.planner_research.research_category_with_budget", fake_research)

    tabs = pd.build_activity_tabs(
        conn=None,
        profile={"goals": {"sports": "Basketball"}, "citizenship": "India", "class": "11", "gender": ""},
        existing=[],
        opp_year=2027,
        budget_per_tab=5,
        settings=Settings(dev_api_mode="replay"),
    )
    sports_tabs = [t for t in tabs if "sport" in t.get("title", "").lower()]
    assert sports_tabs, "Expected Sports activity tab"
    by_name = {r["name"]: r for r in sports_tabs[0]["items"]}

    # School-specific scholarship and FAQ page dropped
    assert "Springfield High School Basketball Endowed Scholarship" not in by_name
    assert "Mensa IQ Test FAQ" not in by_name
    # Non-India / non-online / non-international downgraded from eligible -> unknown
    assert by_name["Texas Youth Basketball Cup"]["eligibility_status"] == "unknown"
    # Gender-specific rule with blank student gender downgraded -> unknown
    assert by_name["All India Girls Basketball Championship"]["eligibility_status"] == "unknown"
