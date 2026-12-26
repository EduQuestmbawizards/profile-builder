import json
from datetime import date

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.seed_catalog import DEFAULT_REFERENCE_HTML, seed_opportunity_catalog


def _mock_planner_llm(system_prompt: str, user_payload: dict, settings, prefer_strong: bool = True, **_kw):
    if "Overview & Profile" in system_prompt:
        return {
            "strengths": [
                {"category": "Academic Foundation", "bullets": ["Strong biology labs"], "is_empty": False, "suggestion": ""},
                {"category": "Communication & Intellectual Expression", "bullets": ["Science journal editing"], "is_empty": False, "suggestion": ""},
                {"category": "Sports & Personal Discipline", "bullets": [], "is_empty": True, "suggestion": "Consider joining a school sport."},
                {"category": "Leadership, Collaboration & Service", "bullets": ["Health camp volunteering"], "is_empty": False, "suggestion": ""},
            ],
            "gap_intro": "Build research depth.",
            "gaps": [
                {"number": 1, "title": "Field Depth", "body": "Deepen inquiry."},
                {"number": 2, "title": "Original Work", "body": "Publish a paper."},
                {"number": 3, "title": "Impact", "body": "Measure outcomes."},
                {"number": 4, "title": "Spike", "body": "Build a distinctive focus."},
            ],
            "strategic_opportunity": {
                "formula": "Biology + Public Health + Data",
                "spike_title": "Public Health Research Spike",
                "takeaway_quote": "An emerging researcher connecting biology with data.",
                "closing": "Focused depth outperforms broad checklists.",
            },
        }
    return {
        "data_science": {
            "title": "Advanced Data Science — Public Health",
            "why_builds_profile": ["Quantitative epidemiology."],
            "progression_flow": ["Biology", "Data Science", "Research"],
            "future_facing_bullets": ["Outbreak analytics"],
            "weak_statement": "Interested in biology.",
            "strong_statement": "Applying data science to public health.",
            "strength_bridge": [{"existing_strength": "Biology", "adds": "Stats", "resulting_profile": "Biostatistics"}],
            "profile_a": "Basic certificate.",
            "profile_b": ["Original public-health study."],
            "projects": [{"title": "AQI Study", "research_question": "PM2.5 vs asthma?", "methods_or_variables": ["PM2.5"], "demonstrates": "Biostats", "steps": ["Clean", "Model"]}],
            "platforms": user_payload.get("platforms", []),
            "narrative_quote": "Data strengthens health evidence.",
            "positioning_flow": ["Biology", "Impact"],
        },
        "ai_ml": {
            "title": "Advanced AI/ML — Healthcare",
            "why_makes_sense": ["Predictive screening."],
            "application_bullets": ["Risk modelling"],
            "strength_bridge": [{"existing_strength": "Biology", "adds": "ML", "resulting_profile": "Health AI"}],
            "weak_framing": "Took an AI course.",
            "strong_framing": "Evaluates clinical ML responsibly.",
            "projects": [{"title": "Outbreak Forecast", "research_question": "Can ML predict spikes?", "methods_or_variables": ["MAE"], "demonstrates": "ML", "steps": ["Train", "Audit"]}],
            "comparison": [{"dimension": "Emphasis", "data_science": "Analysis", "ai_ml": "Prediction"}],
            "pathway_flow": ["Biology", "AI/ML"],
            "narrative_quote": "Responsible AI supports health.",
            "recommended_positioning": "Pick one pathway and go deep.",
        },
        "flagship": {
            "recommendation": "Pick one pathway.",
            "option_1_title": "Option 1 — Data Science",
            "option_1_body": "Public-health analytics.",
            "option_2_title": "Option 2 — AI/ML",
            "option_2_body": "Predictive health models.",
            "stage_two_flow": ["Learn", "Build", "Publish"],
            "spike_mapping": ["Biology anchors domain depth."],
            "narrative_quote": "Turning curiosity into evidence.",
            "outcomes_checklist": ["1 qualification", "1 flagship project"],
        },
    }


def _seed_users_and_profile(db_url: str):
    stu_a = "aaaaaaaa-1111-1111-1111-111111111111"
    stu_b = "bbbbbbbb-2222-2222-2222-222222222222"
    couns = "cccccccc-3333-3333-3333-333333333333"
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            for uid, email, name, role, c_st, co_st in [
                (stu_a, "rohan@example.com", "Rohan Test", "student", "verified", None),
                (stu_b, "other@example.com", "Other Student", "student", "verified", None),
                (couns, "couns@example.com", "Counsellor One", "counsellor", "not_required", "approved"),
            ]:
                cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT DO NOTHING", (uid, email))
                cur.execute(
                    "INSERT INTO pb_users (id, email, name, role, is_active, consent_status, counsellor_status) VALUES (%s, %s, %s, %s, true, %s, %s) ON CONFLICT DO NOTHING",
                    (uid, email, name, role, c_st, co_st),
                )
            cur.execute(
                "INSERT INTO pb_counsellor_students (counsellor_id, student_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (couns, stu_a),
            )
            cur.execute(
                'INSERT INTO pb_profiles (student_id, "class", goals, expected_graduation_year, date_of_birth) VALUES (%s, \'Class 11\', %s, 2028, \'2010-05-01\') ON CONFLICT DO NOTHING',
                (stu_a, json.dumps({"intended_major": "Medicine"})),
            )
            if DEFAULT_REFERENCE_HTML.exists():
                seed_opportunity_catalog(conn, DEFAULT_REFERENCE_HTML)
            else:
                cur.execute(
                    "INSERT INTO pb_opportunity_catalog (kind, name, fields, cycle_year, deadline_at, verification_status) VALUES ('competition', 'Past Bio Test', ARRAY['biology'], 2026, '2026-01-10', 'verified')"
                )
            cur.execute(
                "INSERT INTO pb_opportunity_catalog (kind, name, fields, cycle_year, deadline_at, verification_status) VALUES ('summer', 'Bio Past Deadline Summer', ARRAY['biology'], 2026, '2026-02-01', 'verified') RETURNING id"
            )
            past_cat_id = str(cur.fetchone()[0])
    return stu_a, stu_b, couns, past_cat_id


def test_planner_generate_persist_approval_isolation_and_live_dates(client: TestClient, db_url: str, monkeypatch):
    from tests.jwt_helpers import make_test_jwt

    stu_a, stu_b, couns, past_cat_id = _seed_users_and_profile(db_url)
    monkeypatch.setattr("app.llm.planner_graph.call_gemini_json", _mock_planner_llm)

    hdr_a = {"Authorization": f"Bearer {make_test_jwt(stu_a, 'rohan@example.com')}"}
    hdr_b = {"Authorization": f"Bearer {make_test_jwt(stu_b, 'other@example.com')}"}
    hdr_c = {"Authorization": f"Bearer {make_test_jwt(couns, 'couns@example.com')}"}

    # 1. Generate planner via SSE
    gen = client.post(f"/api/students/{stu_a}/planner/generate", headers=hdr_a)
    assert gen.status_code == 200
    assert '"type": "done"' in gen.text

    # 2. Save item decision + scores + pathway decision
    r_item = client.patch(
        f"/api/students/{stu_a}/planner/items/{past_cat_id}",
        headers=hdr_a,
        json={"decision": "Approved by Family", "score_academic": 5, "score_eligibility": 4, "score_affordability": 3, "score_schedule": 5},
    )
    assert r_item.status_code == 200

    r_pw = client.patch(
        f"/api/students/{stu_a}/planner/pathways",
        headers=hdr_a,
        json={"data_science": "Approved by Family"},
    )
    assert r_pw.status_code == 200
    assert r_pw.json()["pathway_decisions"]["data_science"] == "Approved by Family"

    # 3. Student CANNOT self-approve; assigned counsellor CAN (after acknowledging unverified counts)
    assert client.patch(f"/api/students/{stu_a}/planner/approve", headers=hdr_a).status_code == 403
    ok_app = client.patch(
        f"/api/students/{stu_a}/planner/approve",
        json={"acknowledge_unverified": True},
        headers=hdr_c,
    )
    assert ok_app.status_code == 200
    assert ok_app.json()["status"] == "published"
    assert ok_app.json()["approved_by"] == couns

    # 4. Student B AND unassigned counsellor are strictly blocked (403)
    assert client.get(f"/api/students/{stu_a}/planner", headers=hdr_b).status_code == 403
    unassigned = "dddddddd-4444-4444-4444-444444444444"
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT DO NOTHING", (unassigned, "unassigned@example.com"))
            cur.execute(
                "INSERT INTO pb_users (id, email, name, role, is_active, consent_status, counsellor_status) VALUES (%s, %s, 'Unassigned Counsellor', 'counsellor', true, 'not_required', 'approved') ON CONFLICT DO NOTHING",
                (unassigned, "unassigned@example.com"),
            )
    hdr_u = {"Authorization": f"Bearer {make_test_jwt(unassigned, 'unassigned@example.com')}"}
    assert client.get(f"/api/students/{stu_a}/planner", headers=hdr_u).status_code == 403
    assert client.patch(f"/api/students/{stu_a}/planner/approve", headers=hdr_u).status_code == 403

    # 5. Regenerate single tab & confirm decisions/scores + pathway_decisions survive AND past deadline is closed
    gen2 = client.post(f"/api/students/{stu_a}/planner/generate?tab=overview", headers=hdr_a)
    assert gen2.status_code == 200 and '"type": "done"' in gen2.text

    fetched = client.get(f"/api/students/{stu_a}/planner", headers=hdr_a)
    assert fetched.status_code == 200
    data = fetched.json()
    assert data["pathway_decisions"]["data_science"] == "Approved by Family"
    # Closed items must NOT appear in active recommendations or action tracker
    assert all(s["catalog_id"] != past_cat_id for s in data["content"]["summer"])
    assert all("Bio Past Deadline Summer" not in t["milestone"] for t in data["content"]["competitions"]["tracker"])
    # Persisted family decision/score survives in pb_planner_item_states even after item drops out
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT decision, score_academic FROM pb_planner_item_states WHERE student_id = %s AND catalog_id = %s",
                (stu_a, past_cat_id),
            )
            st_row = cur.fetchone()
    assert st_row == ("Approved by Family", 5)


def test_medicine_empty_catalog_triggers_research_and_no_finance_items(client: TestClient, db_url: str, monkeypatch):
    """When catalog has only finance rows, a Medicine student triggers research_gaps and receives ZERO finance items."""
    from tests.jwt_helpers import make_test_jwt

    stu = "eeeeeeee-5555-5555-5555-555555555555"
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, %s)", (stu, "med@example.com"))
            cur.execute(
                "INSERT INTO pb_users (id, email, name, role, is_active, consent_status) VALUES (%s, %s, 'Med Student', 'student', true, 'verified')",
                (stu, "med@example.com"),
            )
            cur.execute(
                'INSERT INTO pb_profiles (student_id, "class", goals, expected_graduation_year) VALUES (%s, \'Class 11\', %s, 2028)',
                (stu, json.dumps({"intended_major": "Medicine"})),
            )
            # Only a finance competition exists in catalog
            cur.execute(
                "INSERT INTO pb_opportunity_catalog (kind, name, fields, cycle_year, verification_status) VALUES ('competition', 'Wharton Investment Competition', ARRAY['finance'], 2027, 'verified')"
            )

    tavily_calls = []

    def fake_tavily(query, settings, deadline_monotonic=None):
        tavily_calls.append(query)
        return [{"url": "https://example.edu/bio-olympiad?utm_source=test", "title": "Bio Olympiad", "content": "Official 2027 biology contest"}]

    def fake_llm(system_prompt, user_payload, settings, prefer_strong=True, **_kw):
        if "Extract real high-school opportunities" in system_prompt:
            kind = user_payload.get("kind")
            return {
                "items": [
                    {
                        "name": f"National Medicine {kind.title()} 2027",
                        "organizer": "Medical Academy",
                        "category": "Medicine",
                        "eligibility": "Grades 9-12 worldwide",
                        "deadline_at": "2027-04-15",
                        "deadline_text": "15 Apr 2027",
                        "why_it_matters": "Builds biomedical depth.",
                        "profile_value": 5,
                        "source_url": "https://example.edu/bio-olympiad?utm_source=test",
                    },
                    {
                        "name": "Wharton Finance Challenge",
                        "organizer": "Finance Group",
                        "category": "Finance",
                        "eligibility": "Grades 9-12",
                        "deadline_text": "TBA",
                        "why_it_matters": "Finance contest.",
                        "profile_value": 4,
                        "source_url": "https://example.edu/bio-olympiad?utm_source=test",
                    },
                ]
            }
        return _mock_planner_llm(system_prompt, user_payload, settings, prefer_strong=prefer_strong)

    monkeypatch.setattr("app.llm.planner_graph.tavily_search", fake_tavily)
    monkeypatch.setattr("app.llm.planner_graph._safe_fetch_text", lambda url, timeout: "Official 2027 biology and medicine opportunity open to grades 9-12.")
    monkeypatch.setattr("app.llm.planner_graph.is_safe_public_url", lambda url: True)
    monkeypatch.setattr("app.llm.planner_graph.call_gemini_json", fake_llm)

    hdr = {"Authorization": f"Bearer {make_test_jwt(stu, 'med@example.com')}"}
    res = client.post(f"/api/students/{stu}/planner/generate", headers=hdr)
    assert res.status_code == 200 and '"type": "done"' in res.text
    assert len(tavily_calls) >= 1, "Expected research_gaps to call Tavily"

    got = client.get(f"/api/students/{stu}/planner", headers=hdr).json()
    all_items = (
        [i for arr in got["content"]["competitions"]["groups"].values() for i in arr]
        + got["content"]["enrichment"]
        + got["content"]["summer"]
    )
    assert len(all_items) >= 1
    for item in all_items:
        assert "finance" not in item["name"].lower(), f"Finance item leaked into Medicine planner: {item['name']}"
        assert "wharton" not in item["name"].lower(), f"Wharton leaked into Medicine planner: {item['name']}"
        if item.get("source_url"):
            assert "utm_source" not in item["source_url"]
