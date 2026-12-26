BEGIN;

ALTER TABLE pb_cds
  ADD COLUMN is_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN verified_by uuid REFERENCES pb_users(id) ON DELETE SET NULL,
  ADD COLUMN verified_at timestamptz,
  ADD COLUMN uploaded_filename text;

CREATE INDEX IF NOT EXISTS pb_idx_cds_verified ON pb_cds (is_verified, college_key);

COMMIT;
