-- Phase 1 Initial Schema for AI Profile Builder
-- All objects are prefixed with pb_ to isolate from existing tables in the shared Supabase project.
-- Runs in a single transaction; any name clash aborts and rolls back cleanly.
-- Note: Requires the pgvector extension (`vector` type) for pb_opportunities.embedding.

BEGIN;

-- 1. Enums
CREATE TYPE pb_user_role AS ENUM ('student', 'counsellor', 'admin');
CREATE TYPE pb_counsellor_status AS ENUM ('pending', 'approved', 'rejected');
CREATE TYPE pb_consent_status AS ENUM ('not_required', 'pending', 'verified');
CREATE TYPE pb_report_status AS ENUM ('draft', 'published');
CREATE TYPE pb_task_status AS ENUM ('todo', 'in_progress', 'done');

-- 2. Tables
CREATE TABLE pb_users (
    id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    role pb_user_role NOT NULL,
    name text NOT NULL,
    email text NOT NULL,
    counsellor_status pb_counsellor_status,
    is_minor boolean NOT NULL DEFAULT false,
    consent_status pb_consent_status NOT NULL DEFAULT 'not_required',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pb_uq_users_email UNIQUE (email),
    CONSTRAINT pb_chk_counsellor_status_role CHECK (
        (role = 'counsellor' AND counsellor_status IS NOT NULL)
        OR (role <> 'counsellor' AND counsellor_status IS NULL)
    )
);

CREATE TABLE pb_consent_records (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    guardian_name text NOT NULL,
    guardian_email text NOT NULL,
    token_hash text NOT NULL,
    token_expires_at timestamptz NOT NULL,
    verified_at timestamptz,
    consent_version text NOT NULL DEFAULT 'v1',
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pb_uq_consent_token_hash UNIQUE (token_hash)
);

CREATE TABLE pb_invite_codes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code text NOT NULL,
    counsellor_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    max_uses integer NOT NULL DEFAULT 25,
    uses_count integer NOT NULL DEFAULT 0,
    expires_at timestamptz,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pb_uq_invite_codes_code UNIQUE (code),
    CONSTRAINT pb_chk_invite_max_uses_positive CHECK (max_uses > 0),
    CONSTRAINT pb_chk_invite_uses_non_negative CHECK (uses_count >= 0 AND uses_count <= max_uses)
);

CREATE TABLE pb_counsellor_students (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    counsellor_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pb_uq_counsellor_students_pair UNIQUE (counsellor_id, student_id),
    CONSTRAINT pb_chk_counsellor_not_self CHECK (counsellor_id <> student_id)
);

CREATE TABLE pb_profiles (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    class text,
    board text,
    marks jsonb NOT NULL DEFAULT '{}'::jsonb,
    hobbies jsonb NOT NULL DEFAULT '[]'::jsonb,
    achievements jsonb NOT NULL DEFAULT '[]'::jsonb,
    goals jsonb NOT NULL DEFAULT '{}'::jsonb,
    countries jsonb NOT NULL DEFAULT '[]'::jsonb,
    budget text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pb_uq_profiles_student_id UNIQUE (student_id)
);

CREATE TABLE pb_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    status pb_report_status NOT NULL DEFAULT 'draft',
    -- Set once at creation by the backend: true for counsellor-managed reports. Fails closed.
    requires_review boolean NOT NULL DEFAULT true,
    sections jsonb NOT NULL DEFAULT '{}'::jsonb,
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pb_chk_reports_version_positive CHECK (version > 0)
);

CREATE TABLE pb_counsellor_notes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    counsellor_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE pb_opportunities (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    type text NOT NULL,
    name text NOT NULL,
    edition_year integer,
    country text,
    data jsonb NOT NULL DEFAULT '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE pb_facts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    opportunity_id uuid NOT NULL REFERENCES pb_opportunities(id) ON DELETE CASCADE,
    field text NOT NULL,
    value text NOT NULL,
    source_url text NOT NULL,
    verified_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE pb_roadmap_tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    title text NOT NULL,
    due_date date,
    status pb_task_status NOT NULL DEFAULT 'todo',
    opportunity_id uuid REFERENCES pb_opportunities(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- 3. Indexes
CREATE INDEX pb_idx_users_role ON pb_users (role);
CREATE INDEX pb_idx_consent_records_student_id ON pb_consent_records (student_id);
CREATE INDEX pb_idx_invite_codes_counsellor_id ON pb_invite_codes (counsellor_id);
CREATE INDEX pb_idx_counsellor_students_counsellor_id ON pb_counsellor_students (counsellor_id);
CREATE INDEX pb_idx_counsellor_students_student_id ON pb_counsellor_students (student_id);
CREATE INDEX pb_idx_reports_student_id ON pb_reports (student_id);
CREATE INDEX pb_idx_counsellor_notes_student_id ON pb_counsellor_notes (student_id);
CREATE INDEX pb_idx_counsellor_notes_counsellor_id ON pb_counsellor_notes (counsellor_id);
CREATE INDEX pb_idx_roadmap_tasks_student_id ON pb_roadmap_tasks (student_id);
CREATE INDEX pb_idx_facts_opportunity_id ON pb_facts (opportunity_id);

-- 4. Hardened SECURITY DEFINER Helper Functions
CREATE FUNCTION pb_has_pb_user()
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

CREATE FUNCTION pb_current_user_role()
RETURNS pb_user_role
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT role FROM pb_users WHERE id = auth.uid();
$$;

CREATE FUNCTION pb_is_approved_counsellor()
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

CREATE FUNCTION pb_is_assigned_counsellor(p_student_id uuid)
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

CREATE FUNCTION pb_is_student_consent_verified(p_student_id uuid)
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

CREATE FUNCTION pb_is_counsellor_managed_student(p_student_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM pb_counsellor_students
        WHERE student_id = p_student_id
    );
$$;

-- Atomic invite code redemption (backend-only via service_role)
CREATE FUNCTION pb_redeem_invite_code(p_code text, p_student_id uuid)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_invite pb_invite_codes%ROWTYPE;
    v_counsellor_approved boolean;
BEGIN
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

-- 5. Function Privileges
REVOKE ALL ON FUNCTION pb_has_pb_user() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION pb_has_pb_user() TO authenticated, service_role;

REVOKE ALL ON FUNCTION pb_current_user_role() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION pb_current_user_role() TO authenticated, service_role;

REVOKE ALL ON FUNCTION pb_is_approved_counsellor() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION pb_is_approved_counsellor() TO authenticated, service_role;

REVOKE ALL ON FUNCTION pb_is_assigned_counsellor(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION pb_is_assigned_counsellor(uuid) TO authenticated, service_role;

REVOKE ALL ON FUNCTION pb_is_student_consent_verified(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION pb_is_student_consent_verified(uuid) TO authenticated, service_role;

REVOKE ALL ON FUNCTION pb_is_counsellor_managed_student(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION pb_is_counsellor_managed_student(uuid) TO authenticated, service_role;

-- Backend-only function: revoke from PUBLIC, anon, AND authenticated
REVOKE ALL ON FUNCTION pb_redeem_invite_code(text, uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION pb_redeem_invite_code(text, uuid) TO service_role;

-- 6. Enable RLS on all pb_ tables
ALTER TABLE pb_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_invite_codes ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_counsellor_students ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_counsellor_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_opportunities ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_facts ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_roadmap_tasks ENABLE ROW LEVEL SECURITY;

-- 7. RLS Policies

-- pb_users: read-only for own row or assigned approved counsellor; NO client INSERT/UPDATE/DELETE
CREATE POLICY pb_users_select_own ON pb_users
    FOR SELECT TO authenticated
    USING (id = auth.uid());

CREATE POLICY pb_users_select_assigned_counsellor ON pb_users
    FOR SELECT TO authenticated
    USING (pb_is_assigned_counsellor(id));

-- pb_consent_records: student can read own; NO client INSERT/UPDATE/DELETE
CREATE POLICY pb_consent_records_select_own ON pb_consent_records
    FOR SELECT TO authenticated
    USING (student_id = auth.uid() AND pb_has_pb_user());

-- pb_invite_codes: approved counsellor can read own; NO client INSERT/UPDATE/DELETE
CREATE POLICY pb_invite_codes_select_own ON pb_invite_codes
    FOR SELECT TO authenticated
    USING (counsellor_id = auth.uid() AND pb_is_approved_counsellor());

-- pb_counsellor_students: student or approved counsellor can read own links; NO client INSERT/UPDATE/DELETE
CREATE POLICY pb_counsellor_students_select_own ON pb_counsellor_students
    FOR SELECT TO authenticated
    USING (
        pb_has_pb_user() AND (
            student_id = auth.uid()
            OR (counsellor_id = auth.uid() AND pb_is_approved_counsellor())
        )
    );

-- pb_profiles: verified student own, or assigned approved counsellor
CREATE POLICY pb_profiles_select_student ON pb_profiles
    FOR SELECT TO authenticated
    USING (student_id = auth.uid() AND pb_is_student_consent_verified(student_id));

CREATE POLICY pb_profiles_select_counsellor ON pb_profiles
    FOR SELECT TO authenticated
    USING (pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_profiles_insert_student ON pb_profiles
    FOR INSERT TO authenticated
    WITH CHECK (
        student_id = auth.uid()
        AND pb_current_user_role() = 'student'
        AND pb_is_student_consent_verified(student_id)
    );

CREATE POLICY pb_profiles_insert_counsellor ON pb_profiles
    FOR INSERT TO authenticated
    WITH CHECK (pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_profiles_update_student ON pb_profiles
    FOR UPDATE TO authenticated
    USING (student_id = auth.uid() AND pb_is_student_consent_verified(student_id))
    WITH CHECK (student_id = auth.uid() AND pb_is_student_consent_verified(student_id));

CREATE POLICY pb_profiles_update_counsellor ON pb_profiles
    FOR UPDATE TO authenticated
    USING (pb_is_assigned_counsellor(student_id))
    WITH CHECK (pb_is_assigned_counsellor(student_id));

-- pb_reports: counsellor-managed students only see published reports; independent students see own
CREATE POLICY pb_reports_select_student ON pb_reports
    FOR SELECT TO authenticated
    USING (
        student_id = auth.uid()
        AND pb_is_student_consent_verified(student_id)
        AND (status = 'published' OR (NOT requires_review AND NOT pb_is_counsellor_managed_student(student_id)))
    );

CREATE POLICY pb_reports_select_counsellor ON pb_reports
    FOR SELECT TO authenticated
    USING (pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_reports_insert_counsellor ON pb_reports
    FOR INSERT TO authenticated
    WITH CHECK (pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_reports_update_counsellor ON pb_reports
    FOR UPDATE TO authenticated
    USING (pb_is_assigned_counsellor(student_id))
    WITH CHECK (pb_is_assigned_counsellor(student_id));

-- pb_counsellor_notes: approved assigned counsellor only, zero student access
CREATE POLICY pb_counsellor_notes_select_counsellor ON pb_counsellor_notes
    FOR SELECT TO authenticated
    USING (counsellor_id = auth.uid() AND pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_counsellor_notes_insert_counsellor ON pb_counsellor_notes
    FOR INSERT TO authenticated
    WITH CHECK (counsellor_id = auth.uid() AND pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_counsellor_notes_update_counsellor ON pb_counsellor_notes
    FOR UPDATE TO authenticated
    USING (counsellor_id = auth.uid() AND pb_is_assigned_counsellor(student_id))
    WITH CHECK (counsellor_id = auth.uid() AND pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_counsellor_notes_delete_counsellor ON pb_counsellor_notes
    FOR DELETE TO authenticated
    USING (counsellor_id = auth.uid() AND pb_is_assigned_counsellor(student_id));

-- pb_roadmap_tasks: verified student own, or assigned approved counsellor
CREATE POLICY pb_roadmap_tasks_select_student ON pb_roadmap_tasks
    FOR SELECT TO authenticated
    USING (student_id = auth.uid() AND pb_is_student_consent_verified(student_id));

CREATE POLICY pb_roadmap_tasks_select_counsellor ON pb_roadmap_tasks
    FOR SELECT TO authenticated
    USING (pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_roadmap_tasks_insert_student ON pb_roadmap_tasks
    FOR INSERT TO authenticated
    WITH CHECK (
        student_id = auth.uid()
        AND pb_current_user_role() = 'student'
        AND pb_is_student_consent_verified(student_id)
    );

CREATE POLICY pb_roadmap_tasks_insert_counsellor ON pb_roadmap_tasks
    FOR INSERT TO authenticated
    WITH CHECK (pb_is_assigned_counsellor(student_id));

CREATE POLICY pb_roadmap_tasks_update_student ON pb_roadmap_tasks
    FOR UPDATE TO authenticated
    USING (student_id = auth.uid() AND pb_is_student_consent_verified(student_id))
    WITH CHECK (student_id = auth.uid() AND pb_is_student_consent_verified(student_id));

CREATE POLICY pb_roadmap_tasks_update_counsellor ON pb_roadmap_tasks
    FOR UPDATE TO authenticated
    USING (pb_is_assigned_counsellor(student_id))
    WITH CHECK (pb_is_assigned_counsellor(student_id));

-- pb_opportunities & pb_facts: public cache readable by authenticated pb_users only
CREATE POLICY pb_opportunities_select_authenticated ON pb_opportunities
    FOR SELECT TO authenticated
    USING (pb_has_pb_user());

CREATE POLICY pb_facts_select_authenticated ON pb_facts
    FOR SELECT TO authenticated
    USING (pb_has_pb_user());

-- 8. Table privileges (Supabase no longer grants these by default). RLS still decides which rows.
REVOKE ALL ON pb_users, pb_consent_records, pb_invite_codes, pb_counsellor_students, pb_profiles,
    pb_reports, pb_counsellor_notes, pb_opportunities, pb_facts, pb_roadmap_tasks FROM anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON pb_users, pb_consent_records, pb_invite_codes, pb_counsellor_students,
    pb_profiles, pb_reports, pb_counsellor_notes, pb_opportunities, pb_facts, pb_roadmap_tasks TO service_role;

GRANT SELECT ON pb_users, pb_consent_records, pb_invite_codes, pb_counsellor_students,
    pb_opportunities, pb_facts TO authenticated;
GRANT SELECT, INSERT, UPDATE ON pb_profiles, pb_reports, pb_roadmap_tasks TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON pb_counsellor_notes TO authenticated;

COMMIT;
