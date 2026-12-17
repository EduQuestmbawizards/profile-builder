-- Rollback for 001_pb_initial_schema.sql
-- Drops ONLY the exact pb_ objects created in 001_pb_initial_schema.sql.
-- Do NOT run automatically; review before running in Supabase SQL Editor.

BEGIN;

-- 1. Drop RLS Policies
DROP POLICY pb_facts_select_authenticated ON pb_facts;
DROP POLICY pb_opportunities_select_authenticated ON pb_opportunities;

DROP POLICY pb_roadmap_tasks_update_counsellor ON pb_roadmap_tasks;
DROP POLICY pb_roadmap_tasks_update_student ON pb_roadmap_tasks;
DROP POLICY pb_roadmap_tasks_insert_counsellor ON pb_roadmap_tasks;
DROP POLICY pb_roadmap_tasks_insert_student ON pb_roadmap_tasks;
DROP POLICY pb_roadmap_tasks_select_counsellor ON pb_roadmap_tasks;
DROP POLICY pb_roadmap_tasks_select_student ON pb_roadmap_tasks;

DROP POLICY pb_counsellor_notes_delete_counsellor ON pb_counsellor_notes;
DROP POLICY pb_counsellor_notes_update_counsellor ON pb_counsellor_notes;
DROP POLICY pb_counsellor_notes_insert_counsellor ON pb_counsellor_notes;
DROP POLICY pb_counsellor_notes_select_counsellor ON pb_counsellor_notes;

DROP POLICY pb_reports_update_counsellor ON pb_reports;
DROP POLICY pb_reports_insert_counsellor ON pb_reports;
DROP POLICY pb_reports_select_counsellor ON pb_reports;
DROP POLICY pb_reports_select_student ON pb_reports;

DROP POLICY pb_profiles_update_counsellor ON pb_profiles;
DROP POLICY pb_profiles_update_student ON pb_profiles;
DROP POLICY pb_profiles_insert_counsellor ON pb_profiles;
DROP POLICY pb_profiles_insert_student ON pb_profiles;
DROP POLICY pb_profiles_select_counsellor ON pb_profiles;
DROP POLICY pb_profiles_select_student ON pb_profiles;

DROP POLICY pb_counsellor_students_select_own ON pb_counsellor_students;
DROP POLICY pb_invite_codes_select_own ON pb_invite_codes;
DROP POLICY pb_consent_records_select_own ON pb_consent_records;
DROP POLICY pb_users_select_assigned_counsellor ON pb_users;
DROP POLICY pb_users_select_own ON pb_users;

-- 2. Drop Functions
DROP FUNCTION pb_redeem_invite_code(text, uuid);
DROP FUNCTION pb_is_counsellor_managed_student(uuid);
DROP FUNCTION pb_is_student_consent_verified(uuid);
DROP FUNCTION pb_is_assigned_counsellor(uuid);
DROP FUNCTION pb_is_approved_counsellor();
DROP FUNCTION pb_current_user_role();
DROP FUNCTION pb_has_pb_user();

-- 3. Drop Tables (in reverse dependency order)
DROP TABLE pb_roadmap_tasks;
DROP TABLE pb_facts;
DROP TABLE pb_opportunities;
DROP TABLE pb_counsellor_notes;
DROP TABLE pb_reports;
DROP TABLE pb_profiles;
DROP TABLE pb_counsellor_students;
DROP TABLE pb_invite_codes;
DROP TABLE pb_consent_records;
DROP TABLE pb_users;

-- 4. Drop Enums
DROP TYPE pb_task_status;
DROP TYPE pb_report_status;
DROP TYPE pb_consent_status;
DROP TYPE pb_counsellor_status;
DROP TYPE pb_user_role;

COMMIT;
