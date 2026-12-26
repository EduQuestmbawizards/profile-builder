BEGIN;

DROP TABLE IF EXISTS pb_api_usage_monthly;

ALTER TABLE pb_opportunity_catalog
  DROP COLUMN IF EXISTS how_to_apply,
  DROP COLUMN IF EXISTS team_or_individual,
  DROP COLUMN IF EXISTS financial_aid,
  DROP COLUMN IF EXISTS age_grade_text,
  DROP COLUMN IF EXISTS country_or_online;

COMMIT;
