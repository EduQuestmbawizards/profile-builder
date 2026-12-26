BEGIN;

DROP TABLE IF EXISTS pb_planner_item_states;
DROP TABLE IF EXISTS pb_planner_items;
DROP TABLE IF EXISTS pb_planners;
DROP TABLE IF EXISTS pb_opportunity_catalog;

ALTER TABLE pb_profiles
  DROP COLUMN IF EXISTS date_of_birth,
  DROP COLUMN IF EXISTS citizenship,
  DROP COLUMN IF EXISTS expected_graduation_year,
  DROP COLUMN IF EXISTS summer_availability,
  DROP COLUMN IF EXISTS program_format_preference;

COMMIT;
