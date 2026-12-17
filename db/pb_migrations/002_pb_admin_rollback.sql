-- Rollback for 002_pb_admin.sql
-- Reverts ONLY the objects added/changed in 002_pb_admin.sql.
-- Do NOT run automatically; review before running in Supabase SQL Editor.

BEGIN;

DROP POLICY pb_admin_audit_log_select_admin ON pb_admin_audit_log;
DROP TABLE pb_admin_audit_log;

DROP POLICY pb_users_select_own ON pb_users;
CREATE POLICY pb_users_select_own ON pb_users
    FOR SELECT TO authenticated
    USING (id = auth.uid());

DROP FUNCTION pb_is_active_admin();

CREATE OR REPLACE FUNCTION pb_has_pb_user()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM pb_users WHERE id = auth.uid()
    );
$$;

CREATE OR REPLACE FUNCTION pb_current_user_role()
RETURNS pb_user_role
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT role FROM pb_users WHERE id = auth.uid();
$$;

CREATE OR REPLACE FUNCTION pb_is_approved_counsellor()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM pb_users
        WHERE id = auth.uid()
          AND role = 'counsellor'
          AND counsellor_status = 'approved'
    );
$$;

CREATE OR REPLACE FUNCTION pb_is_assigned_counsellor(p_student_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM pb_counsellor_students cs
        JOIN pb_users u ON u.id = cs.counsellor_id
        JOIN pb_users s ON s.id = cs.student_id
         AND s.role = 'student'
         AND s.consent_status IN ('not_required', 'verified')
        WHERE cs.counsellor_id = auth.uid()
          AND cs.student_id = p_student_id
          AND u.role = 'counsellor'
          AND u.counsellor_status = 'approved'
    );
$$;

CREATE OR REPLACE FUNCTION pb_is_student_consent_verified(p_student_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM pb_users
        WHERE id = p_student_id
          AND role = 'student'
          AND consent_status IN ('not_required', 'verified')
    );
$$;

DROP INDEX pb_idx_users_is_active;
ALTER TABLE pb_users DROP COLUMN is_active;

COMMIT;
