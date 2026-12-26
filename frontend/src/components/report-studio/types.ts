import { ReportV2SectionData, StudentReportData } from "@/lib/api";

export type BlockType =
  | "heading"
  | "subheading"
  | "paragraph"
  | "richtext"
  | "bullets"
  | "numbered"
  | "table"
  | "project_card"
  | "timeline"
  | "research_topic"
  | "image"
  | "link"
  | "callout";

export interface TableData {
  headers: string[];
  rows: string[][];
}

export interface TimelineItem {
  period: string;
  title: string;
  detail: string;
}

export interface ProjectCardData {
  title: string;
  description: string;
  impact: string;
  howToPublicize: string;
}

export interface ResearchTopicData {
  area: string;
  topics: string;
  whyItStandsOut: string;
}

export interface StudioBlock {
  id: string;
  type: BlockType;
  content: string;
  items?: string[];
  table?: TableData;
  timeline?: TimelineItem[];
  project?: ProjectCardData;
  research?: ResearchTopicData;
  url?: string;
  alt?: string;
  tone?: "blue" | "amber" | "emerald" | "slate";
}

export interface StudioSection {
  id: string;
  title: string;
  sectionClass: "S" | "P" | "V" | "T" | "CUSTOM";
  level: 1 | 2;
  collapsed: boolean;
  includeInPdf: boolean;
  pageBreakBefore: boolean;
  blocks: StudioBlock[];
  /** Preserves original backend payload for Ask AI / CDS / classic sync */
  sourceSectionId?: string;
  edited?: boolean;
}

export interface StudioDocument {
  reportId: string;
  title: string;
  studentName: string;
  grade: string;
  intendedField: string;
  version: number;
  updatedAt: string;
  sections: StudioSection[];
}

export interface PdfExportSettings {
  documentName: string;
  pageSize: "A4" | "Letter" | "Custom";
  customWidthMm: number;
  customHeightMm: number;
  orientation: "portrait" | "landscape";
  includeCover: boolean;
  includeToc: boolean;
  includePageNumbers: boolean;
  includeLogo: boolean;
  brandColor: string;
  headerText: string;
  footerText: string;
  marginMm: 12 | 18 | 24;
  fontFamily: "Inter" | "Georgia" | "System";
  fontSizePt: 10 | 11 | 12;
  includedSectionIds: Record<string, boolean>;
  pageBreakSectionIds: Record<string, boolean>;
}

const HIDDEN_KEYS = new Set(["profile_link", "why_you", "assumed", "_failed", "_error"]);

const FRIENDLY_LABELS: Record<string, string> = {
  a1_early_preview: "Early Preview of College Applications",
  a2_solidify_extracurricular: "Solidifying Current Extracurriculars",
  a3_new_verticals: "Creating New Verticals",
  b1_sat_act_primer: "SAT / ACT Preparation Primer",
  b2_ap_or_equivalent: "AP & Equivalent Rigour",
  b3_extracurricular_binder: "Extracurricular Binder",
  c1_focusing_grades: "Focusing on School Grades",
  c2_external_academic_growth: "External Academic Growth",
  c3_high_school_transition: "High-School Transition",
  rigor_expectation: "Coursework Rigour Expectations",
  olympiads_guidance: "Olympiads & Competitions Guidance",
  testing_guidance: "Standardized Testing Guidance",
  school_initiatives: "School Leadership Initiatives",
  club_and_simulation_ideas: "Club & Simulation Ideas",
  tutoring_and_service_ideas: "Community & Service Ideas",
};

function labelOf(raw: string): string {
  if (FRIENDLY_LABELS[raw]) return FRIENDLY_LABELS[raw];
  return raw
    .replace(/^[a-c]\d+_/i, "")
    .replace(/_/g, " ")
    .trim()
    .replace(/\b\w/g, (m) => m.toUpperCase());
}

function flatText(val: unknown): string {
  if (val === null || val === undefined) return "";
  if (typeof val === "string" || typeof val === "number" || typeof val === "boolean") {
    return String(val);
  }
  if (Array.isArray(val)) {
    return val.map(flatText).filter(Boolean).join("; ");
  }
  if (typeof val === "object") {
    return Object.entries(val as Record<string, unknown>)
      .filter(([k, v]) => !HIDDEN_KEYS.has(k) && v !== null && v !== undefined && v !== "")
      .map(([k, v]) => `${labelOf(k)}: ${flatText(v)}`)
      .join(" · ");
  }
  return String(val);
}

let _seq = 1;
export function uid(prefix = "id"): string {
  _seq += 1;
  return `${prefix}-${Date.now().toString(36)}-${_seq.toString(36)}`;
}

function payloadToBlocks(secId: string, sec: ReportV2SectionData): StudioBlock[] {
  const payload = (sec.payload || {}) as Record<string, unknown>;
  const blocks: StudioBlock[] = [];

  if (typeof payload.subtitle === "string" && payload.subtitle.trim()) {
    blocks.push({ id: uid("blk"), type: "callout", content: payload.subtitle.trim(), tone: "blue" });
  }

  if (typeof payload.intro === "string" && payload.intro.trim()) {
    blocks.push({ id: uid("blk"), type: "paragraph", content: payload.intro.trim() });
  }

  if (typeof payload.body === "string" && payload.body.trim()) {
    blocks.push({ id: uid("blk"), type: "richtext", content: payload.body.trim() });
  }

  if (typeof payload.text === "string" && payload.text.trim()) {
    blocks.push({ id: uid("blk"), type: "paragraph", content: payload.text.trim() });
  }

  // Verified opportunities items (class V)
  if (Array.isArray(payload.items) && payload.items.length > 0) {
    const items = payload.items as Record<string, unknown>[];
    const hasLinkOrDeadline = items.some(
      (i) => i && typeof i === "object" && ("source_url" in i || "deadline" in i || "eligibility" in i)
    );
    if (hasLinkOrDeadline) {
      blocks.push({
        id: uid("blk"),
        type: "table",
        content: sec.title,
        table: {
          headers: ["Program / Name", "Details", "Eligibility", "Deadline", "Fee", "Source"],
          rows: items.map((it) => [
            flatText(it.name),
            flatText(it.summary || it.why_it_fits_you || it.relevance_reason),
            flatText(it.eligibility) || "Not found, check official page",
            flatText(it.deadline) || "Not found, check official page",
            flatText(it.fee) || "Not found, check official page",
            flatText(it.source_url) || "Not found",
          ]),
        },
      });
    } else {
      blocks.push({
        id: uid("blk"),
        type: "bullets",
        content: "",
        items: items.map((it) => flatText(it)).filter(Boolean),
      });
    }
  }

  // Table rows (P-class tables: projects, research topics, articles, passion projects)
  if (Array.isArray(payload.rows) && payload.rows.length > 0) {
    const rows = payload.rows.filter((r): r is Record<string, unknown> => Boolean(r) && typeof r === "object");
    if (secId === "project_ideas" || secId === "passion_projects") {
      for (const r of rows) {
        blocks.push({
          id: uid("blk"),
          type: "project_card",
          content: "",
          project: {
            title: flatText(r.project_title || r.title || r.theme || "Project Idea"),
            description: flatText(r.description || r.summary),
            impact: flatText(r.impact || r.public_impact || r.outcome),
            howToPublicize: flatText(r.how_to_publicize || r.publishability),
          },
        });
      }
    } else if (secId === "research_topics") {
      for (const r of rows) {
        blocks.push({
          id: uid("blk"),
          type: "research_topic",
          content: "",
          research: {
            area: flatText(r.research_area || r.area || "Research Area"),
            topics: flatText(r.suggested_topics || r.topics),
            whyItStandsOut: flatText(r.why_it_stands_out || r.outcome),
          },
        });
      }
    } else if (rows.length > 0) {
      const keys = Object.keys(rows[0]).filter((k) => !HIDDEN_KEYS.has(k));
      if (keys.length > 0) {
        blocks.push({
          id: uid("blk"),
          type: "table",
          content: sec.title,
          table: {
            headers: keys.map(labelOf),
            rows: rows.map((r) => keys.map((k) => flatText(r[k]))),
          },
        });
      }
    }
  }

  // Timeline milestones (T-class)
  if (Array.isArray(payload.milestones) && payload.milestones.length > 0) {
    blocks.push({
      id: uid("blk"),
      type: "timeline",
      content: "Timeline Milestones",
      timeline: (payload.milestones as Record<string, unknown>[]).map((m) => ({
        period: flatText(m.month || m.period || "Milestone"),
        title: flatText(m.title || m.stage || ""),
        detail: flatText(m.tasks || m.detail || m.description || ""),
      })),
    });
  }

  // Generic structured keys (Focus A/B/C, narratives, field overview, profile analysis)
  const handled = new Set(["subtitle", "intro", "body", "text", "items", "rows", "milestones", "empty_reason"]);
  for (const [k, v] of Object.entries(payload)) {
    if (handled.has(k) || HIDDEN_KEYS.has(k) || v === null || v === undefined || v === "") continue;
    if (Array.isArray(v) && v.length > 0) {
      blocks.push({ id: uid("blk"), type: "subheading", content: labelOf(k) });
      blocks.push({
        id: uid("blk"),
        type: "bullets",
        content: "",
        items: v.map((it) => flatText(it)).filter(Boolean),
      });
    } else if (typeof v === "object") {
      blocks.push({ id: uid("blk"), type: "subheading", content: labelOf(k) });
      const entries = Object.entries(v as Record<string, unknown>).filter(
        ([sk, sv]) => !HIDDEN_KEYS.has(sk) && sv !== null && sv !== undefined && sv !== ""
      );
      if (entries.length > 0) {
        blocks.push({
          id: uid("blk"),
          type: "bullets",
          content: "",
          items: entries.map(([sk, sv]) => `${labelOf(sk)}: ${flatText(sv)}`),
        });
      }
    } else if (typeof v === "string" || typeof v === "number") {
      const str = String(v).trim();
      if (!str) continue;
      if (str.length > 90) {
        blocks.push({ id: uid("blk"), type: "subheading", content: labelOf(k) });
        blocks.push({ id: uid("blk"), type: "paragraph", content: str });
      } else {
        blocks.push({
          id: uid("blk"),
          type: "callout",
          content: `${labelOf(k)}: ${str}`,
          tone: "slate",
        });
      }
    }
  }

  // Always preserve empty-state message cleanly without inventing data
  if (blocks.length === 0) {
    const emptyMsg =
      typeof payload.empty_reason === "string" && payload.empty_reason.trim()
        ? payload.empty_reason.trim()
        : "No verified content saved for this section yet. Click Edit to add content or Retry to re-fetch.";
    blocks.push({ id: uid("blk"), type: "callout", content: emptyMsg, tone: "amber" });
  }

  return blocks;
}

export function reportToStudioDocument(
  report: StudentReportData,
  fallbackStudentName = "Student"
): StudioDocument {
  const sectionsMap = report.sections.sections_v2 || {};
  const order = report.sections.sections_order || Object.keys(sectionsMap);
  const coverPayload = (sectionsMap.cover?.payload || {}) as Record<string, unknown>;

  const sections: StudioSection[] = [];
  for (const id of order) {
    const sec = sectionsMap[id];
    if (!sec) continue;
    sections.push({
      id: sec.section_id || id,
      title: sec.title || labelOf(id),
      sectionClass: (sec.section_class as "S" | "P" | "V" | "T") || "P",
      level: 1,
      collapsed: false,
      includeInPdf: !sec.hidden,
      pageBreakBefore: id === "focus_a" || id === "grade_12_process" || id === "internships_table" || id === "summer_programs",
      blocks: payloadToBlocks(id, sec),
      sourceSectionId: sec.section_id || id,
      edited: Boolean(sec.edited_by_counsellor),
    });
  }

  return {
    reportId: report.id,
    title: "The Ultimate Guide to Profile Building",
    studentName: String(coverPayload.student_first_name || fallbackStudentName),
    grade: String(coverPayload.grade || ""),
    intendedField: String(coverPayload.intended_field || ""),
    version: report.version || 1,
    updatedAt: report.created_at || new Date().toISOString(),
    sections,
  };
}

export function defaultPdfSettings(doc: StudioDocument): PdfExportSettings {
  const included: Record<string, boolean> = {};
  const breaks: Record<string, boolean> = {};
  for (const s of doc.sections) {
    included[s.id] = s.includeInPdf;
    breaks[s.id] = s.pageBreakBefore;
  }
  const safeName = `${doc.studentName || "EduQuest"}_Profile_Report_v${doc.version}`.replace(/\s+/g, "_");
  return {
    documentName: safeName,
    pageSize: "A4",
    customWidthMm: 210,
    customHeightMm: 297,
    orientation: "portrait",
    includeCover: true,
    includeToc: true,
    includePageNumbers: true,
    includeLogo: true,
    brandColor: "#2563eb",
    headerText: "EduQuest Mentorship · Profile Building Guide",
    footerText: `Prepared for ${doc.studentName} · Confidential`,
    marginMm: 18,
    fontFamily: "Inter",
    fontSizePt: 11,
    includedSectionIds: included,
    pageBreakSectionIds: breaks,
  };
}

export function defaultBlock(type: BlockType): StudioBlock {
  switch (type) {
    case "heading":
      return { id: uid("blk"), type, content: "New Heading" };
    case "subheading":
      return { id: uid("blk"), type, content: "New Subheading" };
    case "paragraph":
    case "richtext":
      return { id: uid("blk"), type, content: "Write your content here…" };
    case "bullets":
    case "numbered":
      return { id: uid("blk"), type, content: "", items: ["Point one", "Point two"] };
    case "table":
      return {
        id: uid("blk"),
        type,
        content: "Table",
        table: {
          headers: ["Column 1", "Column 2", "Column 3"],
          rows: [["", "", ""]],
        },
      };
    case "project_card":
      return {
        id: uid("blk"),
        type,
        content: "",
        project: { title: "Project Title", description: "", impact: "", howToPublicize: "" },
      };
    case "research_topic":
      return {
        id: uid("blk"),
        type,
        content: "",
        research: { area: "Research Area", topics: "", whyItStandsOut: "" },
      };
    case "timeline":
      return {
        id: uid("blk"),
        type,
        content: "Timeline",
        timeline: [{ period: "Month 1", title: "Milestone", detail: "Action items…" }],
      };
    case "image":
      return { id: uid("blk"), type, content: "", url: "", alt: "Image caption" };
    case "link":
      return { id: uid("blk"), type, content: "Official Link", url: "https://" };
    case "callout":
      return { id: uid("blk"), type, content: "Key highlight or note…", tone: "blue" };
  }
}
