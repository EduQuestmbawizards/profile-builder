-- 004_pb_phase4_cache_rollback.sql
-- Rollback for 004_pb_phase4_cache.sql

BEGIN;

DROP INDEX IF EXISTS pb_idx_facts_opp_field;
DROP INDEX IF EXISTS pb_idx_opportunities_embedding;
DROP INDEX IF EXISTS pb_idx_opportunities_lookup;

ALTER TABLE pb_opportunities
    DROP COLUMN IF EXISTS track;

COMMIT;
