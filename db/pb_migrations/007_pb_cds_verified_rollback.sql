BEGIN;

DROP INDEX IF EXISTS pb_idx_cds_verified;

ALTER TABLE pb_cds
  DROP COLUMN IF EXISTS uploaded_filename,
  DROP COLUMN IF EXISTS verified_at,
  DROP COLUMN IF EXISTS verified_by,
  DROP COLUMN IF EXISTS is_verified;

COMMIT;
