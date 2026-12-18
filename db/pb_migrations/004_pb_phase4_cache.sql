-- 004_pb_phase4_cache.sql
-- Phase 4 shared cache enhancements for pb_opportunities and pb_facts.

BEGIN;

ALTER TABLE pb_opportunities
    ADD COLUMN IF NOT EXISTS track text NOT NULL DEFAULT '';

CREATE INDEX pb_idx_opportunities_lookup
    ON pb_opportunities (type, lower(name), COALESCE(edition_year, 0), COALESCE(lower(country), ''), lower(track));

CREATE INDEX pb_idx_opportunities_embedding
    ON pb_opportunities USING hnsw (embedding vector_cosine_ops);

CREATE INDEX pb_idx_facts_opp_field
    ON pb_facts (opportunity_id, field);

COMMIT;
