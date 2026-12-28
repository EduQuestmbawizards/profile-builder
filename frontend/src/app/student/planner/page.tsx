"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { AlertCircle, Download, Loader2, Pencil, RefreshCw, Sparkles, X } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, getDestinationForUser, studentApi, UserMe } from "@/lib/api";
import { ElitePlanner } from "@/components/elite-planner/elite-planner";
import { PlannerInlineEditor } from "@/components/elite-planner/planner-inline-editor";
import { CustomTabsSection } from "@/components/elite-planner/custom-tabs-bar";
import { DecisionValue, PathwayDecisions, PlannerRecord } from "@/types/planner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function StudentPlannerPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [planner, setPlanner] = useState<PlannerRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [liveStep, setLiveStep] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);

  const loadPlanner = useCallback(async (accessToken: string, studentId: string) => {
    const res = await fetch(`${API_BASE}/api/students/${studentId}/planner`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    if (res.status === 404) {
      setPlanner(null);
      return;
    }
    if (!res.ok) {
      const body = await res.json().catch(() => null);
      throw new Error(body?.detail || "Failed to load planner");
    }
    setPlanner((await res.json()) as PlannerRecord);
  }, []);

  useEffect(() => {
    async function init() {
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!data.session) {
          router.replace("/login");
          return;
        }
        const accessToken = data.session.access_token;
        const me = await api.me(accessToken);
        if (me.role !== "student" || me.consent_status === "pending") {
          router.replace(getDestinationForUser(me));
          return;
        }
        // New students MUST complete onboarding details before seeing/generating the planner
        const prof = await studentApi.getProfile(accessToken, me.id);
        if (!prof || !prof.is_complete) {
          router.replace("/student/onboarding");
          return;
        }
        setUser(me);
        setToken(accessToken);
        await loadPlanner(accessToken, me.id);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load Elite Planner");
      } finally {
        setLoading(false);
      }
    }
    init();
  }, [router, loadPlanner]);

  async function handleGenerate(tab?: string, searchMore = false) {
    if (!token || !user) return;
    setGenerating(true);
    setError(null);
    setLiveStep(
      searchMore && tab
        ? `Searching more ${tab} opportunities…`
        : tab
        ? `Retrying ${tab}…`
        : "Starting planner generation…"
    );
    try {
      const params = new URLSearchParams();
      if (tab) params.set("tab", tab);
      if (searchMore) params.set("search_more", "true");
      const qs = params.toString();
      const url = `${API_BASE}/api/students/${user.id}/planner/generate${qs ? `?${qs}` : ""}`;
      const res = await fetch(url, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok || !res.body) {
        throw new Error("Planner generation request failed.");
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";
        for (const ev of events) {
          const line = ev.split("\n").find((l) => l.startsWith("data: "));
          if (!line) continue;
          const payload = JSON.parse(line.slice(6));
          if (payload.type === "step") setLiveStep(payload.step);
          else if (payload.type === "done" && payload.planner) setPlanner(payload.planner as PlannerRecord);
          else if (payload.type === "error") throw new Error(payload.message || "Planner generation failed.");
        }
      }
      setLiveStep(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Planner generation failed. Please retry.");
      setLiveStep(null);
    } finally {
      setGenerating(false);
    }
  }

  async function handleUpdateDecision(catalogId: string, decision: DecisionValue) {
    if (!token || !user) return;
    await fetch(`${API_BASE}/api/students/${user.id}/planner/items/${encodeURIComponent(catalogId)}`, {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
  }

  async function handleUpdateScores(
    catalogId: string,
    scores: {
      score_academic?: number | null;
      score_eligibility?: number | null;
      score_affordability?: number | null;
      score_schedule?: number | null;
    }
  ) {
    if (!token || !user) return;
    await fetch(`${API_BASE}/api/students/${user.id}/planner/items/${encodeURIComponent(catalogId)}`, {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(scores),
    });
  }

  async function handleUpdatePathway(key: keyof PathwayDecisions, decision: DecisionValue) {
    if (!token || !user) return;
    await fetch(`${API_BASE}/api/students/${user.id}/planner/pathways`, {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ [key]: decision }),
    });
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-[#F8FAFC] flex items-center justify-center gap-2 text-sm text-slate-600">
        <Loader2 className="h-4 w-4 animate-spin text-[#0D7377]" />
        Loading EduQuest Elite Planner…
      </div>
    );
  }

  if (!planner) {
    return (
      <div className="min-h-screen bg-[#F8FAFC] flex items-center justify-center p-4">
        <Card className="max-w-lg w-full">
          <CardHeader>
            <CardTitle className="font-heading text-xl text-[#0f172a]">EduQuest Elite Planner</CardTitle>
            <CardDescription>
              Generate your 7-tab master planner from your onboarding profile and verified opportunity catalog.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {generating && liveStep && (
              <div className="flex items-center gap-2 rounded-lg border border-teal-200 bg-[#f0fdfa] px-3 py-2 text-sm text-[#0D7377]">
                <Loader2 className="h-4 w-4 animate-spin" />
                {liveStep}
              </div>
            )}
            {error && (
              <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => handleGenerate()} disabled={generating}>
                <Sparkles className="h-4 w-4" />
                {generating ? "Generating…" : "Generate Elite Planner"}
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  async function handleDownloadHtml() {
    if (!token || !user) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/students/${user.id}/planner/html`, {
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "HTML export failed");
    }
  }

  async function handleDownloadPdf() {
    if (!token || !user) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/students/${user.id}/planner/pdf`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`PDF export failed (${res.status}) — try Download HTML`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "eduquest-elite-planner.pdf";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF export failed — try Download HTML");
    }
  }

  return (
    <div className="relative">
      <div className="no-print flex flex-wrap items-center justify-end gap-2 bg-[#0f172a] px-4 py-2 text-xs text-slate-200 border-b border-slate-800">
        <Link href="/student/onboarding" className="hover:text-white underline-offset-2 hover:underline mr-auto">
          Edit Onboarding
        </Link>
        <Link href="/student/roadmap" className="hover:text-white px-2">Roadmap</Link>
        <Link href="/student/cds" className="hover:text-white px-2">College Data</Link>
        <Button size="sm" variant="outline" className="h-7 text-xs bg-white/10 text-white border-white/20 hover:bg-white/20" onClick={() => handleGenerate()} disabled={generating}>
          <RefreshCw className={`h-3.5 w-3.5 ${generating ? "animate-spin" : ""}`} /> Regenerate
        </Button>
        <Button size="sm" variant="outline" className="h-7 text-xs bg-teal-500/20 text-teal-100 border-teal-400/40 hover:bg-teal-500/30" onClick={() => setEditing((v) => !v)}>
          {editing ? <><X className="h-3.5 w-3.5" /> Close Editor</> : <><Pencil className="h-3.5 w-3.5" /> Edit / Add Rows</>}
        </Button>
        <Button size="sm" variant="outline" className="h-7 text-xs bg-white/10 text-white border-white/20 hover:bg-white/20" onClick={handleDownloadHtml}>
          <Download className="h-3.5 w-3.5" /> Download HTML
        </Button>
        <Button size="sm" variant="outline" className="h-7 text-xs bg-white/10 text-white border-white/20 hover:bg-white/20" onClick={handleDownloadPdf}>
          <Download className="h-3.5 w-3.5" /> Download PDF
        </Button>
      </div>
      {error && (
        <div className="no-print sticky top-0 z-50 flex items-center justify-between gap-3 border-b border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          <span>{error}</span>
          <Button size="sm" variant="outline" onClick={() => handleGenerate()} disabled={generating}>
            <RefreshCw className="h-3 w-3" /> Retry
          </Button>
        </div>
      )}
      {generating && liveStep && (
        <div className="no-print sticky top-0 z-50 flex items-center justify-center gap-2 border-b border-teal-200 bg-[#f0fdfa] px-4 py-2 text-xs font-medium text-[#0D7377]">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          {liveStep}
        </div>
      )}
      {editing && token && user && (
        <div className="no-print mx-auto max-w-6xl m-4">
          <PlannerInlineEditor
            token={token}
            studentId={user.id}
            initialContent={planner.content}
            onSaved={(updated) => setPlanner(updated)}
            onClose={() => setEditing(false)}
          />
        </div>
      )}
      <ElitePlanner
        planner={planner}
        studentId={user?.id}
        authToken={token || undefined}
        onSaveContent={
          token && user
            ? async (nextContent) => {
                const res = await fetch(`${API_BASE}/api/students/${user.id}/planner/content`, {
                  method: "PATCH",
                  headers: {
                    "Content-Type": "application/json",
                    Authorization: `Bearer ${token}`,
                  },
                  body: JSON.stringify({ content: nextContent }),
                });
                if (!res.ok) throw new Error(`Save failed (${res.status})`);
                const updated = (await res.json()) as PlannerRecord;
                setPlanner(updated);
              }
            : undefined
        }
        onUpdateItemDecision={handleUpdateDecision}
        onUpdateItemScores={handleUpdateScores}
        onUpdatePathwayDecision={handleUpdatePathway}
        onRetryTab={(tab) => handleGenerate(tab)}
      />
      {token && user && (
        <CustomTabsSection
          token={token}
          studentId={user.id}
          customTabs={planner.content.custom_tabs || []}
          onPlannerUpdated={(updated) => setPlanner(updated)}
          onSearchMoreBuiltin={(tab) => handleGenerate(tab, true)}
        />
      )}
    </div>
  );
}
