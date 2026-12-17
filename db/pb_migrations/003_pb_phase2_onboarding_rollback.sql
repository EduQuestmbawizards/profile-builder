-- Rollback for 003_pb_phase2_onboarding.sql
-- Drops ONLY the objects added in 003_pb_phase2_onboarding.sql.
-- Do NOT run automatically; review before running in Supabase SQL Editor.

BEGIN;

DROP POLICY pb_report_jobs_select_counsellor ON pb_report_jobs;
DROP POLICY pb_report_jobs_select_student ON pb_report_jobs;
DROP INDEX pb_uq_report_jobs_one_running_per_student;
DROP INDEX pb_idx_report_jobs_triggered_by;
DROP INDEX pb_idx_report_jobs_student_id;
DROP TABLE pb_report_jobs;
DROP TYPE pb_report_job_status;

DROP POLICY pb_profiler_outputs_select_counsellor ON pb_profiler_outputs;
DROP POLICY pb_profiler_outputs_select_student ON pb_profiler_outputs;
DROP TABLE pb_profiler_outputs;

ALTER TABLE pb_profiles
    DROP CONSTRAINT pb_chk_profiles_onboarding_step,
    DROP COLUMN is_complete,
    DROP COLUMN onboarding_step;

COMMIT;
