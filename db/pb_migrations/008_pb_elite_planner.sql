BEGIN;

-- 1. Additive onboarding fields on pb_profiles (nullable so existing rows stay valid)
ALTER TABLE pb_profiles
  ADD COLUMN date_of_birth date,
  ADD COLUMN citizenship text,
  ADD COLUMN expected_graduation_year integer,
  ADD COLUMN summer_availability text,
  ADD COLUMN program_format_preference text;

-- 2. Shared opportunity catalog (read-only for authenticated students; unique key prevents duplicates)
CREATE TABLE pb_opportunity_catalog (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind text NOT NULL CHECK (kind IN ('competition', 'enrichment', 'summer')),
  name text NOT NULL,
  organizer text,
  fields text[] NOT NULL DEFAULT '{}',
  category text NOT NULL DEFAULT 'general',
  provider_type text,
  location text,
  eligibility text,
  min_age integer,
  max_age integer,
  age_as_of date,
  grades integer[] NOT NULL DEFAULT '{}',
  eligible_grad_years integer[] NOT NULL DEFAULT '{}',
  cycle_year integer,
  opens_at date,
  deadline_at date,
  deadline_text text,
  event_timeline text,
  programme_dates text,
  fees_text text,
  why_it_matters text,
  profile_value integer CHECK (profile_value IS NULL OR (profile_value BETWEEN 1 AND 5)),
  source_url text,
  source_type text NOT NULL DEFAULT 'none' CHECK (source_type IN ('official', 'third_party', 'none')),
  verification_status text NOT NULL DEFAULT 'unverified'
    CHECK (verification_status IN ('verified', 'previous_cycle', 'unverified', 'watchlist', 'closed')),
  verification_note text,
  checked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX pb_idx_catalog_unique
  ON pb_opportunity_catalog (kind, lower(name), COALESCE(cycle_year, 0));
CREATE INDEX pb_idx_catalog_kind_status
  ON pb_opportunity_catalog (kind, verification_status);

-- 3. Student planners (stores pathway decisions & parental approval recorded by counsellor/admin)
CREATE TABLE pb_planners (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
  report_id uuid REFERENCES pb_reports(id) ON DELETE SET NULL,
  status text NOT NULL DEFAULT 'pending_approval'
    CHECK (status IN ('generating', 'draft', 'pending_approval', 'published')),
  content jsonb NOT NULL DEFAULT '{}'::jsonb,
  pathway_decisions jsonb NOT NULL DEFAULT '{"data_science":"Pending Decision","ai_ml":"Pending Decision","flagship":"Pending Decision"}'::jsonb,
  approved_by uuid REFERENCES pb_users(id) ON DELETE SET NULL,
  approved_at timestamptz,
  verified_at timestamptz,
  schema_version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX pb_idx_planners_student_created
  ON pb_planners (student_id, created_at DESC);

-- 4. Per-planner snapshot links to catalog items
CREATE TABLE pb_planner_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  planner_id uuid NOT NULL REFERENCES pb_planners(id) ON DELETE CASCADE,
  catalog_id uuid NOT NULL REFERENCES pb_opportunity_catalog(id) ON DELETE CASCADE,
  rank integer NOT NULL DEFAULT 0,
  fit_note text,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (planner_id, catalog_id)
);

CREATE INDEX pb_idx_planner_items_planner
  ON pb_planner_items (planner_id, rank);

-- 5. Persistent family decisions & scorecard scores keyed uniquely by (student_id, catalog_id)
--    so choices survive regeneration even if an item drops out of a newer planner snapshot.
CREATE TABLE pb_planner_item_states (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
  catalog_id uuid NOT NULL REFERENCES pb_opportunity_catalog(id) ON DELETE CASCADE,
  decision text NOT NULL DEFAULT 'Pending Decision'
    CHECK (decision IN ('Pending Decision', 'Watchlist', 'Approved by Family', 'Deferred')),
  decided_by uuid REFERENCES pb_users(id) ON DELETE SET NULL,
  decided_at timestamptz,
  score_academic integer CHECK (score_academic IS NULL OR (score_academic BETWEEN 1 AND 5)),
  score_eligibility integer CHECK (score_eligibility IS NULL OR (score_eligibility BETWEEN 1 AND 5)),
  score_affordability integer CHECK (score_affordability IS NULL OR (score_affordability BETWEEN 1 AND 5)),
  score_schedule integer CHECK (score_schedule IS NULL OR (score_schedule BETWEEN 1 AND 5)),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (student_id, catalog_id)
);

CREATE INDEX pb_idx_item_states_student
  ON pb_planner_item_states (student_id);

-- 6. RLS & explicit least-privilege grants (never touch auth.users)
ALTER TABLE pb_opportunity_catalog ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_planners ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_planner_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_planner_item_states ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON pb_opportunity_catalog, pb_planners, pb_planner_items, pb_planner_item_states FROM anon, authenticated;

-- Students & authenticated users can ONLY read the shared catalog
GRANT SELECT ON pb_opportunity_catalog TO authenticated;
CREATE POLICY pb_catalog_read_authenticated ON pb_opportunity_catalog
  FOR SELECT TO authenticated
  USING (true);

-- Planners: student reads own; assigned & consented counsellor reads/updates via backend; admin full via backend
GRANT SELECT ON pb_planners TO authenticated;
CREATE POLICY pb_planners_select_own ON pb_planners
  FOR SELECT TO authenticated
  USING (student_id = auth.uid());

GRANT SELECT ON pb_planner_items TO authenticated;
CREATE POLICY pb_planner_items_select_own ON pb_planner_items
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM pb_planners p
      WHERE p.id = pb_planner_items.planner_id
        AND p.student_id = auth.uid()
    )
  );

-- Item states: student can read/manage their own decisions & scorecard scores
GRANT SELECT, INSERT, UPDATE ON pb_planner_item_states TO authenticated;
CREATE POLICY pb_item_states_own ON pb_planner_item_states
  FOR ALL TO authenticated
  USING (student_id = auth.uid())
  WITH CHECK (student_id = auth.uid());

COMMIT;
