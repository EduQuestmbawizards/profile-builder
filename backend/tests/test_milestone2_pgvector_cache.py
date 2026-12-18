from datetime import datetime, timedelta, timezone

from app.config import Settings
from app.llm.memory_cache import (
    EMBEDDING_DIMENSIONS,
    fact_ttl_days,
    lookup_cached_opportunity,
    research_with_cache,
)


def _unit_vec(primary_idx: int, second_idx: int = 1, second_val: float = 0.0) -> list[float]:
    v = [0.0] * EMBEDDING_DIMENSIONS
    v[primary_idx] = 1.0
    if second_val:
        v[second_idx] = second_val
    return v


def test_phase4_cache_case1_new_query_saves_public_data_and_ttls(db_conn, monkeypatch):
    assert fact_ttl_days("deadline") == 3
    assert fact_ttl_days("fee") == 30
    assert fact_ttl_days("eligibility") == 30
    assert fact_ttl_days("college_programs") == 90
    assert fact_ttl_days("career_theory") == 180

    monkeypatch.setattr(
        "app.llm.memory_cache.get_embedding",
        lambda text, settings: _unit_vec(0),
    )

    fetched_calls: list[list[str]] = []

    def fake_fetch(missing_fields: list[str]):
        fetched_calls.append(missing_fields)
        return (
            {"name": "Wharton Global Youth", "official_url": "https://wharton.upenn.edu"},
            {
                "deadline": ("2027-02-15", "https://wharton.upenn.edu/apply"),
                "fee": ("$150", "https://wharton.upenn.edu/fees"),
                "eligibility": ("Grade 11 International", "https://wharton.upenn.edu/elig"),
            },
        )

    settings = Settings(openai_embedding_model="text-embedding-3-small")
    now = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
    data, facts, status = research_with_cache(
        db_conn,
        opp_type="competitions",
        name="Wharton Global Youth",
        query_text="Wharton Global Youth competition 2027 India",
        edition_year=2027,
        country="India",
        track="Management",
        fetch_missing_fn=fake_fetch,
        settings=settings,
        now=now,
    )

    assert status == "miss"
    assert len(fetched_calls) == 1
    assert facts["deadline"].value == "2027-02-15"
    assert (facts["deadline"].expires_at - now).days == 3
    assert (facts["fee"].expires_at - now).days == 30


def test_phase4_cache_case2_reworded_query_served_from_cache_via_vector_similarity(
    db_conn, monkeypatch
):
    # First query embeds at _unit_vec(0); reworded query embeds very close (_unit_vec(0, 1, 0.1) -> sim > 0.99)
    monkeypatch.setattr(
        "app.llm.memory_cache.get_embedding",
        lambda text, settings: _unit_vec(0) if "initial" in text else _unit_vec(0, 1, 0.1),
    )

    calls = 0

    def fake_fetch(missing_fields: list[str]):
        nonlocal calls
        calls += 1
        return (
            {"name": "Global Debate Cup"},
            {
                "deadline": ("2027-03-01", "https://debate.edu/apply"),
                "fee": ("Free", "https://debate.edu/fees"),
                "eligibility": ("Grade 11 India", "https://debate.edu/elig"),
            },
        )

    settings = Settings(openai_embedding_model="text-embedding-3-small")
    now = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
    _, _, st1 = research_with_cache(
        db_conn,
        opp_type="competitions",
        name="Global Debate Cup",
        query_text="initial debate competition query",
        edition_year=2027,
        country="India",
        track="Debate",
        fetch_missing_fn=fake_fetch,
        settings=settings,
        now=now,
    )
    assert st1 == "miss"
    assert calls == 1

    # Reworded query with matching name, edition_year, country, track -> served from cache (0 web fetches)
    _, facts2, st2 = research_with_cache(
        db_conn,
        opp_type="competitions",
        name="Global Debate Cup",
        query_text="reworded international debating contest for class 11",
        edition_year=2027,
        country="India",
        track="Debate",
        fetch_missing_fn=fake_fetch,
        settings=settings,
        now=now + timedelta(hours=2),
    )
    assert st2 == "hit"
    assert calls == 1
    assert facts2["deadline"].value == "2027-03-01"


def test_phase4_cache_case3_different_track_or_country_misses_and_searches_only_missing(
    db_conn, monkeypatch
):
    monkeypatch.setattr("app.llm.memory_cache.get_embedding", lambda text, settings: _unit_vec(0))

    calls: list[tuple[str, list[str]]] = []

    def fake_fetch_india(missing_fields: list[str]):
        calls.append(("India-Mgmt", missing_fields))
        return (
            {"name": "ISEF"},
            {
                "deadline": ("2027-01-20", "https://isef.edu/india"),
                "fee": ("Free", "https://isef.edu/india"),
                "eligibility": ("India Grade 11", "https://isef.edu/india"),
            },
        )

    settings = Settings(openai_embedding_model="text-embedding-3-small")
    now = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
    research_with_cache(
        db_conn,
        opp_type="competitions",
        name="ISEF",
        query_text="ISEF Management India",
        edition_year=2027,
        country="India",
        track="Management",
        fetch_missing_fn=fake_fetch_india,
        settings=settings,
        now=now,
    )

    # Same competition & vector, DIFFERENT track ("Robotics") -> must NOT reuse Management hit
    diff_track = lookup_cached_opportunity(
        db_conn,
        opp_type="competitions",
        name="ISEF",
        edition_year=2027,
        country="India",
        track="Robotics",
        query_embedding=_unit_vec(0),
        now=now,
    )
    assert diff_track.match_type == "miss"

    # Same competition & vector, DIFFERENT country ("Singapore") -> must NOT reuse India hit
    diff_country = lookup_cached_opportunity(
        db_conn,
        opp_type="competitions",
        name="ISEF",
        edition_year=2027,
        country="Singapore",
        track="Management",
        query_embedding=_unit_vec(0),
        now=now,
    )
    assert diff_country.match_type == "miss"


def test_phase4_cache_case4_expired_deadline_reverified_while_fee_and_eligibility_stay_cached(
    db_conn, monkeypatch
):
    monkeypatch.setattr("app.llm.memory_cache.get_embedding", lambda text, settings: _unit_vec(2))

    calls: list[list[str]] = []

    def fake_fetch(missing_fields: list[str]):
        calls.append(missing_fields)
        if missing_fields == ["deadline"]:
            return ({}, {"deadline": ("2027-02-28", "https://comp.edu/updated")})
        return (
            {"name": "Case Comp"},
            {
                "deadline": ("2027-02-01", "https://comp.edu/old"),
                "fee": ("$50", "https://comp.edu/fee"),
                "eligibility": ("Grade 11", "https://comp.edu/elig"),
            },
        )

    settings = Settings(openai_embedding_model="text-embedding-3-small")
    t0 = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
    _, _, st1 = research_with_cache(
        db_conn,
        opp_type="competitions",
        name="Case Comp",
        query_text="Case Comp 2027",
        edition_year=2027,
        country="India",
        track="Management",
        fetch_missing_fn=fake_fetch,
        settings=settings,
        now=t0,
    )
    assert st1 == "miss"

    # Advance 5 days: deadline (3d TTL) is EXPIRED; fee & eligibility (30d TTL) are STILL VALID
    t_after_5_days = t0 + timedelta(days=5)
    _, facts2, st2 = research_with_cache(
        db_conn,
        opp_type="competitions",
        name="Case Comp",
        query_text="Case Comp 2027",
        edition_year=2027,
        country="India",
        track="Management",
        fetch_missing_fn=fake_fetch,
        settings=settings,
        now=t_after_5_days,
    )
    assert st2 == "partial"
    assert calls[-1] == ["deadline"]
    assert facts2["deadline"].value == "2027-02-28"
    assert facts2["fee"].value == "$50"
    assert facts2["eligibility"].value == "Grade 11"


def test_concurrent_opportunity_inserts_produce_single_row(db_url, db_conn):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import psycopg
    from app.llm.memory_cache import save_opportunity_and_facts

    barrier = threading.Barrier(2)

    def _worker(idx: int) -> str:
        with psycopg.connect(db_url) as conn:
            barrier.wait(timeout=5)
            return save_opportunity_and_facts(
                conn,
                opp_type="competitions",
                name="Concurrent Comp",
                edition_year=2027,
                country="India",
                track="Management",
                data={"name": "Concurrent Comp", "worker": idx},
                embedding=_unit_vec(4),
                facts={"deadline": ("2027-03-01", "https://concurrent.edu")},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(_worker, [1, 2]))

    assert ids[0] == ids[1]
    with db_conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS cnt FROM pb_opportunities WHERE lower(name) = 'concurrent comp'")
        assert cur.fetchone()["cnt"] == 1
        cur.execute("SELECT COUNT(*) AS cnt FROM pb_facts WHERE opportunity_id = %s", (ids[0],))
        assert cur.fetchone()["cnt"] == 1


def test_no_student_specific_fields_or_pii_written_to_cache_tables(db_conn):
    import json
    from app.llm.memory_cache import save_opportunity_and_facts

    opp_id = save_opportunity_and_facts(
        db_conn,
        opp_type="competitions",
        name="Public Comp",
        edition_year=2027,
        country="India",
        track="Debate",
        data={
            "name": "Public Comp",
            "relevance_reason": "Fits Aarav Sharma's Debate goal",
            "profile_building_value": "Great for Aarav",
            "student_email": "aarav@example.com",
            "dossier": {
                "name": "Public Comp",
                "relevance_reason": "Nested student text",
                "profile_building_value": "Nested student value",
                "guardian_name": "Meera Sharma",
            },
        },
        embedding=_unit_vec(5),
        facts={"deadline": ("2027-04-01", "https://public.edu")},
    )

    with db_conn.cursor() as cur:
        cur.execute("SELECT data FROM pb_opportunities WHERE id = %s", (opp_id,))
        saved_data = json.dumps(cur.fetchone()["data"])
        cur.execute("SELECT field, value FROM pb_facts WHERE opportunity_id = %s", (opp_id,))
        saved_facts = json.dumps(cur.fetchall())

    for blob in (saved_data, saved_facts):
        low = blob.lower()
        assert "relevance_reason" not in low
        assert "profile_building_value" not in low
        assert "aarav" not in low
        assert "meera" not in low
        assert "student_email" not in low
