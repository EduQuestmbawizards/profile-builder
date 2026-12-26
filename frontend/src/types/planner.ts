export type DecisionValue =
  | "Pending Decision"
  | "Watchlist"
  | "Approved by Family"
  | "Deferred";

export type CatalogKind = "competition" | "enrichment" | "summer";
export type SourceType = "official" | "third_party" | "none";
export type VerificationStatus =
  | "verified"
  | "auto_checked"
  | "partially_confirmed"
  | "previous_cycle"
  | "unverified"
  | "watchlist"
  | "rejected"
  | "closed";

export type PlannerStatus =
  | "generating"
  | "draft"
  | "pending_approval"
  | "published";

export interface StrengthCard {
  category: string;
  bullets: string[];
  is_empty?: boolean;
  suggestion?: string;
}

export interface GapCard {
  number: number;
  title: string;
  body: string;
}

export interface StrategicOpportunity {
  formula: string;
  spike_title: string;
  takeaway_quote: string;
  closing: string;
}

export interface OverviewTab {
  strengths: StrengthCard[];
  gap_intro: string;
  gaps: GapCard[];
  strategic_opportunity: StrategicOpportunity;
}

export interface TrackerRow {
  month: string;
  milestone: string;
  proposed_action: string;
}

export interface PlannerItemView {
  catalog_id: string;
  kind: CatalogKind;
  name: string;
  organizer?: string | null;
  category: string;
  provider_type?: string | null;
  location?: string | null;
  country_or_online?: string;
  eligibility: string;
  age_grade_text?: string;
  opens_at?: string | null;
  deadline_at?: string | null;
  deadline_text: string;
  event_timeline: string;
  programme_dates: string;
  fees_text: string;
  financial_aid?: string;
  team_or_individual?: string;
  how_to_apply?: string;
  why_it_matters: string;
  why_it_fits?: string;
  fit_note: string;
  profile_value?: number | null;
  source_url?: string | null;
  source_type: SourceType;
  verification_status: VerificationStatus;
  verification_note?: string | null;
  confirmed_fields?: string[];
  eligibility_quote?: string | null;
  deadline_quote?: string | null;
  eligibility_status?: "eligible" | "excluded" | "unknown";
  checked_at?: string | null;
  live_status: string;
  is_closed: boolean;
  decision: DecisionValue;
  score_academic?: number | null;
  score_eligibility?: number | null;
  score_affordability?: number | null;
  score_schedule?: number | null;
}

export interface CompetitionsTab {
  audit_note: string;
  groups: Record<string, PlannerItemView[]>;
  tracker: TrackerRow[];
  deadline_clusters: string[];
  possible_clashes: string[];
}

export interface StartingRoadmap {
  first_30_days: string[];
  months_3: string[];
  months_12: string[];
}

export interface PathwayProject {
  title: string;
  level?: string;
  research_question: string;
  methods_or_variables: string[];
  datasets_or_tools?: string[];
  demonstrates: string;
  steps?: string[];
}

export interface StrengthBridgeRow {
  existing_strength: string;
  adds: string;
  resulting_profile: string;
}

export interface PlatformRoleRow {
  platform: string;
  role: string;
}

export interface ComparisonRow {
  dimension: string;
  data_science: string;
  ai_ml: string;
}

export interface DataScienceTab {
  title: string;
  why_builds_profile: string[];
  current_and_future_landscape?: string[];
  benefits_for_student?: string[];
  core_field_skills?: string[];
  progression_flow: string[];
  future_facing_bullets: string[];
  weak_statement: string;
  strong_statement: string;
  strength_bridge: StrengthBridgeRow[];
  profile_a: string;
  profile_b: string[];
  projects: PathwayProject[];
  platforms: PlatformRoleRow[];
  starting_roadmap?: StartingRoadmap | null;
  narrative_quote: string;
  closing_message?: string;
  positioning_flow: string[];
}

export interface AiMlTab {
  title: string;
  why_makes_sense: string[];
  current_and_future_landscape?: string[];
  benefits_for_student?: string[];
  core_field_skills?: string[];
  application_bullets: string[];
  strength_bridge: StrengthBridgeRow[];
  weak_framing: string;
  strong_framing: string;
  projects: PathwayProject[];
  platforms?: PlatformRoleRow[];
  comparison: ComparisonRow[];
  starting_roadmap?: StartingRoadmap | null;
  pathway_flow: string[];
  narrative_quote: string;
  closing_message?: string;
  recommended_positioning: string;
}

export interface FlagshipTab {
  recommendation: string;
  option_1_title: string;
  option_1_body: string;
  option_2_title: string;
  option_2_body: string;
  stage_two_flow: string[];
  spike_mapping: string[];
  narrative_quote: string;
  outcomes_checklist: string[];
}

export interface PathwayDecisions {
  data_science: DecisionValue;
  ai_ml: DecisionValue;
  flagship: DecisionValue;
}

export interface CategoryCheckpoint {
  category: string;
  status: "pending" | "running" | "done" | "partial" | "paused";
  tier_reached: number;
  queries_tried: string[];
  items_count: number;
  paused_reason?: string | null;
}

export interface CustomTab {
  id: string;
  title: string;
  topic: string;
  columns: string[];
  items: PlannerItemView[];
  checkpoint?: CategoryCheckpoint | null;
}

export interface PlannerContent {
  student_first_name: string;
  student_class: string;
  expected_graduation_year?: number | null;
  roadmap_title: string;
  opportunity_year: number;
  pathway_formula: string;
  overview: OverviewTab;
  competitions: CompetitionsTab;
  enrichment: PlannerItemView[];
  summer: PlannerItemView[];
  summer_timeline: TrackerRow[];
  custom_tabs?: CustomTab[];
  research_checkpoints?: Record<string, CategoryCheckpoint>;
  subjects_needed?: { subject_or_test: string; target_region: string; requirement: string; source_url?: string }[];
  data_science: DataScienceTab;
  ai_ml: AiMlTab;
  flagship: FlagshipTab;
  last_verified_at?: string | null;
}

export interface PlannerRecord {
  id: string;
  student_id: string;
  report_id?: string | null;
  status: PlannerStatus;
  content: PlannerContent;
  pathway_decisions: PathwayDecisions;
  approved_by?: string | null;
  approved_at?: string | null;
  verified_at?: string | null;
  schema_version: number;
}
