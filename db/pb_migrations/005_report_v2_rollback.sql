-- 005_report_v2_rollback.sql
-- Rollback for 005_report_v2.sql

BEGIN;

DROP POLICY IF EXISTS pb_chat_messages_select_counsellor ON pb_chat_messages;
DROP POLICY IF EXISTS pb_chat_messages_select_student ON pb_chat_messages;
DROP POLICY IF EXISTS pb_chat_threads_select_counsellor ON pb_chat_threads;
DROP POLICY IF EXISTS pb_chat_threads_select_student ON pb_chat_threads;
DROP POLICY IF EXISTS pb_report_chunks_select_counsellor ON pb_report_chunks;
DROP POLICY IF EXISTS pb_report_chunks_select_student ON pb_report_chunks;
DROP POLICY IF EXISTS pb_report_sections_select_counsellor ON pb_report_sections;
DROP POLICY IF EXISTS pb_report_sections_select_student ON pb_report_sections;
DROP POLICY IF EXISTS pb_curated_resources_select_active ON pb_curated_resources;
DROP POLICY IF EXISTS pb_content_blocks_select_active ON pb_content_blocks;

DROP TABLE IF EXISTS pb_chat_messages;
DROP TABLE IF EXISTS pb_chat_threads;
DROP TABLE IF EXISTS pb_report_chunks;
DROP TABLE IF EXISTS pb_report_sections;
DROP TABLE IF EXISTS pb_curated_resources;
DROP TABLE IF EXISTS pb_content_blocks;

ALTER TABLE pb_users DROP COLUMN IF EXISTS ngo_certificate_enabled;
ALTER TABLE pb_reports DROP COLUMN IF EXISTS schema_version;
ALTER TABLE pb_report_jobs
    DROP COLUMN IF EXISTS cost_counters,
    DROP COLUMN IF EXISTS section_statuses;
ALTER TABLE pb_opportunities
    DROP COLUMN IF EXISTS field_tags,
    DROP COLUMN IF EXISTS section_kind;

COMMIT;
