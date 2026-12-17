-- Phase 2 Migration: Onboarding Wizard & Basic Report Generation
-- Adds onboarding_step / is_complete to pb_profiles,
-- backend-only writable pb_profiler_outputs, and pb_report_jobs (one running job per student).
-- Runs in a single transaction. Do NOT edit 001 or 002.

BEGIN;

-- 1. Extend pb_profiles for multi-step onboarding draft
ALTER TABLE pb_profiles
    ADD COLUMN onboarding_step integer NOT NULL DEFAULT 1,
    ADD COLUMN is_complete boolean NOT NULL DEFAULT false;

ALTER TABLE pb_profiles
    ADD CONSTRAINT pb_chk_profiles_onboarding_step CHECK (onboarding_step >= 1 AND onboarding_step <= 6);

-- 2. Backend-only writable table for Profiler structured output & follow-up Q&A
CREATE TABLE pb_profiler_outputs (
    student_id uuid PRIMARY KEY REFERENCES pb_users(id) ON DELETE CASCADE,
    profiler_output jsonb NOT NULL DEFAULT '{}'::jsonb,
    follow_up_answers jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE pb_profiler_outputs ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON pb_profiler_outputs FROM anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON pb_profiler_outputs TO service_role;
GRANT SELECT ON pb_profiler_outputs TO authenticated;

CREATE POLICY pb_profiler_outputs_select_student ON pb_profiler_outputs
    FOR SELECT TO authenticated
    USING (student_id = auth.uid() AND pb_is_student_consent_verified(student_id));

CREATE POLICY pb_profiler_outputs_select_counsellor ON pb_profiler_outputs
    FOR SELECT TO authenticated
    USING (pb_is_assigned_counsellor(student_id));

-- 3. Report generation jobs table (live step tracking, concurrency lock & per-user rate limiting)
CREATE TYPE pb_report_job_status AS ENUM ('running', 'completed', 'failed');

CREATE TABLE pb_report_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    triggered_by uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    status pb_report_job_status NOT NULL DEFAULT 'running',
    current_step text NOT NULL DEFAULT 'starting',
    error_message text,
    report_id uuid REFERENCES pb_reports(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX pb_idx_report_jobs_student_id ON pb_report_jobs (student_id, created_at DESC);
CREATE INDEX pb_idx_report_jobs_triggered_by ON pb_report_jobs (triggered_by, created_at DESC);
CREATE UNIQUE INDEX pb_uq_report_jobs_one_running_per_student
    ON pb_report_jobs (student_id)
    WHERE status = 'running';

ALTER TABLE pb_report_jobs ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON pb_report_jobs FROM anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON pb_report_jobs TO service_role;
GRANT SELECT ON pb_report_jobs TO authenticated;

-- Uses 002's is_active and consent-aware helper functions
CREATE POLICY pb_report_jobs_select_student ON pb_report_jobs
    FOR SELECT TO authenticated
    USING (student_id = auth.uid() AND pb_is_student_consent_verified(student_id));

CREATE POLICY pb_report_jobs_select_counsellor ON pb_report_jobs
    FOR SELECT TO authenticated
    USING (pb_is_assigned_counsellor(student_id));

COMMIT;
