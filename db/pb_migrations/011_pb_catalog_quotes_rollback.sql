-- Rollback for migration 011
ALTER TABLE pb_opportunity_catalog
  DROP COLUMN IF EXISTS deadline_quote,
  DROP COLUMN IF EXISTS eligibility_quote;
