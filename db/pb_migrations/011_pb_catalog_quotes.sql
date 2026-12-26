-- Migration 011: Store verbatim eligibility_quote and deadline_quote per catalog row (local only until user approves remote).
ALTER TABLE pb_opportunity_catalog
  ADD COLUMN IF NOT EXISTS eligibility_quote text,
  ADD COLUMN IF NOT EXISTS deadline_quote text;
