"use client";

import { useEffect, useRef, useState } from "react";
import { Check, Loader2, Plus, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { PlannerItemView, PlannerRecord } from "@/types/planner";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function makeBlankItem(kind: "competition" | "enrichment" | "summer"): PlannerItemView {
  return {
    catalog_id: `manual-${kind}-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
    kind,
    name: kind === "competition" ? "New Competition" : kind === "enrichment" ? "New Course / Enrichment" : "New Summer Programme",
    category: kind === "competition" ? "Field Competitions" : kind === "enrichment" ? "Essential Course" : "Summer Program",
    eligibility: "Check official page",
    eligibility_status: "unknown",
    deadline_text: "Check official page",
    event_timeline: "Check official page",
    programme_dates: "Check official page",
    fees_text: "Check official page",
    why_it_matters: "",
    fit_note: "",
    source_url: "",
    source_type: "none",
    verification_status: "unverified",
    verification_note: "Manually added",
    confirmed_fields: [],
    live_status: "unverified",
    is_closed: false,
    decision: "Pending Decision",
  };
}

export function PlannerInlineEditor({
  token,
  studentId,
  initialContent,
  onSaved,
  onClose,
}: {
  token: string;
  studentId: string;
  initialContent: PlannerRecord["content"];
  onSaved: (updated: PlannerRecord) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<PlannerRecord["content"]>(
    () => JSON.parse(JSON.stringify(initialContent)) as PlannerRecord["content"]
  );
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const mountedRef = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  async function persist(next: PlannerRecord["content"]) {
    setSaveState("saving");
    setSaveError(null);
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/content`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ content: next }),
      });
      if (!res.ok) throw new Error(`Autosave failed (${res.status})`);
      const updated = (await res.json()) as PlannerRecord;
      onSaved(updated);
      setSaveState("saved");
    } catch (err) {
      setSaveState("error");
      setSaveError(err instanceof Error ? err.message : "Autosave failed");
    }
  }

  // Debounced autosave (800ms after last edit)
  useEffect(() => {
    if (!mountedRef.current) {
      mountedRef.current = true;
      return;
    }
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      persist(draft);
    }, 800);
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);

  function updateArrayItem(
    sec: "enrichment" | "summer",
    idx: number,
    field: keyof PlannerItemView,
    val: string
  ) {
    setDraft((prev) => {
      const list = [...prev[sec]];
      list[idx] = { ...list[idx], [field]: val };
      return { ...prev, [sec]: list };
    });
  }

  function removeArrayItem(sec: "enrichment" | "summer", idx: number) {
    setDraft((prev) => ({
      ...prev,
      [sec]: prev[sec].filter((_, i) => i !== idx),
    }));
  }

  function addCompetition() {
    setDraft((prev) => {
      const groups = { ...(prev.competitions?.groups || {}) };
      const key = "Field Competitions";
      groups[key] = [...(groups[key] || []), makeBlankItem("competition")];
      return { ...prev, competitions: { ...prev.competitions, groups } };
    });
  }

  function updateCompetitionItem(
    grp: string,
    idx: number,
    field: keyof PlannerItemView,
    val: string
  ) {
    setDraft((prev) => {
      const groups = { ...(prev.competitions?.groups || {}) };
      const list = [...(groups[grp] || [])];
      list[idx] = { ...list[idx], [field]: val };
      groups[grp] = list;
      return { ...prev, competitions: { ...prev.competitions, groups } };
    });
  }

  function removeCompetitionItem(grp: string, idx: number) {
    setDraft((prev) => {
      const groups = { ...(prev.competitions?.groups || {}) };
      groups[grp] = (groups[grp] || []).filter((_, i) => i !== idx);
      if (groups[grp].length === 0) delete groups[grp];
      return { ...prev, competitions: { ...prev.competitions, groups } };
    });
  }

  const compGroups = Object.entries(draft.competitions?.groups || {});

  return (
    <div className="no-print rounded-xl border border-teal-200 bg-white p-5 shadow-md space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
        <div>
          <h2 className="text-base font-bold text-[#1B365D]">
            Live Planner Editor (Debounced Autosave)
          </h2>
          <p className="text-xs text-slate-500">
            Changes save automatically to Supabase 0.8s after you stop typing.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {saveState === "saving" && (
            <span className="flex items-center gap-1 text-xs text-sky-700 font-medium">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Saving…
            </span>
          )}
          {saveState === "saved" && (
            <span className="flex items-center gap-1 text-xs text-emerald-700 font-medium">
              <Check className="h-3.5 w-3.5" /> Saved
            </span>
          )}
          {saveState === "error" && (
            <span className="text-xs text-red-600 font-medium">{saveError}</span>
          )}
          <Button size="sm" variant="outline" onClick={onClose}>
            <X className="h-3.5 w-3.5" /> Done
          </Button>
        </div>
      </div>

      {/* Header fields */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
        <label className="font-medium text-slate-700">
          Roadmap Title
          <input
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            value={draft.roadmap_title || ""}
            onChange={(e) => setDraft({ ...draft, roadmap_title: e.target.value })}
          />
        </label>
        <label className="font-medium text-slate-700">
          Pathway Formula
          <input
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            value={draft.pathway_formula || ""}
            onChange={(e) => setDraft({ ...draft, pathway_formula: e.target.value })}
          />
        </label>
        <label className="font-medium text-slate-700">
          Student Class
          <input
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            value={draft.student_class || ""}
            onChange={(e) => setDraft({ ...draft, student_class: e.target.value })}
          />
        </label>
      </div>

      {/* Competitions */}
      <div className="space-y-2 border-t border-slate-200 pt-3">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wide text-[#0f766e]">
            Competitions
          </h3>
          <Button size="sm" variant="outline" className="h-7 text-xs" onClick={addCompetition}>
            <Plus className="h-3.5 w-3.5" /> Add Competition
          </Button>
        </div>
        {compGroups.map(([grp, items]) =>
          items.map((it, idx) => (
            <div key={it.catalog_id || `${grp}-${idx}`} className="grid gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-3 text-xs">
              <input className="rounded border border-slate-300 bg-white px-2 py-1" placeholder="Name" value={it.name} onChange={(e) => updateCompetitionItem(grp, idx, "name", e.target.value)} />
              <input className="rounded border border-slate-300 bg-white px-2 py-1" placeholder="Deadline" value={it.deadline_text} onChange={(e) => updateCompetitionItem(grp, idx, "deadline_text", e.target.value)} />
              <div className="flex gap-1">
                <input className="flex-1 rounded border border-slate-300 bg-white px-2 py-1" placeholder="Source URL" value={it.source_url || ""} onChange={(e) => updateCompetitionItem(grp, idx, "source_url", e.target.value)} />
                <button type="button" onClick={() => removeCompetitionItem(grp, idx)} className="rounded border border-rose-200 bg-white px-2 text-rose-600 hover:bg-rose-50" title="Remove">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <input className="rounded border border-slate-300 bg-white px-2 py-1 sm:col-span-2" placeholder="Eligibility" value={it.eligibility} onChange={(e) => updateCompetitionItem(grp, idx, "eligibility", e.target.value)} />
              <input className="rounded border border-slate-300 bg-white px-2 py-1" placeholder="Category" value={it.category} onChange={(e) => updateCompetitionItem(grp, idx, "category", e.target.value)} />
            </div>
          ))
        )}
      </div>

      {/* Academic Enrichment & Summer */}
      {(["enrichment", "summer"] as const).map((sec) => (
        <div key={sec} className="space-y-2 border-t border-slate-200 pt-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold uppercase tracking-wide text-[#0f766e]">
              {sec === "enrichment" ? "Academic Enrichment & Essential Courses" : "Summer Programmes"} ({draft[sec].length})
            </h3>
            <Button
              size="sm"
              variant="outline"
              className="h-7 text-xs"
              onClick={() => setDraft((prev) => ({ ...prev, [sec]: [...prev[sec], makeBlankItem(sec)] }))}
            >
              <Plus className="h-3.5 w-3.5" /> Add {sec === "enrichment" ? "Course / Program" : "Summer Program"}
            </Button>
          </div>
          {draft[sec].map((it, idx) => (
            <div key={it.catalog_id || idx} className="grid gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-3 text-xs">
              <input className="rounded border border-slate-300 bg-white px-2 py-1" placeholder="Name" value={it.name} onChange={(e) => updateArrayItem(sec, idx, "name", e.target.value)} />
              <input className="rounded border border-slate-300 bg-white px-2 py-1" placeholder="Deadline" value={it.deadline_text} onChange={(e) => updateArrayItem(sec, idx, "deadline_text", e.target.value)} />
              <div className="flex gap-1">
                <input className="flex-1 rounded border border-slate-300 bg-white px-2 py-1" placeholder="Source URL" value={it.source_url || ""} onChange={(e) => updateArrayItem(sec, idx, "source_url", e.target.value)} />
                <button type="button" onClick={() => removeArrayItem(sec, idx)} className="rounded border border-rose-200 bg-white px-2 text-rose-600 hover:bg-rose-50" title="Remove">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <input className="rounded border border-slate-300 bg-white px-2 py-1 sm:col-span-2" placeholder="Eligibility" value={it.eligibility} onChange={(e) => updateArrayItem(sec, idx, "eligibility", e.target.value)} />
              <input className="rounded border border-slate-300 bg-white px-2 py-1" placeholder="Fees" value={it.fees_text} onChange={(e) => updateArrayItem(sec, idx, "fees_text", e.target.value)} />
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
