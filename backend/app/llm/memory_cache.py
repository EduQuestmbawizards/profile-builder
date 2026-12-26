import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx
import psycopg
from psycopg.rows import dict_row

from app.config import Settings
from app.llm.dev_recorder import record_or_replay
from app.llm.gemini_client import LLMError

logger = logging.getLogger("pb.memory_cache")

EMBEDDING_DIMENSIONS = 1536

FACT_TTL_DAYS: dict[str, int] = {
    "deadline": 3,
    "openings": 3,
    "fee": 30,
    "eligibility": 30,
    "college_programs": 90,
    "colleges": 90,
    "career_theory": 180,
    "what_it_is": 180,
    "organizer": 180,
    "format": 180,
    "past_editions": 180,
}

_STUDENT_SPECIFIC_KEYS = frozenset(
    {
        "relevance_reason",
        "profile_building_value",
        "student_id",
        "student_name",
        "student_email",
        "guardian_name",
        "guardian_email",
    }
)


def strip_student_specific_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Ensure no student-specific text or PII is written into shared cache tables."""
    cleaned: dict[str, Any] = {}
    for k, v in (data or {}).items():
        if k in _STUDENT_SPECIFIC_KEYS:
            continue
        if isinstance(v, dict):
            cleaned[k] = strip_student_specific_fields(v)
        else:
            cleaned[k] = v
    return cleaned


@dataclass
class CachedFact:
    field: str
    value: str
    source_url: str
    verified_at: datetime
    expires_at: datetime


@dataclass
class CacheLookupResult:
    opportunity_id: str | None
    data: dict[str, Any]
    valid_facts: dict[str, CachedFact] = field(default_factory=dict)
    expired_fields: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    match_type: str = "miss"  # exact | vector | miss


def fact_ttl_days(field_name: str) -> int:
    return FACT_TTL_DAYS.get(field_name.strip().lower(), 30)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def get_embedding(text: str, settings: Settings) -> list[float]:
    """Generate a 1536-dim embedding using configured provider from env (with record/replay)."""
    provider = (settings.llm_provider or "openai").strip().lower()
    use_gemini = provider == "gemini" and bool((settings.gemini_embedding_model or "").strip())

    if use_gemini:
        model = settings.gemini_embedding_model.strip()
        model_ref = model if model.startswith("models/") else f"models/{model}"

        def _live_gemini() -> list[float]:
            if not settings.gemini_api_key:
                raise LLMError("GEMINI_API_KEY is not configured")
            res = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/{model_ref}:embedContent",
                headers={
                    "x-goog-api-key": settings.gemini_api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "model": model_ref,
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": EMBEDDING_DIMENSIONS,
                },
                timeout=float(settings.llm_timeout_seconds),
                follow_redirects=False,
            )
            res.raise_for_status()
            vec = [float(v) for v in res.json()["embedding"]["values"]]
            if len(vec) != EMBEDDING_DIMENSIONS:
                raise LLMError(
                    f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSIONS}, got {len(vec)}"
                )
            return vec

        return record_or_replay(
            kind="embedding",
            request_spec={"provider": "gemini", "model": model_ref, "text": text},
            settings=settings,
            live_fn=_live_gemini,
            on_missing_error=LLMError,
        )

    model = (settings.openai_embedding_model or "").strip()
    if not model:
        raise LLMError("OPENAI_EMBEDDING_MODEL is not configured")

    def _live() -> list[float]:
        if not settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY is not configured")
        res = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            json={"model": model, "input": text},
            timeout=float(settings.llm_timeout_seconds),
            follow_redirects=False,
        )
        res.raise_for_status()
        vec = [float(v) for v in res.json()["data"][0]["embedding"]]
        if len(vec) != EMBEDDING_DIMENSIONS:
            raise LLMError(
                f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSIONS}, got {len(vec)}"
            )
        return vec

    vec = record_or_replay(
        kind="embedding",
        request_spec={"model": model, "input": text},
        settings=settings,
        live_fn=_live,
        on_missing_error=LLMError,
    )
    if len(vec) != EMBEDDING_DIMENSIONS:
        raise LLMError(
            f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSIONS}, got {len(vec)}"
        )
    return vec


def _vector_schema(conn: psycopg.Connection[Any]) -> str | None:
    """Return the schema where pgvector is installed (e.g. 'extensions' or 'public'), or None."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.nspname
            FROM pg_extension e
            JOIN pg_namespace n ON n.oid = e.extnamespace
            WHERE e.extname = 'vector'
            """
        )
        row = cur.fetchone()
        if not row:
            return None
        schema = str(row["nspname"] if isinstance(row, dict) else row[0])
        return schema if re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", schema) else None


def _has_pgvector(conn: psycopg.Connection[Any]) -> bool:
    return _vector_schema(conn) is not None


def lookup_cached_opportunity(
    conn: psycopg.Connection[Any],
    *,
    opp_type: str,
    name: str,
    edition_year: int | None,
    country: str,
    track: str = "",
    query_embedding: list[float] | None = None,
    required_fields: tuple[str, ...] = ("deadline", "fee", "eligibility"),
    similarity_threshold: float = 0.85,
    now: datetime | None = None,
) -> CacheLookupResult:
    """
    1. Exact match on (type, lower(name), edition_year, lower(country), lower(track)).
    2. Vector similarity match (>= threshold) ONLY if name, edition_year, country, and track also match.
    """
    now_dt = now or datetime.now(timezone.utc)
    norm_name = (name or "").strip().lower()
    norm_country = (country or "").strip().lower()
    norm_track = (track or "").strip().lower()
    yr_val = edition_year or 0

    matched_row: dict[str, Any] | None = None
    match_type = "miss"

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id::text, type, name, edition_year, country, track, data
            FROM pb_opportunities
            WHERE type = %s
              AND lower(name) = %s
              AND COALESCE(edition_year, 0) = %s
              AND COALESCE(lower(country), '') = %s
              AND lower(track) = %s
            LIMIT 1
            """,
            (opp_type, norm_name, yr_val, norm_country, norm_track),
        )
        matched_row = cur.fetchone()
        if matched_row:
            match_type = "exact"
        elif query_embedding is not None:
            vec_schema = _vector_schema(conn)
            if vec_schema:
                vec_lit = "[" + ",".join(f"{x:.8f}" for x in query_embedding) + "]"
                op = f"OPERATOR({vec_schema}.<=>)"
                cur.execute(
                    f"""
                    SELECT id::text, type, name, edition_year, country, track, data,
                           1 - (embedding {op} %s::{vec_schema}.vector) AS sim
                    FROM pb_opportunities
                    WHERE embedding IS NOT NULL
                      AND type = %s
                      AND lower(name) = %s
                      AND COALESCE(edition_year, 0) = %s
                      AND COALESCE(lower(country), '') = %s
                      AND lower(track) = %s
                    ORDER BY embedding {op} %s::{vec_schema}.vector ASC
                    LIMIT 1
                    """,
                    (vec_lit, opp_type, norm_name, yr_val, norm_country, norm_track, vec_lit),
                )
                row = cur.fetchone()
                if row and float(row["sim"]) >= similarity_threshold:
                    matched_row = row
                    match_type = "vector"
            else:
                cur.execute(
                    """
                    SELECT id::text, type, name, edition_year, country, track, data, embedding
                    FROM pb_opportunities
                    WHERE embedding IS NOT NULL
                      AND type = %s
                      AND lower(name) = %s
                      AND COALESCE(edition_year, 0) = %s
                      AND COALESCE(lower(country), '') = %s
                      AND lower(track) = %s
                    """,
                    (opp_type, norm_name, yr_val, norm_country, norm_track),
                )
                best_sim = -1.0
                for row in cur.fetchall():
                    emb = row.get("embedding")
                    if emb:
                        sim = _cosine_similarity(query_embedding, [float(v) for v in emb])
                        if sim >= similarity_threshold and sim > best_sim:
                            best_sim = sim
                            matched_row = row
                            match_type = "vector"

    if not matched_row:
        return CacheLookupResult(
            opportunity_id=None,
            data={},
            missing_fields=list(required_fields),
            match_type="miss",
        )

    opp_id = matched_row["id"]
    valid_facts: dict[str, CachedFact] = {}
    expired_fields: list[str] = []

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT field, value, source_url, verified_at, expires_at
            FROM pb_facts
            WHERE opportunity_id = %s
            """,
            (opp_id,),
        )
        for frow in cur.fetchall():
            f_name = str(frow["field"])
            exp = frow["expires_at"]
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            ver = frow["verified_at"]
            if ver.tzinfo is None:
                ver = ver.replace(tzinfo=timezone.utc)
            if exp > now_dt:
                valid_facts[f_name] = CachedFact(
                    field=f_name,
                    value=str(frow["value"]),
                    source_url=str(frow["source_url"]),
                    verified_at=ver,
                    expires_at=exp,
                )
            else:
                expired_fields.append(f_name)

    missing_fields = [
        f for f in required_fields if f not in valid_facts and f not in expired_fields
    ]

    logger.info(
        "Memory cache %s: opp_id=%s valid=%s expired=%s missing=%s",
        match_type,
        opp_id,
        sorted(valid_facts.keys()),
        sorted(expired_fields),
        sorted(missing_fields),
    )
    return CacheLookupResult(
        opportunity_id=opp_id,
        data=dict(matched_row.get("data") or {}),
        valid_facts=valid_facts,
        expired_fields=expired_fields,
        missing_fields=missing_fields,
        match_type=match_type,
    )


def _has_opp_v2_columns(conn: psycopg.Connection[Any]) -> bool:
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS cnt FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'pb_opportunities'
                  AND column_name IN ('section_kind', 'field_tags')
                """
            )
            row = cur.fetchone()
            return bool(row and int(row["cnt"]) == 2)
    except Exception:
        return False


def save_opportunity_and_facts(
    conn: psycopg.Connection[Any],
    *,
    opp_type: str,
    name: str,
    edition_year: int | None,
    country: str,
    track: str = "",
    section_kind: str = "",
    field_tags: list[str] | None = None,
    data: dict[str, Any],
    embedding: list[float] | None,
    facts: dict[str, tuple[str, str]],
    now: datetime | None = None,
) -> str:
    """
    Save public opportunity metadata and per-fact TTLs to pb_opportunities & pb_facts.
    Never stores student PII.
    """
    now_dt = now or datetime.now(timezone.utc)
    if embedding is not None and len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError(f"Expected {EMBEDDING_DIMENSIONS}-dim embedding, got {len(embedding)}")

    vec_schema = _vector_schema(conn)
    has_vec = vec_schema is not None
    emb_param: Any = None
    if embedding is not None:
        emb_param = (
            "[" + ",".join(f"{x:.8f}" for x in embedding) + "]"
            if has_vec
            else [float(x) for x in embedding]
        )

    public_data = strip_student_specific_fields(data)
    cast = f"::{vec_schema}.vector" if vec_schema else "::float8[]"
    has_v2_cols = _has_opp_v2_columns(conn)

    with conn.transaction():
        with conn.cursor(row_factory=dict_row) as cur:
            if emb_param is not None and has_v2_cols:
                cur.execute(
                    f"""
                    INSERT INTO pb_opportunities (type, name, edition_year, country, track, section_kind, field_tags, data, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s{cast})
                    ON CONFLICT (type, lower(name), COALESCE(edition_year, 0), COALESCE(lower(country), ''), lower(track))
                    DO UPDATE SET
                        section_kind = CASE WHEN EXCLUDED.section_kind <> '' THEN EXCLUDED.section_kind ELSE pb_opportunities.section_kind END,
                        field_tags = CASE WHEN cardinality(EXCLUDED.field_tags) > 0 THEN EXCLUDED.field_tags ELSE pb_opportunities.field_tags END,
                        data = EXCLUDED.data,
                        embedding = COALESCE(EXCLUDED.embedding, pb_opportunities.embedding),
                        updated_at = now()
                    RETURNING id::text
                    """,
                    (
                        opp_type,
                        name.strip(),
                        edition_year,
                        country.strip(),
                        track.strip(),
                        (section_kind or opp_type).strip(),
                        [str(t).strip().lower() for t in (field_tags or []) if str(t).strip()],
                        psycopg.types.json.Jsonb(public_data),
                        emb_param,
                    ),
                )
            elif emb_param is not None:
                cur.execute(
                    f"""
                    INSERT INTO pb_opportunities (type, name, edition_year, country, track, data, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s{cast})
                    ON CONFLICT (type, lower(name), COALESCE(edition_year, 0), COALESCE(lower(country), ''), lower(track))
                    DO UPDATE SET
                        data = EXCLUDED.data,
                        embedding = COALESCE(EXCLUDED.embedding, pb_opportunities.embedding),
                        updated_at = now()
                    RETURNING id::text
                    """,
                    (
                        opp_type,
                        name.strip(),
                        edition_year,
                        country.strip(),
                        track.strip(),
                        psycopg.types.json.Jsonb(public_data),
                        emb_param,
                    ),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO pb_opportunities (type, name, edition_year, country, track, data)
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (type, lower(name), COALESCE(edition_year, 0), COALESCE(lower(country), ''), lower(track))
                    DO UPDATE SET
                        data = EXCLUDED.data,
                        updated_at = now()
                    RETURNING id::text
                    """,
                    (
                        opp_type,
                        name.strip(),
                        edition_year,
                        country.strip(),
                        track.strip(),
                        psycopg.types.json.Jsonb(public_data),
                    ),
                )
            opp_id = cur.fetchone()["id"]

            for field_name, (val, src_url) in facts.items():
                ttl = fact_ttl_days(field_name)
                expires_at = now_dt + timedelta(days=ttl)
                cur.execute(
                    """
                    INSERT INTO pb_facts (opportunity_id, field, value, source_url, verified_at, expires_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (opportunity_id, field)
                    DO UPDATE SET
                        value = EXCLUDED.value,
                        source_url = EXCLUDED.source_url,
                        verified_at = EXCLUDED.verified_at,
                        expires_at = EXCLUDED.expires_at
                    """,
                    (opp_id, field_name, val, src_url, now_dt, expires_at),
                )
    return opp_id


def research_with_cache(
    conn: psycopg.Connection[Any],
    *,
    opp_type: str,
    name: str,
    query_text: str,
    edition_year: int | None,
    country: str,
    track: str = "",
    required_fields: tuple[str, ...] = ("deadline", "fee", "eligibility"),
    fetch_missing_fn: Callable[[list[str]], tuple[dict[str, Any], dict[str, tuple[str, str]]]],
    settings: Settings,
    now: datetime | None = None,
) -> tuple[dict[str, Any], dict[str, CachedFact], str]:
    """
    Phase 4 memory check + partial refresh:
    - Returns (data, facts_by_field, cache_status['hit'|'partial'|'miss'])
    - Only calls fetch_missing_fn for missing or expired fields.
    """
    now_dt = now or datetime.now(timezone.utc)
    emb = get_embedding(query_text, settings)
    lookup = lookup_cached_opportunity(
        conn,
        opp_type=opp_type,
        name=name,
        edition_year=edition_year,
        country=country,
        track=track,
        query_embedding=emb,
        required_fields=required_fields,
        now=now_dt,
    )

    to_fetch = list(dict.fromkeys([*lookup.expired_fields, *lookup.missing_fields]))
    if lookup.opportunity_id and not to_fetch:
        return lookup.data, lookup.valid_facts, "hit"

    new_data, new_facts = fetch_missing_fn(to_fetch)
    merged_data = {**lookup.data, **new_data}
    if merged_data or new_facts:
        save_opportunity_and_facts(
            conn,
            opp_type=opp_type,
            name=name,
            edition_year=edition_year,
            country=country,
            track=track,
            data=merged_data,
            embedding=emb,
            facts=new_facts,
            now=now_dt,
        )

    combined_facts = dict(lookup.valid_facts)
    for k, (val, src) in new_facts.items():
        combined_facts[k] = CachedFact(
            field=k,
            value=val,
            source_url=src,
            verified_at=now_dt,
            expires_at=now_dt + timedelta(days=fact_ttl_days(k)),
        )
    status_label = "partial" if lookup.opportunity_id else "miss"
    return merged_data, combined_facts, status_label
