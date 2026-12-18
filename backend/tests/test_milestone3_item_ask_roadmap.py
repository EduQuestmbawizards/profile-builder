import json
import uuid

from fastapi.testclient import TestClient

from app.config import get_settings
from app.llm.memory_cache import EMBEDDING_DIMENSIONS
from app.routers.students import reset_ask_ai_rate_limiter
from tests.conftest import create_auth_user, make_jwt


def test_item_detail_and_ask_ai_uses_cache_sanitizes_pii_and_rate_limits(
    db_conn, client: TestClient, monkeypatch
):
    reset_ask_ai_rate_limiter()
    s1 = str(uuid.uuid4())
    s2 = str(uuid.uuid4())
    create_auth_user(db_conn, s1, "ask_s1@example.com")
    create_auth_user(db_conn, s2, "ask_s2@example.com")
    h1 = {"Authorization": f"Bearer {make_jwt(s1, 'ask_s1@example.com')}"}
    h2 = {"Authorization": f"Bearer {make_jwt(s2, 'ask_s2@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Priya SecretName"}, headers=h1)
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "Other Student"}, headers=h2)

    client.put(
        f"/api/students/{s1}/profile",
        json={
            "class_name": "Grade 11",
            "board": "CBSE",
            "marks": {"Math": "95"},
            "hobbies": ["Debate"],
            "achievements": ["Debate Winner"],
            "goals": {"primary_goal": "Management"},
            "countries": ["India"],
            "budget": "Under $20k/year",
            "onboarding_step": 6,
            "is_complete": True,
        },
        headers=h1,
    )

    rep = client.post(
        f"/api/students/{s1}/reports",
        json={
            "sections": {
                "competitions": [
                    {
                        "name": "Wharton Global Youth 2027",
                        "source_url": "https://wharton.upenn.edu/comp",
                        "verified_on": "2026-12-18",
                        "deadline": "2027-02-15",
                        "fee": "Free",
                        "eligibility": "Grade 11 India",
                        "summary": "Business competition.",
                    }
                ]
            }
        },
        headers=h1,
    ).json()
    report_id = rep["id"]

    # Other student denied
    assert client.get(f"/api/students/{s1}/reports/{report_id}/items/competitions/0", headers=h2).status_code == 403

    detail = client.get(f"/api/students/{s1}/reports/{report_id}/items/competitions/0", headers=h1)
    assert detail.status_code == 200
    assert detail.json()["item"]["name"] == "Wharton Global Youth 2027"

    monkeypatch.setattr("app.llm.memory_cache.get_embedding", lambda text, settings: [0.1] * EMBEDDING_DIMENSIONS)
    monkeypatch.setattr("app.routers.students.is_safe_public_url", lambda u: True)
    monkeypatch.setattr(
        "app.routers.students.firecrawl_scrape",
        lambda u, s: (True, "Wharton Global Youth 2027 is free for Grade 11 Indian students."),
    )

    captured_payloads: list[str] = []

    def fake_ask_llm(system_prompt, user_payload, settings, timeout_override=None):
        captured_payloads.append(json.dumps(user_payload))
        return {
            "answer": "Yes, you are eligible as a Grade 11 student in India and the fee is Free.",
            "sources": ["https://wharton.upenn.edu/comp", "https://invented.bad.com"],
        }

    monkeypatch.setattr("app.routers.students.call_gemini_json", fake_ask_llm)

    monkeypatch.setenv("ASK_AI_RATE_LIMIT_MAX_REQUESTS", "2")
    get_settings.cache_clear()
    try:
        r1 = client.post(
            f"/api/students/{s1}/reports/{report_id}/items/competitions/0/ask",
            json={"question": "Am I eligible?"},
            headers=h1,
        )
        assert r1.status_code == 200
        body = r1.json()
        assert "eligible" in body["answer"].lower()
        assert body["sources"] == ["https://wharton.upenn.edu/comp"]
        assert "https://invented.bad.com" not in body["sources"]
        assert "priya secretname" not in captured_payloads[0].lower()
        assert "ask_s1@example.com" not in captured_payloads[0].lower()
        assert "<scraped_page_data>" in captured_payloads[0]

        # 2nd request ok, 3rd hits rate limit 429
        assert client.post(
            f"/api/students/{s1}/reports/{report_id}/items/competitions/0/ask",
            json={"question": "What is the fee?"},
            headers=h1,
        ).status_code == 200
        assert client.post(
            f"/api/students/{s1}/reports/{report_id}/items/competitions/0/ask",
            json={"question": "Again?"},
            headers=h1,
        ).status_code == 429
    finally:
        monkeypatch.setenv("ASK_AI_RATE_LIMIT_MAX_REQUESTS", "10")
        get_settings.cache_clear()


def test_roadmap_crud_and_isolation(db_conn, client: TestClient):
    s1 = str(uuid.uuid4())
    s2 = str(uuid.uuid4())
    create_auth_user(db_conn, s1, "rm_s1@example.com")
    create_auth_user(db_conn, s2, "rm_s2@example.com")
    h1 = {"Authorization": f"Bearer {make_jwt(s1, 'rm_s1@example.com')}"}
    h2 = {"Authorization": f"Bearer {make_jwt(s2, 'rm_s2@example.com')}"}

    client.post("/api/auth/bootstrap", json={"role": "student", "name": "RM One"}, headers=h1)
    client.post("/api/auth/bootstrap", json={"role": "student", "name": "RM Two"}, headers=h2)

    created = client.post(
        f"/api/students/{s1}/roadmap",
        json={"title": "Apply: Wharton 2027", "due_date": "2027-02-15", "status": "todo"},
        headers=h1,
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    # Isolation: s2 blocked
    assert client.get(f"/api/students/{s1}/roadmap", headers=h2).status_code == 403
    assert client.patch(f"/api/students/{s1}/roadmap/{task_id}", json={"status": "done"}, headers=h2).status_code == 403
    assert client.delete(f"/api/students/{s1}/roadmap/{task_id}", headers=h2).status_code == 403

    upd = client.patch(
        f"/api/students/{s1}/roadmap/{task_id}",
        json={"status": "done"},
        headers=h1,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "done"

    listed = client.get(f"/api/students/{s1}/roadmap", headers=h1)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    assert client.delete(f"/api/students/{s1}/roadmap/{task_id}", headers=h1).status_code == 204
    assert client.get(f"/api/students/{s1}/roadmap", headers=h1).json() == []
