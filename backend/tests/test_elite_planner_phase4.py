"""Phase 4 tests:
1. Automatic pipeline results are labelled 'auto_checked'; only admin-approved rows become 'verified'.
2. Admin catalog review queue API: approve, reject, edit; non-admins blocked with 403.
3. Unknown-eligibility rows appear ONLY in the Watchlist, never in main competition tables.
4. Counsellor approval is blocked (400) until unverified/unknown counts are acknowledged.
"""
from __future__ import annotations

import json
from datetime import date

import psycopg
from fastapi.testclient import TestClient

from app.llm import planner_graph as pg
from app.planner_schema import PlannerItemView


def _seed_admin_counsellor_student(db_url: str):
    admin = "11111111-1111-1111-1111-111111111111"
    couns = "22222222-2222-2222-2222-222222222222"
    stu = "33333333-3333-3333-3333-333333333333"
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            for uid, email, name, role, c_st, co_st in [
                (admin, "admin@example.com", "Admin One", "admin", "not_required", None),
                (couns, "couns@example.com", "Counsellor One", "counsellor", "not_required", "approved"),
                (stu, "stu@example.com", "Student One", "student", "verified", None),
            ]:
                cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT DO NOTHING", (uid, email))
                cur.execute(
                    "INSERT INTO pb_users (id, email, name, role, is_active, consent_status, counsellor_status) VALUES (%s, %s, %s, %s, true, %s, %s) ON CONFLICT DO NOTHING",
                    (uid, email, name, role, c_st, co_st),
                )
            cur.execute(
                "INSERT INTO pb_counsellor_students (counsellor_id, student_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (couns, stu),
            )
    return admin, couns, stu


def test_auto_results_are_auto_checked_and_admin_approves_to_verified(client: TestClient, db_url: str):
    from tests.jwt_helpers import make_test_jwt

    # 1. Automatic pipeline marks full 4-field official match as 'auto_checked', NOT 'verified'
    auto_item = pg._verify_item_accuracy(
        PlannerItemView(
            catalog_id="auto-1",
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
    assert auto_item.verification_status == "auto_checked"
    assert "auto-checked, confirm on official page" in (auto_item.verification_note or "").lower()

    # 2. Seed catalog row and test admin review queue approve/reject + 403 for non-admin
    admin, couns, stu = _seed_admin_counsellor_student(db_url)
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_opportunity_catalog (kind, name, organizer, category, source_url, verification_status, confirmed_fields)
                VALUES ('competition', 'Alpha Med Olympiad', 'Alpha Med Foundation', 'Medicine', 'https://alphamed.org/olympiad', 'auto_checked', ARRAY['name','cycle','eligibility','deadline'])
                RETURNING id
                """
            )
            cat_id = str(cur.fetchone()[0])

    hdr_admin = {"Authorization": f"Bearer {make_test_jwt(admin, 'admin@example.com')}"}
    hdr_couns = {"Authorization": f"Bearer {make_test_jwt(couns, 'couns@example.com')}"}
    hdr_stu = {"Authorization": f"Bearer {make_test_jwt(stu, 'stu@example.com')}"}

    assert client.get("/api/admin/catalog?status=review_queue", headers=hdr_stu).status_code == 403
    assert client.post(f"/api/admin/catalog/{cat_id}/review", json={"action": "approve"}, headers=hdr_couns).status_code == 403

    q = client.get("/api/admin/catalog?status=review_queue", headers=hdr_admin)
    assert q.status_code == 200
    assert any(r["id"] == cat_id and r["verification_status"] == "auto_checked" for r in q.json())

    # Admin approves -> 'verified'
    appr = client.post(f"/api/admin/catalog/{cat_id}/review", json={"action": "approve"}, headers=hdr_admin)
    assert appr.status_code == 200
    assert appr.json()["verification_status"] == "verified"
    assert appr.json()["reviewed_by"] == admin

    # Admin rejects -> 'rejected'
    rej = client.post(f"/api/admin/catalog/{cat_id}/review", json={"action": "reject", "note": "Lookalike domain"}, headers=hdr_admin)
    assert rej.status_code == 200
    assert rej.json()["verification_status"] == "rejected"


def test_unknown_eligibility_items_appear_only_in_watchlist(monkeypatch):
    from app.config import Settings

    # Stub LLM for strategy & pathways
    def fake_llm(system_prompt: str, user_payload: dict, settings, **_kw):
        if "Overview & Profile" in system_prompt:
            return {
                "strengths": [
                    {"category": "Academic Foundation", "bullets": ["Bio"], "is_empty": False, "suggestion": ""},
                    {"category": "Communication & Intellectual Expression", "bullets": ["Writing"], "is_empty": False, "suggestion": ""},
                    {"category": "Sports & Personal Discipline", "bullets": [], "is_empty": True, "suggestion": "Join a sport."},
                    {"category": "Leadership, Collaboration & Service", "bullets": ["Volunteer"], "is_empty": False, "suggestion": ""},
                ],
                "gap_intro": "Build depth.",
                "gaps": [{"number": i, "title": f"Gap {i}", "body": "Do more."} for i in range(1, 5)],
                "strategic_opportunity": {"formula": "Bio+Data", "spike_title": "Spike", "takeaway_quote": "Q", "closing": "C"},
            }
        if "Tabs 5, 6, and 7" in system_prompt:
            return {
                "data_science": {
                    "title": "DS", "why_builds_profile": ["a"], "progression_flow": ["a"], "future_facing_bullets": ["a"],
                    "weak_statement": "w", "strong_statement": "s", "strength_bridge": [{"existing_strength": "a", "adds": "b", "resulting_profile": "c"}],
                    "profile_a": "pa", "profile_b": ["pb"], "projects": [{"title": "p", "research_question": "q", "methods_or_variables": ["m"], "demonstrates": "d", "steps": ["s"]}],
                    "platforms": user_payload.get("platforms", []), "narrative_quote": "n", "positioning_flow": ["p"],
                },
                "ai_ml": {
                    "title": "AI", "why_makes_sense": ["a"], "application_bullets": ["a"],
                    "strength_bridge": [{"existing_strength": "a", "adds": "b", "resulting_profile": "c"}],
                    "weak_framing": "w", "strong_framing": "s", "projects": [{"title": "p", "research_question": "q", "methods_or_variables": ["m"], "demonstrates": "d", "steps": ["s"]}],
                    "comparison": [{"dimension": "d", "data_science": "ds", "ai_ml": "ai"}],
                    "pathway_flow": ["p"], "narrative_quote": "n", "recommended_positioning": "r",
                },
                "flagship": {
                    "recommendation": "r", "option_1_title": "1", "option_1_body": "b1",
                    "option_2_title": "2", "option_2_body": "b2", "stage_two_flow": ["s"],
                    "spike_mapping": ["m"], "narrative_quote": "n", "outcomes_checklist": ["o"],
                },
            }
        return {"items": []}

    monkeypatch.setattr(pg, "call_gemini_json", fake_llm)
    monkeypatch.setattr(
        pg,
        "_extract_catalog_candidates",
        lambda kind, **_kw: [
            {
                "name": "Mystery Med Competition",
                "organizer": "Unknown Org",
                "category": "Field Competitions",
                "kind": "competition",
                "eligibility": "Not verified",
                "deadline_text": "Check site",
                "source_url": None,
                "_official_text": "",
            }
        ]
        if kind == "competition"
        else [],
    )

    content = pg.run_planner_pipeline(
        conn=None,
        raw_profile={"class": "Class 11", "country": "India", "citizenship": "Indian", "goals": {"intended_major": "Medicine"}},
        student_first_name="Aarav",
        student_email="aarav@example.test",
        settings=Settings(dev_api_mode="replay"),
        today=date(2026, 12, 26),
    )
    groups = content.competitions.groups
    assert "Field Competitions" not in groups
    watchlist_names = [it.name for it in groups.get("Verification Pending — Watchlist", [])]
    assert "Mystery Med Competition" in watchlist_names


def test_counsellor_cannot_approve_without_acknowledging_unverified_counts(client: TestClient, db_url: str):
    from tests.jwt_helpers import make_test_jwt

    _admin, couns, stu = _seed_admin_counsellor_student(db_url)
    planner_content = {
        "competitions": {
            "groups": {
                "Field Competitions": [
                    {"catalog_id": "1", "name": "Alpha", "verification_status": "auto_checked", "eligibility_status": "eligible"},
                    {"catalog_id": "2", "name": "Beta", "verification_status": "watchlist", "eligibility_status": "unknown"},
                ]
            }
        },
        "enrichment": [],
        "summer": [],
    }
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO pb_planners (student_id, status, content) VALUES (%s, 'pending_approval', %s::jsonb)",
                (stu, json.dumps(planner_content)),
            )

    hdr_couns = {"Authorization": f"Bearer {make_test_jwt(couns, 'couns@example.com')}"}
    got = client.get(f"/api/students/{stu}/planner", headers=hdr_couns)
    assert got.status_code == 200
    rs = got.json()["review_summary"]
    assert rs["unverified_count"] == 2
    assert rs["unknown_eligibility_count"] == 1

    # Without acknowledgement -> 400 with exact counts
    blocked = client.patch(f"/api/students/{stu}/planner/approve", headers=hdr_couns)
    assert blocked.status_code == 400
    assert "2 unverified" in blocked.json()["detail"]
    assert "1 unknown-eligibility" in blocked.json()["detail"]

    # With explicit acknowledgement -> 200 published
    ok = client.patch(
        f"/api/students/{stu}/planner/approve",
        json={"acknowledge_unverified": True},
        headers=hdr_couns,
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "published"


def test_seeded_catalog_has_no_admin_less_verified_rows_and_onboarding_and_planner_pdf(client: TestClient, db_url: str):
    from app.pdf_export import build_planner_html
    from app.seed_catalog import DEFAULT_REFERENCE_HTML, parse_reference_catalog
    from tests.jwt_helpers import make_test_jwt

    # 1. Zero seeded catalog rows may be 'verified' without admin approval
    if DEFAULT_REFERENCE_HTML.exists():
        recs = parse_reference_catalog(DEFAULT_REFERENCE_HTML)
        assert recs, "Expected parsed catalog rows"
        assert all(r["verification_status"] != "verified" for r in recs)
        assert any(r["verification_status"] == "auto_checked" for r in recs)

    # 2. New onboarding fields persist via PUT/GET /api/students/{id}/profile
    _admin, _couns, stu = _seed_admin_counsellor_student(db_url)
    hdr_stu = {"Authorization": f"Bearer {make_test_jwt(stu, 'stu@example.com')}"}
    put = client.put(
        f"/api/students/{stu}/profile",
        headers=hdr_stu,
        json={
            "class_name": "Class 11",
            "date_of_birth": "2010-05-15",
            "citizenship": "Indian",
            "expected_graduation_year": 2028,
            "summer_availability": "June-July, 4 weeks",
            "program_format_preference": "In-person or Hybrid",
            "onboarding_step": 5,
            "is_complete": False,
        },
    )
    assert put.status_code == 200
    got = put.json()
    assert got["date_of_birth"] == "2010-05-15"
    assert got["citizenship"] == "Indian"
    assert got["expected_graduation_year"] == 2028
    assert got["summer_availability"] == "June-July, 4 weeks"
    assert got["program_format_preference"] == "In-person or Hybrid"

    # 3. 7-tab planner PDF HTML renders all 7 tab headings
    html_out = build_planner_html(
        {
            "status": "pending_approval",
            "content": {
                "student_first_name": "Rohan",
                "student_class": "Class 11",
                "expected_graduation_year": 2028,
                "roadmap_title": "Biology Roadmap",
                "opportunity_year": 2027,
                "pathway_formula": "Bio + Data",
                "overview": {"strengths": [], "gaps": [], "strategic_opportunity": {}},
                "competitions": {"groups": {}},
                "enrichment": [],
                "summer": [],
                "data_science": {"title": "DS"},
                "ai_ml": {"title": "AI"},
                "flagship": {"recommendation": "Pick one", "outcomes_checklist": []},
            },
        }
    )
    for tab_heading in (
        "1. Overview",
        "2. Competitions",
        "3. Academic Enrichment",
        "4. Summer 2027",
        "5. DS",
        "6. AI",
        "7. Flagship Project",
    ):
        assert tab_heading in html_out
    assert "Last verification:" not in html_out
