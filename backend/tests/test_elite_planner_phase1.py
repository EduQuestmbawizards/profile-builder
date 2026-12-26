from datetime import date
from pathlib import Path

import psycopg
import pytest

from app.llm.sanitizer import sanitize_profile_for_llm
from app.planner_schema import (
    compute_age_years,
    compute_live_date_status,
    find_first_person_ai_phrases,
    strip_tracking_params,
)
from app.seed_catalog import DEFAULT_REFERENCE_HTML, parse_reference_catalog, seed_opportunity_catalog


def test_strip_tracking_params_and_ai_phrases():
    raw = "https://schoolhouse.world/certification/about?utm_source=chatgpt.com&ref_id=1&tab=info"
    cleaned = strip_tracking_params(raw)
    assert cleaned == "https://schoolhouse.world/certification/about?tab=info"

    hits = find_first_person_ai_phrases({
        "summary": "Yes, I would recommend this track.",
        "note": "I would avoid doing both at once.",
        "good": "This pathway strengthens quantitative analysis.",
    })
    assert len(hits) == 2


def test_compute_live_date_status_marks_past_deadlines_closed():
    past = compute_live_date_status(deadline_at="2026-09-11", today=date(2026, 12, 26))
    assert past["is_closed"] is True
    assert past["live_status"] == "closed"

    soon = compute_live_date_status(deadline_at="2027-01-14", today=date(2026, 12, 26))
    assert soon["is_closed"] is False
    assert soon["live_status"] == "closing_soon"
    assert soon["days_left"] == 19

    assert compute_age_years(date(2010, 6, 15), as_of=date(2027, 6, 14)) == 16
    assert compute_age_years(date(2010, 6, 15), as_of=date(2027, 6, 15)) == 17


def test_sanitizer_strips_dob_and_citizenship():
    out = sanitize_profile_for_llm(
        {
            "class_name": "Class 11",
            "date_of_birth": "2010-05-01",
            "dob": "2010-05-01",
            "citizenship": "Indian",
            "goals": {"target": "Medicine"},
        },
        student_name="Ananya Verma",
        student_email="ananya@example.com",
    )
    assert "date_of_birth" not in out
    assert "dob" not in out
    assert "citizenship" not in out
    assert "student_name" not in out


@pytest.mark.skipif(not DEFAULT_REFERENCE_HTML.exists(), reason="Reference HTML not available locally")
def test_seed_catalog_has_no_student_leakage_or_utm_params():
    records = parse_reference_catalog(DEFAULT_REFERENCE_HTML)
    assert len(records) == 44, f"Expected 27+5+12=44, got {len(records)}"
    counts = {k: sum(1 for r in records if r["kind"] == k) for k in ("competition", "enrichment", "summer")}
    assert counts == {"competition": 27, "enrichment": 5, "summer": 12}, counts
    forbidden = ("shreya", "her debate", "her accountancy", "she can", "academic fit: yes", "utm_source=")
    for r in records:
        blob = " ".join(str(r.get(k) or "") for k in ("name", "eligibility", "why_it_matters", "deadline_text", "source_url")).lower()
        for bad in forbidden:
            assert bad not in blob, f"Leaked '{bad}' in catalog row '{r['name']}'"
        if r.get("verification_status") == "verified":
            assert r.get("source_type") == "official"
            assert r.get("source_url")
            assert r.get("checked_at") is not None


def test_migration_008_rls_and_unique_constraints(db_url: str):
    mig_008 = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "008_pb_elite_planner.sql"
    mig_009 = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "009_pb_catalog_review.sql"
    mig_010 = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "010_pb_custom_tabs_and_item_fields.sql"
    mig_011 = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "011_pb_catalog_quotes.sql"
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS pb_api_usage_monthly, pb_planner_item_states, pb_planner_items, pb_planners, pb_opportunity_catalog CASCADE;")
            cur.execute(
                """
                ALTER TABLE pb_profiles
                  DROP COLUMN IF EXISTS date_of_birth,
                  DROP COLUMN IF EXISTS citizenship,
                  DROP COLUMN IF EXISTS expected_graduation_year,
                  DROP COLUMN IF EXISTS summer_availability,
                  DROP COLUMN IF EXISTS program_format_preference;
                """
            )
            cur.execute(mig_008.read_text(encoding="utf-8"))
            cur.execute(mig_009.read_text(encoding="utf-8"))
            cur.execute(mig_010.read_text(encoding="utf-8"))
            cur.execute(mig_011.read_text(encoding="utf-8"))

            if DEFAULT_REFERENCE_HTML.exists():
                count1 = seed_opportunity_catalog(conn, DEFAULT_REFERENCE_HTML)
                count2 = seed_opportunity_catalog(conn, DEFAULT_REFERENCE_HTML)
                assert count1 == count2 and count1 >= 35

            # Duplicate insert must fail unique constraint
            cur.execute(
                """
                INSERT INTO pb_opportunity_catalog (kind, name, cycle_year)
                VALUES ('competition', 'Test Unique Comp', 2027)
                """
            )
            with pytest.raises(psycopg.errors.UniqueViolation):
                cur.execute(
                    """
                    INSERT INTO pb_opportunity_catalog (kind, name, cycle_year)
                    VALUES ('competition', 'test unique comp', 2027)
                    """
                )

            # Student role can SELECT catalog, CANNOT INSERT/UPDATE/DELETE (must run in a transaction for SET LOCAL ROLE)
            with conn.transaction():
                cur.execute("SET LOCAL ROLE authenticated;")
                cur.execute("SELECT count(*) FROM pb_opportunity_catalog;")
                assert cur.fetchone()[0] >= 1
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute(
                        """
                        INSERT INTO pb_opportunity_catalog (kind, name, cycle_year)
                        VALUES ('competition', 'Should Fail', 2027)
                        """
                    )

            # Full RLS isolation tests: Student A, Student B, and Unassigned Counsellor
            stu_a = "11111111-1111-1111-1111-111111111111"
            stu_b = "22222222-2222-2222-2222-222222222222"
            couns_u = "33333333-3333-3333-3333-333333333333"
            for uid, email, role, c_status, couns_status in [
                (stu_a, "a@example.com", "student", "verified", None),
                (stu_b, "b@example.com", "student", "verified", None),
                (couns_u, "cu@example.com", "counsellor", "not_required", "approved"),
            ]:
                cur.execute("INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT DO NOTHING;", (uid, email))
                cur.execute(
                    "INSERT INTO pb_users (id, email, name, role, is_active, consent_status, counsellor_status) VALUES (%s, %s, %s, %s, true, %s, %s) ON CONFLICT DO NOTHING;",
                    (uid, email, email, role, c_status, couns_status),
                )

            cur.execute("SELECT id FROM pb_opportunity_catalog LIMIT 1;")
            cat_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO pb_planners (student_id, status, content) VALUES (%s, 'pending_approval', '{}'::jsonb) RETURNING id;",
                (stu_a,),
            )
            planner_a = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO pb_planner_items (planner_id, catalog_id, rank) VALUES (%s, %s, 1);",
                (planner_a, cat_id),
            )
            cur.execute(
                "INSERT INTO pb_planner_item_states (student_id, catalog_id, decision, score_academic) VALUES (%s, %s, 'Approved by Family', 5);",
                (stu_a, cat_id),
            )

            # Student A can read own planner/items/states, CANNOT set approved_by
            with conn.transaction():
                cur.execute("SET LOCAL ROLE authenticated;")
                cur.execute("SELECT set_config('request.jwt.claim.sub', %s, true);", (stu_a,))
                cur.execute("SELECT count(*) FROM pb_planners WHERE id = %s;", (planner_a,))
                assert cur.fetchone()[0] == 1
                cur.execute("SELECT count(*) FROM pb_planner_items WHERE planner_id = %s;", (planner_a,))
                assert cur.fetchone()[0] == 1
                cur.execute("SELECT count(*) FROM pb_planner_item_states WHERE student_id = %s;", (stu_a,))
                assert cur.fetchone()[0] == 1
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("UPDATE pb_planners SET approved_by = %s WHERE id = %s;", (stu_a, planner_a))

            # Student B CANNOT read Student A's planner, items, or item states
            with conn.transaction():
                cur.execute("SET LOCAL ROLE authenticated;")
                cur.execute("SELECT set_config('request.jwt.claim.sub', %s, true);", (stu_b,))
                cur.execute("SELECT count(*) FROM pb_planners WHERE id = %s;", (planner_a,))
                assert cur.fetchone()[0] == 0
                cur.execute("SELECT count(*) FROM pb_planner_items WHERE planner_id = %s;", (planner_a,))
                assert cur.fetchone()[0] == 0
                cur.execute("SELECT count(*) FROM pb_planner_item_states WHERE student_id = %s;", (stu_a,))
                assert cur.fetchone()[0] == 0
                cur.execute("UPDATE pb_planner_item_states SET decision = 'Deferred' WHERE student_id = %s;", (stu_a,))
                assert cur.rowcount == 0

            # Unassigned counsellor has NO access to Student A's planner, items, or states
            with conn.transaction():
                cur.execute("SET LOCAL ROLE authenticated;")
                cur.execute("SELECT set_config('request.jwt.claim.sub', %s, true);", (couns_u,))
                cur.execute("SELECT count(*) FROM pb_planners WHERE id = %s;", (planner_a,))
                assert cur.fetchone()[0] == 0
                cur.execute("SELECT count(*) FROM pb_planner_items WHERE planner_id = %s;", (planner_a,))
                assert cur.fetchone()[0] == 0
                cur.execute("SELECT count(*) FROM pb_planner_item_states WHERE student_id = %s;", (stu_a,))
                assert cur.fetchone()[0] == 0
