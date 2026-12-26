"use client";

import { useState } from "react";
import { Loader2, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { CustomTab, PlannerRecord } from "@/types/planner";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function CustomTabsSection({
  token,
  studentId,
  customTabs,
  onPlannerUpdated,
  onSearchMoreBuiltin,
  showTabCards = false,
}: {
  token: string;
  studentId: string;
  customTabs: CustomTab[];
  onPlannerUpdated: (updated: PlannerRecord) => void;
  onSearchMoreBuiltin?: (tab: "competitions" | "enrichment" | "summer") => void;
  showTabCards?: boolean;
}) {
  const [openAdd, setOpenAdd] = useState(false);
  const [topic, setTopic] = useState("");
  const [busy, setBusy] = useState(false);
  const [busyTabId, setBusyTabId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleAddTab(e: React.FormEvent) {
    e.preventDefault();
    if (!topic.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/tabs`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ topic: topic.trim() }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed to add tab (${res.status})`);
      }
      onPlannerUpdated((await res.json()) as PlannerRecord);
      setTopic("");
      setOpenAdd(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add tab");
    } finally {
      setBusy(false);
    }
  }

  async function handleSearchMore(tabId: string) {
    setBusyTabId(tabId);
    setError(null);
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/tabs/${tabId}/search-more`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Search more failed (${res.status})`);
      }
      onPlannerUpdated((await res.json()) as PlannerRecord);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search more failed");
    } finally {
      setBusyTabId(null);
    }
  }

  async function handleDelete(tabId: string) {
    setBusyTabId(tabId);
    setError(null);
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/tabs/${tabId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`Delete failed (${res.status})`);
      onPlannerUpdated((await res.json()) as PlannerRecord);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusyTabId(null);
    }
  }

  return (
    <div className="no-print mx-auto max-w-[1400px] px-4 py-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e2e8f0] bg-white px-4 py-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <span className="font-semibold text-[#1B365D]">Search more:</span>
          {onSearchMoreBuiltin && (
            <>
              <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => onSearchMoreBuiltin("competitions")}>
                <Search className="h-3 w-3" /> Competitions
              </Button>
              <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => onSearchMoreBuiltin("enrichment")}>
                <Search className="h-3 w-3" /> Enrichment
              </Button>
              <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => onSearchMoreBuiltin("summer")}>
                <Search className="h-3 w-3" /> Summer
              </Button>
            </>
          )}
        </div>
        <Button size="sm" className="h-8 bg-[#0D7377] hover:bg-[#0f766e] text-white" onClick={() => setOpenAdd((v) => !v)}>
          <Plus className="h-3.5 w-3.5" /> Add tab
        </Button>
      </div>

      {openAdd && (
        <form onSubmit={handleAddTab} className="flex flex-wrap items-center gap-2 rounded-xl border border-teal-200 bg-[#f0fdfa] p-4">
          <input
            className="flex-1 min-w-[220px] rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            placeholder="Type a custom topic (e.g. Scholarships, Research internships, Volunteering)"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            maxLength={80}
          />
          <Button type="submit" disabled={busy || topic.trim().length < 2}>
            {busy ? <><Loader2 className="h-4 w-4 animate-spin" /> Researching…</> : "Create & Research Tab"}
          </Button>
        </form>
      )}

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {showTabCards && customTabs.map((tab) => {
        const eligibleItems = (tab.items || []).filter((i) => i.eligibility_status !== "unknown");
        const checkEligItems = (tab.items || []).filter((i) => i.eligibility_status === "unknown");
        const cp = tab.checkpoint;
        return (
          <div key={tab.id} className="rounded-2xl border border-[#e2e8f0] bg-white p-5 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-heading text-lg font-bold text-[#1B365D]">{tab.title}</h3>
                <p className="text-xs text-slate-500">
                  Custom tab · {tab.items.length} item(s)
                  {cp ? ` · Tier ${cp.tier_reached}/5 · ${cp.status}` : ""}
                </p>
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" disabled={busyTabId === tab.id} onClick={() => handleSearchMore(tab.id)}>
                  <RefreshCw className={`h-3.5 w-3.5 ${busyTabId === tab.id ? "animate-spin" : ""}`} /> Search more
                </Button>
                <Button size="sm" variant="outline" disabled={busyTabId === tab.id} onClick={() => handleDelete(tab.id)}>
                  <Trash2 className="h-3.5 w-3.5 text-rose-600" />
                </Button>
              </div>
            </div>

            {cp?.status === "paused" && (
              <div className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900 font-medium">
                Research paused: {cp.paused_reason || "Quota or rate limit reached."} Saved progress is shown below — click Search more later to resume.
              </div>
            )}

            {eligibleItems.length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-[#e2e8f0]">
                <table className="w-full border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="bg-[#e2e8f0] text-[#1B365D]">
                      <th className="p-2.5 font-bold">Name</th>
                      <th className="p-2.5 font-bold">Country / Online</th>
                      <th className="p-2.5 font-bold">Eligibility</th>
                      <th className="p-2.5 font-bold">Deadline</th>
                      <th className="p-2.5 font-bold">Fees &amp; Aid</th>
                      <th className="p-2.5 font-bold">How to Apply</th>
                    </tr>
                  </thead>
                  <tbody>
                    {eligibleItems.map((it, i) => (
                      <tr key={it.catalog_id || i} className={i % 2 === 1 ? "bg-[#f8fafc]" : "bg-white"}>
                        <td className="p-2.5 border-b border-[#e2e8f0] font-semibold">
                          {it.name}
                          {it.source_url && (
                            <div><a href={it.source_url} target="_blank" rel="noopener noreferrer" className="text-[11px] font-normal text-[#0D7377] underline">Official source</a></div>
                          )}
                        </td>
                        <td className="p-2.5 border-b border-[#e2e8f0]">{it.country_or_online || "Check official page"}</td>
                        <td className="p-2.5 border-b border-[#e2e8f0]">{it.eligibility}</td>
                        <td className="p-2.5 border-b border-[#e2e8f0]">{it.deadline_text}</td>
                        <td className="p-2.5 border-b border-[#e2e8f0]">{it.fees_text}{it.financial_aid && it.financial_aid !== "Check official page" ? ` · Aid: ${it.financial_aid}` : ""}</td>
                        <td className="p-2.5 border-b border-[#e2e8f0]">{it.how_to_apply || "Check official page"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {checkEligItems.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 space-y-1">
                <div className="text-xs font-bold text-amber-900">
                  Check eligibility ({checkEligItems.length}) — not included in recommendations or action tracker
                </div>
                <ul className="list-disc pl-5 text-xs text-amber-950 space-y-0.5">
                  {checkEligItems.map((it, i) => (
                    <li key={it.catalog_id || i}>
                      <span className="font-semibold">{it.name}</span> — {it.deadline_text}
                      {it.source_url ? ` · ` : ""}
                      {it.source_url && <a href={it.source_url} target="_blank" rel="noopener noreferrer" className="text-[#0D7377] underline">source</a>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
