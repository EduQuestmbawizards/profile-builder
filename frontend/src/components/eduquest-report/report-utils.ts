import { ReportV2SectionData, StudentProfileData, StudentReportData } from "@/lib/api";

export interface ReportSectionEntry {
  id: string;
  label: string;
  number: string;
  data: ReportV2SectionData;
}

const HIDDEN_KEYS = new Set([
  "profile_link",
  "why_you",
  "assumed",
  "_failed",
  "_error",
  "source_url",
  "verified_on",
  "days_left",
  "deadline_badge",
  "fit_score",
  "budget_fit",
]);

const FRIENDLY_SUBHEADS: Record<string, string> = {
  a1_early_preview: "Early Preview of College Applications",
  a2_solidify_extracurricular: "Solidifying Current Extracurriculars",
  a3_new_verticals: "Creating New Verticals",
  b1_sat_act_primer: "SAT / ACT Preparation Primer",
  b2_ap_or_equivalent: "AP & Equivalent Subjects",
  b3_extracurricular_binder: "Extracurricular Binder",
  c1_focusing_grades: "Focusing on School Grades",
  c2_external_academic_growth: "External Academic Growth",
  c3_high_school_transition: "High-School Transition",
  rigor_expectation: "Coursework Rigour Expectations",
  olympiads_guidance: "Olympiads & Competitions",
  testing_guidance: "Standardized Testing",
  school_initiatives: "School Initiatives",
  club_and_simulation_ideas: "Club & Simulation Ideas",
  tutoring_and_service_ideas: "Community & Service",
};

/** Remove citation junk like "Wikipedia+10", "Sources+3", "[12]" and clean whitespace. */
export function cleanText(raw: unknown): string {
  if (raw === null || raw === undefined) return "";
  let s = String(raw);
  // Strip patterns like "Wikipedia+10", "Reddit + 4", "Source Url: ..."
  s = s.replace(/\b[A-Za-z][A-Za-z0-9.\s]{1,20}\+\d+\b/g, "");
  s = s.replace(/Source\s*Url\s*:\s*\S+/gi, "");
  s = s.replace(/\[\d+\]/g, "");
  s = s.replace(/\s{2,}/g, " ").trim();
  return s;
}

export function friendlyLabel(rawKey: string): string {
  if (FRIENDLY_SUBHEADS[rawKey]) return FRIENDLY_SUBHEADS[rawKey];
  return rawKey
    .replace(/^[a-c]\d+_/i, "")
    .replace(/_/g, " ")
    .trim()
    .replace(/\b\w/g, (m) => m.toUpperCase());
}

/** Return clean scalar text for table cells — NEVER raw JSON or object dumps. */
export function cellText(val: unknown): string {
  if (val === null || val === undefined) return "";
  if (typeof val === "string" || typeof val === "number" || typeof val === "boolean") {
    return cleanText(val);
  }
  if (Array.isArray(val)) {
    return val
      .map((item) => cellText(item))
      .filter(Boolean)
      .join(", ");
  }
  if (typeof val === "object") {
    const obj = val as Record<string, unknown>;
    const preferred = obj.title || obj.name || obj.value || obj.summary || obj.description;
    if (preferred !== undefined) return cellText(preferred);
    return Object.entries(obj)
      .filter(([k, v]) => !HIDDEN_KEYS.has(k) && v !== null && v !== undefined && v !== "")
      .map(([k, v]) => `${friendlyLabel(k)}: ${cellText(v)}`)
      .filter(Boolean)
      .join(" · ");
  }
  return "";
}

export function isValidHttpsUrl(url: unknown): url is string {
  return typeof url === "string" && /^https?:\/\//i.test(url.trim());
}

export function shortLinkLabel(url: string, fallback = "Official site"): string {
  try {
    const host = new URL(url).hostname.replace(/^www\./, "");
    if (host.length <= 24) return host;
    return fallback;
  } catch {
    return fallback;
  }
}

export function isDeadlinePast(deadlineStr?: unknown, badge?: unknown): boolean {
  if (typeof badge === "string" && badge.toLowerCase().includes("closed")) return true;
  if (typeof deadlineStr !== "string" || !deadlineStr.trim()) return false;
  const low = deadlineStr.toLowerCase();
  if (low.includes("rolling") || low.includes("not found") || low.includes("not announced")) {
    return false;
  }
  const parsed = Date.parse(deadlineStr);
  if (!Number.isNaN(parsed)) {
    const todayStart = new Date();
    todayStart.setHours(0, 0, 0, 0);
    return parsed < todayStart.getTime();
  }
  return false;
}

const JOURNAL_KEYWORDS = [
  "journal",
  "review",
  "magazine",
  "press",
  "publication",
  "researcher",
  "fellowship",
  "polyphony",
  "concord",
  "curieux",
  "literary",
  "lit",
  "chronicle",
  "gazette",
  "times",
  "paper",
  "publish",
];

export function filterJournalsOnly(items: Record<string, unknown>[]): Record<string, unknown>[] {
  const matched = items.filter((it) => {
    const hay = `${it.name || ""} ${it.summary || ""} ${it.source_url || ""}`.toLowerCase();
    return JOURNAL_KEYWORDS.some((kw) => hay.includes(kw));
  });
  return matched.length > 0 ? matched : items;
}

function sectionHasContent(id: string, sec: ReportV2SectionData | undefined): boolean {
  if (!sec || sec.hidden) return false;
  const p = (sec.payload || {}) as Record<string, unknown>;
  if (id === "cover" || id === "mentorship_intro") return true;
  if (Array.isArray(p.items)) return p.items.length > 0;
  if (Array.isArray(p.rows)) return p.rows.length > 0;
  if (Array.isArray(p.milestones)) return p.milestones.length > 0;

  for (const [k, v] of Object.entries(p)) {
    if (HIDDEN_KEYS.has(k) || k === "empty_reason" || k === "status") continue;
    if (typeof v === "string" && cleanText(v).length > 0) return true;
    if (Array.isArray(v) && v.length > 0) return true;
    if (v && typeof v === "object" && Object.keys(v as object).length > 0) return true;
  }
  return false;
}

/** Exact PDF section sequence requested by EduQuest. */
const PDF_SECTION_ORDER: { id: string; label: string }[] = [
  { id: "cover", label: "Cover" },
  { id: "mentorship_intro", label: "Mentorship" },
  { id: "field_overview", label: "Field Overview" },
  { id: "focus_a", label: "Focus A" },
  { id: "focus_b", label: "Focus B" },
  { id: "focus_c", label: "Focus C" },
  { id: "grade_12_process", label: "Grade 12 Process" },
  { id: "academic_roadmap_timeline", label: "Timeline" },
  { id: "academic_strengths_narrative", label: "Academics & Activities" },
  { id: "extracurriculars_leadership", label: "Leadership & Service" },
  { id: "internships_table", label: "Internships" },
  { id: "project_ideas", label: "Projects" },
  { id: "publicize_tips", label: "Publicizing" },
  { id: "research_topics", label: "Research Topics" },
  { id: "article_ideas", label: "Article Ideas" },
  { id: "how_to_research", label: "Journals" },
  { id: "beginner_courses", label: "Courses" },
  { id: "recommended_online_programs", label: "Online Programs" },
  { id: "summer_programs", label: "Summer Programs" },
  { id: "competitions", label: "Competitions" },
  { id: "colleges_and_scholarships", label: "Colleges" },
];

export function buildOrderedSections(report: StudentReportData): ReportSectionEntry[] {
  const map = report.sections?.sections_v2 || {};
  const backendOrder = report.sections?.sections_order || Object.keys(map);
  const seen = new Set<string>();
  const entries: ReportSectionEntry[] = [];
  let num = 0;

  const pushEntry = (id: string, preferredLabel?: string) => {
    if (seen.has(id)) return;
    const sec = map[id];
    if (!sec || sec.hidden) return;
    seen.add(id);
    const isCover = id === "cover";
    if (!isCover) num += 1;
    entries.push({
      id,
      label: preferredLabel || sec.title || friendlyLabel(id),
      number: isCover ? "" : String(num),
      data: sec,
    });
  };

  // Preferred EduQuest PDF order first
  for (const spec of PDF_SECTION_ORDER) {
    pushEntry(spec.id, spec.label);
  }
  // Never drop any extra section returned by the backend
  for (const id of backendOrder) {
    pushEntry(id);
  }
  for (const id of Object.keys(map)) {
    pushEntry(id);
  }
  return entries;
}

export function extractStudentMeta(
  report: StudentReportData,
  profile: StudentProfileData | null,
  fallbackName: string
): { name: string; grade: string; major: string; dateLabel: string } {
  const cover = (report.sections?.sections_v2?.cover?.payload || {}) as Record<string, unknown>;
  const name = cleanText(cover.student_first_name) || fallbackName || "Student";
  const profRec = (profile as unknown as Record<string, unknown> | null) || null;
  const grade =
    cleanText(cover.grade) ||
    cleanText(profRec?.grade) ||
    cleanText(profRec?.class_name) ||
    "";
  const rawInterests = profRec?.interests;
  const major =
    cleanText(cover.intended_field) ||
    cleanText(
      Array.isArray(rawInterests) ? rawInterests.join(", ") : rawInterests
    ) ||
    "";
  const dt = report.created_at ? new Date(report.created_at) : new Date();
  const dateLabel = Number.isNaN(dt.getTime())
    ? ""
    : dt.toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
  return { name, grade, major, dateLabel };
}
