BEGIN;

-- Phase 5: Maximum public item info + monthly API credit tracking (Tavily 1,000/mo free tier).
-- Per-student fields (e.g. why_it_fits) stay strictly inside pb_planners.content, NEVER in pb_opportunity_catalog.

ALTER TABLE pb_opportunity_catalog
  ADD COLUMN country_or_online text,
  ADD COLUMN age_grade_text text,
  ADD COLUMN financial_aid text,
  ADD COLUMN team_or_individual text,
  ADD COLUMN how_to_apply text;

CREATE TABLE pb_api_usage_monthly (
  month_key text NOT NULL,              -- e.g. '2026-12'
  provider text NOT NULL,               -- e.g. 'tavily', 'gemini'
  credits_used integer NOT NULL DEFAULT 0,
  calls_count integer NOT NULL DEFAULT 0,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (month_key, provider)
);

ALTER TABLE pb_api_usage_monthly ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON pb_api_usage_monthly FROM anon, authenticated;

COMMIT;
