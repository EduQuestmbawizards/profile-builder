-- Phase 1B Migration: Instant Signup & Admin Dashboard Support
-- Adds pb_users.is_active, pb_admin_audit_log, and updates pb_ RLS helpers/policies
-- so revoked users (is_active = false) immediately lose all access, including reading own rows.
-- Runs in a single transaction. Do NOT edit 001_pb_initial_schema.sql.

BEGIN;

-- 1. Add is_active to pb_users
ALTER TABLE pb_users
    ADD COLUMN is_active boolean NOT NULL DEFAULT true;

CREATE INDEX pb_idx_users_is_active ON pb_users (is_active);

-- 2. Admin audit log table
CREATE TABLE pb_admin_audit_log (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    admin_id uuid REFERENCES pb_users(id) ON DELETE SET NULL,
    target_user_id uuid REFERENCES pb_users(id) ON DELETE SET NULL,
    action text NOT NULL,
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX pb_idx_admin_audit_log_created_at ON pb_admin_audit_log (created_at DESC);
CREATE INDEX pb_idx_admin_audit_log_target_user_id ON pb_admin_audit_log (target_user_id);

-- 3. Update pb_ SECURITY DEFINER helper functions to enforce is_active = true
CREATE OR REPLACE FUNCTION pb_has_pb_user()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM pb_users
        WHERE id = auth.uid()
          AND is_active = true
    );
$$;

CREATE OR REPLACE FUNCTION pb_current_user_role()
RETURNS pb_user_role
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT role FROM pb_users
    WHERE id = auth.uid()
      AND is_active = true;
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
          AND is_active = true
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
         AND s.is_active = true
         AND s.role = 'student'
         AND s.consent_status IN ('not_required', 'verified')
        WHERE cs.counsellor_id = auth.uid()
          AND cs.student_id = p_student_id
          AND u.is_active = true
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
          AND is_active = true
          AND role = 'student'
          AND consent_status IN ('not_required', 'verified')
    );
$$;

-- A revoked counsellor's codes must stop working, and a revoked student cannot redeem.
CREATE OR REPLACE FUNCTION pb_redeem_invite_code(p_code text, p_student_id uuid)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_invite pb_invite_codes%ROWTYPE;
    v_counsellor_approved boolean;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pb_users
        WHERE id = p_student_id AND is_active = true AND role = 'student'
    ) THEN
        RAISE EXCEPTION 'Student is not active';
    END IF;

    SELECT * INTO v_invite
    FROM pb_invite_codes
    WHERE code = p_code
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid invite code';
    END IF;

    IF NOT v_invite.is_active THEN
        RAISE EXCEPTION 'Invite code is inactive';
    END IF;

    IF v_invite.expires_at IS NOT NULL AND v_invite.expires_at <= now() THEN
        RAISE EXCEPTION 'Invite code has expired';
    END IF;

    IF v_invite.uses_count >= v_invite.max_uses THEN
        RAISE EXCEPTION 'Invite code has reached maximum uses';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM pb_users
        WHERE id = v_invite.counsellor_id
          AND is_active = true
          AND role = 'counsellor'
          AND counsellor_status = 'approved'
    ) INTO v_counsellor_approved;

    IF NOT v_counsellor_approved THEN
        RAISE EXCEPTION 'Counsellor is not approved';
    END IF;

    IF EXISTS (
        SELECT 1 FROM pb_counsellor_students
        WHERE counsellor_id = v_invite.counsellor_id
          AND student_id = p_student_id
    ) THEN
        RETURN v_invite.counsellor_id;
    END IF;

    UPDATE pb_invite_codes
    SET uses_count = uses_count + 1
    WHERE id = v_invite.id;

    INSERT INTO pb_counsellor_students (counsellor_id, student_id)
    VALUES (v_invite.counsellor_id, p_student_id);

    RETURN v_invite.counsellor_id;
END;
$$;

CREATE FUNCTION pb_is_active_admin()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM pb_users
        WHERE id = auth.uid()
          AND is_active = true
          AND role = 'admin'
    );
$$;

REVOKE ALL ON FUNCTION pb_is_active_admin() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION pb_is_active_admin() TO authenticated, service_role;

-- 4. Update pb_users_select_own policy to block revoked users from reading own row
DROP POLICY pb_users_select_own ON pb_users;
CREATE POLICY pb_users_select_own ON pb_users
    FOR SELECT TO authenticated
    USING (id = auth.uid() AND is_active = true);

-- 5. RLS & explicit GRANTs for pb_admin_audit_log
ALTER TABLE pb_admin_audit_log ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON pb_admin_audit_log FROM anon, authenticated;
REVOKE ALL ON pb_admin_audit_log FROM service_role;
GRANT SELECT, INSERT ON pb_admin_audit_log TO service_role;
GRANT SELECT ON pb_admin_audit_log TO authenticated;

CREATE POLICY pb_admin_audit_log_select_admin ON pb_admin_audit_log
    FOR SELECT TO authenticated
    USING (pb_is_active_admin());

COMMIT;