BEGIN;

DROP INDEX IF EXISTS pb_idx_catalog_review_queue;

ALTER TABLE pb_opportunity_catalog
  DROP COLUMN IF EXISTS reviewed_at,
  DROP COLUMN IF EXISTS reviewed_by,
  DROP COLUMN IF EXISTS confirmed_fields;

ALTER TABLE pb_opportunity_catalog
  DROP CONSTRAINT IF EXISTS pb_opportunity_catalog_verification_status_check;

UPDATE pb_opportunity_catalog
  SET verification_status = 'unverified'
  WHERE verification_status IN ('auto_checked', 'partially_confirmed', 'rejected');

ALTER TABLE pb_opportunity_catalog
  ADD CONSTRAINT pb_opportunity_catalog_verification_status_check
  CHECK (verification_status IN (
    'verified',
    'previous_cycle',
    'unverified',
    'watchlist',
    'closed'
  ));

COMMIT;
