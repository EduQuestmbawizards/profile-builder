import json
import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.llm.researcher import CandidateOpportunity
from app.llm.verifier import verify_candidates
from tests.conftest import create_auth_user, make_jwt


def _uid() -> str:
    return str(uuid.uuid4())


def _sample_profile(grade: str = "Grade 10", countries: list[str] | None = None) -> dict:
    return {
        "class_name": grade,
        "board": "CBSE",
        "marks": {"Math": "94", "Science": "91"},
        "hobbies": ["Robotics", "Coding"],
        "achievements": ["School coding club lead"],
        "goals": {"primary_goal": "Build AI applications", "target_major": "Computer Science"},
        "countries": countries or ["India"],
        "budget": "Under $20k/year",
        "onboarding_step": 6,
        "is_complete": True,
    }


def _valid_candidate(**overrides) -> CandidateOpportunity:
    future = (date.today() + timedelta(days=45)).isoformat()
    base = {
        "category": "competitions",
        "name": "Valid National Olympiad",
        "source_url": "https://official.example.org/olympiad",
        "deadline": future,
        "fee": "Not announced / not found",
        "eligibility_summary": "Open to Grade 9-12 students in India",
        "eligible_grades": [9, 10, 11, 12],
        "eligible_countries": ["India"],
        "summary": "Annual CS olympiad.",
        "supporting_quote": f"Open to Grade 9-12 students in India. Deadline: {future}.",
        "is_reachable": True,
        "page_content": f"Valid National Olympiad. Open to Grade 9-12 students in India. Deadline: {future}.",
    }
    base.update(overrides)
    return CandidateOpportunity(**base)


def test_verifier_excludes_expired_deadline():
    past = (date.today() - timedelta(days=10)).isoformat()
    expired = _valid_candidate(name="Expired Comp", deadline=past)
    valid = _valid_candidate(name="Active Comp")

    verified = verify_candidates([expired, valid], student_profile=_sample_profile())
    names = [v.name for v in verified]
    assert names == ["Active Comp"]


def test_verifier_excludes_dead_link():
    dead = _valid_candidate(
        name="Dead Link Comp",
        source_url="https://dead.example.org/404",
        is_reachable=False,
    )
    valid = _valid_candidate(name="Live Link Comp")

    verified = verify_candidates([dead, valid], student_profile=_sample_profile())
    names = [v.name for v in verified]
    assert names == ["Live Link Comp"]


def test_verifier_excludes_missing_source():
    no_source = _valid_candidate(name="Missing Source Comp", source_url="")
    bad_scheme = _valid_candidate(name="Relative Source Comp", source_url="/local/path")
    valid = _valid_candidate(name="Valid Source Comp")

    verified = verify_candidates([no_source, bad_scheme, valid], student_profile=_sample_profile())
    names = [v.name for v in verified]
    assert names == ["Valid Source Comp"]


def test_verifier_excludes_ineligible_student():
    wrong_grade = _valid_candidate(
        name="Grade 12 Only Comp",
        eligible_grades=[12],
        eligible_countries=["India"],
    )
    wrong_country = _valid_candidate(
        name="USA Citizens Only Comp",
        eligible_grades=[10],
        eligible_countries=["USA"],
    )
    valid = _valid_candidate(name="Eligible Grade 10 India Comp")

    verified = verify_candidates(
        [wrong_grade, wrong_country, valid],
        student_profile=_sample_profile(grade="Grade 10", countries=["India"]),
    )
    names = [v.name for v in verified]
    assert names == ["Eligible Grade 10 India Comp"]


def test_end_to_end_langgraph_pipeline_fills_all_8_sections_and_excludes_all_four_violations(
    db_conn, client: TestClient, monkeypatch
):
    s_id = _uid()
    create_auth_user(db_conn, s_id, "phase3_student@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'phase3_student@example.com')}"}
    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Rohan Verma", "is_minor": False},
        headers=headers,
    )
    client.put(
        f"/api/students/{s_id}/profile",
        json=_sample_profile(grade="Grade 10", countries=["India"]),
        headers=headers,
    )

    future_deadline = (date.today() + timedelta(days=60)).isoformat()
    past_deadline = (date.today() - timedelta(days=30)).isoformat()

    def fake_tavily(query, settings, deadline_monotonic=None):
        if "competition" in query.lower():
            return [
                {"url": "https://valid-comp.example.org", "title": "Valid Comp", "content": "..."},
                {"url": "https://expired-comp.example.org", "title": "Expired Comp", "content": "..."},
            ]
        if "internship" in query.lower():
            return [
                {"url": "https://dead-intern.example.org/404", "title": "Dead Intern", "content": "..."},
            ]
        if "college" in query.lower():
            return [
                {"url": "https://valid-college.example.edu", "title": "IIIT Example", "content": "..."},
            ]
        return [
            {"url": "https://ineligible-prog.example.org", "title": "Grade 12 USA Prog", "content": "..."},
        ]

    def fake_firecrawl(url, settings):
        if "dead-intern" in url:
            return False, ""
        if "valid-comp" in url:
            return True, f"National CS Olympiad for Grade 10 students in India. Deadline {future_deadline}."
        if "expired-comp" in url:
            return True, f"Old Hackathon 2024. Deadline {past_deadline}."
        if "valid-college" in url:
            return True, "IIIT Example Undergraduate B.Tech CS in India. 2027 admissions open to India applicants. Merit scholarship available."
        if "ineligible-prog" in url:
            return True, "Senior USA Research Camp strictly for Grade 12 students in USA."
        return False, ""

    captured_extraction_prompts: list[str] = []

    def fake_llm(system_prompt: str, user_payload: dict, settings, timeout_override=None):
        if "Profiler agent" in system_prompt:
            return {
                "structured_profile": {
                    "academic_stage": "Grade 10",
                    "board": "CBSE",
                    "academic_focus": ["Math", "Science"],
                    "interests": ["Robotics", "Coding"],
                    "achievements_summary": ["Coding club"],
                    "target_fields": ["Computer Science"],
                    "target_countries": ["India"],
                    "budget_band": "Under $20k/year",
                },
                "needs_follow_up": False,
                "follow_up_questions": [],
            }
        if "Planner agent" in system_prompt:
            return {
                "queries": [
                    {"category": "competitions", "query": "computer science competition India high school"},
                    {"category": "internships", "query": "high school coding internship India"},
                    {"category": "summer_programs", "query": "CS summer program high school"},
                    {"category": "colleges", "query": "computer science college scholarship India"},
                ]
            }
        if "Researcher extraction agent" in system_prompt:
            captured_extraction_prompts.append(json.dumps(user_payload))
            url = user_payload["source_url"]
            if "valid-comp" in url:
                return {
                    "items": [
                        {
                            "name": "National CS Olympiad",
                            "deadline": future_deadline,
                            "fee": "Not announced / not found",
                            "eligibility_summary": "Grade 10 students in India",
                            "eligible_grades": [10, 11, 12],
                            "eligible_countries": ["India"],
                            "summary": "Verified national olympiad.",
                            "supporting_quote": f"National CS Olympiad for Grade 10 students in India. Deadline {future_deadline}.",
                        },
                        {
                            "name": "Unverified Missing Source Item",
                            "deadline": future_deadline,
                            "fee": "Free",
                            "eligibility_summary": "All",
                            "eligible_grades": [10],
                            "eligible_countries": ["India"],
                            "summary": "Should be dropped if source missing",
                            "supporting_quote": "NOT_IN_PAGE_TEXT_FABRICATED",
                        },
                    ]
                }
            if "expired-comp" in url:
                return {
                    "items": [
                        {
                            "name": "Old Hackathon 2024",
                            "deadline": past_deadline,
                            "fee": "Free",
                            "eligibility_summary": "All students",
                            "eligible_grades": [10],
                            "eligible_countries": ["India"],
                            "summary": "Expired competition.",
                            "supporting_quote": "Old Hackathon 2024",
                        }
                    ]
                }
            if "valid-college" in url:
                return {
                    "items": [
                        {
                            "name": "IIIT Example",
                            "deadline": "Not announced / not found",
                            "fee": "Not announced / not found",
                            "eligibility_summary": "India applicants",
                            "eligible_grades": [10, 11, 12],
                            "eligible_countries": ["India"],
                            "summary": "Merit scholarship available.",
                            "supporting_quote": "IIIT Example Undergraduate B.Tech CS in India. 2027 admissions open to India applicants.",
                        }
                    ]
                }
            if "ineligible-prog" in url:
                return {
                    "items": [
                        {
                            "name": "Senior USA Research Camp",
                            "deadline": future_deadline,
                            "fee": "Free",
                            "eligibility_summary": "Grade 12 USA only",
                            "eligible_grades": [12],
                            "eligible_countries": ["USA"],
                            "summary": "Ineligible for Grade 10 India.",
                            "supporting_quote": "Senior USA Research Camp strictly for Grade 12 students in USA",
                        }
                    ]
                }
            return {"items": []}

        if "Field Overview" in system_prompt:
            return {
                "title": "Field Overview",
                "theory": "CS covers algorithms and systems.",
                "scope": "Strong global demand.",
                "careers": ["Software Engineer", "ML Engineer"],
            }
        if "Profile Analysis" in system_prompt:
            return {
                "title": "Profile Analysis",
                "strengths": ["Strong Math & Science"],
                "gaps": ["Build portfolio projects"],
                "summary": "Promising Grade 10 profile.",
            }
        if "Colleges and Roadmap" in system_prompt:
            return {
                "colleges": [
                    {
                        "tier": "target",
                        "name": "IIIT Example",
                        "scholarships": ["Merit Scholarship"],
                        "source_url": "https://valid-college.example.edu",
                        "verified_on": date.today().isoformat(),
                        "notes": "Strong CS program.",
                    },
                    {
                        "tier": "dream",
                        "name": "Invented Hallucinated University",
                        "scholarships": [],
                        "source_url": "https://invented.example.com",
                        "verified_on": date.today().isoformat(),
                        "notes": "Should be stripped by writer guard!",
                    },
                ],
                "roadmap": [
                    {
                        "month": "Month 1",
                        "step": "Register for National CS Olympiad",
                        "how_to_achieve": "Practice algorithmic problems weekly.",
                        "source_url": "https://valid-comp.example.org",
                        "verified_on": date.today().isoformat(),
                    }
                ],
            }
        raise AssertionError(f"Unexpected prompt: {system_prompt[:80]}")

    monkeypatch.setattr("app.llm.researcher.tavily_search", fake_tavily)
    monkeypatch.setattr("app.llm.researcher.firecrawl_scrape", fake_firecrawl)
    monkeypatch.setattr("app.llm.profiler.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.planner.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.researcher.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.report_writer.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.graph.call_gemini_json", fake_llm)

    res = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)
    assert res.status_code == 200
    assert '"type": "done"' in res.text

    reports = client.get(f"/api/students/{s_id}/reports", headers=headers).json()
    assert len(reports) == 1
    sections = reports[0]["sections"]

    # All 8 report sections present
    assert set(sections.keys()) == {
        "field_overview",
        "profile_analysis",
        "competitions",
        "internships",
        "summer_programs",
        "projects_and_research",
        "colleges",
        "roadmap",
    }

    # Valid verified items present with source_url & verified_on
    assert len(sections["competitions"]) == 1
    assert sections["competitions"][0]["name"] == "National CS Olympiad"
    assert sections["competitions"][0]["source_url"] == "https://valid-comp.example.org"
    assert sections["competitions"][0]["verified_on"] == date.today().isoformat()

    assert len(sections["colleges"]) == 1
    assert sections["colleges"][0]["name"] == "IIIT Example"

    # All 4 violations + hallucinated college excluded from the report
    serialized = json.dumps(sections)
    assert "Old Hackathon 2024" not in serialized
    assert "dead-intern.example.org" not in serialized
    assert "Unverified Missing Source Item" not in serialized
    assert "Senior USA Research Camp" not in serialized
    assert "Invented Hallucinated University" not in serialized

    # Prompt injection defense: scraped content wrapped in <scraped_page_data>
    assert len(captured_extraction_prompts) > 0
    for payload_str in captured_extraction_prompts:
        assert "<scraped_page_data>" in payload_str


def test_verifier_excludes_unsupported_page_quote():
    unsupported = _valid_candidate(
        name="Unsupported Quote Comp",
        supporting_quote="This exact claim does not exist anywhere on the fetched page.",
        page_content="Completely unrelated page text about gardening and weather.",
    )
    valid = _valid_candidate(name="Supported Quote Comp")

    verified = verify_candidates([unsupported, valid], student_profile=_sample_profile())
    assert [v.name for v in verified] == ["Supported Quote Comp"]


def test_ssrf_blocks_private_loopback_link_local_and_metadata_urls(monkeypatch):
    from app.llm.researcher import is_safe_public_url

    assert is_safe_public_url("http://127.0.0.1/admin") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_public_url("http://metadata.google.internal/computeMetadata/v1/") is False
    assert is_safe_public_url("http://10.0.0.5/internal") is False
    assert is_safe_public_url("file:///etc/passwd") is False

    # Public IP resolution succeeds
    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    assert is_safe_public_url("https://example.org/olympiad") is True


def test_slow_full_job_beyond_75s_blocks_second_generate_and_cas_discards_non_running_job(
    db_conn, client: TestClient, monkeypatch
):
    from app.config import get_settings

    s_id = _uid()
    create_auth_user(db_conn, s_id, "slow_full@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'slow_full@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "SlowFull"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_sample_profile(), headers=headers)

    # Seed an active full job updated 120s ago (> 75s basic timeout, < 360s full timeout)
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pb_report_jobs (student_id, triggered_by, status, current_step, updated_at)
                VALUES (%s, %s, 'running', 'Researching live opportunities', now() - interval '120 seconds')
                """,
                (s_id, s_id),
            )

    monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "0")
    get_settings.cache_clear()
    try:
        # Second generate request must NOT mark the 120s-old full job stale; gets 409
        second = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)
        assert second.status_code == 409
    finally:
        monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "30")
        get_settings.cache_clear()

    # Now test CAS: if a running job is flipped to 'failed' mid-flight, pipeline discards report
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("DELETE FROM pb_report_jobs WHERE student_id = %s", (s_id,))

    def flip_job_midflight(*args, **kwargs):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute("UPDATE pb_report_jobs SET status = 'failed' WHERE student_id = %s", (s_id,))
        return _valid_candidate()

    def fake_langgraph(**kwargs):
        flip_job_midflight()
        from app.llm.graph import FullReportSections
        from app.llm.report_writer import FieldOverviewSection, ProfileAnalysisSection

        return FullReportSections(
            field_overview=FieldOverviewSection(theory="T", scope="S", careers=["C"]),
            profile_analysis=ProfileAnalysisSection(strengths=["S"], gaps=["G"], summary="Sum"),
        )

    monkeypatch.setattr("app.routers.students.run_phase3_langgraph", fake_langgraph)
    monkeypatch.setattr(
        "app.routers.students.run_profiler",
        lambda *a, **kw: __import__("app.llm.profiler", fromlist=["ProfilerOutput"]).ProfilerOutput(
            structured_profile={"academic_stage": "10"}
        ),
    )

    monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "0")
    get_settings.cache_clear()
    try:
        cas_res = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)
        assert cas_res.status_code == 200
        assert "Report generation failed. Please retry." in cas_res.text
        with db_conn.cursor() as cur:
            cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
            assert cur.fetchall() == []
    finally:
        monkeypatch.setenv("REPORT_RATE_LIMIT_COOLDOWN_SECONDS", "30")
        get_settings.cache_clear()


def test_writer_drops_invented_url_and_roadmap_unlinked_item_has_no_deadline_or_fee(
    monkeypatch,
):
    from app.config import Settings
    from app.llm.graph import run_phase3_langgraph
    from app.llm.profiler import ProfilerOutput

    future = (date.today() + timedelta(days=30)).isoformat()
    verified_comp = _valid_candidate(
        name="Verified Comp",
        source_url="https://verified.example.org/comp",
        deadline=future,
        fee="$25",
        supporting_quote=f"Open to Grade 9-12 students in India. Deadline: {future}. Fee: $25.",
        page_content=f"Verified Comp. Open to Grade 9-12 students in India. Deadline: {future}. Fee: $25.",
    )

    monkeypatch.setattr("app.llm.graph.run_planner", lambda **kw: __import__("app.llm.planner", fromlist=["PlannerOutput"]).PlannerOutput(queries=[]))
    monkeypatch.setattr("app.llm.graph.run_researcher", lambda **kw: [verified_comp])
    monkeypatch.setattr(
        "app.llm.report_writer.call_gemini_json",
        lambda system_prompt, user_payload, settings: (
            {"title": "Field Overview", "theory": "T", "scope": "S", "careers": ["C"]}
            if "Field Overview" in system_prompt
            else {"title": "Profile Analysis", "strengths": ["S"], "gaps": ["G"], "summary": "Sum"}
        ),
    )
    monkeypatch.setattr(
        "app.llm.graph.call_gemini_json",
        lambda system_prompt, user_payload, settings: {
            "colleges": [
                {
                    "tier": "dream",
                    "name": "Invented College",
                    "scholarships": [],
                    "source_url": "https://invented-url.example.com",
                    "verified_on": date.today().isoformat(),
                }
            ],
            "roadmap": [
                {
                    "month": "Month 1",
                    "step": "Join Verified Comp",
                    "how_to_achieve": "Prepare weekly",
                    "source_url": "https://verified.example.org/comp",
                    "deadline": "2099-01-01",
                    "fee": "$999",
                },
                {
                    "month": "Month 2",
                    "step": "Build personal project",
                    "how_to_achieve": "Code a portfolio app",
                    "source_url": "https://invented-roadmap.example.com",
                    "deadline": "2026-12-31",
                    "fee": "$500",
                },
            ],
        },
    )

    sections = run_phase3_langgraph(
        sanitized_profile=_sample_profile(),
        profiler_output=ProfilerOutput(structured_profile={"academic_stage": "10"}),
        settings=Settings(gemini_api_key="test"),
    )

    assert sections.colleges == []
    assert len(sections.roadmap) == 2
    # Linked item keeps verified deadline/fee from Verifier, not hallucinated values
    assert sections.roadmap[0].source_url == "https://verified.example.org/comp"
    assert sections.roadmap[0].deadline == future
    assert sections.roadmap[0].fee == "$25"
    # Unlinked item drops invented URL and has deadline=None, fee=None
    assert sections.roadmap[1].source_url is None
    assert sections.roadmap[1].deadline is None
    assert sections.roadmap[1].fee is None


def test_tavily_and_firecrawl_outgoing_payloads_contain_no_pii(monkeypatch):
    from app.config import Settings
    from app.llm.planner import PlannedQuery, run_planner
    from app.llm.profiler import ProfilerOutput
    from app.llm.researcher import run_researcher
    from app.llm.sanitizer import sanitize_profile_for_llm

    raw_profile = {
        "class_name": "Grade 11",
        "board": "CBSE",
        "school": "Delhi Public School",
        "marks": {"Math": "95"},
        "hobbies": ["Robotics with Aarav Sharma"],
        "achievements": ["Delhi Public School Hackathon Winner"],
        "goals": {"primary_goal": "Aarav Sharma (aarav@example.com) aims for CS"},
        "countries": ["India"],
        "budget": "Under $20k",
    }
    sanitized = sanitize_profile_for_llm(
        raw_profile,
        student_name="Aarav Sharma",
        student_email="aarav@example.com",
        guardian_name="Meera Sharma",
        guardian_email="meera@example.com",
    )

    monkeypatch.setattr(
        "app.llm.planner.call_gemini_json",
        lambda **kw: {
            "queries": [
                {
                    "category": "competitions",
                    "query": "Aarav Sharma Delhi Public School aarav@example.com CS competition India",
                }
            ]
        },
    )
    planned = run_planner(
        sanitized_profile=sanitized,
        profiler_output=ProfilerOutput(structured_profile={"academic_stage": "11"}),
        settings=Settings(gemini_api_key="test"),
        pii_names=["Aarav Sharma", "Meera Sharma", "Delhi Public School"],
        pii_emails=["aarav@example.com", "meera@example.com"],
    )

    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    outgoing_requests: list[tuple[str, dict]] = []

    class FakeResp:
        def __init__(self, payload: dict):
            self.status_code = 200
            self.content = json.dumps(payload).encode("utf-8")
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def fake_http_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        outgoing_requests.append((url, json))
        if "tavily.com" in url:
            return FakeResp({"results": [{"url": "https://official.example.org/comp", "title": "Comp", "content": "..."}]})
        return FakeResp({"success": True, "data": {"markdown": "Official CS Competition page"}})

    monkeypatch.setattr("app.llm.researcher.httpx.post", fake_http_post)
    monkeypatch.setattr("app.llm.researcher.call_gemini_json", lambda **kw: {"items": []})

    run_researcher(
        queries=planned.queries,
        settings=Settings(tavily_api_key="tvly-test", firecrawl_api_key="fc-test"),
    )

    assert len(outgoing_requests) == 2
    for url, body in outgoing_requests:
        serialized = json.dumps(body).lower()
        assert "aarav" not in serialized
        assert "sharma" not in serialized
        assert "aarav@example.com" not in serialized
        assert "delhi public school" not in serialized
        assert "meera@example.com" not in serialized


def test_daily_search_cap_fails_with_generic_error_and_no_partial_report(
    db_conn, client: TestClient, monkeypatch
):
    from app.config import get_settings

    s_id = _uid()
    create_auth_user(db_conn, s_id, "quota@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'quota@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Quota"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_sample_profile(), headers=headers)

    monkeypatch.setattr(
        "app.llm.profiler.call_gemini_json",
        lambda **kw: {"structured_profile": {"academic_stage": "10"}, "needs_follow_up": False, "follow_up_questions": []},
    )
    monkeypatch.setattr(
        "app.llm.planner.call_gemini_json",
        lambda **kw: {"queries": [{"category": "competitions", "query": "CS olympiad India"}]},
    )

    monkeypatch.setenv("DAILY_SEARCH_CALL_LIMIT", "0")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    get_settings.cache_clear()
    try:
        res = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)
        assert res.status_code == 200
        assert "Report generation failed. Please retry." in res.text
        assert "Daily research call limit" not in res.text

        with db_conn.cursor() as cur:
            cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
            assert cur.fetchall() == []
    finally:
        monkeypatch.setenv("DAILY_SEARCH_CALL_LIMIT", "200")
        monkeypatch.setenv("TAVILY_API_KEY", "")
        get_settings.cache_clear()


def test_verifier_rejects_scattered_quote_words():
    scattered = _valid_candidate(
        name="Scattered Comp",
        deadline="Not announced / not found",
        fee="Not announced / not found",
        eligibility_summary="Not announced / not found",
        supporting_quote="Grade 10 India competition deadline",
        page_content="This page is about Grade 10 students. Separate paragraph mentions India. Another section says competition. Footer says deadline.",
    )
    assert verify_candidates([scattered], student_profile=_sample_profile()) == []


def test_verifier_rejects_deadline_not_in_quote():
    future = (date.today() + timedelta(days=45)).isoformat()
    missing_deadline_in_quote = _valid_candidate(
        name="Deadline Not In Quote Comp",
        deadline=future,
        fee="Not announced / not found",
        eligibility_summary="Open to Grade 9-12 students in India",
        supporting_quote="Open to Grade 9-12 students in India",
        page_content=f"Open to Grade 9-12 students in India. Deadline: {future}.",
    )
    assert verify_candidates([missing_deadline_in_quote], student_profile=_sample_profile()) == []


def test_verifier_rejects_short_word_inside_longer_word():
    subword = _valid_candidate(
        name="Subword Comp",
        deadline="Not announced / not found",
        fee="Not announced / not found",
        eligibility_summary="Not announced / not found",
        supporting_quote="win",
        page_content="Welcome to the winter hackathon showcase.",
    )
    assert verify_candidates([subword], student_profile=_sample_profile()) == []


def test_full_pipeline_cancels_at_full_report_timeout_seconds_and_marks_job_failed(
    db_conn, client: TestClient, monkeypatch
):
    import time as pytime
    from app.config import get_settings

    s_id = _uid()
    create_auth_user(db_conn, s_id, "timeout_full@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'timeout_full@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "TimeoutFull"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_sample_profile(), headers=headers)

    monkeypatch.setattr(
        "app.routers.students.run_profiler",
        lambda *a, **kw: __import__("app.llm.profiler", fromlist=["ProfilerOutput"]).ProfilerOutput(
            structured_profile={"academic_stage": "10"}
        ),
    )

    def slow_langgraph(**kwargs):
        pytime.sleep(2.5)
        raise AssertionError("Should have timed out before completing")

    monkeypatch.setattr("app.routers.students.run_phase3_langgraph", slow_langgraph)
    monkeypatch.setenv("FULL_REPORT_TIMEOUT_SECONDS", "1")
    get_settings.cache_clear()
    try:
        res = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)
        assert res.status_code == 200
        assert "Report generation failed. Please retry." in res.text

        with db_conn.cursor() as cur:
            cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
            assert cur.fetchall() == []
            cur.execute("SELECT status::text FROM pb_report_jobs WHERE student_id = %s", (s_id,))
            assert cur.fetchone()["status"] == "failed"
    finally:
        monkeypatch.setenv("FULL_REPORT_TIMEOUT_SECONDS", "300")
        get_settings.cache_clear()


def test_slow_researcher_loop_stops_making_calls_after_timeout(
    db_conn, client: TestClient, monkeypatch
):
    import time as pytime
    from app.config import get_settings

    s_id = _uid()
    create_auth_user(db_conn, s_id, "slow_loop@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'slow_loop@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "SlowLoop"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_sample_profile(), headers=headers)

    monkeypatch.setattr(
        "app.llm.profiler.call_gemini_json",
        lambda **kw: {
            "structured_profile": {"academic_stage": "10"},
            "needs_follow_up": False,
            "follow_up_questions": [],
        },
    )
    monkeypatch.setattr(
        "app.llm.planner.call_gemini_json",
        lambda **kw: {
            "queries": [
                {"category": "competitions", "query": f"CS competition {i}"}
                for i in range(5)
            ]
        },
    )

    tavily_calls: list[str] = []
    firecrawl_calls: list[str] = []

    def counting_tavily(query, settings):
        tavily_calls.append(query)
        return [{"url": f"https://example.org/p/{len(tavily_calls)}", "title": "P", "content": "..."}]

    def slow_firecrawl(url, settings):
        firecrawl_calls.append(url)
        pytime.sleep(0.6)
        return True, "Page content"

    monkeypatch.setattr("app.llm.researcher.tavily_search", counting_tavily)
    monkeypatch.setattr("app.llm.researcher.firecrawl_scrape", slow_firecrawl)
    monkeypatch.setattr("app.llm.researcher.call_gemini_json", lambda **kw: {"items": []})
    monkeypatch.setenv("FULL_REPORT_TIMEOUT_SECONDS", "1")
    get_settings.cache_clear()
    try:
        started = pytime.monotonic()
        res = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)
        elapsed = pytime.monotonic() - started

        assert res.status_code == 200
        assert "Report generation failed. Please retry." in res.text
        # Request returned promptly at ~1s timeout without waiting for all 5 pages (3.0s+)
        assert elapsed < 2.2

        calls_at_return = (len(tavily_calls), len(firecrawl_calls))
        pytime.sleep(0.8)
        # No further Tavily or Firecrawl calls happened after timeout
        assert (len(tavily_calls), len(firecrawl_calls)) == calls_at_return
        assert len(firecrawl_calls) < 5

        with db_conn.cursor() as cur:
            cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
            assert cur.fetchall() == []
            cur.execute("SELECT status::text FROM pb_report_jobs WHERE student_id = %s", (s_id,))
            assert cur.fetchone()["status"] == "failed"
    finally:
        monkeypatch.setenv("FULL_REPORT_TIMEOUT_SECONDS", "300")
        get_settings.cache_clear()


def test_firecrawl_410_fails_job_with_no_report_and_not_counted_against_quota(
    db_conn, client: TestClient, monkeypatch, caplog
):
    from app.config import get_settings
    from app.llm.researcher import get_daily_search_count

    s_id = _uid()
    create_auth_user(db_conn, s_id, "fc410@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'fc410@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "FC410"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_sample_profile(), headers=headers)

    monkeypatch.setattr(
        "app.llm.profiler.call_gemini_json",
        lambda **kw: {
            "structured_profile": {"academic_stage": "10"},
            "needs_follow_up": False,
            "follow_up_questions": [],
        },
    )
    monkeypatch.setattr(
        "app.llm.planner.call_gemini_json",
        lambda **kw: {"queries": [{"category": "competitions", "query": "CS olympiad India"}]},
    )
    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    class FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self.content = json.dumps(payload).encode("utf-8")
            self._payload = payload

        def json(self):
            return self._payload

    def fake_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        if "tavily.com" in url:
            return FakeResp(
                200,
                {"results": [{"url": "https://official.example.org/comp", "title": "Comp", "content": "..."}]},
            )
        return FakeResp(
            410,
            {"success": False, "code": "ENDPOINT_REMOVED", "error": "/v1/scrape is deprecated"},
        )

    monkeypatch.setattr("app.llm.researcher.httpx.post", fake_post)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-test")
    get_settings.cache_clear()
    try:
        with caplog.at_level("ERROR", logger="pb.researcher"):
            res = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)

        assert res.status_code == 200
        assert "Report generation failed. Please retry." in res.text
        assert any("status=410" in r.message and "ENDPOINT_REMOVED" in r.message for r in caplog.records)

        # Only the 200 Tavily call counted; 410 Firecrawl call was NOT counted
        assert get_daily_search_count() == 1

        with db_conn.cursor() as cur:
            cur.execute("SELECT * FROM pb_reports WHERE student_id = %s", (s_id,))
            assert cur.fetchall() == []
            cur.execute("SELECT status::text FROM pb_report_jobs WHERE student_id = %s", (s_id,))
            assert cur.fetchone()["status"] == "failed"
    finally:
        monkeypatch.setenv("TAVILY_API_KEY", "")
        monkeypatch.setenv("FIRECRAWL_API_KEY", "")
        get_settings.cache_clear()


def test_firecrawl_v2_success_response_shape_parsed_correctly(monkeypatch):
    from app.config import Settings
    from app.llm.researcher import firecrawl_scrape

    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    seen_calls: list[tuple[str, dict]] = []

    class FakeV2Resp:
        status_code = 200
        content = b'{"success": true}'

        def json(self):
            return {
                "success": True,
                "data": {
                    "markdown": "# Official CS Olympiad\nOpen to Grade 10 students.",
                    "metadata": {
                        "title": "Official CS Olympiad",
                        "sourceURL": "https://official.example.org/comp",
                        "statusCode": 200,
                    },
                },
            }

    def fake_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        seen_calls.append((url, json))
        return FakeV2Resp()

    monkeypatch.setattr("app.llm.researcher.httpx.post", fake_post)
    ok, md = firecrawl_scrape(
        "https://official.example.org/comp",
        Settings(firecrawl_api_key="fc-test"),
    )

    assert ok is True
    assert "Official CS Olympiad" in md
    assert len(seen_calls) == 1
    assert seen_calls[0][0] == "https://api.firecrawl.dev/v2/scrape"
    assert seen_calls[0][1]["onlyMainContent"] is True
    assert seen_calls[0][1]["formats"] == ["markdown"]


def test_pii_never_sent_to_openai_provider_payload(db_conn, client: TestClient, monkeypatch):
    from app.config import get_settings

    s_id = _uid()
    create_auth_user(db_conn, s_id, "aarav.openai@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'aarav.openai@example.com')}"}

    client.post(
        "/api/auth/bootstrap",
        json={
            "role": "student",
            "name": "Aarav Sharma",
            "is_minor": True,
            "guardian_name": "Meera Sharma",
            "guardian_email": "meera.openai@example.com",
        },
        headers=headers,
    )
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute("UPDATE pb_users SET consent_status = 'verified' WHERE id = %s", (s_id,))

    client.put(
        f"/api/students/{s_id}/profile",
        json={
            "class_name": "Grade 11",
            "board": "CBSE",
            "marks": {"Math": "95 at Delhi Public School"},
            "hobbies": ["Robotics with Aarav Sharma"],
            "achievements": ["Delhi Public School Science Fair, contact aarav.openai@example.com"],
            "goals": {
                "primary_goal": "Aarav Sharma supported by Meera Sharma (meera.openai@example.com)",
                "target_major": "Computer Science",
            },
            "countries": ["India"],
            "budget": "Under $20k",
            "onboarding_step": 6,
            "is_complete": True,
        },
        headers=headers,
    )

    captured_openai_bodies: list[dict] = []

    class FakeOpenAIResp:
        def __init__(self, content_obj: dict):
            self._content = json.dumps(content_obj)

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": self._content}}]}

    def fake_openai_post(url, headers=None, json=None, timeout=None):
        assert url == "https://api.openai.com/v1/chat/completions"
        captured_openai_bodies.append(json)
        return FakeOpenAIResp(
            {
                "structured_profile": {"academic_stage": "Grade 11", "board": "CBSE"},
                "needs_follow_up": False,
                "follow_up_questions": [],
            }
        )

    monkeypatch.setattr("app.llm.gemini_client.httpx.post", fake_openai_post)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
    get_settings.cache_clear()
    try:
        res = client.post(
            f"/api/students/{s_id}/profiler",
            json={
                "follow_up_answers": {
                    "q1": "Aarav Sharma at Delhi Public School, guardian Meera Sharma (meera.openai@example.com)"
                }
            },
            headers=headers,
        )
        assert res.status_code == 200
        assert len(captured_openai_bodies) == 1
        assert captured_openai_bodies[0]["model"] == "gpt-4o-mini"
        serialized = json.dumps(captured_openai_bodies[0]["messages"]).lower()
        assert "aarav" not in serialized
        assert "sharma" not in serialized
        assert "aarav.openai@example.com" not in serialized
        assert "delhi public school" not in serialized
        assert "meera" not in serialized
        assert "meera.openai@example.com" not in serialized
    finally:
        monkeypatch.setenv("LLM_PROVIDER", "gemini")
        monkeypatch.setenv("OPENAI_API_KEY", "")
        get_settings.cache_clear()


def test_parallel_researcher_stays_within_deadline_and_respects_page_caps(monkeypatch):
    import time as pytime
    from app.config import Settings
    from app.llm.planner import PlannedQuery
    from app.llm.researcher import run_researcher

    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    scrape_urls: list[str] = []

    class FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self.content = json.dumps(payload).encode("utf-8")
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def fake_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        if "tavily.com" in url:
            q = json["query"]
            return FakeResp(
                200,
                {
                    "results": [
                        {"url": f"https://example.org/{q}/{i}", "title": "T", "content": "..."}
                        for i in range(4)
                    ]
                },
            )
        scrape_urls.append(json["url"])
        pytime.sleep(0.25)
        return FakeResp(200, {"success": True, "data": {"markdown": "Valid page"}})

    monkeypatch.setattr("app.llm.researcher.httpx.post", fake_post)
    monkeypatch.setattr("app.llm.researcher.call_gemini_json", lambda **kw: {"items": []})

    queries = [
        PlannedQuery(category="competitions", query="query1"),
        PlannedQuery(category="competitions", query="query2"),
        PlannedQuery(category="internships", query="query3"),
        PlannedQuery(category="summer_programs", query="query4"),
        PlannedQuery(category="colleges", query="query5"),
    ]
    steps: list[str] = []
    t0 = pytime.monotonic()
    run_researcher(
        queries=queries,
        settings=Settings(
            tavily_api_key="tvly-test",
            firecrawl_api_key="fc-test",
            research_max_workers=6,
            research_max_urls_per_section=3,
            research_max_pages_per_run=10,
        ),
        deadline_monotonic=t0 + 5.0,
        on_step=steps.append,
    )
    elapsed = pytime.monotonic() - t0

    # 10 pages total (capped at research_max_pages_per_run=10), competitions capped at 3
    assert len(scrape_urls) <= 10
    assert sum(1 for u in scrape_urls if "/query1/" in u or "/query2/" in u) <= 3
    # Parallel execution with 6 workers completes 10 * 0.25s in well under 1.8s
    assert elapsed < 1.8
    assert any(s.startswith("Reading pages ") for s in steps)


def test_host_skip_on_5xx_or_timeout_but_not_on_404(monkeypatch):
    from app.config import Settings
    from app.llm.planner import PlannedQuery
    from app.llm.researcher import run_researcher

    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    attempted_urls: list[str] = []

    class FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self.content = json.dumps(payload).encode("utf-8")
            self._payload = payload

        def json(self):
            return self._payload

    def fake_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        if "tavily.com" in url:
            return FakeResp(
                200,
                {
                    "results": [
                        {"url": "https://bad5xx.example.org/1"},
                        {"url": "https://bad5xx.example.org/2"},
                        {"url": "https://notfound.example.org/1"},
                        {"url": "https://notfound.example.org/2"},
                        {"url": "https://good.example.org/1"},
                    ]
                },
            )
        target = json["url"]
        attempted_urls.append(target)
        if "bad5xx.example.org" in target:
            return FakeResp(502, {"success": False, "code": "BAD_GATEWAY"})
        if "notfound.example.org/1" in target:
            return FakeResp(404, {"success": False, "code": "NOT_FOUND"})
        if "notfound.example.org/2" in target:
            return FakeResp(200, {"success": True, "data": {"markdown": "Recovered 2nd URL"}})
        return FakeResp(200, {"success": True, "data": {"markdown": "Good page"}})

    monkeypatch.setattr("app.llm.researcher.httpx.post", fake_post)
    monkeypatch.setattr("app.llm.researcher.call_gemini_json", lambda **kw: {"items": []})

    run_researcher(
        queries=[PlannedQuery(category="competitions", query="test")],
        settings=Settings(
            tavily_api_key="tvly-test",
            firecrawl_api_key="fc-test",
            research_max_workers=1,  # deterministic order
            research_max_urls_per_section=10,
            research_max_pages_per_run=10,
        ),
    )

    # bad5xx.example.org/2 was skipped after bad5xx.example.org/1 returned 502
    assert "https://bad5xx.example.org/1" in attempted_urls
    assert "https://bad5xx.example.org/2" not in attempted_urls
    # notfound.example.org/2 was NOT skipped after 404 on /1
    assert "https://notfound.example.org/1" in attempted_urls
    assert "https://notfound.example.org/2" in attempted_urls


def test_concurrent_quota_reservation_never_exceeds_limit_and_releases_on_error(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from app.config import Settings
    from app.llm.gemini_client import LLMError
    from app.llm.researcher import get_daily_search_count, tavily_search

    class FakeResp:
        def __init__(self, status_code: int):
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError("HTTP error")

        def json(self):
            return {"results": []}

    monkeypatch.setattr("app.llm.researcher.httpx.post", lambda *a, **kw: FakeResp(200))
    settings = Settings(tavily_api_key="tvly-test", daily_search_call_limit=3)

    def worker(i: int) -> str:
        try:
            tavily_search(f"q{i}", settings)
            return "ok"
        except LLMError:
            return "quota"

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(worker, range(6)))

    assert outcomes.count("ok") == 3
    assert outcomes.count("quota") == 3
    assert get_daily_search_count() == 3


def test_in_flight_calls_bounded_by_per_page_timeout_and_no_new_calls_after_timeout(
    db_conn, client: TestClient, monkeypatch
):
    import time as pytime
    from app.config import get_settings

    s_id = _uid()
    create_auth_user(db_conn, s_id, "perpage@example.com")
    headers = {"Authorization": f"Bearer {make_jwt(s_id, 'perpage@example.com')}"}
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "PerPage"}, headers=headers)
    client.put(f"/api/students/{s_id}/profile", json=_sample_profile(), headers=headers)

    monkeypatch.setattr(
        "app.llm.profiler.call_gemini_json",
        lambda **kw: {
            "structured_profile": {"academic_stage": "10"},
            "needs_follow_up": False,
            "follow_up_questions": [],
        },
    )
    monkeypatch.setattr(
        "app.llm.planner.call_gemini_json",
        lambda **kw: {
            "queries": [{"category": "competitions", "query": f"CS comp {i}"} for i in range(4)]
        },
    )
    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    seen_timeouts: list[float] = []
    call_count = 0

    class FakeResp:
        def __init__(self, payload: dict):
            self.status_code = 200
            self.content = json.dumps(payload).encode("utf-8")
            self._payload = payload

        def json(self):
            return self._payload

    def slow_http_post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        nonlocal call_count
        call_count += 1
        seen_timeouts.append(float(timeout))
        if "tavily.com" in url:
            pytime.sleep(0.7)
            return FakeResp({"results": [{"url": f"https://example.org/p/{call_count}"}]})
        pytime.sleep(0.7)
        return FakeResp({"success": True, "data": {"markdown": "Page"}})

    monkeypatch.setattr("app.llm.researcher.httpx.post", slow_http_post)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-test")
    monkeypatch.setenv("PER_PAGE_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("FULL_REPORT_TIMEOUT_SECONDS", "1")
    get_settings.cache_clear()
    try:
        res = client.post(f"/api/students/{s_id}/reports/generate?mode=full", headers=headers)
        assert res.status_code == 200
        assert "Report generation failed. Please retry." in res.text
        assert len(seen_timeouts) > 0
        assert all(t <= 5.0 for t in seen_timeouts)

        count_at_return = call_count
        pytime.sleep(0.9)
        assert call_count == count_at_return
    finally:
        monkeypatch.setenv("TAVILY_API_KEY", "")
        monkeypatch.setenv("FIRECRAWL_API_KEY", "")
        monkeypatch.setenv("PER_PAGE_TIMEOUT_SECONDS", "20")
        monkeypatch.setenv("FULL_REPORT_TIMEOUT_SECONDS", "300")
        get_settings.cache_clear()


def test_create_app_logging_is_idempotent():
    import logging
    from app.main import create_app

    create_app()
    handlers_first = list(logging.getLogger("pb").handlers)
    stream_first = [h for h in handlers_first if type(h) is logging.StreamHandler]
    create_app()
    handlers_second = list(logging.getLogger("pb").handlers)
    stream_second = [h for h in handlers_second if type(h) is logging.StreamHandler]
    assert len(stream_first) == 1
    assert len(stream_second) == 1
    assert len(handlers_second) == len(handlers_first)


def test_verifier_drops_uk_only_other_group_2023_and_missing_eligibility_keeps_2027_international():
    student = {
        "class_name": "Grade 11",
        "countries": ["India"],
        "interests": ["Management", "Entrepreneurship", "Debate"],
        "goals": {"primary_goal": "Entrepreneurship and Debate", "target_major": "Management"},
    }
    today = date(2026, 12, 18)

    uk_only = _valid_candidate(
        name="UK Futures 2027",
        eligible_grades=[11, 12],
        eligible_countries=["UK"],
        eligibility_summary="Black students and graduates in the UK",
        supporting_quote="UK Futures 2027 leadership programme.",
        eligibility_quote="Open only to UK residents: Black students and graduates in the UK (UK-only).",
        deadline="2027-03-01",
        deadline_quote="Apply by 2027-03-01.",
        page_content="UK Futures 2027 leadership programme. Open only to UK residents: Black students and graduates in the UK (UK-only). Apply by 2027-03-01.",
    )
    old_2023 = _valid_candidate(
        name="Global Debate Cup 2023",
        eligible_grades=[11],
        eligible_countries=["International"],
        eligibility_summary="International Grade 11 students",
        supporting_quote="Global Debate Cup 2023 for international Grade 11 students.",
        eligibility_quote="International Grade 11 students.",
        deadline="Not announced / not found",
        page_content="Global Debate Cup 2023 for international Grade 11 students. Copyright 2026.",
    )
    no_elig = _valid_candidate(
        name="Entrepreneurship Summit 2027",
        eligibility_summary="Not announced / not found",
        eligible_grades=[],
        eligible_countries=[],
        supporting_quote="Entrepreneurship Summit 2027 in Singapore.",
        deadline="2027-04-10",
        deadline_quote="Deadline: 2027-04-10.",
        page_content="Entrepreneurship Summit 2027 in Singapore. Deadline: 2027-04-10.",
    )
    irrelevant = _valid_candidate(
        name="Clinical Surgery Symposium 2027",
        eligible_grades=[11],
        eligible_countries=["International"],
        eligibility_summary="International Grade 11 students",
        supporting_quote="Clinical Surgery Symposium 2027.",
        eligibility_quote="Open to international Grade 11 students.",
        deadline="2027-05-01",
        deadline_quote="Deadline 2027-05-01.",
        is_relevant=False,
        relevance_reason="Unrelated to Management, Entrepreneurship, or Debate.",
        page_content="Clinical Surgery Symposium 2027. Open to international Grade 11 students. Deadline 2027-05-01.",
    )
    valid_intl = _valid_candidate(
        name="Wharton Global Youth Entrepreneurship & Debate 2027",
        eligible_grades=[10, 11, 12],
        eligible_countries=["International"],
        eligibility_summary="Open to international Grade 10-12 students",
        supporting_quote="Wharton Global Youth Entrepreneurship & Debate 2027 program.",
        deadline="2027-02-15",
        deadline_quote="2027 application deadline: 2027-02-15.",
        fee="$150",
        fee_quote="Application fee is $150.",
        eligibility_quote="Open to international Grade 10-12 students worldwide.",
        is_relevant=True,
        relevance_reason="Directly builds Grade 11 Management, Entrepreneurship, and Debate profile.",
        page_content=(
            "Wharton Global Youth Entrepreneurship & Debate 2027 program. "
            "Open to international Grade 10-12 students worldwide. "
            "Application fee is $150. 2027 application deadline: 2027-02-15."
        ),
    )

    verified = verify_candidates(
        [uk_only, old_2023, no_elig, irrelevant, valid_intl],
        student_profile=student,
        today=today,
    )
    assert [v.name for v in verified] == ["Wharton Global Youth Entrepreneurship & Debate 2027"]
    assert verified[0].relevance_reason == "Directly builds Grade 11 Management, Entrepreneurship, and Debate profile."


def test_verifier_accepts_field_wise_quotes_from_different_sections_and_truncation_preserves_apply_section():
    from app.llm.researcher import _MAX_PAGE_CHARS, _select_relevant_markdown

    filler = "Overview paragraph about campus life and alumni stories.\n" * 800  # > 40,000 chars
    apply_section = (
        "\n## Apply & Deadlines 2027\n"
        "Open to international Grade 10-12 students including India.\n"
        "Program fee: Free.\n"
        "Final deadline: 2027-03-20.\n"
    )
    selected = _select_relevant_markdown(filler + apply_section, _MAX_PAGE_CHARS)
    assert len(selected) <= _MAX_PAGE_CHARS
    assert "Final deadline: 2027-03-20." in selected

    cand = _valid_candidate(
        name="Global Management Challenge 2027",
        deadline="2027-03-20",
        fee="Free",
        eligibility_summary="Open to international Grade 10-12 students including India",
        eligible_grades=[10, 11, 12],
        eligible_countries=["International", "India"],
        supporting_quote="Overview paragraph about campus life and alumni stories.",
        deadline_quote="Final deadline: 2027-03-20.",
        fee_quote="Program fee: Free.",
        eligibility_quote="Open to international Grade 10-12 students including India.",
        page_content=selected,
    )
    verified = verify_candidates([cand], student_profile=_sample_profile(), today=date(2026, 12, 18))
    assert len(verified) == 1
    assert verified[0].deadline == "2027-03-20"


def test_two_step_followup_respects_ssrf_and_hard_page_cap(monkeypatch):
    from app.config import Settings
    from app.llm.planner import PlannedQuery
    from app.llm.researcher import run_researcher

    monkeypatch.setattr(
        "app.llm.researcher.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    scraped: list[str] = []

    def fake_tavily(query, settings, deadline_monotonic=None):
        return [{"url": "https://program.example.edu/overview", "title": "Overview", "content": "..."}]

    def fake_firecrawl(url, settings):
        scraped.append(url)
        if url.endswith("/overview"):
            return True, (
                "Global Debate Cup 2027 overview.\n"
                "[Bad Local](http://127.0.0.1/apply)\n"
                "[Apply & Deadlines](https://program.example.edu/apply-2027)\n"
            )
        if url.endswith("/apply-2027"):
            return True, "2027 deadline is 2027-04-01. Open to Grade 10-12 international students."
        return False, ""

    def fake_extract(system_prompt, user_payload, settings, timeout_override=None):
        if "2027 deadline is 2027-04-01" not in user_payload["scraped_page_data"]:
            return {
                "items": [
                    {
                        "name": "Global Debate Cup 2027",
                        "deadline": "Not announced / not found",
                        "fee": "Not announced / not found",
                        "eligibility_summary": "Not announced / not found",
                        "supporting_quote": "Global Debate Cup 2027 overview.",
                        "is_relevant": True,
                        "relevance_reason": "Matches debate interest.",
                    }
                ]
            }
        return {
            "items": [
                {
                    "name": "Global Debate Cup 2027",
                    "deadline": "2027-04-01",
                    "fee": "Not announced / not found",
                    "eligibility_summary": "Open to Grade 10-12 international students",
                    "eligible_grades": [10, 11, 12],
                    "eligible_countries": ["International"],
                    "supporting_quote": "2027 deadline is 2027-04-01.",
                    "deadline_quote": "2027 deadline is 2027-04-01.",
                    "eligibility_quote": "Open to Grade 10-12 international students.",
                    "is_relevant": True,
                    "relevance_reason": "Matches debate interest.",
                }
            ]
        }

    monkeypatch.setattr("app.llm.researcher.tavily_search", fake_tavily)
    monkeypatch.setattr("app.llm.researcher.firecrawl_scrape", fake_firecrawl)
    monkeypatch.setattr("app.llm.researcher.call_gemini_json", fake_extract)

    # With cap=1, follow-up is blocked by hard cap
    cands_capped = run_researcher(
        queries=[PlannedQuery(category="competitions", query="global debate 2027")],
        settings=Settings(research_max_pages_per_run=1, research_max_urls_per_section=5),
    )
    assert scraped == ["https://program.example.edu/overview"]
    assert cands_capped[0].deadline == "Not announced / not found"

    # With cap=2, follow-up runs on https://program.example.edu/apply-2027 and merges deadline
    scraped.clear()
    cands_ok = run_researcher(
        queries=[PlannedQuery(category="competitions", query="global debate 2027")],
        settings=Settings(research_max_pages_per_run=2, research_max_urls_per_section=5),
    )
    assert scraped == [
        "https://program.example.edu/overview",
        "https://program.example.edu/apply-2027",
    ]
    assert cands_ok[0].deadline == "2027-04-01"


def test_tavily_ranking_boosts_edu_and_apply_paths_not_org_and_demotes_blogs():
    from app.llm.researcher import score_tavily_url

    edu_apply = score_tavily_url("https://wharton.upenn.edu/apply")
    org_plain = score_tavily_url("https://somecharity.org/about")
    com_plain = score_tavily_url("https://example.com/about")
    blog_url = score_tavily_url("https://medium.com/@user/top-10-competitions")

    assert edu_apply > org_plain
    # .org alone is NOT boosted over .com
    assert org_plain == com_plain
    assert blog_url < com_plain
