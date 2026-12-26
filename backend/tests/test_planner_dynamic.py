from app.llm.planner_dynamic import activity_topics, field_tag
from app.llm.planner_graph import _derive_student_fields, choose_pathway_pair


def test_major_drives_pathway_with_whole_words():
    p = {"goals": {"target_major": "Biomedical Engineering", "primary_goal": "Design affordable tools, build communication aids"}}
    assert choose_pathway_pair(p)[0] == "Clinical & Public Health Research"


def test_physics_is_not_cs_and_own_field_is_kept():
    fields = _derive_student_fields({"goals": {"target_major": "Physics"}})
    assert "physics" in fields and "data_science" not in fields
    assert field_tag("Bioacoustics, Wildlife Conservation") == "bioacoustics"


def test_activity_tabs_only_from_filled_data():
    assert activity_topics({"goals": {"sports": "cricket"}, "hobbies": ["debate"]}) == ["Sports Opportunities", "Debate & MUN"]
    assert activity_topics({"goals": {"target_major": "Finance"}}) == []


def test_auto_activity_tab_removed_when_activity_removed_manual_tab_kept(monkeypatch):
    from app.config import Settings
    from app.llm import planner_dynamic as pd
    from app.llm import planner_research as pr

    monkeypatch.setattr(pr, "research_category_with_budget", lambda **_kw: ([], pr.CategoryCheckpoint(category=_kw["category"], status="partial", tier_reached=1, queries_tried=[], items_count=0)))
    existing = [
        {"id": "auto-1", "title": "Sports Opportunities", "topic": "Sports Opportunities", "source": "auto_activity", "items": []},
        {"id": "man-1", "title": "Scholarships", "topic": "Scholarships", "source": "manual", "items": []},
    ]
    # Student removed sports, kept debate -> auto Sports removed, manual Scholarships kept, auto Debate added
    out = pd.build_activity_tabs(
        conn=None,
        profile={"goals": {"sports": "", "target_major": "Finance"}, "hobbies": ["debate"]},
        existing=existing,
        opp_year=2027,
        settings=Settings(dev_api_mode="replay"),
    )
    topics = [t["topic"] for t in out]
    assert "Sports Opportunities" not in topics
    assert "Scholarships" in topics
    assert "Debate & MUN" in topics


def test_activity_tab_shows_research_paused_on_quota_error(monkeypatch):
    from app.config import Settings
    from app.llm import planner_dynamic as pd
    from app.llm import planner_research as pr

    def boom(**_kw):
        raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")

    monkeypatch.setattr(pr, "research_category_with_budget", boom)
    steps = []
    out = pd.build_activity_tabs(
        conn=None,
        profile={"goals": {"sports": "football"}},
        existing=[],
        opp_year=2027,
        settings=Settings(dev_api_mode="replay"),
        on_step=steps.append,
    )
    assert any("Sports Opportunities" in s for s in steps)
    assert len(out) == 1
    assert out[0]["checkpoint"]["status"] == "paused"
    assert "paused" in out[0]["checkpoint"]["paused_reason"].lower()


def test_catalog_row_preserves_confirmed_fields():
    from datetime import date
    from app.llm.planner_graph import _row_to_item

    item = _row_to_item(
        {
            "id": "cat-1",
            "kind": "competition",
            "name": "Alpha Olympiad",
            "category": "Field Competitions",
            "source_url": "https://alpha.org/2027",
            "source_type": "official",
            "verification_status": "auto_checked",
            "confirmed_fields": ["name", "cycle", "eligibility", "deadline"],
            "country_or_online": "Online / Global",
            "financial_aid": "Fee waiver available",
        },
        date(2026, 12, 26),
    )
    assert item.confirmed_fields == ["name", "cycle", "eligibility", "deadline"]
    assert item.country_or_online == "Online / Global"
    assert item.financial_aid == "Fee waiver available"


def test_search_more_keeps_existing_rows_and_searches_again(monkeypatch):
    from datetime import date
    from app.config import Settings
    from app.llm import planner_graph as pg

    searched_kinds = []

    def fake_extract(kind, **_kw):
        searched_kinds.append(kind)
        return [
            {
                "name": "New Competition Found",
                "organizer": "New Org",
                "category": "Field Competitions",
                "eligibility": "Grades 9-12",
                "deadline_text": "May 2027",
                "source_url": "https://neworg.org/comp",
                "_official_text": "New Competition Found 2027 Grades 9-12 May 2027",
            }
        ]

    def fake_llm(system_prompt, user_payload, **_kw):
        if "Overview & Profile" in system_prompt:
            return {
                "strengths": [{"category": c, "bullets": [], "is_empty": True, "suggestion": "Add."} for c in ["Academic Foundation", "Communication & Intellectual Expression", "Sports & Personal Discipline", "Leadership, Collaboration & Service"]],
                "gap_intro": "g", "gaps": [{"number": i, "title": f"G{i}", "body": "b"} for i in range(1, 5)],
                "strategic_opportunity": {"formula": "f", "spike_title": "s", "takeaway_quote": "q", "closing": "c"},
            }
        return {
            "data_science": {"title": "DS", "why_builds_profile": ["a"], "progression_flow": ["a"], "future_facing_bullets": ["a"], "weak_statement": "w", "strong_statement": "s", "strength_bridge": [{"existing_strength": "a", "adds": "b", "resulting_profile": "c"}], "profile_a": "pa", "profile_b": ["pb"], "projects": [{"title": "p", "research_question": "q", "methods_or_variables": ["m"], "demonstrates": "d", "steps": ["s"]}], "platforms": user_payload.get("platforms", []), "narrative_quote": "n", "positioning_flow": ["p"]},
            "ai_ml": {"title": "AI", "why_makes_sense": ["a"], "application_bullets": ["a"], "strength_bridge": [{"existing_strength": "a", "adds": "b", "resulting_profile": "c"}], "weak_framing": "w", "strong_framing": "s", "projects": [{"title": "p", "research_question": "q", "methods_or_variables": ["m"], "demonstrates": "d", "steps": ["s"]}], "comparison": [{"dimension": "d", "data_science": "ds", "ai_ml": "ai"}], "pathway_flow": ["p"], "narrative_quote": "n", "recommended_positioning": "r"},
            "flagship": {"recommendation": "r", "option_1_title": "1", "option_1_body": "b1", "option_2_title": "2", "option_2_body": "b2", "stage_two_flow": ["s"], "spike_mapping": ["m"], "narrative_quote": "n", "outcomes_checklist": ["o"]},
        }

    monkeypatch.setattr(pg, "_extract_catalog_candidates", fake_extract)
    monkeypatch.setattr(pg, "call_gemini_json", fake_llm)

    existing = {
        "competitions": {
            "groups": {
                "Field Competitions": [
                    {
                        "catalog_id": "old-1",
                        "kind": "competition",
                        "name": "Existing Competition",
                        "organizer": "Existing Org",
                        "category": "Field Competitions",
                        "eligibility": "Grades 9-12",
                        "eligibility_status": "eligible",
                        "deadline_text": "Apr 2027",
                        "source_url": "https://existingorg.org/comp",
                        "source_type": "official",
                        "verification_status": "auto_checked",
                        "confirmed_fields": ["name", "cycle", "eligibility", "deadline"],
                    }
                ]
            }
        }
    }
    content = pg.run_planner_pipeline(
        conn=None,
        raw_profile={"class": "Class 11", "goals": {"target_major": "Finance"}},
        student_first_name="Test",
        student_email="t@example.test",
        settings=Settings(dev_api_mode="replay"),
        today=date(2026, 12, 26),
        existing_content=existing,
        tab_only="competitions",
        search_more=True,
    )
    assert searched_kinds == ["competition"]
    all_names = [it.name for grp in content.competitions.groups.values() for it in grp]
    assert "Existing Competition" in all_names
    assert "New Competition Found" in all_names


def test_per_category_tavily_budget_and_strong_fallback_cap_of_3(monkeypatch):
    from app.config import Settings
    from app.llm import planner_graph as pg

    tavily_calls = {"n": 0}
    strong_calls = {"n": 0}

    def fake_tavily(query, _s):
        tavily_calls["n"] += 1
        return [{"url": f"https://example{tavily_calls['n']}.org/item", "title": f"Item {tavily_calls['n']}", "content": "text"}]

    def fake_fetch(url, _t):
        return f"Page text for {url}"

    def fake_llm(prefer_strong=False, **_kw):
        if prefer_strong:
            strong_calls["n"] += 1
        raise RuntimeError("503 Service Unavailable")

    monkeypatch.setattr(pg, "tavily_search", fake_tavily)
    monkeypatch.setattr(pg, "_safe_fetch_text", fake_fetch)
    monkeypatch.setattr(pg, "call_gemini_json", fake_llm)

    # Even with 2 rounds and 5 queries each, hard cap of 4 Tavily calls holds
    # AND strong-model fallback is capped at 3 calls total across batches
    fallback_budget = [3]
    try:
        pg._extract_catalog_candidates(
            kind="competition",
            target_field="Finance",
            settings=Settings(dev_api_mode="replay"),
            max_tavily_calls=4,
            max_pages=15,
            strong_fallback_remaining=fallback_budget,
        )
    except RuntimeError:
        pass
    assert tavily_calls["n"] <= 4
    assert strong_calls["n"] <= 3
    assert fallback_budget[0] >= 0
