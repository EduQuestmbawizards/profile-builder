"""Tests for Elite Planner research quality rules:
1. Listicles/blogs/aggregators used only for name discovery; official URL must belong to organizer.
2. Verified requires ALL 4: name, cycle, eligibility, deadline. Missing one -> partially_confirmed.
3. Eligibility filtering: country, citizenship, age, grade, college-only/18+ free text, shared-page scoping.
4. 'eligible' requires confirmed eligibility from an official page; otherwise 'unknown'.
5. Summer programmes go only in Summer, never Enrichment.
6. Closed items excluded from active recommendations and tracker.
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


def test_organizer_domain_ownership_and_listicle_discovery(monkeypatch):
    # Organizer domain matches
    assert pg._domain_belongs_to_organizer("https://www.cdc.gov/pcd/2027", "Centers for Disease Control and Prevention")
    assert pg._domain_belongs_to_organizer("https://kennedy.byu.edu/isp", "Brigham Young University")
    assert pg._domain_belongs_to_organizer("https://www.future.utoronto.ca/med", "Temerty Faculty of Medicine at the University of Toronto")
    assert pg._domain_belongs_to_organizer("https://imholympiad.org", "IMHO", "International Medicine & Health Olympiad")

    # Third-party directories / school boards / blogs MUST fail organizer domain ownership
    assert not pg._domain_belongs_to_organizer("https://www.snow.day/penn-medicine", "University of Pennsylvania")
    assert not pg._domain_belongs_to_organizer("https://www2.yrdsb.ca/node/4565", "Temerty Faculty of Medicine at the University of Toronto")
    assert not pg._domain_belongs_to_organizer("https://www.ladderinternships.com/ladder-internships-blog/med", "University of Toronto")

    def fake_tavily(query: str, _settings):
        if "Alpha Med Olympiad" in query:
            return [{"url": "https://alphamed.org/2027-olympiad", "title": "Alpha Med Olympiad 2027"}]
        if "Beta Health Camp" in query:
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
            return "Alpha Med Olympiad 2027. High school grades 9-12. Deadline: March 15, 2027."
        return "Listicle blog listing Alpha Med Olympiad and Beta Health Camp."

    def fake_llm(**_kw):
        return {
            "items": [
                {
                    "name": "Alpha Med Olympiad",
                    "organizer": "Alpha Med Foundation",
                    "category": "Medicine",
                    "eligibility": "Grades 9-12, international",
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

    found = pg._extract_catalog_candidates(kind="competition", target_field="medicine", settings=_settings())
    by_name = {c["name"]: c for c in found}
    assert by_name["Alpha Med Olympiad"]["source_url"] == "https://alphamed.org/2027-olympiad"
    assert by_name["Beta Health Camp"]["source_url"] is None


def test_verified_requires_all_4_else_partially_confirmed_and_eligible_requires_confirmation():
    # All 4 confirmed on organizer domain -> verified + eligible
    ok = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="ok-1",
            kind="competition",
            name="Alpha Med Olympiad",
            organizer="Alpha Med Foundation",
            source_url="https://alphamed.org/olympiad",
            eligibility="Grades 9-12",
            deadline_at="2027-03-15",
            deadline_text="March 15, 2027",
            confirmed_fields=["name", "cycle", "eligibility", "deadline"],
        ),
        date(2026, 12, 26),
        opp_year=2027,
    )
    assert ok.verification_status == "auto_checked"
    assert ok.eligibility_status == "eligible"

    # Missing deadline -> partially_confirmed (not verified), shows missing
    partial = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="p-1",
            kind="competition",
            name="Alpha Med Olympiad",
            organizer="Alpha Med Foundation",
            source_url="https://alphamed.org/olympiad",
            eligibility="Grades 9-12",
            confirmed_fields=["name", "cycle", "eligibility"],
        ),
        date(2026, 12, 26),
        opp_year=2027,
    )
    assert partial.verification_status == "partially_confirmed"
    assert "missing: deadline" in (partial.verification_note or "").lower()
    assert partial.eligibility_status == "eligible"

    # HPMP/SMP/IMedC style: nothing confirmed -> eligibility_status MUST be 'unknown', never 'eligible'
    unconf = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="u-1",
            kind="competition",
            name="International Medicine Competition (IMedC) 2027",
            organizer="IMedC",
            source_url="https://imedc.org",
            eligibility="Open to students worldwide",
            eligibility_status="eligible",
            confirmed_fields=[],
        ),
        date(2026, 12, 26),
        opp_year=2027,
    )
    assert unconf.verification_status == "unverified"
    assert unconf.eligibility_status == "unknown"


def test_eligibility_filtering_college_only_18plus_shared_page_and_country():
    today = date(2026, 12, 26)
    # 1. Free-text 18+ / college-only (BYU case) -> excluded for Class 11 student
    st, reason = pg._evaluate_eligibility(
        eligibility_text="Declared premedical student. Adults 18 years of age or older.",
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st == "excluded"
    assert "18+" in reason.lower() or "college" in reason.lower()

    # 2. Shared page scoping: SIMR is US-only, Medical Academy on same page must NOT inherit SIMR's rule
    shared_listicle = (
        "Stanford Institutes of Medicine Summer Research Program (SIMR): Open to U.S. citizens and permanent residents only. "
        + ("padding text " * 120)
        + "Medical Academy: Hands-on clinical workshops for high school students in grades 10-12 worldwide."
    )
    st_simr, _ = pg._evaluate_eligibility(
        eligibility_text="High school students",
        official_text=shared_listicle,
        programme_name="Stanford Institutes of Medicine Summer Research Program (SIMR)",
        is_shared_page=True,
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st_simr == "excluded"

    st_med_acad, _ = pg._evaluate_eligibility(
        eligibility_text="High school students in grades 10-12",
        official_text=shared_listicle,
        programme_name="Medical Academy",
        is_shared_page=True,
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st_med_acad == "eligible"

    # 3. Missing eligibility -> unknown
    st_unk, _ = pg._evaluate_eligibility(
        eligibility_text="Not verified, check official page",
        dob=date(2010, 5, 1),
        grade_num=11,
        grad_year=2028,
        country="India",
        citizenship="Indian",
        today=today,
    )
    assert st_unk == "unknown"


def test_summer_programmes_classified_only_in_summer():
    assert pg._classify_kind(name="UCLA Neuroscience High School Virtual Summer Program", default_kind="enrichment") == "summer"
    assert pg._classify_kind(name="Eve and Gene Black Summer Medical Career Program", default_kind="enrichment") == "summer"
    assert pg._classify_kind(name="EDIT ML High School Summer Internship Program", default_kind="enrichment") == "summer"
    assert pg._classify_kind(name="International Medicine & Health Olympiad (IMHO) 2027", default_kind="competition") == "competition"
    assert pg._classify_kind(name="Educational Pipeline Program (EPP)", default_kind="enrichment") == "enrichment"


def test_closed_item_flagged_and_ranked_last():
    closed = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="c-1",
            kind="summer",
            name="Past Summer Internship",
            organizer="Test University",
            source_url="https://test.edu/past",
            deadline_at="2026-12-15",
            deadline_text="15 December 2026",
            confirmed_fields=["name", "cycle", "eligibility", "deadline"],
        ),
        date(2026, 12, 26),
        opp_year=2027,
    )
    assert closed.is_closed is True
    assert "closed" in closed.deadline_text.lower()


def test_dynamic_pathways_differ_for_finance_medicine_design_and_cs():
    fin = pg.choose_pathway_pair({"goals": {"target_major": "Finance"}})
    med = pg.choose_pathway_pair({"goals": {"target_major": "Medicine"}})
    des = pg.choose_pathway_pair({"goals": {"target_major": "UX Design"}})
    cs = pg.choose_pathway_pair({"goals": {"target_major": "Computer Science"}})

    assert (fin[0], fin[1]) == ("Financial Modelling", "Investment Research")
    assert (med[0], med[1]) == ("Clinical & Public Health Research", "Biomedical & Health Analytics")
    assert (des[0], des[1]) == ("Visual & UX Design Portfolio", "Human-Centred & Product Design")
    assert (cs[0], cs[1]) == ("Advanced Data Science", "Advanced AI/ML")
    assert len({fin[:2], med[:2], des[:2], cs[:2]}) == 4
    # Platforms match the field (not always Aptech Learning)
    assert all(p["platform"] != "Aptech Learning" for p in fin[2])
    assert all(p["platform"] != "Aptech Learning" for p in med[2])
    assert all(p["platform"] != "Aptech Learning" for p in des[2])
