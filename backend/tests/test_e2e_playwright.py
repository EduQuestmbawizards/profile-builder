import json
import os
import socket
import subprocess
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from app.config import get_settings
from tests.conftest import create_auth_user, make_jwt


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_port(port: int, timeout_s: float = 40.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with httpx.Client(timeout=1.0) as c:
                r = c.get(f"http://127.0.0.1:{port}/login")
                if r.status_code < 500:
                    return
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"Next.js server did not start on port {port}")


def test_playwright_e2e_replay_generate_navigate_ask_ai_and_export_pdf(
    db_conn, client: TestClient, monkeypatch, tmp_path
):
    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if not (frontend_dir / ".next").exists():
        raise RuntimeError("Frontend .next build is required for Playwright e2e test")

    # 1. Create student + completed profile in local Postgres
    s_id = str(uuid.uuid4())
    email = "e2e_student@example.com"
    jwt_token = make_jwt(s_id, email)
    create_auth_user(db_conn, s_id, email)
    headers = {"Authorization": f"Bearer {jwt_token}"}

    client.post(
        "/api/auth/bootstrap",
        json={"role": "student", "name": "Ananya Rao", "is_minor": False},
        headers=headers,
    )
    client.put(
        f"/api/students/{s_id}/profile",
        json={
            "class_name": "Grade 11",
            "board": "CBSE",
            "marks": {"Economics": "95", "Mathematics": "92"},
            "hobbies": ["Stock markets", "Debate", "Football"],
            "achievements": ["MUN Best Delegate"],
            "goals": {"primary_goal": "Study Economics abroad", "target_major": "Economics"},
            "countries": ["India", "USA"],
            "budget": "Under $25,000/year",
            "onboarding_step": 6,
            "is_complete": True,
        },
        headers=headers,
    )

    # 2. Seed replay recordings directory (zero live paid calls)
    rec_dir = tmp_path / "replay_recordings"
    rec_dir.mkdir(parents=True, exist_ok=True)
    future = (date.today() + timedelta(days=25)).isoformat()

    monkeypatch.setenv("DEV_API_MODE", "record")
    monkeypatch.setenv("DEV_RECORDINGS_DIR", str(rec_dir))
    monkeypatch.setenv("RESEARCH_APPROACH", "tavily")
    monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "")
    get_settings.cache_clear()

    def fake_tavily(query, settings, deadline_monotonic=None):
        return [{"url": "https://ecolymp.org/2027", "title": "IEO 2027", "content": "..."}]

    def fake_firecrawl(url, settings, deadline_monotonic=None):
        return (
            True,
            f"International Economics Olympiad 2027 open to Grade 11 students in India. Deadline {future}. Fee Free.",
        )

    def fake_llm(*, system_prompt: str, user_payload: dict, settings, timeout_override=None, **_kw):
        if "Profiler agent" in system_prompt:
            return {
                "structured_profile": {
                    "academic_stage": "Grade 11",
                    "grade": "11",
                    "board": "CBSE",
                    "intended_majors": ["Economics"],
                    "target_fields": ["Economics"],
                    "interests": ["Stock markets", "Debate", "Football"],
                    "signature_themes": ["Economics + Debate + Football"],
                    "target_countries": ["India", "USA"],
                    "budget_band": "Under $25,000/year",
                },
                "needs_follow_up": False,
                "follow_up_questions": [],
            }
        if "Suggest 5 to 8" in system_prompt:
            cat = user_payload.get("category")
            if cat == "competitions":
                return {"names": ["International Economics Olympiad"]}
            return {"names": []}
        if "research extraction agent" in system_prompt.lower():
            return {
                "what_it_is": {"value": "Global high school economics olympiad", "source_url": "https://ecolymp.org/2027"},
                "organizer": {"value": "IEO", "source_url": "https://ecolymp.org/2027"},
                "format": {"value": "Online + team rounds", "source_url": "https://ecolymp.org/2027"},
                "official_url": "https://ecolymp.org/2027",
                "past_editions": [],
                "next_edition": {"status": "announced", "window": future, "source_url": "https://ecolymp.org/2027"},
                "deadline": {"value": future, "source_url": "https://ecolymp.org/2027"},
                "fee": {"value": "Free", "source_url": "https://ecolymp.org/2027"},
                "eligibility": {
                    "status": "stated",
                    "summary": "Grade 11 students in India",
                    "eligible_grades": [11],
                    "eligible_countries": ["India"],
                    "source_url": "https://ecolymp.org/2027",
                },
                "relevance_reason": "Matches your Economics and Debate strengths.",
                "profile_building_value": "Strong international recognition.",
            }
        if "Field Overview" in system_prompt:
            return {"title": "Field Overview", "theory": "Economics studies markets.", "scope": "Global demand.", "careers": ["Economist"]}
        if "Profile Analysis" in system_prompt:
            return {"title": "Profile Analysis", "strengths": ["Strong math and debate"], "gaps": ["Add research paper"], "summary": "Promising foundation."}
        if "Writer agent" in system_prompt:
            return {
                "colleges": [],
                "roadmap": [{"month": "Month 1", "step": "Register for IEO", "how_to_achieve": "Prepare macroeconomics", "source_url": "https://ecolymp.org/2027", "verified_on": date.today().isoformat()}],
            }
        if "Project Ideas" in system_prompt:
            return {
                "rows": [
                    {
                        "project_title": "EcoFootball Analytics",
                        "description": "Analyze football club economics.",
                        "first_steps": "Collect league financial data.",
                        "expected_output": "Interactive report.",
                        "time_estimate": "4 hrs/week",
                        "difficulty": "Grade 11",
                        "impact_outcome": "Portfolio highlight",
                        "how_to_publicize": "Publish on portfolio",
                        "profile_link": "interest: football; major: Economics",
                        "why_you": "Connects your football hobby with Economics.",
                    }
                ]
            }
        if "Ask AI" in system_prompt or "EduQuest Ask AI" in system_prompt:
            return {
                "answer": "Here is a simple 2-step plan for you based on your report.",
                "sources": ["https://ecolymp.org/2027"],
            }
        return {"summary": "Tailored to Economics", "rows": []}

    monkeypatch.setattr("app.llm.dossier_researcher.is_safe_public_url", lambda u: True)
    monkeypatch.setattr("app.llm.dossier_researcher.tavily_search", fake_tavily)
    monkeypatch.setattr("app.llm.dossier_researcher.firecrawl_scrape", fake_firecrawl)
    monkeypatch.setattr("app.llm.profiler.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.dossier_researcher.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.report_writer.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.graph.call_gemini_json", fake_llm)
    monkeypatch.setattr("app.llm.rag_chat.call_gemini_json", fake_llm)

    # 3. Reuse running frontend on 3000 if available, otherwise start Next.js server on a free port
    proc = None
    port = 3000
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/login", timeout=1.5)
        if r.status_code >= 500:
            raise RuntimeError("not ready")
    except Exception:
        port = _free_port()
        next_bin = frontend_dir / "node_modules" / ".bin" / "next.cmd"
        cmd = (
            ["cmd", "/c", str(next_bin), "start", "-p", str(port)]
            if next_bin.exists()
            else ["cmd", "/c", "npx", "next", "start", "-p", str(port)]
        )
        proc = subprocess.Popen(
            cmd,
            cwd=str(frontend_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    try:
        if proc is not None:
            _wait_port(port)

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()

            # Intercept Supabase auth token/user endpoints
            def handle_auth(route):
                url = route.request.url
                if "/auth/v1/token" in url:
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "access_token": jwt_token,
                                "token_type": "bearer",
                                "expires_in": 3600,
                                "refresh_token": "e2e-refresh",
                                "user": {"id": s_id, "email": email, "role": "authenticated"},
                            }
                        ),
                    )
                    return
                if "/auth/v1/user" in url:
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({"id": s_id, "email": email, "role": "authenticated"}),
                    )
                    return
                route.continue_()

            page.route("**/auth/v1/**", handle_auth)

            pdf_responses: list[tuple[int, str]] = []

            # Forward /api/** requests directly to FastAPI TestClient
            def handle_api(route):
                req = route.request
                from urllib.parse import urlparse

                parsed = urlparse(req.url)
                path_qs = parsed.path + (f"?{parsed.query}" if parsed.query else "")
                fwd_headers = {
                    k: v
                    for k, v in req.headers.items()
                    if k.lower() not in ("host", "content-length", "origin", "referer")
                }
                body = req.post_data_buffer if req.post_data else None
                resp = client.request(req.method, path_qs, headers=fwd_headers, content=body)
                ctype = resp.headers.get("content-type", "application/json")
                if path_qs.endswith("/pdf"):
                    pdf_responses.append((resp.status_code, ctype))
                route.fulfill(
                    status=resp.status_code,
                    headers={"content-type": ctype, "access-control-allow-origin": "*"},
                    body=resp.content,
                )

            page.route("**/api/**", handle_api)

            # Log in via /login
            page.goto(f"http://127.0.0.1:{port}/login", wait_until="networkidle")
            page.fill('input[type="email"]', email)
            page.fill('input[type="password"]', "Password123!")
            page.click('button[type="submit"]')
            page.wait_for_url(f"**/student", timeout=15000)
            page.goto(f"http://127.0.0.1:{port}/student/report", wait_until="networkidle")

            # Generate Report
            page.get_by_role("button", name="Generate Report").click()
            page.wait_for_selector("text=The Ultimate Guide to Profile Building", timeout=25000)

            # Navigate sections via left navigator
            page.locator('nav[aria-label="Report index"] button', has_text="Project Ideas").first.click()
            assert page.locator("#sec-project_ideas").is_visible()
            assert page.locator("text=EcoFootball Analytics").is_visible()

            # Open Ask AI drawer and ask a question
            page.locator("#sec-project_ideas").get_by_role("button", name="Ask AI").first.click()
            page.wait_for_selector('[role="dialog"]', timeout=5000)
            page.fill('input[aria-label="Ask AI question"]', "Explain in simple words")
            page.locator('[role="dialog"] button[type="submit"]').click()
            page.wait_for_selector("text=Here is a simple 2-step plan", timeout=10000)
            page.click('button[aria-label="Close Ask AI drawer"]')

            # Export PDF
            page.get_by_role("button", name="Export PDF").click()
            page.wait_for_timeout(1500)
            assert any(st == 200 and "application/pdf" in ct for st, ct in pdf_responses), pdf_responses

            browser.close()
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
