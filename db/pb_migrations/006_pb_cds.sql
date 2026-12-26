BEGIN;

CREATE TABLE IF NOT EXISTS pb_cds (
  college_key text PRIMARY KEY,
  college_name text NOT NULL,
  year_label text,
  source_url text,
  data jsonb NOT NULL DEFAULT '{}',
  fetched_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pb_student_cds (
  student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
  college_key text NOT NULL REFERENCES pb_cds(college_key) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (student_id, college_key)
);

-- backend-only access: RLS on, no client policies
ALTER TABLE pb_cds ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_student_cds ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON pb_cds, pb_student_cds FROM anon, authenticated;

COMMIT;
