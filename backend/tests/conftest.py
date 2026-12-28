import os
import re
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app import security
from app.config import get_settings
from app.db import close_pool
from app.main import app
from app.llm.researcher import reset_daily_search_quota
from app.routers.auth import reset_signup_rate_limiter
from tests.jwt_helpers import (
    TEST_ISSUER,
    TEST_SUPABASE_URL,
    TestJWKSClient,
    make_test_jwt as make_jwt,
)

MIGRATION_001_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "001_pb_initial_schema.sql"
MIGRATION_002_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "002_pb_admin.sql"
MIGRATION_003_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "003_pb_phase2_onboarding.sql"
MIGRATION_004_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "004_pb_phase4_cache.sql"
MIGRATION_005_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "005_report_v2.sql"
MIGRATION_006_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "006_pb_cds.sql"
MIGRATION_007_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "007_pb_cds_verified.sql"
MIGRATION_008_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "008_pb_elite_planner.sql"
MIGRATION_009_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "009_pb_catalog_review.sql"
MIGRATION_010_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "010_pb_custom_tabs_and_item_fields.sql"
MIGRATION_011_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "011_pb_catalog_quotes.sql"
MIGRATION_012_PATH = Path(__file__).resolve().parents[2] / "db" / "pb_migrations" / "012_pb_planner_messages.sql"


def get_test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        raise RuntimeError(
            "TEST_DATABASE_URL must be set to a local Postgres database for RLS tests"
        )
    if "supabase.co" in url or "pooler.supabase.com" in url:
        raise RuntimeError("Refusing to run destructive tests against a remote Supabase URL")
    return url


@pytest.fixture(scope="session", autouse=True)
def mock_jwks_client():
    original = security._get_jwks_client
    security._get_jwks_client = lambda _url: TestJWKSClient()
    yield
    security._get_jwks_client = original


@pytest.fixture(scope="session")
def db_url() -> str:
    url = get_test_db_url()
    os.environ["DATABASE_URL"] = url
    os.environ["SUPABASE_URL"] = TEST_SUPABASE_URL
    os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
    os.environ["APP_ENV"] = "development"
    os.environ["FRONTEND_URL"] = "http://localhost:3000"
    os.environ["SMTP_HOST"] = ""
    os.environ["SMTP_FROM_EMAIL"] = ""
    os.environ["LLM_PROVIDER"] = "gemini"
    os.environ["RESEARCH_APPROACH"] = "tavily"
    os.environ["DEV_API_MODE"] = "off"
    os.environ["GEMINI_API_KEY"] = "test-gemini-key"
    os.environ["GEMINI_MODEL"] = "gemini-2.5-flash"
    os.environ["OPENAI_MODEL"] = "gpt-4o-mini"
    os.environ["OPENAI_EMBEDDING_MODEL"] = "text-embedding-3-small"
    get_settings.cache_clear()
    close_pool()
    return url


@pytest.fixture(scope="session", autouse=True)
def setup_local_supabase_db(db_url: str):
    """
    Initialize a clean local Postgres database mimicking Supabase:
    - anon, authenticated, service_role roles
    - auth.users table and auth.uid() function
    - Supabase default privileges (EXECUTE on new functions granted to authenticated & anon)
    - Runs 001_pb_initial_schema.sql
    """
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            # Clean schema for fresh test run
            cur.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")
            cur.execute("DROP SCHEMA IF EXISTS auth CASCADE; CREATE SCHEMA auth;")

            # Create Supabase-like roles if missing
            for role_name, attrs in [
                ("anon", "NOLOGIN NOINHERIT"),
                ("authenticated", "NOLOGIN NOINHERIT"),
                ("service_role", "NOLOGIN BYPASSRLS"),
            ]:
                cur.execute(
                    f"""
                    DO $$
                    BEGIN
                        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role_name}') THEN
                            CREATE ROLE {role_name} {attrs};
                        END IF;
                    END $$;
                    """
                )

            cur.execute("GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;")
            cur.execute("GRANT ALL ON SCHEMA public TO service_role;")

            # Mimic Supabase default privileges: new functions are executable by authenticated & anon
            cur.execute(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO anon, authenticated;"
            )

            # Minimal auth.users & auth.uid()
            cur.execute(
                """
                CREATE TABLE auth.users (
                    id uuid PRIMARY KEY,
                    email text NOT NULL
                );
                CREATE FUNCTION auth.uid() RETURNS uuid
                LANGUAGE sql STABLE
                AS $$
                    SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid;
                $$;
                GRANT USAGE ON SCHEMA auth TO anon, authenticated, service_role;
                GRANT EXECUTE ON FUNCTION auth.uid() TO anon, authenticated, service_role;
                """
            )

            # Apply 001_pb_initial_schema.sql and 002_pb_admin.sql
            sql_001 = MIGRATION_001_PATH.read_text(encoding="utf-8")
            # If local Postgres doesn't have pgvector compiled, substitute vector(1536) for local test
            cur.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
            has_vector = bool(cur.fetchone())
            if has_vector:
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            else:
                sql_001 = re.sub(r"\bvector\(\d+\)", "float8[]", sql_001)

            cur.execute(sql_001)
            cur.execute(MIGRATION_002_PATH.read_text(encoding="utf-8"))
            cur.execute(MIGRATION_003_PATH.read_text(encoding="utf-8"))
            sql_004 = MIGRATION_004_PATH.read_text(encoding="utf-8")
            if not has_vector:
                sql_004 = re.sub(
                    r"CREATE INDEX\s+pb_idx_opportunities_embedding[\s\S]*?;",
                    "",
                    sql_004,
                )
            cur.execute(sql_004)
            sql_005 = MIGRATION_005_PATH.read_text(encoding="utf-8")
            if not has_vector:
                sql_005 = re.sub(r"\bvector\(\d+\)", "float8[]", sql_005)
                sql_005 = re.sub(
                    r"CREATE INDEX\s+pb_idx_report_chunks_embedding[\s\S]*?;",
                    "",
                    sql_005,
                )
            cur.execute(sql_005)
            cur.execute(MIGRATION_006_PATH.read_text(encoding="utf-8"))
            cur.execute(MIGRATION_007_PATH.read_text(encoding="utf-8"))
            cur.execute(MIGRATION_008_PATH.read_text(encoding="utf-8"))
            cur.execute(MIGRATION_009_PATH.read_text(encoding="utf-8"))
            cur.execute(MIGRATION_010_PATH.read_text(encoding="utf-8"))
            cur.execute(MIGRATION_011_PATH.read_text(encoding="utf-8"))
            cur.execute(MIGRATION_012_PATH.read_text(encoding="utf-8"))
    yield
    close_pool()


@pytest.fixture(autouse=True)
def clean_pb_tables(db_url: str):
    """Truncate pb_ and auth.users tables before each test."""
    reset_signup_rate_limiter()
    reset_daily_search_quota()
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                TRUNCATE TABLE
                    pb_api_usage_monthly,
                    pb_planner_item_states,
                    pb_planner_items,
                    pb_planners,
                    pb_opportunity_catalog,
                    pb_student_cds,
                    pb_cds,
                    pb_chat_messages,
                    pb_chat_threads,
                    pb_report_chunks,
                    pb_report_sections,
                    pb_curated_resources,
                    pb_content_blocks,
                    pb_report_jobs,
                    pb_profiler_outputs,
                    pb_admin_audit_log,
                    pb_roadmap_tasks,
                    pb_facts,
                    pb_opportunities,
                    pb_counsellor_notes,
                    pb_reports,
                    pb_profiles,
                    pb_counsellor_students,
                    pb_invite_codes,
                    pb_consent_records,
                    pb_users,
                    auth.users
                CASCADE;
                """
            )


@pytest.fixture
def db_conn(db_url: str):
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        yield conn


@pytest.fixture
def client(db_url: str) -> TestClient:
    return TestClient(app)


def create_auth_user(conn: psycopg.Connection[Any], user_id: str, email: str) -> None:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, %s)",
                (user_id, email),
            )


def as_authenticated(conn: psycopg.Connection[Any], user_id: str):
    """Context helper: execute queries as Postgres `authenticated` role with auth.uid() = user_id."""
    cur = conn.cursor()
    cur.execute("SET LOCAL ROLE authenticated;")
    cur.execute("SELECT set_config('request.jwt.claim.sub', %s, true);", (user_id,))
    return cur


def as_service_role(conn: psycopg.Connection[Any]):
    """Context helper: execute queries as Postgres `service_role`."""
    cur = conn.cursor()
    cur.execute("SET LOCAL ROLE service_role;")
    return cur
