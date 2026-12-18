import json
from datetime import date

from app.config import Settings
from app.llm.dossier_researcher import (
    PastEdition,
    compute_expected_window,
    research_dossiers,
    verify_dossier,
)
from app.llm.graph import _safe_roadmap_deadline, _safe_roadmap_fee, dossier_to_verified_opportunity


def test_research_dossiers_grounded_and_tavily_produce_same_schema_and_no_pii(monkeypatch):
    outgoing_payloads: list[str] = []

    monkeypatch.setattr(
        "app.llm.dossier_researcher.is_safe_public_url",
        lambda url: True,
    )

    def fake_llm(system_prompt, user_payload, settings, timeout_override=None):
        outgoing_payloads.append(json.dumps(user_payload))
        if "Suggest 5 to 8" in system_prompt:
            return {"names": ["Wharton Youth Comp", "John Doe Special", "Global Debate Cup"]}
        return {
            "what_it_is": {"value": "Global business competition", "source_url": "https://wharton.upenn.edu/comp"},
            "organizer": {"value": "Wharton", "source_url": "https://wharton.upenn.edu/comp"},
            "format": {"value": "Team pitch", "source_url": "https://wharton.upenn.edu/comp"},
            "official_url": "https://wharton.upenn.edu/comp",
            "past_editions": [
                {"year": 2024, "date": "February 10, 2024", "key_detail": "Finals", "source_url": "https://wharton.upenn.edu/comp"},
                {"year": 2025, "date": "February 14, 2025", "key_detail": "Finals", "source_url": "https://wharton.upenn.edu/comp"},
            ],
            "next_edition": {"status": "not_announced_yet", "window": "Not found, check official page", "source_url": "https://wharton.upenn.edu/comp"},
            "deadline": {"value": "2027-02-15", "source_url": "https://wharton.upenn.edu/comp"},
            "fee": {"value": "Free", "source_url": "https://wharton.upenn.edu/comp"},
            "eligibility": {
                "status": "stated",
                "summary": "Open to Grade 11 international students",
                "eligible_grades": [11],
                "eligible_countries": ["International"],
                "source_url": "https://wharton.upenn.edu/comp",
            },
            "relevance_reason": "Fits your Management interest.",
            "profile_building_value": "Strong international credential.",
        }

    page_text = (
        "Global business competition by Wharton. Team pitch. "
        "Past editions: February 10, 2024 and February 14, 2025. "
        "Deadline: 2027-02-15. Fee: Free. Open to Grade 11 international students."
    )

    def fake_grounded_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        import json as _json

        outgoing_payloads.append(_json.dumps(json))

        class Resp:
            status_code = 200

            def json(self):
                return {
                    "output": [
                        {
                            "type": "web_search_call",
                            "action": {"sources": [{"url": "https://wharton.upenn.edu/comp"}]},
                        },
                        {
                            "type": "message",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": _json.dumps(fake_llm("", {}, None)),
                                    "annotations": [
                                        {"type": "url_citation", "url": "https://wharton.upenn.edu/comp"}
                                    ],
                                }
                            ],
                        },
                    ]
                }

        return Resp()

    monkeypatch.setattr("app.llm.dossier_researcher.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.dossier_researcher.httpx.post", fake_grounded_post)
    monkeypatch.setattr("app.llm.dossier_researcher._safe_fetch_text", lambda url, t: page_text)
    monkeypatch.setattr(
        "app.llm.dossier_researcher.tavily_search",
        lambda q, s, deadline_monotonic=None: outgoing_payloads.append(q)
        or [{"url": "https://wharton.upenn.edu/comp", "title": "Wharton", "content": "..."}],
    )
    monkeypatch.setattr(
        "app.llm.dossier_researcher.firecrawl_scrape",
        lambda u, s, deadline_monotonic=None: outgoing_payloads.append(u) or (True, page_text),
    )

    student_ctx = {
        "class": "Grade 11",
        "countries": ["India"],
        "interests": ["Management", "Entrepreneurship"],
        "goals": "Study abroad",
    }

    res_grounded = research_dossiers(
        categories=["competitions"],
        student_context=student_ctx,
        settings=Settings(research_approach="grounded", openai_api_key="sk-test", openai_model="gpt-4o-mini"),
        pii_names=["John Doe", "Meera Doe"],
        pii_emails=["john@example.com"],
    )
    res_tavily = research_dossiers(
        categories=["competitions"],
        student_context=student_ctx,
        settings=Settings(research_approach="tavily", tavily_api_key="tvly-test", firecrawl_api_key="fc-test"),
        pii_names=["John Doe", "Meera Doe"],
        pii_emails=["john@example.com"],
    )

    assert len(res_grounded) == 3
    assert len(res_tavily) == 3
    assert set(res_grounded[0].model_dump().keys()) == set(res_tavily[0].model_dump().keys())
    opp = dossier_to_verified_opportunity(res_tavily[0])
    assert opp.dossier is not None

    joined_out = "\n".join(outgoing_payloads).lower()
    assert "john doe" not in joined_out
    assert "meera doe" not in joined_out
    assert "john@example.com" not in joined_out


def test_dossier_verification_keeps_item_on_missing_date_fee_and_drops_only_restricted_or_dead():
    student_ctx = {"class": "Grade 11", "countries": ["India"]}

    # Unverified date & fee -> KEPT with "Not found, check official page"
    kept = verify_dossier(
        category="competitions",
        name="Unannounced Comp",
        raw={
            "official_url": "https://comp.example.edu",
            "what_it_is": {"value": "Case competition", "source_url": "https://comp.example.edu"},
            "deadline": {"value": "2027-09-09", "source_url": "https://comp.example.edu"},
            "fee": {"value": "$999", "source_url": "https://comp.example.edu"},
            "eligibility": {"status": "not_stated", "summary": "Not found, check official page", "source_url": "https://comp.example.edu"},
        },
        allowed_urls={"https://comp.example.edu"},
        fetched_pages={"https://comp.example.edu": "Case competition overview without dates or fees."},
        student_context=student_ctx,
    )
    assert kept is not None
    assert kept.deadline.value == "Not found, check official page"
    assert kept.fee.value == "Not found, check official page"

    # Restricted to UK-only -> dropped
    restricted = verify_dossier(
        category="competitions",
        name="UK Only Comp",
        raw={
            "official_url": "https://uk.example.ac.uk",
            "eligibility": {
                "status": "restricted",
                "summary": "UK-only schools",
                "eligible_countries": ["UK"],
                "source_url": "https://uk.example.ac.uk",
            },
        },
        allowed_urls={"https://uk.example.ac.uk"},
        fetched_pages={"https://uk.example.ac.uk": "UK-only schools."},
        student_context=student_ctx,
    )
    assert restricted is None

    # Dead/no allowed URLs -> dropped
    dead = verify_dossier(
        category="competitions",
        name="Dead Comp",
        raw={},
        allowed_urls=set(),
        fetched_pages={},
        student_context=student_ctx,
    )
    assert dead is None


def test_expected_window_computed_from_two_past_dates_and_never_shown_as_deadline():
    two_dates = [
        PastEdition(year=2024, date="March 12, 2024", source_url="https://x.edu"),
        PastEdition(year=2025, date="March 18, 2025", source_url="https://x.edu"),
    ]
    win = compute_expected_window(two_dates, today=date(2026, 12, 18))
    assert win is not None
    assert win.startswith("Expected, not announced")
    assert "March 2027" in win

    dossier = verify_dossier(
        category="summer_programs",
        name="Summer Program",
        raw={
            "official_url": "https://x.edu",
            "past_editions": [e.model_dump() for e in two_dates],
            "next_edition": {"status": "not_announced_yet", "window": "Not found, check official page", "source_url": "https://x.edu"},
            "deadline": {"value": "Not found, check official page", "source_url": "https://x.edu"},
            "eligibility": {"status": "stated", "summary": "International", "eligible_countries": ["International"], "source_url": "https://x.edu"},
        },
        allowed_urls={"https://x.edu"},
        fetched_pages={"https://x.edu": "Past dates: March 12, 2024 and March 18, 2025."},
        student_context={"class": "Grade 11", "countries": ["India"]},
        today=date(2026, 12, 18),
    )
    assert dossier is not None
    assert dossier.next_edition.status == "expected"
    assert dossier.next_edition.window.startswith("Expected, not announced")
    assert dossier.deadline.value == "Not found, check official page"

    # Fewer than 2 past dates -> not_announced_yet
    one_date_dossier = verify_dossier(
        category="summer_programs",
        name="One Date Program",
        raw={
            "official_url": "https://x.edu",
            "past_editions": [{"year": 2025, "date": "March 18, 2025", "source_url": "https://x.edu"}],
            "eligibility": {"status": "not_stated", "summary": "Not found, check official page", "source_url": "https://x.edu"},
        },
        allowed_urls={"https://x.edu"},
        fetched_pages={"https://x.edu": "March 18, 2025."},
        student_context={"class": "Grade 11", "countries": ["India"]},
        today=date(2026, 12, 18),
    )
    assert one_date_dossier is not None
    assert one_date_dossier.next_edition.status == "not_announced_yet"

    # Roadmap guards
    assert _safe_roadmap_deadline("Expected, not announced (~March 2027)") is None
    assert _safe_roadmap_deadline("Not found, check official page") is None
    assert _safe_roadmap_deadline("2027-02-15") == "2027-02-15"
    assert _safe_roadmap_fee("Not found, check official page") is None
    assert _safe_roadmap_fee("Free") == "Free"
