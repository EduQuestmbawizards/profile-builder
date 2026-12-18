import json
import uuid
from datetime import date

from app.config import Settings
from app.llm.deadlines import enrich_and_sort_opportunities
from app.llm.profiler import ProfilerOutput, StructuredProfile, compute_profile_completeness, run_profiler
from app.llm.report_v2_builder import build_report_v2, persist_report_v2_sections
from app.report_v2_schema import validate_p_class_grounding
from tests.conftest import create_auth_user


def test_thin_input_profile_triggers_followup_and_low_completeness(monkeypatch):
    monkeypatch.setattr(
        "app.llm.profiler.call_gemini_json",
        lambda **_kw: {
            "structured_profile": {
                "academic_stage": "Grade 11",
                "grade": "11",
                "signature_themes": ["General academic exploration"],
            },
            "needs_follow_up": False,
            "follow_up_questions": [],
        },
    )
    thin_payload = {"class": "11", "board": "", "marks": {}, "hobbies": [], "achievements": [], "goals": {}, "countries": [], "budget": ""}
    assert compute_profile_completeness(thin_payload) < 50
    out = run_profiler(thin_payload, Settings(gemini_model="gemini-2.5-flash"))
    assert out.structured_profile.is_thin_input is True
    assert out.needs_follow_up is True
    assert len(out.follow_up_questions) >= 1


def test_grounding_and_differentiation_validators():
    good_items = [
        {
            "project_title": "EcoFootball Analytics",
            "profile_link": "interest: football; major: economics; strength: math",
            "why_you": "Combines your varsity football background with quantitative economics.",
        },
        {
            "project_title": "MUN Trade Briefs",
            "profile_link": "activity: MUN Secretary; interest: global policy",
            "why_you": "Builds directly on your two years of MUN leadership.",
        },
        {
            "project_title": "Youth Financial Literacy",
            "profile_link": "interest: stock markets; activity: community tutoring",
            "why_you": "Connects your market observation hobby with community teaching.",
        },
    ]
    assert validate_p_class_grounding(good_items) == []

    too_generic = [
        {"project_title": "Generic 1", "profile_link": "general", "why_you": "Good for students."},
        {"project_title": "Generic 2", "profile_link": "interest: econ", "why_you": "Good for econ."},
        {"project_title": "Specific 3", "profile_link": "interest: econ; activity: MUN", "why_you": "Fits both threads."},
    ]
    errs = validate_p_class_grounding(too_generic)
    assert any(">30%" in e or "generic" in e for e in errs)


def test_eight_diverse_profiles_variation_and_critic_regeneration(db_conn, monkeypatch):
    profiles = [
        ("Econ-Football", ["Economics", "Actuarial Science"], ["Football", "Stock markets", "MUN"]),
        ("CS-AI", ["Computer Science", "AI"], ["Robotics", "Open-source coding", "Chess"]),
        ("Pre-Med", ["Medicine", "Biology"], ["First-aid volunteering", "Biology Olympiad"]),
        ("Film-Arts", ["Film", "Visual Design"], ["Short filmmaking", "Photography"]),
        ("Law-Policy", ["Law", "Public Policy"], ["Debate", "Model UN", "School newspaper"]),
        ("Mech-Eng", ["Mechanical Engineering"], ["CAD prototyping", "3D printing"]),
        ("Fin-Math", ["Finance", "Applied Math"], ["Quantitative trading", "Math club"]),
        ("Env-Sci", ["Environmental Science"], ["Climate club", "Water quality testing"]),
    ]

    critic_calls = {"count": 0}
    regen_calls = {"count": 0}

    def fake_llm(*, system_prompt: str, user_payload: dict, settings: Settings, **_kwargs):
        if "quality critic" in system_prompt.lower():
            critic_calls["count"] += 1
            # Fail project_ideas on pass 1 to verify critic regeneration loop, pass on pass 2
            passed = critic_calls["count"] > 1
            return {
                "scores": {
                    "project_ideas": {
                        "overall": 55 if not passed else 88,
                        "personalisation": 55 if not passed else 90,
                        "field_fit": 60 if not passed else 88,
                        "grade_appropriateness": 80,
                        "feasibility": 80,
                        "non_repetition": 80,
                        "passed": passed,
                        "feedback": "Cite multiple profile threads." if not passed else "Strong.",
                    }
                }
            }
        if "_critic_feedback" in (user_payload.get("profile") or {}):
            regen_calls["count"] += 1

        sp = user_payload.get("structured_profile") or {}
        majors = sp.get("intended_majors") or ["General"]
        interests = sp.get("interests") or ["General"]
        tag = f"{majors[0]} + {interests[0]}"
        if "Project Ideas" in system_prompt:
            return {
                "rows": [
                    {
                        "project_title": f"{tag} Capstone",
                        "description": f"Applied project uniting {tag}.",
                        "first_steps": "Scope dataset and draft 1-page plan.",
                        "expected_output": "Public report and interactive model.",
                        "time_estimate": "4 hrs/week for 6 weeks",
                        "difficulty": "Grade 11 intermediate",
                        "impact_outcome": "Measurable community reach",
                        "how_to_publicize": "Publish on portfolio",
                        "profile_link": f"major: {majors[0]}; interest: {interests[0]}",
                        "why_you": f"Unites your {majors[0]} goal with {interests[0]}.",
                    }
                ]
            }
        if "Article Ideas" in system_prompt:
            return {
                "rows": [
                    {
                        "theme": majors[0],
                        "working_title": f"Why I Explore {tag} as a High Schooler",
                        "article_title": f"Why I Explore {tag} as a High Schooler",
                        "angle": "Personal analytical perspective",
                        "target_venue": "Curieux Academic Journal",
                        "what_it_showcases": "Interdisciplinary depth",
                        "profile_link": f"major: {majors[0]}; interest: {interests[0]}",
                        "why_you": f"Showcases your voice in {tag}.",
                    }
                ]
            }
        return {"summary": f"Focused on {tag}", "rows": []}

    monkeypatch.setattr("app.llm.v2_ideation.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.timeline_builder.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.report_v2_builder.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.v2_critic.call_gemini_json", fake_llm)

    settings = Settings(openai_model="gpt-4o-mini", gemini_model="gemini-2.5-flash")
    seen_payloads: set[str] = set()
    last_rep = None

    for label, majors, interests in profiles:
        critic_calls["count"] = 0
        prof_out = ProfilerOutput(
            structured_profile=StructuredProfile(
                grade="11",
                board="CBSE",
                intended_majors=majors,
                target_fields=majors,
                interests=interests,
                signature_themes=[f"{majors[0]} + {interests[0]}"],
                hours_per_week_available=8,
                target_countries=["India", "USA"],
                budget_band="Under $20k/year",
            )
        )
        rep = build_report_v2(
            conn=None,
            sanitized_profile={"class": "11", "board": "CBSE", "countries": ["India", "USA"], "budget": "Under $20k/year"},
            profiler_output=prof_out,
            field_overview={"theory": label, "scope": label, "careers": majors},
            profile_analysis={"strengths": [label], "gaps": [], "summary": label},
            verified_by_cat={},
            colleges=[],
            roadmap=[],
            settings=settings,
            today=date(2026, 12, 18),
        )
        last_rep = rep
        seen_payloads.add(json.dumps(rep.sections["project_ideas"].payload))
        assert rep.sections["project_ideas"].quality_score["overall"] == 88

    assert len(seen_payloads) == 8
    assert regen_calls["count"] >= 8

    # Verify quality_score persists into pb_report_sections
    s_id = str(uuid.uuid4())
    create_auth_user(db_conn, s_id, "qual@example.com")
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO pb_users (id, role, name, email, consent_status) VALUES (%s, 'student', 'Q', 'qual@example.com', 'verified')",
                (s_id,),
            )
            cur.execute(
                "INSERT INTO pb_reports (student_id, status, requires_review, sections, version, schema_version) VALUES (%s, 'draft', false, '{}'::jsonb, 1, 2) RETURNING id::text",
                (s_id,),
            )
            rep_id = cur.fetchone()["id"]
            persist_report_v2_sections(db_conn, report_id=rep_id, report_v2=last_rep)
            cur.execute(
                "SELECT quality_score FROM pb_report_sections WHERE report_id = %s AND section_id = 'project_ideas'",
                (rep_id,),
            )
            row = cur.fetchone()
            assert row["quality_score"]["overall"] == 88


def test_verified_fit_ranking_and_budget_awareness():
    ref = date(2026, 12, 18)
    items = [
        {
            "name": "Expensive Unrelated Camp",
            "deadline": "March 1, 2027",
            "fee": "$8,500",
            "eligibility": "High school students",
            "summary": "Marine biology camp",
        },
        {
            "name": "Affordable Econ Camp",
            "deadline": "March 15, 2027",
            "fee": "Free",
            "eligibility": "Open worldwide to India high school students",
            "summary": "Economics and finance program",
        },
        {
            "name": "Unrelated Free Camp",
            "deadline": "March 15, 2027",
            "fee": "Free",
            "eligibility": "High school students",
            "summary": "Ceramics workshop",
        },
    ]
    ranked = enrich_and_sort_opportunities(
        items,
        today=ref,
        target_fields=["Economics", "Finance"],
        countries=["India"],
        budget_band="Under $5,000/year",
        scholarship_need="Full scholarship",
        filter_unaffordable=True,
    )
    names = [r["name"] for r in ranked]
    assert "Expensive Unrelated Camp" not in names
    assert names[0] == "Affordable Econ Camp"
    assert ranked[0]["fit_score"] > ranked[1]["fit_score"]
    assert "why_it_fits_you" in ranked[0]
