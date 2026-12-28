"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Download, Pencil } from "lucide-react";
import { ElitePlanner } from "@/components/elite-planner/elite-planner";
import { PlannerInlineEditor } from "@/components/elite-planner/planner-inline-editor";
import { CustomTabsSection } from "@/components/elite-planner/custom-tabs-bar";
import { Button } from "@/components/ui/button";
import type { PlannerRecord } from "@/types/planner";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface ReviewSummary {
  total_items: number;
  unverified_count: number;
  unknown_eligibility_count: number;
  auto_checked_count: number;
  watchlist_count: number;
}

export function CounsellorPlannerPanel({
  token,
  studentId,
}: {
  token: string;
  studentId: string;
}) {
  const [planner, setPlanner] = useState<(PlannerRecord & { review_summary?: ReviewSummary }) | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [acknowledge, setAcknowledge] = useState(false);
  const [approving, setApproving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function loadPlanner() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 404) {
        setPlanner(null);
        return;
      }
      if (!res.ok) throw new Error(`Failed to load planner (${res.status})`);
      setPlanner(await res.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load planner");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (token && studentId) loadPlanner();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, studentId]);

  async function handleApprove() {
    if (!planner) return;
    setApproving(true);
    setError(null);
    setMsg(null);
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/approve`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ acknowledge_unverified: acknowledge }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Approval failed (${res.status})`);
      }
      setMsg("Planner approved and published.");
      await loadPlanner();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Approval failed");
    } finally {
      setApproving(false);
    }
  }

  async function handleDownloadHtml() {
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/html`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTML export failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "eduquest-elite-planner.html";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "HTML export failed");
    }
  }

  async function handleDownloadPdf() {
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/pdf`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`PDF export failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "eduquest-elite-planner.pdf";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "PDF export failed");
    }
  }

  if (loading) {
    return <p className="text-sm text-slate-500">Loading Elite Planner…</p>;
  }
  if (!planner) {
    return <p className="text-sm text-slate-500">No Elite Planner generated for this student yet.</p>;
  }

  const rs = planner.review_summary;
  const needsAck = Boolean(rs && (rs.unverified_count > 0 || rs.unknown_eligibility_count > 0));

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1 text-sm text-amber-950">
          <div className="font-semibold">
            Counsellor Review Summary ({planner.status.replace("_", " ")})
          </div>
          {rs && (
            <div>
              <strong>{rs.unverified_count}</strong> unverified/auto-checked ·{" "}
              <strong>{rs.unknown_eligibility_count}</strong> unknown eligibility ·{" "}
              <strong>{rs.watchlist_count}</strong> watchlist (of {rs.total_items} items)
            </div>
          )}
          {needsAck && planner.status !== "published" && (
            <label className="mt-1 flex items-center gap-2 text-xs">
              <input
                type="checkbox"
                checked={acknowledge}
                onChange={(e) => setAcknowledge(e.target.checked)}
              />
              I have reviewed the unverified and unknown-eligibility counts above.
            </label>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => setEditing((v) => !v)}>
            <Pencil className="h-4 w-4" />
            {editing ? "Close Editor" : "Edit / Add Rows"}
          </Button>
          <Button variant="outline" size="sm" onClick={handleDownloadHtml}>
            <Download className="h-4 w-4" />
            Download HTML
          </Button>
          <Button variant="outline" size="sm" onClick={handleDownloadPdf}>
            <Download className="h-4 w-4" />
            Download 7-Tab PDF
          </Button>
          {planner.status !== "published" && (
            <Button
              size="sm"
              disabled={approving || (needsAck && !acknowledge)}
              onClick={handleApprove}
            >
              <CheckCircle2 className="h-4 w-4" />
              Approve &amp; Publish
            </Button>
          )}
        </div>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
          {msg}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {editing && (
        <PlannerInlineEditor
          token={token}
          studentId={studentId}
          initialContent={planner.content}
          onSaved={(updated) => setPlanner(updated as PlannerRecord & { review_summary?: ReviewSummary })}
          onClose={() => setEditing(false)}
        />
      )}

      <ElitePlanner
        planner={planner}
        studentId={studentId}
        authToken={token}
        onSaveContent={async (nextContent) => {
          const res = await fetch(`${API}/api/students/${studentId}/planner/content`, {
            method: "PATCH",
            headers: {
              "Content-Type": "application/json",
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({ content: nextContent }),
          });
          if (!res.ok) throw new Error(`Save failed (${res.status})`);
          const updated = (await res.json()) as PlannerRecord & { review_summary?: ReviewSummary };
          setPlanner(updated);
        }}
      />
      <CustomTabsSection
        token={token}
        studentId={studentId}
        customTabs={planner.content.custom_tabs || []}
        onPlannerUpdated={(updated) => setPlanner(updated as PlannerRecord & { review_summary?: ReviewSummary })}
      />
    </div>
  );
}
