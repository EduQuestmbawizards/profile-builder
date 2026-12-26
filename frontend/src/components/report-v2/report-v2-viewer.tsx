"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight, EyeOff, Pencil, RefreshCw, Save, Search } from "lucide-react";
import { ReportV2SectionData, StudentReportData, reportV2Api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { AskAIButton, AskAIDrawer, AskAIScope } from "./ask-ai-drawer";
import { DeadlineBadge, SourceLink, VerifiedBadge } from "./badges";
import { CdsPanel } from "@/components/cds-panel";
import { TimelineMilestone, TimelineView } from "./timeline-view";
import { TriangleApproach } from "./triangle-approach";

interface VerifiedItem {
  category?: string;
  name?: string;
  source_url?: string;
  verified_on?: string;
  deadline?: string;
  deadline_badge?: string;
  days_left?: number | null;
  fee?: string;
  eligibility?: string;
  summary?: string;
  relevance_reason?: string;
  why_it_fits_you?: string;
  fit_score?: number;
  budget_fit?: string;
}

const HIDDEN_REPORT_KEYS = new Set(["profile_link", "why_you", "assumed", "_failed", "_error"]);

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

function formatFriendlyLabel(rawKey: string): string {
  if (FRIENDLY_LABELS[rawKey]) return FRIENDLY_LABELS[rawKey];
  const cleaned = rawKey.replace(/^[a-c]\d+_/i, "").replace(/_/g, " ").trim();
  return cleaned.replace(/\b\w/g, (m) => m.toUpperCase());
}

function formatDisplayValue(val: unknown): string {
  if (val === null || val === undefined) return "";
  if (typeof val === "string" || typeof val === "number" || typeof val === "boolean") {
    return String(val);
  }
  if (Array.isArray(val)) {
    return val.map((item) => formatDisplayValue(item)).filter(Boolean).join("; ");
  }
  if (typeof val === "object") {
    return Object.entries(val as Record<string, unknown>)
      .filter(([k, v]) => !HIDDEN_REPORT_KEYS.has(k) && v !== null && v !== undefined && v !== "")
      .map(([k, v]) => `${formatFriendlyLabel(k)}: ${formatDisplayValue(v)}`)
      .join(" · ");
  }
  return String(val);
}

export function ReportV2Viewer({
  report,
  accessToken,
  studentId,
  isCounsellor = false,
  isGenerating = false,
  onRegenerateSection,
  onReportUpdated,
}: {
  report: StudentReportData;
  accessToken: string;
  studentId: string;
  isCounsellor?: boolean;
  isGenerating?: boolean;
  onRegenerateSection?: (sectionId: string) => void;
  onReportUpdated?: (updated: ReportV2SectionData, sectionId: string) => void;
}) {
  const sectionsMap = report.sections.sections_v2 || {};
  const order = report.sections.sections_order || Object.keys(sectionsMap);

  const visibleOrder = useMemo(
    () =>
      order.filter((id) => {
        const s = sectionsMap[id];
        if (!s) return false;
        if (!isCounsellor && s.hidden) return false;
        return true;
      }),
    [order, sectionsMap, isCounsellor]
  );

  const collegeNamesFromReport = useMemo(() => {
    const names: string[] = [];
    const colPayload = sectionsMap.colleges_and_scholarships?.payload as
      | { items?: { name?: string }[] }
      | undefined;
    for (const item of colPayload?.items || []) {
      const nm = String(item?.name || "").trim();
      if (nm && !names.includes(nm)) names.push(nm);
    }
    for (const c of report.sections.colleges || []) {
      const nm = String(c?.name || "").trim();
      if (nm && !names.includes(nm)) names.push(nm);
    }
    return names;
  }, [sectionsMap, report.sections.colleges]);

  const [activeSec, setActiveSec] = useState<string>(visibleOrder[0] || "cover");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [askScope, setAskScope] = useState<AskAIScope | null>(null);
  const [filterText, setFilterText] = useState("");
  const [badgeFilter, setBadgeFilter] = useState<string>("all");
  const [editingSec, setEditingSec] = useState<string | null>(null);
  const [editJson, setEditJson] = useState<string>("");
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  useEffect(() => {
    function onScroll() {
      for (const id of visibleOrder) {
        const el = document.getElementById(`sec-${id}`);
        if (!el) continue;
        const rect = el.getBoundingClientRect();
        if (rect.top >= 0 && rect.top < 260) {
          setActiveSec(id);
          break;
        }
      }
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [visibleOrder]);

  function openAsk(section_id: string, section_title: string, point_title: string, item_id = "") {
    setAskScope({ section_id, section_title, point_title, item_id });
  }

  async function saveCounsellorSection(secId: string) {
    try {
      const parsed = JSON.parse(editJson);
      await reportV2Api.editCounsellorSection(accessToken, studentId, report.id, secId, {
        payload: parsed,
      });
      const existing = sectionsMap[secId];
      if (existing && onReportUpdated) {
        onReportUpdated({ ...existing, payload: parsed, edited_by_counsellor: true }, secId);
      }
      setEditingSec(null);
      setSaveMsg(`Saved edits to ${secId}`);
    } catch {
      setSaveMsg("Invalid JSON in section editor.");
    }
  }

  async function toggleHideSection(secId: string, hidden: boolean) {
    await reportV2Api.editCounsellorSection(accessToken, studentId, report.id, secId, { hidden });
    const existing = sectionsMap[secId];
    if (existing && onReportUpdated) {
      onReportUpdated({ ...existing, hidden, edited_by_counsellor: true }, secId);
    }
  }

  function renderVTable(sec: ReportV2SectionData, items: VerifiedItem[], emptyReason?: string) {
    const filtered = items.filter((it) => {
      const q = filterText.trim().toLowerCase();
      if (q) {
        const hay = `${it.name || ""} ${it.summary || ""} ${it.eligibility || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (badgeFilter !== "all" && (it.deadline_badge || "Not announced") !== badgeFilter) {
        return false;
      }
      return true;
    });

    if (items.length === 0) {
      return (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-600 flex flex-wrap items-center justify-between gap-2">
          <span>{emptyReason || "No verified opportunities found for this section yet."}</span>
          {onRegenerateSection && (
            <Button
              size="sm"
              variant="outline"
              disabled={isGenerating}
              onClick={() => onRegenerateSection(sec.section_id)}
            >
              <RefreshCw className={`h-3.5 w-3.5 mr-1 ${isGenerating ? "animate-spin" : ""}`} />
              {isGenerating ? "Generating..." : "Try again"}
            </Button>
          )}
        </div>
      );
    }

    return (
      <div className="space-y-3">
        <div className="hidden md:block overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left text-xs" aria-label={sec.title}>
            <thead className="bg-slate-50 text-slate-700 border-b border-slate-200">
              <tr>
                <th className="p-2.5 font-semibold">Program</th>
                <th className="p-2.5 font-semibold">Details</th>
                <th className="p-2.5 font-semibold">Eligibility</th>
                <th className="p-2.5 font-semibold">Deadline</th>
                <th className="p-2.5 font-semibold">Fee</th>
                <th className="p-2.5 font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((it, idx) => (
                <tr key={idx} className="hover:bg-slate-50/70">
                  <td className="p-2.5 align-top">
                    <div className="font-semibold text-slate-900">{it.name}</div>
                    <div className="mt-1">
                      <VerifiedBadge verifiedOn={it.verified_on} />
                    </div>
                  </td>
                  <td className="p-2.5 align-top text-slate-700 max-w-xs">
                    <div>{it.summary}</div>
                    {(it.why_it_fits_you || it.relevance_reason) && (
                      <div className="mt-1 text-[11px] text-teal-800 bg-teal-50/70 rounded px-1.5 py-0.5">
                        <strong>Why this fits you:</strong> {it.why_it_fits_you || it.relevance_reason}
                      </div>
                    )}
                  </td>
                  <td className="p-2.5 align-top text-slate-700">{it.eligibility || "Not found, check official page"}</td>
                  <td className="p-2.5 align-top">
                    <div className="text-slate-800">{it.deadline || "Not found, check official page"}</div>
                    <div className="mt-1">
                      <DeadlineBadge badge={it.deadline_badge} daysLeft={it.days_left} />
                    </div>
                  </td>
                  <td className="p-2.5 align-top text-slate-700">{it.fee || "Not found, check official page"}</td>
                  <td className="p-2.5 align-top space-y-1.5">
                    <div>
                      <SourceLink url={it.source_url} />
                    </div>
                    <div>
                      <AskAIButton
                        onClick={() => openAsk(sec.section_id, sec.title, String(it.name || "Item"), String(it.name || idx))}
                      />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Mobile card layout */}
        <div className="md:hidden space-y-2.5">
          {filtered.map((it, idx) => (
            <div key={idx} className="rounded-lg border border-slate-200 p-3 bg-white space-y-1.5">
              <div className="flex items-start justify-between gap-2">
                <div className="font-semibold text-sm text-slate-900">{it.name}</div>
                <DeadlineBadge badge={it.deadline_badge} daysLeft={it.days_left} />
              </div>
              <p className="text-xs text-slate-700">{it.summary}</p>
              <div className="text-xs text-slate-600">
                <strong>Deadline:</strong> {it.deadline || "Not found, check official page"} · <strong>Fee:</strong>{" "}
                {it.fee || "Not found, check official page"}
              </div>
              <div className="flex items-center justify-between pt-1">
                <SourceLink url={it.source_url} />
                <AskAIButton
                  onClick={() => openAsk(sec.section_id, sec.title, String(it.name || "Item"), String(it.name || idx))}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  function renderSectionBody(sec: ReportV2SectionData) {
    const p = sec.payload || {};
    if (sec.section_id === "cover") {
      return (
        <div className="rounded-xl border-2 border-slate-900 bg-gradient-to-b from-teal-50 to-white p-6 text-center space-y-3">
          <div className="text-xs font-bold uppercase tracking-widest text-teal-700">EduQuest Mentorship</div>
          <h2 className="text-2xl font-extrabold text-slate-900">{String(p.title || "The Ultimate Guide to Profile Building")}</h2>
          <p className="text-sm text-slate-600">{String(p.subtitle || "")}</p>
          <div className="inline-block rounded-lg border border-slate-200 bg-white px-5 py-3 text-left text-xs space-y-1">
            <div><strong>Student:</strong> {String(p.student_first_name || "Student")}</div>
            <div><strong>Grade:</strong> {String(p.grade || "")}</div>
            <div><strong>Intended Field:</strong> {String(p.intended_field || "")}</div>
            <div><strong>Date:</strong> {String(p.date || "")} (Version {report.version})</div>
          </div>
        </div>
      );
    }

    if (sec.section_id === "eduquest_intro") {
      return (
        <div className="space-y-4">
          <p className="text-sm text-slate-700 whitespace-pre-line">{String(p.body || "")}</p>
          <TriangleApproach triangle={p.triangle as Record<string, unknown>} />
        </div>
      );
    }

    if (sec.section_id === "field_overview_and_analysis") {
      const fo = (p.field_overview || {}) as Record<string, unknown>;
      const pa = (p.profile_analysis || {}) as Record<string, unknown>;
      return (
        <div className="space-y-4 text-sm">
          <div>
            <h4 className="font-semibold text-blue-900">Theory &amp; Foundations</h4>
            <p className="text-slate-700 mt-1">{String(fo.theory || "")}</p>
          </div>
          <div>
            <h4 className="font-semibold text-blue-900">Scope</h4>
            <p className="text-slate-700 mt-1">{String(fo.scope || "")}</p>
          </div>
          {Array.isArray(fo.careers) && fo.careers.length > 0 && (
            <div>
              <h4 className="font-semibold text-blue-900">Career Paths</h4>
              <ul className="list-disc pl-5 text-slate-700 mt-1">
                {fo.careers.map((c, i) => <li key={i}>{String(c)}</li>)}
              </ul>
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
            <div className="rounded-lg bg-emerald-50/50 border border-emerald-200 p-3">
              <div className="font-semibold text-emerald-900">Your Strengths</div>
              <ul className="list-disc pl-5 text-slate-700 mt-1 space-y-1">
                {((pa.strengths as string[]) || []).map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
            <div className="rounded-lg bg-amber-50/50 border border-amber-200 p-3">
              <div className="font-semibold text-amber-900">Gaps to Address</div>
              <ul className="list-disc pl-5 text-slate-700 mt-1 space-y-1">
                {((pa.gaps as string[]) || []).map((g, i) => <li key={i}>{g}</li>)}
              </ul>
            </div>
          </div>
        </div>
      );
    }

    if (sec.section_id === "academic_roadmap_timeline") {
      return (
        <TimelineView
          stageLabel={String(p.stage_label || "")}
          intakeYear={typeof p.target_intake_year === "number" ? p.target_intake_year : undefined}
          intro={String(p.intro || "")}
          milestones={(p.milestones as TimelineMilestone[]) || []}
          tips={(p.tips as string[]) || []}
          satPrepNote={String(p.sat_prep_note || "")}
        />
      );
    }

    if (Array.isArray(p.items)) {
      return (
        <div className="space-y-3">
          {renderVTable(sec, p.items as VerifiedItem[], String(p.empty_reason || ""))}
          {Array.isArray(p.additional_notes) && p.additional_notes.length > 0 && (
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
              <div className="text-xs font-semibold text-slate-900 mb-1.5">Additional Notes</div>
              <ul className="space-y-1 text-xs text-slate-700 list-disc pl-4">
                {(p.additional_notes as { name?: string; note?: string }[]).map((n, i) => (
                  <li key={i}><strong>{n.name}:</strong> {n.note}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      );
    }

    if (Array.isArray(p.rows)) {
      const rows = p.rows as Record<string, unknown>[];
      if (rows.length === 0) {
        return (
          <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50/70 p-4 text-sm text-slate-600 flex items-center justify-between gap-3">
            <span>No ideas generated for this section yet.</span>
            {onRegenerateSection && (
              <Button size="sm" variant="outline" onClick={() => onRegenerateSection(sec.section_id)} disabled={isGenerating}>
                <RefreshCw className="h-3.5 w-3.5 mr-1" /> Try again
              </Button>
            )}
          </div>
        );
      }
      const cols = Object.keys(rows[0]).filter((c) => !HIDDEN_REPORT_KEYS.has(c));
      return (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                {cols.map((c) => (
                  <th key={c} className="p-2.5 font-semibold text-slate-700">
                    {formatFriendlyLabel(c)}
                  </th>
                ))}
                <th className="p-2.5 font-semibold text-slate-700">Ask AI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r, i) => {
                const titleVal = String(r.project_title || r.article_title || r.research_area || `Idea ${i + 1}`);
                return (
                  <tr key={i} className="hover:bg-slate-50/70">
                    {cols.map((c) => (
                      <td key={c} className="p-2.5 align-top text-slate-700">
                        {Array.isArray(r[c]) ? (r[c] as string[]).join("; ") : String(r[c] || "")}
                      </td>
                    ))}
                    <td className="p-2.5 align-top">
                      <AskAIButton onClick={() => openAsk(sec.section_id, sec.title, titleVal, titleVal)} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      );
    }

    return (
      <div className="space-y-2 text-sm text-slate-700">
        {Object.entries(p).map(([k, v]) => {
          if (k === "headings" || k === "title" || HIDDEN_REPORT_KEYS.has(k) || !v) return null;
          if (typeof v === "string") {
            return <p key={k} className="whitespace-pre-line">{v}</p>;
          }
          if (Array.isArray(v)) {
            return (
              <div key={k}>
                <div className="font-semibold text-slate-900">{formatFriendlyLabel(k)}</div>
                <ul className="list-disc pl-5 mt-1 space-y-0.5">
                  {v.map((item, idx) => <li key={idx}>{formatDisplayValue(item)}</li>)}
                </ul>
              </div>
            );
          }
          if (typeof v === "object") {
            return (
              <div key={k} className="rounded-lg border border-slate-200 bg-slate-50/60 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-blue-900">{formatFriendlyLabel(k)}</span>
                  <AskAIButton onClick={() => openAsk(sec.section_id, sec.title, formatFriendlyLabel(k))} />
                </div>
                <ul className="mt-1.5 space-y-1 text-xs text-slate-700">
                  {Object.entries(v as Record<string, unknown>)
                    .filter(([sk]) => !HIDDEN_REPORT_KEYS.has(sk))
                    .map(([sk, sv]) => (
                    <li key={sk}>
                      <strong>{formatFriendlyLabel(sk)}:</strong>{" "}
                      {formatDisplayValue(sv)}
                    </li>
                  ))}
                </ul>
              </div>
            );
          }
          return null;
        })}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Sticky Left Navigator */}
      <aside className="hidden lg:block lg:col-span-3 sticky top-4 rounded-xl border border-slate-200 bg-white p-3 max-h-[85vh] overflow-y-auto">
        <div className="text-xs font-bold uppercase tracking-wider text-slate-500 px-2 pb-2 border-b border-slate-100">
          Report Sections ({visibleOrder.length})
        </div>
        <nav className="mt-2 space-y-0.5" aria-label="Report sections">
          {visibleOrder.map((id, idx) => {
            const s = sectionsMap[id];
            const itemsArr = Array.isArray((s.payload || {}).items) ? ((s.payload || {}).items as unknown[]) : null;
            return (
              <a
                key={id}
                href={`#sec-${id}`}
                onClick={() => setActiveSec(id)}
                className={`flex items-center justify-between rounded-md px-2 py-1.5 text-xs transition ${
                  activeSec === id
                    ? "bg-blue-50 text-blue-900 font-semibold"
                    : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                <span className="truncate">{idx + 1}. {s.title}</span>
                {itemsArr && (
                  <span className="ml-1 rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-700">
                    {itemsArr.length}
                  </span>
                )}
              </a>
            );
          })}
        </nav>
      </aside>

      {/* Main Content */}
      <div className="lg:col-span-9 space-y-4">
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-4 w-4 text-slate-400 absolute left-2.5 top-2.5" />
            <Input
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Filter opportunities by keyword..."
              className="pl-8 h-9 text-xs"
            />
          </div>
          <select
            value={badgeFilter}
            onChange={(e) => setBadgeFilter(e.target.value)}
            className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-xs text-slate-700"
            aria-label="Filter by deadline status"
          >
            <option value="all">All statuses</option>
            <option value="Closing soon">Closing soon</option>
            <option value="Open">Open</option>
            <option value="Rolling">Rolling</option>
            <option value="Expected">Expected</option>
          </select>
          {saveMsg && <span className="text-xs text-teal-700 font-medium">{saveMsg}</span>}
        </div>

        {visibleOrder.map((id, idx) => {
          const sec = sectionsMap[id];
          const isCollapsed = !!collapsed[id];
          return (
            <Card key={id} id={`sec-${id}`} className={sec.hidden ? "opacity-60" : ""}>
              <CardHeader className="py-3 px-4 flex flex-row items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => setCollapsed((prev) => ({ ...prev, [id]: !prev[id] }))}
                  className="flex items-center gap-2 text-left font-semibold text-slate-900 hover:text-blue-900"
                >
                  {isCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                  <CardTitle className="text-base">
                    {idx + 1}. {sec.title}
                  </CardTitle>
                  {sec.edited_by_counsellor && (
                    <span className="text-[10px] rounded bg-purple-100 text-purple-800 px-1.5 py-0.5">
                      Edited
                    </span>
                  )}
                  {isCounsellor && typeof sec.quality_score?.overall === "number" && (
                    <span
                      className={`text-[10px] rounded px-1.5 py-0.5 font-medium ${
                        sec.quality_score.overall < 70
                          ? "bg-red-100 text-red-800"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      Quality: {sec.quality_score.overall}/100
                      {sec.quality_score.overall < 70 ? " · Low confidence" : ""}
                    </span>
                  )}
                </button>
                <div className="flex items-center gap-1.5">
                  <AskAIButton onClick={() => openAsk(id, sec.title, sec.title)} label="Ask AI" />
                  {isCounsellor && (
                    <>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setEditingSec(editingSec === id ? null : id);
                          setEditJson(JSON.stringify(sec.payload || {}, null, 2));
                        }}
                        title="Edit section"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => toggleHideSection(id, !sec.hidden)}
                        title={sec.hidden ? "Unhide section" : "Hide section"}
                      >
                        <EyeOff className="h-3.5 w-3.5" />
                      </Button>
                    </>
                  )}
                </div>
              </CardHeader>

              {!isCollapsed && (
                <CardContent className="pt-0 px-4 pb-4">
                  {editingSec === id ? (
                    <div className="space-y-2">
                      <textarea
                        value={editJson}
                        onChange={(e) => setEditJson(e.target.value)}
                        rows={10}
                        className="w-full rounded-md border border-slate-300 p-2 font-mono text-xs"
                      />
                      <div className="flex gap-2">
                        <Button size="sm" onClick={() => saveCounsellorSection(id)}>
                          <Save className="h-3.5 w-3.5 mr-1" /> Save Section
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => setEditingSec(null)}>
                          Cancel
                        </Button>
                      </div>
                    </div>
                  ) : (
                    renderSectionBody(sec)
                  )}
                </CardContent>
              )}
            </Card>
          );
        })}

        <Card id="sec-common-data-set" className="scroll-mt-24">
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-base font-bold text-slate-900">
              Common Data Set
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-0 px-4 pb-4">
            <CdsPanel
              token={accessToken}
              studentId={studentId}
              suggestions={collegeNamesFromReport}
            />
          </CardContent>
        </Card>

        <div className="text-center text-xs text-slate-400 py-4">
          Need to adjust your inputs?{" "}
          <Link href="/student/onboarding" className="text-blue-700 hover:underline">
            Update Onboarding Profile
          </Link>
        </div>
      </div>

      <AskAIDrawer
        open={!!askScope}
        onClose={() => setAskScope(null)}
        scope={askScope}
        accessToken={accessToken}
        studentId={studentId}
        reportId={report.id}
        isCounsellor={isCounsellor}
      />
    </div>
  );
}
