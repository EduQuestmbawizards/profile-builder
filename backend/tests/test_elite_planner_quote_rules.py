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
    monkeypatch.setattr(pr, "reverify_catalog_rows", lambda conn, settings, limit=50, opp_year=2027, batch_size=5: {"checked": 1, "updated": 1, "llm_calls": 0, "paused": False, "paused_reason": None, "errors": []})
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


def test_reverify_catalog_row_valid_quote_promotes_unknown_to_eligible(db_url: str, monkeypatch):
    from datetime import date
    from app.llm import dossier_researcher as dr

    page_text = (
        "Alpha Med Olympiad 2027. "
        "Open to high school students in grades 9-12 worldwide, including India. "
        "Final registration deadline is March 15, 2027."
    )
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_opportunity_catalog (
                    kind, name, organizer, category, cycle_year, source_url, source_type,
                    eligibility, deadline_at, deadline_text, verification_status, confirmed_fields
                ) VALUES (
                    'competition', 'Alpha Quote Olympiad', 'Alpha Quote Foundation', 'Medicine', 2027,
                    'https://alphaquote.org/2027', 'official',
                    'Grades 9-12 worldwide', '2027-03-15', 'March 15, 2027', 'unverified', '{}'
                ) RETURNING id
                """
            )
            row_id = str(cur.fetchone()[0])

        monkeypatch.setattr(dr, "_safe_fetch_text", lambda url, _t: page_text)
        monkeypatch.setattr(
            pr,
            "call_gemini_json",
            lambda **_kw: {
                "quotes": [
                    {
                        "id": row_id,
                        "eligibility_quote": "Open to high school students in grades 9-12 worldwide, including India.",
                        "deadline_quote": "Final registration deadline is March 15, 2027.",
                    }
                ]
            },
        )
        res = pr.reverify_catalog_rows(conn, Settings(dev_api_mode="replay"), limit=5, opp_year=2027, batch_size=5)
        assert res["checked"] == 1 and res["updated"] == 1
        assert res["llm_calls"] == 1 and res["paused"] is False

        with conn.cursor() as cur:
            cur.execute(
                "SELECT verification_status, confirmed_fields, eligibility, eligibility_quote, deadline_quote FROM pb_opportunity_catalog WHERE id = %s",
                (row_id,),
            )
            vs, cf, elig, eq, dq = cur.fetchone()
        assert vs == "auto_checked"
        assert set(cf) == {"name", "cycle", "eligibility", "deadline"}
        assert eq == "Open to high school students in grades 9-12 worldwide, including India."
        assert dq == "Final registration deadline is March 15, 2027."

        # Auto-checked rows keep 'unknown' + "Auto-checked, confirm on official page."
        # ONLY admin-approved 'verified' rows may show 'eligible'.
        auto_view = pg._verify_item_accuracy(
            PlannerItemView(
                catalog_id=row_id,
                kind="competition",
                name="Alpha Quote Olympiad",
                organizer="Alpha Quote Foundation",
                source_url="https://alphaquote.org/2027",
                eligibility=elig,
                deadline_at="2027-03-15",
                deadline_text="March 15, 2027",
                verification_status="auto_checked",
                confirmed_fields=list(cf),
            ),
            date(2026, 12, 26),
            opp_year=2027,
        )
        verified_view = pg._verify_item_accuracy(
            PlannerItemView(
                catalog_id=row_id,
                kind="competition",
                name="Alpha Quote Olympiad",
                organizer="Alpha Quote Foundation",
                source_url="https://alphaquote.org/2027",
                eligibility=elig,
                deadline_at="2027-03-15",
                deadline_text="March 15, 2027",
                verification_status="verified",
                confirmed_fields=list(cf),
            ),
            date(2026, 12, 26),
            opp_year=2027,
        )
        assert auto_view.eligibility_status == "unknown"
        assert "auto-checked, confirm on official page" in (auto_view.verification_note or "").lower()
        assert verified_view.eligibility_status == "eligible"


def test_reverify_catalog_row_invented_quote_rejected_and_pauses_on_quota(db_url: str, monkeypatch):
    from app.llm import dossier_researcher as dr

    page_text = "Beta Quote Challenge 2027. Visit our official portal for details."
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_opportunity_catalog (
                    kind, name, organizer, category, cycle_year, source_url, source_type,
                    eligibility, deadline_at, deadline_text, verification_status, confirmed_fields
                ) VALUES (
                    'competition', 'Beta Quote Challenge', 'Beta Quote Foundation', 'Science', 2027,
                    'https://betaquote.org/2027', 'official',
                    'Grades 9-12', '2027-04-20', 'April 20, 2027', 'unverified', '{}'
                ) RETURNING id
                """
            )
            row_id = str(cur.fetchone()[0])

        monkeypatch.setattr(dr, "_safe_fetch_text", lambda url, _t: page_text)
        monkeypatch.setattr(
            pr,
            "call_gemini_json",
            lambda **_kw: {
                "quotes": [
                    {
                        "id": row_id,
                        "eligibility_quote": "Open to all high school students in grades 9-12 globally.",
                        "deadline_quote": "Applications close on April 20, 2027.",
                    }
                ]
            },
        )
        res = pr.reverify_catalog_rows(conn, Settings(dev_api_mode="replay"), limit=5, opp_year=2027, batch_size=5)
        assert res["paused"] is False and res["llm_calls"] == 1

        with conn.cursor() as cur:
            cur.execute(
                "SELECT verification_status, confirmed_fields FROM pb_opportunity_catalog WHERE id = %s",
                (row_id,),
            )
            vs, cf = cur.fetchone()
        assert vs == "partially_confirmed"
        assert "eligibility" not in cf
        assert "deadline" not in cf

        # Simulate 429 quota error -> pauses cleanly
        def raise_429(**_kw):
            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")

        monkeypatch.setattr(pr, "call_gemini_json", raise_429)
        res_paused = pr.reverify_catalog_rows(conn, Settings(dev_api_mode="replay"), limit=5, opp_year=2027, batch_size=5)
        assert res_paused["paused"] is True
        assert "quota" in (res_paused["paused_reason"] or "").lower()


def test_blog_knowledge_base_prep_sites_and_team_logistics_rejected():
    from datetime import date
    # Blog, knowledge-base, and prep sites must never count as official sources
    assert pg._is_non_official_source("https://www.deltainstitute.co/blog-delta-institute/8-economics-internships-for-high-school-students") is True
    assert pg._is_non_official_source("https://www.immerse.education/knowledge-base/15-economics-summer-schools-in-asia-for-high-school-students") is True
    assert pg._is_non_official_source("https://www.econolympiadprep.com/qualifying") is True

    # Items on those URLs get downgraded to watchlist with zero confirmed fields and eligibility 'unknown'
    verified = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="blog-1",
            kind="summer",
            name="Big 4 Work-Experience Program",
            organizer="Delta Institute",
            source_url="https://www.deltainstitute.co/blog-delta-institute/8-economics-internships-for-high-school-students",
            eligibility="Open to high school students globally",
            deadline_at="2027-01-01",
            deadline_text="January 1, 2027",
            confirmed_fields=["name", "cycle", "eligibility", "deadline"],
        ),
        date(2026, 12, 26),
        opp_year=2027,
    )
    assert verified.verification_status == "watchlist"
    assert verified.confirmed_fields == []
    assert verified.eligibility_status == "unknown"

    # Team-registration logistics sentence (e.g. WEC) must NOT confirm eligibility
    wec_text = (
        "World Economics Cup 2027. Individual students can pre-register but remain ineligible until they form a complete team. "
        "School and Student Registration Deadline May 1, 2027."
    )
    cf = pg._evaluate_official_confirmation(
        name="World Economics Cup",
        opp_year=2027,
        eligibility="High school students",
        deadline_at="2027-05-01",
        deadline_text="May 1, 2027",
        official_text=wec_text,
        eligibility_quote="Individual students can pre-register but remain ineligible until they form a complete team.",
        deadline_quote="School and Student Registration Deadline May 1, 2027.",
    )
    assert "eligibility" not in cf
    assert "deadline" in cf


def test_admin_approval_updates_saved_planner_on_read_without_regenerating(client, db_url: str):
    import json
    import uuid
    from tests.jwt_helpers import make_test_jwt

    admin_id = str(uuid.uuid4())
    stu_id = str(uuid.uuid4())
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, 'adm11@ex.test'), (%s, 'stu11@ex.test')", (admin_id, stu_id))
            cur.execute(
                "INSERT INTO pb_users (id, email, name, role, is_active, consent_status) VALUES "
                "(%s, 'adm11@ex.test', 'Admin', 'admin', true, 'verified'), "
                "(%s, 'stu11@ex.test', 'Stu', 'student', true, 'verified')",
                (admin_id, stu_id),
            )
            cur.execute(
                """
                INSERT INTO pb_opportunity_catalog (
                    kind, name, organizer, category, cycle_year, source_url, source_type,
                    eligibility, deadline_at, deadline_text, verification_status, confirmed_fields,
                    eligibility_quote, deadline_quote
                ) VALUES (
                    'competition', 'Gamma Approval Olympiad', 'Gamma Foundation', 'Economics', 2027,
                    'https://gammafoundation.org/2027', 'official',
                    'Grades 9-12 worldwide', '2027-06-15', 'June 15, 2027', 'auto_checked',
                    ARRAY['name','cycle','eligibility','deadline'],
                    'Open to grades 9-12 worldwide.',
                    'Deadline June 15, 2027.'
                ) RETURNING id
                """
            )
            cat_id = str(cur.fetchone()[0])
            content = {
                "student_first_name": "Stu",
                "student_class": "Class 11",
                "roadmap_title": "Economics Roadmap",
                "opportunity_year": 2027,
                "pathway_formula": "Economics + Data",
                "overview": {"strengths": [], "gap_intro": "", "gaps": [], "strategic_opportunity": {"formula": "", "spike_title": "", "takeaway_quote": "", "closing": ""}},
                "competitions": {
                    "audit_note": "",
                    "groups": {
                        "Field": [
                            {
                                "catalog_id": cat_id,
                                "kind": "competition",
                                "name": "Gamma Approval Olympiad",
                                "category": "Economics",
                                "eligibility": "Grades 9-12 worldwide",
                                "eligibility_status": "unknown",
                                "verification_status": "auto_checked",
                                "deadline_at": "2027-06-15",
                                "deadline_text": "June 15, 2027",
                                "source_url": "https://gammafoundation.org/2027",
                            }
                        ]
                    },
                    "tracker": [],
                    "deadline_clusters": [],
                    "possible_clashes": [],
                },
                "enrichment": [],
                "summer": [],
                "summer_timeline": [],
                "custom_tabs": [],
                "data_science": {"title": "DS", "weak_statement": "", "strong_statement": "", "profile_a": "", "narrative_quote": ""},
                "ai_ml": {"title": "AI", "weak_framing": "", "strong_framing": "", "narrative_quote": "", "recommended_positioning": ""},
                "flagship": {"recommendation": "", "option_1_title": "", "option_1_body": "", "option_2_title": "", "option_2_body": "", "narrative_quote": ""},
            }
            cur.execute(
                "INSERT INTO pb_planners (student_id, status, content) VALUES (%s, 'pending_approval', %s::jsonb)",
                (stu_id, json.dumps(content)),
            )

    hdr_stu = {"Authorization": f"Bearer {make_test_jwt(stu_id, 'stu11@ex.test')}"}
    hdr_adm = {"Authorization": f"Bearer {make_test_jwt(admin_id, 'adm11@ex.test')}"}

    # Before admin approval: auto_checked -> NOT eligible, NOT in tracker
    r1 = client.get(f"/api/students/{stu_id}/planner", headers=hdr_stu)
    assert r1.status_code == 200
    item1 = r1.json()["content"]["competitions"]["groups"]["Field"][0]
    assert item1["verification_status"] == "auto_checked"
    assert item1["eligibility_status"] == "unknown"
    assert "auto-checked, confirm on official page" in (item1["verification_note"] or "").lower()
    assert item1["eligibility_quote"] == "Open to grades 9-12 worldwide."
    assert item1["deadline_quote"] == "Deadline June 15, 2027."
    assert r1.json()["content"]["competitions"]["tracker"] == []

    # Admin approves the catalog row
    rev = client.post(f"/api/admin/catalog/{cat_id}/review", headers=hdr_adm, json={"action": "approve"})
    assert rev.status_code == 200

    # Same saved planner read again (NO regeneration): now 'verified' + 'eligible' + in tracker
    r2 = client.get(f"/api/students/{stu_id}/planner", headers=hdr_stu)
    assert r2.status_code == 200
    item2 = r2.json()["content"]["competitions"]["groups"]["Field"][0]
    assert item2["verification_status"] == "verified"
    assert item2["eligibility_status"] == "eligible"
    assert len(r2.json()["content"]["competitions"]["tracker"]) == 1
    assert "Gamma Approval Olympiad" in r2.json()["content"]["competitions"]["tracker"][0]["milestone"]


def test_custom_tab_item_saved_to_catalog_reviewed_and_updated_on_read(client, db_url: str, monkeypatch):
    import json
    import uuid
    from datetime import date
    from tests.jwt_helpers import make_test_jwt

    admin_id = str(uuid.uuid4())
    stu_id = str(uuid.uuid4())
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, 'adm_ct@ex.test'), (%s, 'stu_ct@ex.test')", (admin_id, stu_id))
            cur.execute(
                "INSERT INTO pb_users (id, email, name, role, is_active, consent_status) VALUES "
                "(%s, 'adm_ct@ex.test', 'Admin', 'admin', true, 'verified'), "
                "(%s, 'stu_ct@ex.test', 'Stu', 'student', true, 'verified')",
                (admin_id, stu_id),
            )
            content = {
                "student_first_name": "Stu",
                "student_class": "Class 11",
                "roadmap_title": "Sports Roadmap",
                "opportunity_year": 2027,
                "pathway_formula": "Economics + Sports",
                "overview": {"strengths": [], "gap_intro": "", "gaps": [], "strategic_opportunity": {"formula": "", "spike_title": "", "takeaway_quote": "", "closing": ""}},
                "competitions": {"audit_note": "", "groups": {}, "tracker": [], "deadline_clusters": [], "possible_clashes": []},
                "enrichment": [],
                "summer": [],
                "summer_timeline": [],
                "custom_tabs": [],
                "data_science": {"title": "DS", "weak_statement": "", "strong_statement": "", "profile_a": "", "narrative_quote": ""},
                "ai_ml": {"title": "AI", "weak_framing": "", "strong_framing": "", "narrative_quote": "", "recommended_positioning": ""},
                "flagship": {"recommendation": "", "option_1_title": "", "option_1_body": "", "option_2_title": "", "option_2_body": "", "narrative_quote": ""},
            }
            cur.execute(
                "INSERT INTO pb_planners (student_id, status, content) VALUES (%s, 'pending_approval', %s::jsonb)",
                (stu_id, json.dumps(content)),
            )

        monkeypatch.setattr(pr, "is_safe_public_url", lambda _u: True)
        monkeypatch.setattr(
            pr,
            "tavily_search",
            lambda q, _s: [{"url": "https://youthsportorg.org/2027", "title": "Youth Sport Cup", "content": "Youth Sport Cup 2027 grades 9-12 India"}],
        )
        monkeypatch.setattr(
            pr,
            "call_gemini_json",
            lambda **_kw: {
                "items": [
                    {
                        "name": "Youth Sport Cup",
                        "organizer": "Youth Sport Org",
                        "eligibility": "High school students grades 9-12 in India",
                        "deadline_at": "2027-05-10",
                        "deadline_text": "May 10, 2027",
                        "source_url": "https://youthsportorg.org/2027",
                    }
                ]
            },
        )
        items, _cp = pr.research_category_with_budget(
            conn=conn,
            category="Sports Opportunities",
            topic="basketball",
            target_field="basketball",
            student_country="India",
            student_citizenship="Indian",
            target_countries=["India"],
            grade_num=11,
            grad_year=2028,
            dob=date(2010, 5, 1),
            opp_year=2027,
            budget_cap=3,
            settings=Settings(dev_api_mode="replay"),
            min_target=1,
        )
        assert len(items) == 1
        cat_id = items[0].catalog_id
        # Real UUID persisted to pb_opportunity_catalog (not synthetic 'p5-...' id)
        assert uuid.UUID(cat_id)
        assert items[0].eligibility_status == "unknown"

        # Save into custom_tabs on the student's planner
        content["custom_tabs"] = [
            {
                "id": "tab-sports-test",
                "title": "Sports Opportunities",
                "topic": "Sports Opportunities",
                "columns": ["Opportunity", "Category", "Eligibility", "Deadline", "Source"],
                "items": [items[0].model_dump(mode="json")],
            }
        ]
        with conn.cursor() as cur:
            cur.execute("UPDATE pb_planners SET content = %s::jsonb WHERE student_id = %s", (json.dumps(content), stu_id))

    hdr_adm = {"Authorization": f"Bearer {make_test_jwt(admin_id, 'adm_ct@ex.test')}"}
    hdr_stu = {"Authorization": f"Bearer {make_test_jwt(stu_id, 'stu_ct@ex.test')}"}

    # Appears in admin review queue
    q = client.get("/api/admin/catalog?status=review_queue", headers=hdr_adm)
    assert q.status_code == 200
    assert any(str(r["id"]) == cat_id for r in q.json())

    # Admin approves it
    rev = client.post(f"/api/admin/catalog/{cat_id}/review", headers=hdr_adm, json={"action": "approve"})
    assert rev.status_code == 200

    # Student reads saved planner -> custom_tabs item updates to verified + eligible on read without regenerating
    p = client.get(f"/api/students/{stu_id}/planner", headers=hdr_stu)
    assert p.status_code == 200
    ct_item = p.json()["content"]["custom_tabs"][0]["items"][0]
    assert ct_item["verification_status"] == "verified"
    assert ct_item["eligibility_status"] == "eligible"
