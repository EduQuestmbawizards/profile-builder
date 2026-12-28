"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  BookOpen,
  Cpu,
  FileText,
  Flag,
  GraduationCap,
  LineChart,
  MessageSquare,
  Plus,
  Printer,
  RefreshCw,
  Sun,
  Trophy,
} from "lucide-react";
import {
  DecisionValue,
  PathwayDecisions,
  PlannerItemView,
  PlannerRecord,
} from "@/types/planner";
import { DecisionSelect, FlowChain, FormulaBox, Panel, QuoteBox, SourceLinkBadge, StarRating } from "./shared";
import { MessagesTab } from "./messages-tab";

type TabKey =
  | "overview"
  | "competition"
  | "enrichment"
  | "summer"
  | "data"
  | "ai"
  | "strategy"
  | string;

const TABS: { key: TabKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: "overview", label: "1. Overview & Profile", icon: GraduationCap },
  { key: "competition", label: "2. Competitions", icon: Trophy },
  { key: "enrichment", label: "3. Academic Enrichment", icon: BookOpen },
  { key: "summer", label: "4. Summer & Scorecard", icon: Sun },
  { key: "data", label: "5. Data Science", icon: LineChart },
  { key: "ai", label: "6. AI/ML", icon: Cpu },
  { key: "strategy", label: "7. Flagship Project & Outcomes", icon: Flag },
];

export interface ElitePlannerProps {
  planner: PlannerRecord;
  studentId?: string;
  authToken?: string;
  reportLinkHref?: string;
  onSaveContent?: (next: PlannerRecord["content"]) => Promise<void> | void;
  onUpdateItemDecision?: (catalogId: string, decision: DecisionValue) => void;
  onUpdateItemScores?: (
    catalogId: string,
    scores: {
      score_academic?: number | null;
      score_eligibility?: number | null;
      score_affordability?: number | null;
      score_schedule?: number | null;
    }
  ) => void;
  onUpdatePathwayDecision?: (key: keyof PathwayDecisions, decision: DecisionValue) => void;
  onRetryTab?: (tabKey: TabKey) => void;
}

export function ElitePlanner({
  planner,
  studentId,
  authToken,
  reportLinkHref = "/student/report",
  onSaveContent,
  onUpdateItemDecision,
  onUpdateItemScores,
  onUpdatePathwayDecision,
  onRetryTab,
}: ElitePlannerProps) {
  const [activeTab, setActiveTab] = useState<TabKey>("overview");
  const [localDecisions, setLocalDecisions] = useState<Record<string, DecisionValue>>({});
  const [localScores, setLocalScores] = useState<Record<string, Record<string, number | null>>>({});
  const [localPathways, setLocalPathways] = useState<PathwayDecisions>(planner.pathway_decisions);
  const [addingInTab, setAddingInTab] = useState<string | null>(null);
  const [savingAdd, setSavingAdd] = useState(false);
  const [addDraft, setAddDraft] = useState({
    name: "",
    category: "",
    eligibility: "",
    deadline_text: "",
    source_url: "",
    group: "Field Competitions",
  });

  async function submitInlineAdd(target: "competition" | "enrichment" | "summer" | string) {
    if (!onSaveContent || !addDraft.name.trim()) return;
    setSavingAdd(true);
    try {
      const kind: "competition" | "enrichment" | "summer" =
        target === "enrichment" ? "enrichment" : target === "summer" ? "summer" : "competition";
      const newItem: PlannerItemView = {
        catalog_id: `manual-${kind}-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
        kind,
        name: addDraft.name.trim(),
        category:
          addDraft.category.trim() ||
          (target === "competition"
            ? addDraft.group || "Field Competitions"
            : target === "enrichment"
            ? "Academic Enrichment"
            : target === "summer"
            ? "Summer Program"
            : "General"),
        eligibility: addDraft.eligibility.trim() || "Check official page",
        eligibility_status: "unknown",
        deadline_text: addDraft.deadline_text.trim() || "Check official page",
        event_timeline: "Check official page",
        programme_dates: "Check official page",
        fees_text: "Check official page",
        why_it_matters: "",
        fit_note: "",
        source_url: addDraft.source_url.trim() || null,
        source_type: addDraft.source_url.trim() ? "third_party" : "none",
        verification_status: "unverified",
        verification_note: "Manually added",
        confirmed_fields: [],
        live_status: "unverified",
        is_closed: false,
        decision: "Pending Decision",
      };
      const next: PlannerRecord["content"] = JSON.parse(JSON.stringify(planner.content));
      if (target === "competition") {
        const gKey = addDraft.group.trim() || "Field Competitions";
        next.competitions.groups[gKey] = [...(next.competitions.groups[gKey] || []), newItem];
      } else if (target === "enrichment") {
        next.enrichment = [...(next.enrichment || []), newItem];
      } else if (target === "summer") {
        next.summer = [...(next.summer || []), newItem];
      } else {
        next.custom_tabs = (next.custom_tabs || []).map((ct) =>
          ct.id === target ? { ...ct, items: [...(ct.items || []), newItem] } : ct
        );
      }
      await onSaveContent(next);
      setAddingInTab(null);
      setAddDraft({ name: "", category: "", eligibility: "", deadline_text: "", source_url: "", group: "Field Competitions" });
    } finally {
      setSavingAdd(false);
    }
  }

  function renderInlineAdder(targetKey: string, label: string, showGroupSelect = false, retryTabKey?: string) {
    if (!onSaveContent && !(retryTabKey && onRetryTab)) return null;
    if (addingInTab !== targetKey) {
      return (
        <div className="mb-4 flex flex-wrap justify-end gap-2 no-print">
          {retryTabKey && onRetryTab && (
            <button
              type="button"
              onClick={() => onRetryTab(retryTabKey)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-[#1B365D] hover:bg-slate-50"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Research this tab
            </button>
          )}
          {onSaveContent && (
            <button
              type="button"
              onClick={() => {
                setAddingInTab(targetKey);
                setAddDraft({
                  name: "",
                  category: "",
                  eligibility: "",
                  deadline_text: "",
                  source_url: "",
                  group: Object.keys(c.competitions.groups || {})[0] || "Field Competitions",
                });
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0D7377] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0f766e]"
            >
              <Plus className="h-3.5 w-3.5" /> {label}
            </button>
          )}
        </div>
      );
    }
    return (
      <div className="mb-4 rounded-xl border border-teal-200 bg-[#f0fdfa] p-4 space-y-3 no-print">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-[#1B365D]">{label}</span>
          <button
            type="button"
            onClick={() => setAddingInTab(null)}
            className="text-xs text-slate-600 hover:text-slate-900"
          >
            Cancel
          </button>
        </div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
            placeholder="Name *"
            value={addDraft.name}
            onChange={(e) => setAddDraft({ ...addDraft, name: e.target.value })}
          />
          {showGroupSelect ? (
            <input
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              placeholder="Group (e.g. Field Competitions)"
              value={addDraft.group}
              onChange={(e) => setAddDraft({ ...addDraft, group: e.target.value })}
            />
          ) : (
            <input
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              placeholder="Category"
              value={addDraft.category}
              onChange={(e) => setAddDraft({ ...addDraft, category: e.target.value })}
            />
          )}
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
            placeholder="Eligibility"
            value={addDraft.eligibility}
            onChange={(e) => setAddDraft({ ...addDraft, eligibility: e.target.value })}
          />
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
            placeholder="Deadline (e.g. May 15, 2027)"
            value={addDraft.deadline_text}
            onChange={(e) => setAddDraft({ ...addDraft, deadline_text: e.target.value })}
          />
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs sm:col-span-2"
            placeholder="Official URL (optional)"
            value={addDraft.source_url}
            onChange={(e) => setAddDraft({ ...addDraft, source_url: e.target.value })}
          />
        </div>
        <div className="flex justify-end">
          <button
            type="button"
            disabled={savingAdd || !addDraft.name.trim()}
            onClick={() => submitInlineAdd(targetKey)}
            className="rounded-lg bg-[#1B365D] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0f172a] disabled:opacity-50"
          >
            {savingAdd ? "Saving…" : "Save to this tab"}
          </button>
        </div>
      </div>
    );
  }

  const c = planner.content;
  const totalCompetitions = useMemo(
    () => Object.values(c.competitions.groups || {}).reduce((sum, arr) => sum + arr.length, 0),
    [c.competitions.groups]
  );

  function getDecision(item: PlannerItemView): DecisionValue {
    return localDecisions[item.catalog_id] ?? item.decision ?? "Pending Decision";
  }

  function handleDecision(catalogId: string, val: DecisionValue) {
    setLocalDecisions((prev) => ({ ...prev, [catalogId]: val }));
    onUpdateItemDecision?.(catalogId, val);
  }

  function getScore(item: PlannerItemView, field: "score_academic" | "score_eligibility" | "score_affordability" | "score_schedule"): number | null {
    const loc = localScores[item.catalog_id];
    if (loc && field in loc) return loc[field];
    return item[field] ?? null;
  }

  function handleScore(
    item: PlannerItemView,
    field: "score_academic" | "score_eligibility" | "score_affordability" | "score_schedule",
    raw: string
  ) {
    const parsed = raw === "" ? null : Math.max(1, Math.min(5, Math.round(Number(raw))));
    const nextMap = {
      score_academic: getScore(item, "score_academic"),
      score_eligibility: getScore(item, "score_eligibility"),
      score_affordability: getScore(item, "score_affordability"),
      score_schedule: getScore(item, "score_schedule"),
      [field]: Number.isNaN(parsed as number) ? null : parsed,
    };
    setLocalScores((prev) => ({ ...prev, [item.catalog_id]: nextMap }));
    onUpdateItemScores?.(item.catalog_id, nextMap);
  }

  function handlePathway(key: keyof PathwayDecisions, val: DecisionValue) {
    setLocalPathways((prev) => ({ ...prev, [key]: val }));
    onUpdatePathwayDecision?.(key, val);
  }

  const initial = (c.student_first_name || "S").trim().charAt(0).toUpperCase();

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#1e293b]">
      {/* Dark navy gradient header matching reference */}
      <header className="border-b border-[#1e3a8a] bg-gradient-to-r from-[#0f172a] via-[#1B365D] to-[#0f172a] text-white shadow-xl">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-5 px-5 py-6 sm:px-6 sm:py-7">
          <div className="flex items-center gap-4 min-w-0">
            <div className="flex h-16 w-16 sm:h-20 sm:w-20 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#14b8a6] to-[#1e3a8a] text-2xl sm:text-3xl font-bold shadow-md">
              {initial}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-teal-300">
                <span>EduQuest Elite Planner • Master Hub</span>
              </div>
              <h1 className="font-heading text-2xl sm:text-3xl font-extrabold truncate">
                {c.student_first_name}
              </h1>
              <p className="text-xs sm:text-sm text-slate-300">
                {c.student_class}
                {c.expected_graduation_year ? ` • Expected Class of ${c.expected_graduation_year}` : ""}
                {` • ${c.roadmap_title} • ${c.opportunity_year} opportunities`}
              </p>
            </div>
          </div>

          <div className="flex flex-col items-start gap-2 rounded-xl border border-white/10 bg-white/5 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-bold text-amber-300">
                {planner.status === "published" ? "APPROVED & PUBLISHED" : "PROPOSED — Pending Parental Approval"}
              </span>
              {reportLinkHref && (
                <Link
                  href={reportLinkHref}
                  className="no-print inline-flex items-center gap-1 rounded-lg border border-white/20 bg-white/10 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-white/20"
                >
                  <FileText className="h-3 w-3" />
                  A4 Report
                </Link>
              )}
            </div>
            <div className="font-heading text-base sm:text-lg text-white">
              {c.pathway_formula}
            </div>
          </div>
        </div>
      </header>

      {/* Sticky icon tab bar with teal active underline */}
      <nav className="no-print sticky top-0 z-40 border-b border-slate-200 bg-white shadow-sm">
        <div className="mx-auto flex max-w-7xl items-center gap-1 overflow-x-auto px-3 py-1 sm:px-4">
          {TABS.map(({ key, label, icon: Icon }) => {
            const active = activeTab === key;
            const displayLabel =
              key === "summer"
                ? `4. Summer ${c.opportunity_year} & Scorecard`
                : key === "data"
                ? `5. ${c.data_science.title || "Pathway 1"}`
                : key === "ai"
                ? `6. ${c.ai_ml.title || "Pathway 2"}`
                : label;
            return (
              <button
                key={key}
                type="button"
                onClick={() => {
                  setActiveTab(key);
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
                className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2.5 text-xs transition-colors ${
                  active
                    ? "border-b-[3px] border-[#0D7377] bg-[#f0fdfa] font-bold text-[#0D7377]"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                {displayLabel}
              </button>
            );
          })}
          {(c.custom_tabs ?? []).map((ct, idx) => {
            const active = activeTab === ct.id;
            return (
              <button
                key={ct.id}
                type="button"
                onClick={() => {
                  setActiveTab(ct.id);
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
                className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2.5 text-xs transition-colors ${
                  active
                    ? "border-b-[3px] border-[#0D7377] bg-[#f0fdfa] font-bold text-[#0D7377]"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                }`}
              >
                <FileText className="h-3.5 w-3.5 shrink-0" />
                {`${8 + idx}. ${ct.title}`}
              </button>
            );
          })}
          {studentId && authToken && (
            <button
              type="button"
              onClick={() => {
                setActiveTab("messages");
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
              className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2.5 text-xs transition-colors ${
                activeTab === "messages"
                  ? "border-b-[3px] border-[#0D7377] bg-[#f0fdfa] font-bold text-[#0D7377]"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              <MessageSquare className="h-3.5 w-3.5 shrink-0" />
              Messages
            </button>
          )}
          <button
            type="button"
            onClick={() => window.print()}
            className="ml-auto inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-[#1B365D] hover:bg-slate-100"
          >
            <Printer className="h-3.5 w-3.5" />
            Print Hub
          </button>
        </div>
      </nav>

      {/* Tabs content — all render in print */}
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 space-y-6">
        {/* TAB 1: Overview & Profile */}
        <section className={activeTab === "overview" ? "block" : "hidden print:block"}>
          <Panel title="Overview & Profile" status={planner.status}>
            <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
              {[
                [totalCompetitions, "Competition options"],
                [c.enrichment.length, "Enrichment entries"],
                [c.summer.length, "Summer options"],
                [2, "Technical pathways (choose one)"],
              ].map(([count, lbl]) => (
                <div key={String(lbl)} className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <div className="text-2xl font-bold text-[#0f766e]">{count}</div>
                  <div className="text-sm text-slate-700">{lbl}</div>
                </div>
              ))}
            </div>

            <h3 className="font-heading text-xl font-bold text-[#0f172a] mb-3">Current Strengths</h3>
            <div className="grid gap-4 md:grid-cols-2 mb-6">
              {c.overview.strengths.map((s) => (
                <div key={s.category} className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <h4 className="font-heading text-base font-bold text-[#0D7377] mb-2">{s.category}</h4>
                  {s.is_empty || s.bullets.length === 0 ? (
                    <p className="text-sm text-slate-600">
                      {s.suggestion || "Not yet entered in onboarding. Add activities here to strengthen this category."}
                    </p>
                  ) : (
                    <ul className="list-disc pl-5 space-y-1 text-sm text-[#1e293b]">
                      {s.bullets.map((b, i) => (
                        <li key={i}>{b}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>

            <h3 className="font-heading text-xl font-bold text-[#0f172a] mb-2">Current Profile Gap Analysis</h3>
            {c.overview.gap_intro && <p className="text-sm text-slate-700 mb-4">{c.overview.gap_intro}</p>}
            <div className="grid gap-4 md:grid-cols-2 mb-6">
              {c.overview.gaps.map((g) => (
                <div key={g.number} className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <h4 className="font-heading text-base font-bold text-[#1B365D] mb-1">
                    {g.number}. {g.title}
                  </h4>
                  <p className="text-sm text-slate-700 leading-relaxed">{g.body}</p>
                </div>
              ))}
            </div>

            <h3 className="font-heading text-xl font-bold text-[#0f172a] mb-2">The Strategic Opportunity</h3>
            <p className="text-sm text-slate-700">The strongest natural advantage lies at the intersection of:</p>
            <FormulaBox>{c.overview.strategic_opportunity.formula}</FormulaBox>
            <p className="text-sm text-slate-700">
              Goal: build a recognizable <strong>{c.overview.strategic_opportunity.spike_title}</strong>.
            </p>
            <QuoteBox>&ldquo;{c.overview.strategic_opportunity.takeaway_quote}&rdquo;</QuoteBox>
            <p className="text-sm text-slate-700">{c.overview.strategic_opportunity.closing}</p>
          </Panel>
        </section>

        {/* TAB 2: Competitions */}
        <section className={activeTab === "competition" ? "block" : "hidden print:block"}>
          <Panel title="Competitions" status={planner.status}>
            {c.competitions.audit_note && (
              <p className="mb-4 text-[13px] text-[#64748b]">{c.competitions.audit_note}</p>
            )}
            {renderInlineAdder("competition", "Add Competition", true, "competitions")}
            {Object.keys(c.competitions.groups).length === 0 && (
              <div className="mb-4 rounded-[12px] border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 space-y-1">
                <div className="font-bold">
                  {c.research_checkpoints?.competition?.status === "paused"
                    ? "Research paused — Competitions"
                    : "No competitions returned yet"}
                </div>
                <div>
                  {c.research_checkpoints?.competition?.paused_reason ||
                    "No competition records were returned. A provider error or empty search may have occurred."}
                </div>
                {(c.research_checkpoints?.competition?.queries_tried?.length || 0) > 0 && (
                  <div className="text-[11px] text-amber-900">
                    Searched: {c.research_checkpoints!.competition!.queries_tried.join(" | ")}
                  </div>
                )}
              </div>
            )}
            {Object.entries(c.competitions.groups).map(([groupTitle, items]) => (
              <div key={groupTitle} className="mb-6">
                <h3 className="font-heading text-lg font-bold text-[#0D7377] mb-2">{groupTitle}</h3>
                <div className="overflow-x-auto rounded-lg border border-[#e2e8f0]">
                  <table className="w-full border-collapse text-left text-[13px]">
                    <thead>
                      <tr className="bg-[#e2e8f0] text-[#1B365D]">
                        <th className="p-3 font-bold">Competition</th>
                        <th className="p-3 font-bold">Category</th>
                        <th className="p-3 font-bold">Eligibility</th>
                        <th className="p-3 font-bold">Deadline / Status</th>
                        <th className="p-3 font-bold">Event Timeline</th>
                        <th className="p-3 font-bold">Profile Value</th>
                        <th className="p-3 font-bold">Family decision</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((item, i) => (
                        <tr key={item.catalog_id} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                          <td className="p-3 border-b border-[#e2e8f0] font-semibold text-[#0f172a]">
                            {item.name}
                            {item.verification_note && (
                              <div className="mt-0.5 text-[11px] font-normal text-[#64748b]">{item.verification_note}</div>
                            )}
                          </td>
                          <td className="p-3 border-b border-[#e2e8f0]">{item.category}</td>
                          <td className="p-3 border-b border-[#e2e8f0]">{item.eligibility}</td>
                          <td className="p-3 border-b border-[#e2e8f0]">
                            <div>
                              {item.deadline_text}
                              {item.is_closed && (
                                <span className="ml-1.5 rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-700">
                                  Closed
                                </span>
                              )}
                            </div>
                            <SourceLinkBadge url={item.source_url} />
                          </td>
                          <td className="p-3 border-b border-[#e2e8f0]">{item.event_timeline || "—"}</td>
                          <td className="p-3 border-b border-[#e2e8f0]"><StarRating value={item.profile_value} /></td>
                          <td className="p-3 border-b border-[#e2e8f0]">
                            <DecisionSelect
                              value={getDecision(item)}
                              onChange={(v) => handleDecision(item.catalog_id, v)}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ))}

            {c.competitions.tracker.length > 0 && (
              <div className="mt-6 rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <h3 className="font-heading text-base font-bold text-[#1B365D] mb-2">
                  Competition Deadline Action Tracker
                </h3>
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-[13px]">
                    <thead>
                      <tr className="bg-[#e2e8f0] text-[#1B365D]">
                        <th className="p-2.5 font-bold">Month</th>
                        <th className="p-2.5 font-bold">Official milestone</th>
                        <th className="p-2.5 font-bold">Proposed action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {c.competitions.tracker.map((row, idx) => (
                        <tr key={idx} className={idx % 2 === 1 ? "bg-white" : ""}>
                          <td className="p-2.5 border-b border-[#e2e8f0] font-semibold">{row.month}</td>
                          <td className="p-2.5 border-b border-[#e2e8f0]">{row.milestone}</td>
                          <td className="p-2.5 border-b border-[#e2e8f0]">{row.proposed_action}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {c.competitions.deadline_clusters.map((cl, i) => (
                  <p key={i} className="mt-2 text-xs text-slate-700"><strong>Deadline cluster:</strong> {cl}</p>
                ))}
                {c.competitions.possible_clashes.map((cl, i) => (
                  <p key={i} className="mt-1 text-xs text-amber-800"><strong>Possible clash:</strong> {cl}</p>
                ))}
              </div>
            )}
          </Panel>
        </section>

        {/* TAB 3: Academic Enrichment */}
        <section className={activeTab === "enrichment" ? "block" : "hidden print:block"}>
          <Panel title="Academic Enrichment" status={planner.status}>
            {renderInlineAdder("enrichment", "Add Enrichment Item", false, "enrichment")}
            {c.enrichment.length === 0 && (
              <div className="mb-4 rounded-[12px] border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 space-y-1">
                <div className="font-bold">
                  {c.research_checkpoints?.enrichment?.status === "paused"
                    ? "Research paused — Academic Enrichment"
                    : "No academic enrichment or course records returned yet"}
                </div>
                <div>
                  {c.research_checkpoints?.enrichment?.paused_reason ||
                    "No records were returned for this category. Click 'Search more' or retry shortly."}
                </div>
                {(c.research_checkpoints?.enrichment?.queries_tried?.length || 0) > 0 && (
                  <div className="text-[11px] text-amber-900">
                    Searched: {c.research_checkpoints!.enrichment!.queries_tried.join(" | ")}
                  </div>
                )}
              </div>
            )}
            <div className="overflow-x-auto rounded-lg border border-[#e2e8f0]">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="bg-[#e2e8f0] text-[#1B365D]">
                    <th className="p-3 font-bold">Program</th>
                    <th className="p-3 font-bold">Category</th>
                    <th className="p-3 font-bold">Eligibility</th>
                    <th className="p-3 font-bold">Deadline / Timeline</th>
                    <th className="p-3 font-bold">Why It Matters</th>
                    <th className="p-3 font-bold">Family decision</th>
                  </tr>
                </thead>
                <tbody>
                  {c.enrichment
                    .filter((item) => item.verification_status !== "rejected")
                    .map((item, i) => (
                    <tr key={item.catalog_id} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                      <td className="p-3 border-b border-[#e2e8f0] font-semibold">{item.name}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">{item.category}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        {item.eligibility}
                        {item.eligibility_status === "unknown" && (
                          <span className="ml-1 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                            Unknown
                          </span>
                        )}
                      </td>
                      <td className="p-3 border-b border-[#e2e8f0]">{item.deadline_text}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        <div>{item.why_it_matters}</div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5">
                          <span className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold capitalize ${
                            item.verification_status === "verified"
                              ? "bg-emerald-100 text-emerald-800"
                              : item.verification_status === "auto_checked"
                              ? "bg-sky-100 text-sky-800"
                              : "bg-amber-100 text-amber-800"
                          }`}>
                            {item.verification_status === "verified"
                              ? "Verified"
                              : item.verification_status === "auto_checked"
                              ? "Auto-checked"
                              : item.verification_status === "watchlist"
                              ? "Unverified — Watchlist"
                              : item.verification_status.replace("_", " ")}
                          </span>
                          {item.confirmed_fields && item.confirmed_fields.length > 0 && (
                            <span className="text-[11px] text-[#0f766e]">
                              Confirmed: {item.confirmed_fields.join(", ")}
                            </span>
                          )}
                        </div>
                        <SourceLinkBadge url={item.source_url} />
                      </td>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        <DecisionSelect
                          value={getDecision(item)}
                          onChange={(v) => handleDecision(item.catalog_id, v)}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {c.enrichment.some((item) => item.verification_status === "watchlist" || item.eligibility_status === "unknown") && (
              <div className="mt-4 rounded-[12px] border border-amber-200 bg-amber-50/70 p-4">
                <h3 className="font-heading text-sm font-bold text-amber-900 mb-2">
                  Verification Pending — Watchlist (Official Page or Eligibility Not Confirmed)
                </h3>
                <ul className="space-y-1 text-[13px] text-amber-950 list-disc pl-5">
                  {c.enrichment
                    .filter((item) => item.verification_status === "watchlist" || item.eligibility_status === "unknown")
                    .map((item) => (
                      <li key={item.catalog_id}>
                        <span className="font-semibold">{item.name}</span>
                        {item.eligibility_status === "unknown" ? " (Eligibility unknown)" : ""}
                        {item.verification_note ? ` — ${item.verification_note}` : ""}
                      </li>
                    ))}
                </ul>
              </div>
            )}
          </Panel>
        </section>

        {/* TAB 4: Summer & Scorecard */}
        <section className={activeTab === "summer" ? "block" : "hidden print:block"}>
          <Panel title={`Summer ${c.opportunity_year} & Scorecard`} status={planner.status}>
            {renderInlineAdder("summer", "Add Summer Programme", false, "summer")}
            {c.summer.length === 0 && (
              <div className="mb-4 rounded-[12px] border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 space-y-1">
                <div className="font-bold">
                  {c.research_checkpoints?.summer?.status === "paused"
                    ? "Research paused — Summer Programmes"
                    : "No summer programme records returned yet"}
                </div>
                <div>
                  {c.research_checkpoints?.summer?.paused_reason ||
                    "No records were returned for this category. Click 'Search more' or retry shortly."}
                </div>
                {(c.research_checkpoints?.summer?.queries_tried?.length || 0) > 0 && (
                  <div className="text-[11px] text-amber-900">
                    Searched: {c.research_checkpoints!.summer!.queries_tried.join(" | ")}
                  </div>
                )}
              </div>
            )}
            <div className="overflow-x-auto rounded-lg border border-[#e2e8f0] mb-6">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="bg-[#e2e8f0] text-[#1B365D]">
                    <th className="p-3 font-bold">Priority / Programme</th>
                    <th className="p-3 font-bold">Focus &amp; fit</th>
                    <th className="p-3 font-bold">{c.opportunity_year} dates</th>
                    <th className="p-3 font-bold">Eligibility</th>
                    <th className="p-3 font-bold">Opens</th>
                    <th className="p-3 font-bold">Deadline / status</th>
                    <th className="p-3 font-bold">Fees</th>
                    <th className="p-3 font-bold">Verification</th>
                    <th className="p-3 font-bold">Family decision</th>
                  </tr>
                </thead>
                <tbody>
                  {c.summer
                    .filter((item) => item.verification_status !== "rejected")
                    .map((item, i) => (
                    <tr key={item.catalog_id} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        <div className="font-semibold text-[#0f172a]">{i + 1}. {item.name}</div>
                        {item.location && <div className="text-xs text-slate-500">{item.location}</div>}
                        {item.provider_type && <div className="text-[11px] uppercase tracking-wide text-[#0f766e]">{item.provider_type.replace("_", " ")}</div>}
                      </td>
                      <td className="p-3 border-b border-[#e2e8f0]">{item.fit_note || item.why_it_matters}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">{item.programme_dates}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        {item.eligibility}
                        {item.eligibility_status === "unknown" && (
                          <span className="ml-1 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                            Unknown
                          </span>
                        )}
                      </td>
                      <td className="p-3 border-b border-[#e2e8f0]">{item.opens_at || "Not verified"}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        {item.deadline_text}
                        {item.is_closed && (
                          <span className="ml-1 rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-bold uppercase">Closed</span>
                        )}
                      </td>
                      <td className="p-3 border-b border-[#e2e8f0]">{item.fees_text}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        <div className="text-xs font-semibold capitalize">
                          {item.verification_status === "verified"
                            ? "Verified"
                            : item.verification_status === "auto_checked"
                            ? "Auto-checked"
                            : item.verification_status === "watchlist"
                            ? "Unverified — Watchlist"
                            : item.verification_status.replace("_", " ")}
                        </div>
                        {item.confirmed_fields && item.confirmed_fields.length > 0 && (
                          <div className="mt-0.5 text-[11px] text-[#0f766e]">
                            Confirmed: {item.confirmed_fields.join(", ")}
                          </div>
                        )}
                        <SourceLinkBadge url={item.source_url} />
                      </td>
                      <td className="p-3 border-b border-[#e2e8f0]">
                        <DecisionSelect
                          value={getDecision(item)}
                          onChange={(v) => handleDecision(item.catalog_id, v)}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {c.summer.some((item) => item.verification_status === "watchlist" || item.eligibility_status === "unknown") && (
              <div className="mb-6 rounded-[12px] border border-amber-200 bg-amber-50/70 p-4">
                <h3 className="font-heading text-sm font-bold text-amber-900 mb-2">
                  Verification Pending — Watchlist (Official Page or Eligibility Not Confirmed)
                </h3>
                <ul className="space-y-1 text-[13px] text-amber-950 list-disc pl-5">
                  {c.summer
                    .filter((item) => item.verification_status === "watchlist" || item.eligibility_status === "unknown")
                    .map((item) => (
                      <li key={item.catalog_id}>
                        <span className="font-semibold">{item.name}</span>
                        {item.eligibility_status === "unknown" ? " (Eligibility unknown)" : ""}
                        {item.verification_note ? ` — ${item.verification_note}` : ""}
                      </li>
                    ))}
                </ul>
              </div>
            )}

            {c.summer_timeline.length > 0 && (
              <div className="mb-6 rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <h3 className="font-heading text-base font-bold text-[#1B365D] mb-2">
                  Summer {c.opportunity_year} — Application Deadline &amp; Action Timeline
                </h3>
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-[13px]">
                    <thead>
                      <tr className="bg-[#e2e8f0] text-[#1B365D]">
                        <th className="p-2.5 font-bold">Period</th>
                        <th className="p-2.5 font-bold">Action / deadline</th>
                      </tr>
                    </thead>
                    <tbody>
                      {c.summer_timeline.map((r, i) => (
                        <tr key={i} className={i % 2 === 1 ? "bg-white" : ""}>
                          <td className="p-2.5 border-b border-[#e2e8f0] font-semibold">{r.month}</td>
                          <td className="p-2.5 border-b border-[#e2e8f0]">{r.milestone} — {r.proposed_action}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            <h3 className="font-heading text-lg font-bold text-[#0D7377] mb-1">
              Family Evaluation Scorecard (20 points)
            </h3>
            <p className="text-xs text-[#64748b] mb-3">
              Rate each dimension 1–5. Total shows only when all four are filled.
            </p>
            <div className="overflow-x-auto rounded-lg border border-[#e2e8f0]">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="bg-[#e2e8f0] text-[#1B365D]">
                    <th className="p-3 font-bold">Programme</th>
                    <th className="p-3 font-bold">Academic fit</th>
                    <th className="p-3 font-bold">Eligibility</th>
                    <th className="p-3 font-bold">Affordability</th>
                    <th className="p-3 font-bold">Schedule fit</th>
                    <th className="p-3 font-bold">Total /20</th>
                  </tr>
                </thead>
                <tbody>
                  {c.summer.map((item, i) => {
                    const s1 = getScore(item, "score_academic");
                    const s2 = getScore(item, "score_eligibility");
                    const s3 = getScore(item, "score_affordability");
                    const s4 = getScore(item, "score_schedule");
                    const allFilled = [s1, s2, s3, s4].every((v) => v !== null && v >= 1 && v <= 5);
                    const total = allFilled ? (s1! + s2! + s3! + s4!) : null;
                    return (
                      <tr key={item.catalog_id} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                        <td className="p-3 border-b border-[#e2e8f0] font-medium">{item.name}</td>
                        {(
                          [
                            ["score_academic", s1],
                            ["score_eligibility", s2],
                            ["score_affordability", s3],
                            ["score_schedule", s4],
                          ] as const
                        ).map(([fld, val]) => (
                          <td key={fld} className="p-3 border-b border-[#e2e8f0]">
                            <input
                              type="number"
                              min={1}
                              max={5}
                              aria-label={`${item.name} ${fld}`}
                              value={val ?? ""}
                              onChange={(e) => handleScore(item, fld, e.target.value)}
                              className="w-14 rounded border border-slate-300 px-2 py-1 text-xs"
                            />
                          </td>
                        ))}
                        <td className="p-3 border-b border-[#e2e8f0] font-bold text-[#0f766e]">
                          {total !== null ? `${total}/20` : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>
        </section>

        {/* TAB 5: Data Science */}
        <section className={activeTab === "data" ? "block" : "hidden print:block"}>
          <Panel
            title={c.data_science.title || "Data Science"}
            status={planner.status}
            headerAction={
              <DecisionSelect
                ariaLabel="Data Science pathway decision"
                value={localPathways.data_science}
                onChange={(v) => handlePathway("data_science", v)}
              />
            }
          >
            <h3 className="font-heading text-lg font-bold text-[#0D7377] mb-2">{c.data_science.title}</h3>
            {c.data_science.why_builds_profile.map((p, i) => (
              <p key={i} className="text-sm leading-relaxed mb-2">{p}</p>
            ))}

            {c.data_science.current_and_future_landscape && c.data_science.current_and_future_landscape.length > 0 && (
              <div className="my-4 rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <h4 className="font-heading text-sm font-bold text-[#1B365D] mb-2">Now &amp; Where It Is Heading</h4>
                <ul className="list-disc pl-5 space-y-1 text-sm text-slate-700">
                  {c.data_science.current_and_future_landscape.map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            )}

            {c.data_science.benefits_for_student && c.data_science.benefits_for_student.length > 0 && (
              <div className="my-4 rounded-[12px] border border-teal-200 bg-[#f0fdfa] p-4">
                <h4 className="font-heading text-sm font-bold text-[#0f766e] mb-2">Benefits for Your Studies, Profile &amp; Career</h4>
                <ul className="list-disc pl-5 space-y-1 text-sm text-[#0f172a]">
                  {c.data_science.benefits_for_student.map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            )}

            {c.data_science.core_field_skills && c.data_science.core_field_skills.length > 0 && (
              <div className="my-4 rounded-[12px] border border-amber-200 bg-amber-50/60 p-4">
                <h4 className="font-heading text-sm font-bold text-amber-900 mb-2">Core Field Skills to Keep Building</h4>
                <ul className="list-disc pl-5 space-y-1 text-sm text-amber-950">
                  {c.data_science.core_field_skills.map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            )}

            <FlowChain steps={c.data_science.progression_flow} />

            <h4 className="font-heading text-base font-bold text-[#0D7377] mt-5 mb-2">
              Why {c.data_science.title || "This Pathway"} Is Future-Facing
            </h4>
            <ul className="list-disc pl-6 space-y-1 text-sm mb-4">
              {c.data_science.future_facing_bullets.map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>

            <div className="grid gap-4 md:grid-cols-2 my-4">
              <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <p className="text-xs font-semibold uppercase text-slate-500">Basic framing</p>
                <p className="mt-1 font-bold text-[#1B365D]">&ldquo;{c.data_science.weak_statement}&rdquo;</p>
              </div>
              <div className="rounded-[12px] border border-teal-200 bg-[#f0fdfa] p-4">
                <p className="text-xs font-semibold uppercase text-[#0f766e]">Stronger framing</p>
                <p className="mt-1 font-bold text-[#0f172a]">&ldquo;{c.data_science.strong_statement}&rdquo;</p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-[#e2e8f0] my-5">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="bg-[#e2e8f0] text-[#1B365D]">
                    <th className="p-3 font-bold">Existing Strength</th>
                    <th className="p-3 font-bold">What Data Science Adds</th>
                    <th className="p-3 font-bold">Resulting Profile</th>
                  </tr>
                </thead>
                <tbody>
                  {c.data_science.strength_bridge.map((r, i) => (
                    <tr key={i} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                      <td className="p-3 border-b border-[#e2e8f0] font-semibold">{r.existing_strength}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">{r.adds}</td>
                      <td className="p-3 border-b border-[#e2e8f0] font-bold text-[#0f766e]">{r.resulting_profile}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="grid gap-4 md:grid-cols-2 my-5">
              <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <h4 className="font-heading text-base font-bold text-[#0D7377] mb-1">Profile A</h4>
                <p className="text-sm">{c.data_science.profile_a}</p>
              </div>
              <div className="rounded-[12px] border border-teal-200 bg-[#f0fdfa] p-4">
                <h4 className="font-heading text-base font-bold text-[#0D7377] mb-1">Profile B</h4>
                <ul className="list-disc pl-5 text-sm space-y-1">
                  {c.data_science.profile_b.map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2 my-5">
              {c.data_science.projects.map((p, i) => (
                <div key={i} className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <div className="flex items-start justify-between gap-2 mb-1">
                    <h4 className="font-heading text-base font-bold text-[#0D7377]">{p.title}</h4>
                    {p.level && (
                      <span className="shrink-0 rounded-full bg-teal-100 px-2 py-0.5 text-[11px] font-semibold text-[#0f766e]">
                        {p.level}
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-medium text-[#0f172a]">{p.research_question}</p>
                  <ul className="mt-2 list-disc pl-5 text-xs text-slate-700 space-y-0.5">
                    {p.methods_or_variables.map((m, mi) => <li key={mi}>{m}</li>)}
                  </ul>
                  {p.datasets_or_tools && p.datasets_or_tools.length > 0 && (
                    <p className="mt-2 text-xs text-slate-700">
                      <span className="font-semibold text-[#1B365D]">Free datasets/tools:</span> {p.datasets_or_tools.join(", ")}
                    </p>
                  )}
                  {p.steps && p.steps.length > 0 && <FlowChain steps={p.steps} />}
                  <p className="mt-2 text-xs font-semibold text-[#1B365D]">Demonstrates: {p.demonstrates}</p>
                </div>
              ))}
            </div>

            {c.data_science.starting_roadmap && (
              <div className="my-5 grid gap-4 md:grid-cols-3">
                <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <h4 className="font-heading text-sm font-bold text-[#1B365D] mb-2">First 30 Days</h4>
                  <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1">
                    {c.data_science.starting_roadmap.first_30_days.map((s, i) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
                <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <h4 className="font-heading text-sm font-bold text-[#1B365D] mb-2">3 Months</h4>
                  <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1">
                    {c.data_science.starting_roadmap.months_3.map((s, i) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
                <div className="rounded-[12px] border border-teal-200 bg-[#f0fdfa] p-4">
                  <h4 className="font-heading text-sm font-bold text-[#0f766e] mb-2">12 Months</h4>
                  <ul className="list-disc pl-5 text-xs text-[#0f172a] space-y-1">
                    {c.data_science.starting_roadmap.months_12.map((s, i) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
              </div>
            )}

            <div className="overflow-x-auto rounded-lg border border-[#e2e8f0] my-5">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="bg-[#e2e8f0] text-[#1B365D]">
                    <th className="p-3 font-bold">Platform</th>
                    <th className="p-3 font-bold">Role</th>
                  </tr>
                </thead>
                <tbody>
                  {c.data_science.platforms.map((pl, i) => (
                    <tr key={i} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                      <td className="p-3 border-b border-[#e2e8f0] font-semibold">{pl.platform}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">{pl.role}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <QuoteBox>&ldquo;{c.data_science.narrative_quote}&rdquo;</QuoteBox>
            {c.data_science.closing_message && (
              <p className="text-sm text-slate-700 mt-3">{c.data_science.closing_message}</p>
            )}
            <FlowChain steps={c.data_science.positioning_flow} />
          </Panel>
        </section>

        {/* TAB 6: AI/ML */}
        <section className={activeTab === "ai" ? "block" : "hidden print:block"}>
          <Panel
            title={c.ai_ml.title || "AI/ML"}
            status={planner.status}
            headerAction={
              <DecisionSelect
                ariaLabel="AI/ML pathway decision"
                value={localPathways.ai_ml}
                onChange={(v) => handlePathway("ai_ml", v)}
              />
            }
          >
            <h3 className="font-heading text-lg font-bold text-[#0D7377] mb-2">{c.ai_ml.title}</h3>
            {c.ai_ml.why_makes_sense.map((p, i) => (
              <p key={i} className="text-sm leading-relaxed mb-2">{p}</p>
            ))}

            {c.ai_ml.current_and_future_landscape && c.ai_ml.current_and_future_landscape.length > 0 && (
              <div className="my-4 rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <h4 className="font-heading text-sm font-bold text-[#1B365D] mb-2">Now &amp; Where It Is Heading</h4>
                <ul className="list-disc pl-5 space-y-1 text-sm text-slate-700">
                  {c.ai_ml.current_and_future_landscape.map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            )}

            {c.ai_ml.benefits_for_student && c.ai_ml.benefits_for_student.length > 0 && (
              <div className="my-4 rounded-[12px] border border-teal-200 bg-[#f0fdfa] p-4">
                <h4 className="font-heading text-sm font-bold text-[#0f766e] mb-2">Benefits for Your Studies, Profile &amp; Career</h4>
                <ul className="list-disc pl-5 space-y-1 text-sm text-[#0f172a]">
                  {c.ai_ml.benefits_for_student.map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            )}

            {c.ai_ml.core_field_skills && c.ai_ml.core_field_skills.length > 0 && (
              <div className="my-4 rounded-[12px] border border-amber-200 bg-amber-50/60 p-4">
                <h4 className="font-heading text-sm font-bold text-amber-900 mb-2">Core Field Skills to Keep Building</h4>
                <ul className="list-disc pl-5 space-y-1 text-sm text-amber-950">
                  {c.ai_ml.core_field_skills.map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            )}

            <ul className="list-disc pl-6 space-y-1 text-sm my-4">
              {c.ai_ml.application_bullets.map((b, i) => <li key={i}>{b}</li>)}
            </ul>

            <div className="overflow-x-auto rounded-lg border border-[#e2e8f0] my-4">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="bg-[#e2e8f0] text-[#1B365D]">
                    <th className="p-3 font-bold">Existing Strength</th>
                    <th className="p-3 font-bold">What AI/ML Adds</th>
                    <th className="p-3 font-bold">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {c.ai_ml.strength_bridge.map((r, i) => (
                    <tr key={i} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                      <td className="p-3 border-b border-[#e2e8f0] font-semibold">{r.existing_strength}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">{r.adds}</td>
                      <td className="p-3 border-b border-[#e2e8f0] font-bold text-[#0f766e]">{r.resulting_profile}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="grid gap-4 md:grid-cols-2 my-4">
              <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <p className="text-xs font-semibold uppercase text-slate-500">Weak framing</p>
                <p className="mt-1 text-sm font-medium italic">&ldquo;{c.ai_ml.weak_framing}&rdquo;</p>
              </div>
              <div className="rounded-[12px] border border-teal-200 bg-[#f0fdfa] p-4">
                <p className="text-xs font-semibold uppercase text-[#0f766e]">Strong framing</p>
                <p className="mt-1 text-sm font-bold">&ldquo;{c.ai_ml.strong_framing}&rdquo;</p>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2 my-5">
              {c.ai_ml.projects.map((p, i) => (
                <div key={i} className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <div className="flex items-start justify-between gap-2 mb-1">
                    <h4 className="font-heading text-base font-bold text-[#0D7377]">{p.title}</h4>
                    {p.level && (
                      <span className="shrink-0 rounded-full bg-teal-100 px-2 py-0.5 text-[11px] font-semibold text-[#0f766e]">
                        {p.level}
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-medium">{p.research_question}</p>
                  {p.datasets_or_tools && p.datasets_or_tools.length > 0 && (
                    <p className="mt-2 text-xs text-slate-700">
                      <span className="font-semibold text-[#1B365D]">Free datasets/tools:</span> {p.datasets_or_tools.join(", ")}
                    </p>
                  )}
                  {p.steps && p.steps.length > 0 && <FlowChain steps={p.steps} />}
                  <p className="mt-2 text-xs font-semibold text-[#1B365D]">Demonstrates: {p.demonstrates}</p>
                </div>
              ))}
            </div>

            {c.ai_ml.platforms && c.ai_ml.platforms.length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-[#e2e8f0] my-5">
                <table className="w-full border-collapse text-left text-[13px]">
                  <thead>
                    <tr className="bg-[#e2e8f0] text-[#1B365D]">
                      <th className="p-3 font-bold">Platform</th>
                      <th className="p-3 font-bold">Role</th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.ai_ml.platforms.map((pl, i) => (
                      <tr key={i} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                        <td className="p-3 border-b border-[#e2e8f0] font-semibold">{pl.platform}</td>
                        <td className="p-3 border-b border-[#e2e8f0]">{pl.role}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {c.ai_ml.starting_roadmap && (
              <div className="my-5 grid gap-4 md:grid-cols-3">
                <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <h4 className="font-heading text-sm font-bold text-[#1B365D] mb-2">First 30 Days</h4>
                  <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1">
                    {c.ai_ml.starting_roadmap.first_30_days.map((s, i) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
                <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                  <h4 className="font-heading text-sm font-bold text-[#1B365D] mb-2">3 Months</h4>
                  <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1">
                    {c.ai_ml.starting_roadmap.months_3.map((s, i) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
                <div className="rounded-[12px] border border-teal-200 bg-[#f0fdfa] p-4">
                  <h4 className="font-heading text-sm font-bold text-[#0f766e] mb-2">12 Months</h4>
                  <ul className="list-disc pl-5 text-xs text-[#0f172a] space-y-1">
                    {c.ai_ml.starting_roadmap.months_12.map((s, i) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
              </div>
            )}

            <div className="overflow-x-auto rounded-lg border border-[#e2e8f0] my-5">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="bg-[#e2e8f0] text-[#1B365D]">
                    <th className="p-3 font-bold">Dimension</th>
                    <th className="p-3 font-bold">{c.data_science.title || "Pathway 1"}</th>
                    <th className="p-3 font-bold">{c.ai_ml.title || "Pathway 2"}</th>
                  </tr>
                </thead>
                <tbody>
                  {c.ai_ml.comparison.map((row, i) => (
                    <tr key={i} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                      <td className="p-3 border-b border-[#e2e8f0] font-semibold">{row.dimension}</td>
                      <td className="p-3 border-b border-[#e2e8f0]">{row.data_science}</td>
                      <td className="p-3 border-b border-[#e2e8f0] font-semibold text-[#0f766e]">{row.ai_ml}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <FlowChain steps={c.ai_ml.pathway_flow} />
            <QuoteBox>&ldquo;{c.ai_ml.narrative_quote}&rdquo;</QuoteBox>
            {c.ai_ml.closing_message && (
              <p className="text-sm text-slate-700 mb-2">{c.ai_ml.closing_message}</p>
            )}
            <p className="text-sm text-slate-700"><strong>Recommended positioning:</strong> {c.ai_ml.recommended_positioning}</p>
          </Panel>
        </section>

        {/* TAB 7: Flagship Project & Outcomes */}
        <section className={activeTab === "strategy" ? "block" : "hidden print:block"}>
          <Panel
            title="Flagship Project & Outcomes"
            status={planner.status}
            headerAction={
              <DecisionSelect
                ariaLabel="Flagship pathway decision"
                value={localPathways.flagship}
                onChange={(v) => handlePathway("flagship", v)}
              />
            }
          >
            <p className="text-sm leading-relaxed mb-4">{c.flagship.recommendation}</p>
            <div className="grid gap-4 md:grid-cols-2 my-4">
              <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <h4 className="font-heading text-base font-bold text-[#0D7377] mb-1">{c.flagship.option_1_title}</h4>
                <p className="text-sm leading-relaxed">{c.flagship.option_1_body}</p>
              </div>
              <div className="rounded-[12px] border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <h4 className="font-heading text-base font-bold text-[#0D7377] mb-1">{c.flagship.option_2_title}</h4>
                <p className="text-sm leading-relaxed">{c.flagship.option_2_body}</p>
              </div>
            </div>

            <h3 className="font-heading text-lg font-bold text-[#0D7377] mt-5 mb-2">Stage Two — Real-World Application</h3>
            <FlowChain steps={c.flagship.stage_two_flow} />

            <h3 className="font-heading text-lg font-bold text-[#0D7377] mt-5 mb-2">Why This Becomes the Spike</h3>
            <ul className="list-disc pl-6 space-y-1 text-sm mb-4">
              {c.flagship.spike_mapping.map((s, i) => <li key={i}>{s}</li>)}
            </ul>

            <QuoteBox>&ldquo;{c.flagship.narrative_quote}&rdquo;</QuoteBox>

            <h3 className="font-heading text-lg font-bold text-[#0D7377] mt-5 mb-2">Recommended Outcomes Checklist</h3>
            <ul className="list-disc pl-6 space-y-1.5 text-sm">
              {c.flagship.outcomes_checklist.map((item, i) => <li key={i}>{item}</li>)}
            </ul>
          </Panel>
        </section>

        {/* DYNAMIC ACTIVITY / CUSTOM TABS (e.g. Sports Opportunities, Debate & MUN) */}
        {(c.custom_tabs ?? []).map((ct) => (
          <section key={ct.id} className={activeTab === ct.id ? "block" : "hidden print:block"}>
            <Panel title={ct.title} status={planner.status}>
              {renderInlineAdder(ct.id, `Add to ${ct.title}`)}
              {ct.checkpoint?.status === "paused" && ct.checkpoint.paused_reason && (
                <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                  <strong>Research paused:</strong> {ct.checkpoint.paused_reason}
                </div>
              )}
              {(!ct.items || ct.items.length === 0) ? (
                <p className="text-sm text-slate-600">
                  {ct.checkpoint?.paused_reason || "No opportunities found yet for this tab."}
                </p>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-[#e2e8f0]">
                  <table className="w-full border-collapse text-left text-[13px]">
                    <thead>
                      <tr className="bg-[#e2e8f0] text-[#1B365D]">
                        <th className="p-3 font-bold">Opportunity</th>
                        <th className="p-3 font-bold">Category</th>
                        <th className="p-3 font-bold">Eligibility</th>
                        <th className="p-3 font-bold">Deadline</th>
                        <th className="p-3 font-bold">Source</th>
                        <th className="p-3 font-bold">Family decision</th>
                      </tr>
                    </thead>
                    <tbody>
                      {ct.items.map((item, idx) => (
                        <tr key={`${ct.id}-${item.catalog_id}-${idx}`} className={idx % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                          <td className="p-3 border-b border-[#e2e8f0] font-semibold text-[#0f172a]">
                            <div>{item.name}</div>
                            {item.verification_status === "watchlist" && (
                              <span className="mt-1 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                                Watchlist
                              </span>
                            )}
                          </td>
                          <td className="p-3 border-b border-[#e2e8f0]">{item.category}</td>
                          <td className="p-3 border-b border-[#e2e8f0]">
                            <span className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-semibold ${
                              item.verification_status === "verified" && item.eligibility_status === "eligible"
                                ? "bg-teal-100 text-[#0f766e]"
                                : item.verification_status === "auto_checked"
                                ? "bg-sky-100 text-sky-800"
                                : "bg-slate-100 text-slate-700"
                            }`}>
                              {item.verification_status === "verified" && item.eligibility_status === "eligible"
                                ? "Eligible"
                                : item.verification_status === "auto_checked"
                                ? "Auto-checked, confirm on official page"
                                : "Check eligibility"}
                            </span>
                            {item.eligibility && <div className="mt-1 text-xs text-slate-600">{item.eligibility}</div>}
                          </td>
                          <td className="p-3 border-b border-[#e2e8f0] text-xs">{item.deadline_text || "Check official page"}</td>
                          <td className="p-3 border-b border-[#e2e8f0]">
                            <SourceLinkBadge
                              url={item.source_url}
                              label={item.verification_status === "verified" ? "Verified source" : "Official source"}
                            />
                            {item.verification_note && (
                              <div className="mt-1 text-[11px] text-slate-500">{item.verification_note}</div>
                            )}
                          </td>
                          <td className="p-3 border-b border-[#e2e8f0]">
                            <DecisionSelect
                              value={getDecision(item)}
                              onChange={(v) => handleDecision(item.catalog_id, v)}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </section>
        ))}

        {/* MESSAGES TAB (Student <-> Administration with timestamps & attachments) */}
        {studentId && authToken && (
          <section className={activeTab === "messages" ? "block" : "hidden"}>
            <Panel title="Messages — Student & Administration" status={planner.status}>
              <MessagesTab studentId={studentId} token={authToken} />
            </Panel>
          </section>
        )}
      </main>

      <footer className="bg-[#0f172a] px-6 py-5 text-xs text-slate-300">
        EduQuest Elite Planner — {c.student_first_name} • {c.roadmap_title}
        {c.last_verified_at ? ` • Last verification: ${c.last_verified_at}` : ""}
      </footer>
    </div>
  );
}
