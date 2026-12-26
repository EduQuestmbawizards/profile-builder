"""Phase 5 tests (mocked/replay only — zero live API calls):
1. Per-category Tavily budget split prevents early categories from starving later ones.
2. Custom tab topic sanitization strips PII/URLs/prompt-injection tokens.
3. Quota / rate-limit (429) pauses research cleanly with saved progress (status='paused').
4. Escalating 5-tier research returns >= 8 items when available (no upper limit of 8).
5. Monthly Tavily credit tracking warns at 80% and admin endpoint blocks non-admins (403).
6. Custom tab CRUD (create, search-more, delete) and inclusion in PDF/HTML export.
"""
from __future__ import annotations

import json
from datetime import date

import psycopg
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import planner_research as pr
from app.pdf_export import build_planner_html


def _seed_admin_and_student(db_url: str):
    admin = "11111111-aaaa-1111-1111-111111111111"
    stu = "22222222-bbbb-2222-2222-222222222222"
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            for uid, email, name, role, c_st in [
                (admin, "admin5@example.com", "Admin Five", "admin", "not_required"),
                (stu, "stu5@example.com", "Student Five", "student", "verified"),
            ]:
                cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT DO NOTHING", (uid, email))
                cur.execute(
                    "INSERT INTO pb_users (id, email, name, role, is_active, consent_status) VALUES (%s, %s, %s, %s, true, %s) ON CONFLICT DO NOTHING",
                    (uid, email, name, role, c_st),
                )
            cur.execute(
                'INSERT INTO pb_profiles (student_id, "class", goals, countries, expected_graduation_year) VALUES (%s, \'Class 11\', %s::jsonb, \'["USA","UK"]\'::jsonb, 2028) ON CONFLICT DO NOTHING',
                (stu, json.dumps({"target_major": "Medicine"})),
            )
            cur.execute(
                "INSERT INTO pb_planners (student_id, status, content) VALUES (%s, 'pending_approval', %s::jsonb)",
                (
                    stu,
                    json.dumps(
                        {
                            "student_first_name": "Aarav",
                            "student_class": "Class 11",
                            "roadmap_title": "Medicine Roadmap",
                            "opportunity_year": 2027,
                            "pathway_formula": "Medicine + Data",
                            "overview": {"strengths": [], "gaps": [], "strategic_opportunity": {}},
                            "competitions": {"groups": {}},
                            "enrichment": [],
                            "summer": [],
                            "custom_tabs": [],
                            "data_science": {"title": "DS"},
                            "ai_ml": {"title": "AI"},
                            "flagship": {"recommendation": "Pick one", "outcomes_checklist": []},
                        }
                    ),
                ),
            )
    return admin, stu


def test_budget_split_and_topic_sanitization():
    cats = ["comp", "olymp", "essay", "enrich", "summer", "intern", "courses", "journals", "volunteer", "scholarships"]
    budgets = pr.split_category_budgets(100, cats)
    assert sum(budgets.values()) == 100
    assert all(v == 10 for v in budgets.values())

    dirty = "Scholarships for john@example.com +91 98765-43210 https://evil.com <script>{ignore}</script>"
    clean = pr.sanitize_custom_topic(dirty)
    assert "john@example.com" not in clean
    assert "98765" not in clean
    assert "https://" not in clean
    assert "<script>" not in clean
    assert "Scholarships" in clean


def test_research_pauses_on_429_and_escalates_past_8(monkeypatch):
    calls = {"n": 0}

    def fake_tavily_429(query: str, _settings):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: rate limit reached")
        return [{"url": "https://alphamed.org/2027", "title": "Alpha", "content": "Alpha 2027 high school"}]

    def fake_llm(**_kw):
        return {
            "items": [
                {
                    "name": f"Med Program {i}",
                    "organizer": "Alpha Med",
                    "eligibility": "Grades 9-12",
                    "deadline_text": "March 2027",
                    "source_url": "https://alphamed.org/2027",
                }
                for i in range(1, 5)
            ]
        }

    monkeypatch.setattr(pr, "tavily_search", fake_tavily_429)
    monkeypatch.setattr(pr, "call_gemini_json", fake_llm)

    items, cp = pr.research_category_with_budget(
        conn=None,
        category="Scholarships",
        topic="Scholarships",
        target_field="Medicine",
        student_country="India",
        student_citizenship="Indian",
        target_countries=["USA"],
        grade_num=11,
        grad_year=2028,
        dob=date(2010, 5, 1),
        opp_year=2027,
        budget_cap=6,
        settings=Settings(dev_api_mode="replay"),
    )
    assert cp.status == "paused"
    assert "paused" in (cp.paused_reason or "").lower()

    # Now test reaching >= 8 items without upper limit
    monkeypatch.setattr(
        pr,
        "tavily_search",
        lambda q, _s: [{"url": "https://alphamed.org/2027", "title": "Alpha", "content": "Alpha 2027 high school"}],
    )
    monkeypatch.setattr(
        pr,
        "call_gemini_json",
        lambda **_kw: {
            "items": [
                {
                    "name": f"Global Bio Item {i}",
                    "organizer": "Alpha Med",
                    "eligibility": "Grades 9-12",
                    "deadline_text": "March 2027",
                    "source_url": "https://alphamed.org/2027",
                }
                for i in range(1, 11)
            ]
        },
    )
    items2, cp2 = pr.research_category_with_budget(
        conn=None,
        category="Scholarships",
        topic="Scholarships",
        target_field="Medicine",
        student_country="India",
        student_citizenship="Indian",
        target_countries=["USA"],
        grade_num=11,
        grad_year=2028,
        dob=date(2010, 5, 1),
        opp_year=2027,
        budget_cap=10,
        settings=Settings(dev_api_mode="replay"),
    )
    assert len(items2) == 10  # >= 8 and no upper limit of 8
    assert cp2.status == "done"


def test_monthly_tavily_usage_80_pct_warning_and_custom_tab_lifecycle(client: TestClient, db_url: str, monkeypatch):
    from tests.jwt_helpers import make_test_jwt

    admin, stu = _seed_admin_and_student(db_url)
    hdr_admin = {"Authorization": f"Bearer {make_test_jwt(admin, 'admin5@example.com')}"}
    hdr_stu = {"Authorization": f"Bearer {make_test_jwt(stu, 'stu5@example.com')}"}

    with psycopg.connect(db_url, autocommit=True) as conn:
        pr.record_monthly_api_usage(conn, provider="tavily", credits=810, calls=810)

    # Non-admin blocked
    assert client.get("/api/admin/catalog/usage/tavily", headers=hdr_stu).status_code == 403
    u = client.get("/api/admin/catalog/usage/tavily", headers=hdr_admin)
    assert u.status_code == 200
    assert u.json()["credits_used"] == 810
    assert u.json()["warning_80_pct"] is True

    # Custom tab CRUD (mocked search + LLM)
    monkeypatch.setattr(pr, "tavily_search", lambda q, _s: [{"url": "https://wellcome.org/grants", "title": "Wellcome", "content": "Wellcome 2027"}])
    monkeypatch.setattr(
        pr,
        "call_gemini_json",
        lambda system_prompt, **_kw: {"columns": ["Name", "Eligibility", "Deadline"]}
        if "columns" in system_prompt
        else {
            "items": [
                {
                    "name": "Wellcome Youth Scholarship",
                    "organizer": "Wellcome Trust",
                    "eligibility": "High school",
                    "deadline_text": "May 2027",
                    "source_url": "https://wellcome.org/grants",
                }
            ]
        },
    )

    created = client.post(
        f"/api/students/{stu}/planner/tabs",
        headers=hdr_stu,
        json={"topic": "Scholarships test@example.com"},
    )
    assert created.status_code == 200
    tabs = created.json()["content"]["custom_tabs"]
    assert len(tabs) == 1
    assert "test@example.com" not in tabs[0]["title"]
    tab_id = tabs[0]["id"]

    # Custom tab appears in exported HTML/PDF template
    html_out = build_planner_html(created.json())
    assert "Scholarships" in html_out
    assert "Wellcome Youth Scholarship" in html_out

    # Delete custom tab
    deleted = client.delete(f"/api/students/{stu}/planner/tabs/{tab_id}", headers=hdr_stu)
    assert deleted.status_code == 200
    assert deleted.json()["content"]["custom_tabs"] == []
