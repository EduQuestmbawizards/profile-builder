BEGIN;

-- Phase 4: Admin catalog review queue support.
-- Automatic pipeline results use 'auto_checked'; only admin-approved rows are 'verified'.

ALTER TABLE pb_opportunity_catalog
  DROP CONSTRAINT IF EXISTS pb_opportunity_catalog_verification_status_check;

ALTER TABLE pb_opportunity_catalog
  ADD CONSTRAINT pb_opportunity_catalog_verification_status_check
  CHECK (verification_status IN (
    'verified',
    'auto_checked',
    'partially_confirmed',
    'previous_cycle',
    'unverified',
    'watchlist',
    'rejected',
    'closed'
  ));

ALTER TABLE pb_opportunity_catalog
  ADD COLUMN confirmed_fields text[] NOT NULL DEFAULT '{}',
  ADD COLUMN reviewed_by uuid REFERENCES pb_users(id) ON DELETE SET NULL,
  ADD COLUMN reviewed_at timestamptz;

CREATE INDEX pb_idx_catalog_review_queue
  ON pb_opportunity_catalog (verification_status, updated_at DESC);

COMMIT;
