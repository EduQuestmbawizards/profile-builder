"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, CalendarPlus, ExternalLink, Send } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, studentApi, UserMe } from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  sources?: string[];
}

function SafeLink({ url, label }: { url?: string; label: string }) {
  if (!url || !url.startsWith("https://")) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 underline"
    >
      {label}
      <ExternalLink className="h-3 w-3" />
    </a>
  );
}

function ItemDetailInner() {
  const router = useRouter();
  const params = useSearchParams();
  const reportId = params.get("reportId") || "";
  const category = params.get("category") || "";
  const itemIndex = Number(params.get("index") || "0");

  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState("");
  const [item, setItem] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [addedMsg, setAddedMsg] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  useEffect(() => {
    async function load() {
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!data.session) {
          router.replace("/login");
          return;
        }
        const t = data.session.access_token;
        const me = await api.me(t);
        setUser(me);
        setToken(t);
        const res = await studentApi.getReportItem(t, me.id, reportId, category, itemIndex);
        setItem(res.item);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load item details");
      }
    }
    if (reportId && category) {
      load();
    } else {
      setError("Missing item parameters.");
    }
  }, [router, reportId, category, itemIndex]);

  async function handleAddToRoadmap() {
    if (!user || !token || !item) return;
    setAddedMsg(null);
    try {
      const name = String(item.name || "Opportunity");
      const rawDeadline = String(item.deadline || "");
      const isoMatch = rawDeadline.match(/\b(\d{4}-\d{2}-\d{2})\b/);
      await studentApi.createRoadmapTask(token, user.id, {
        title: `Apply: ${name}`,
        due_date: isoMatch ? isoMatch[1] : null,
        status: "todo",
      });
      setAddedMsg("Added to your roadmap!");
    } catch (err) {
      setAddedMsg(err instanceof Error ? err.message : "Could not add to roadmap");
    }
  }

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!user || !token || !question.trim() || asking) return;
    const q = question.trim();
    setQuestion("");
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    setAsking(true);
    try {
      const res = await studentApi.askReportItem(token, user.id, reportId, category, itemIndex, q);
      setMessages((prev) => [...prev, { role: "assistant", text: res.answer, sources: res.sources }]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: err instanceof Error ? err.message : "Failed to get answer" },
      ]);
    } finally {
      setAsking(false);
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        {error || "Loading item details..."}
      </div>
    );
  }

  const dossier = (item?.dossier as Record<string, unknown> | undefined) || undefined;
  const pastEditions = (dossier?.past_editions as Array<Record<string, unknown>> | undefined) || [];
  const nextEdition = (dossier?.next_edition as Record<string, unknown> | undefined) || undefined;
  const officialUrl = String(dossier?.official_url || item?.source_url || "");

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview", href: "/student" },
        { label: "Onboarding", href: "/student/onboarding" },
        { label: "Roadmap", href: "/student/roadmap" },
        { label: "College data", href: "/student/cds" },
        { label: "Settings", href: "/student/settings" },
      ]}
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="outline" size="sm" onClick={() => router.push("/student")}>
            <ArrowLeft className="h-4 w-4" />
            Back to Overview
          </Button>
          {item && (
            <Button size="sm" onClick={handleAddToRoadmap}>
              <CalendarPlus className="h-4 w-4" />
              Add to Roadmap
            </Button>
          )}
        </div>

        {addedMsg && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">
            {addedMsg}
          </div>
        )}

        {error && (
          <Card>
            <CardContent className="py-6 text-sm text-red-700">{error}</CardContent>
          </Card>
        )}

        {item && (
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>{String(item.name || "Opportunity")}</CardTitle>
                <span className="text-xs text-slate-500">
                  Verified on {String(item.verified_on || "N/A")}
                </span>
              </div>
              <CardDescription className="capitalize">{category.replace(/_/g, " ")}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-sm text-slate-700">
              <div>
                <h4 className="font-semibold text-slate-900">What it is</h4>
                <p>
                  {String(
                    (dossier?.what_it_is as Record<string, unknown> | undefined)?.value ||
                      item.summary ||
                      "Not found, check official page"
                  )}
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <h4 className="font-semibold text-slate-900">Deadline</h4>
                  <p>{String(item.deadline || "Not found, check official page")}</p>
                </div>
                <div>
                  <h4 className="font-semibold text-slate-900">Fee</h4>
                  <p>{String(item.fee || "Not found, check official page")}</p>
                </div>
                <div>
                  <h4 className="font-semibold text-slate-900">Eligibility</h4>
                  <p>{String(item.eligibility || "Not found, check official page")}</p>
                </div>
                <div>
                  <h4 className="font-semibold text-slate-900">Next Edition Status</h4>
                  <p>
                    {nextEdition
                      ? `${String(nextEdition.status)}: ${String(nextEdition.window)}`
                      : "See official page"}
                  </p>
                </div>
              </div>
              {Boolean(item.relevance_reason) && (
                <div>
                  <h4 className="font-semibold text-slate-900">Why it fits you</h4>
                  <p>{String(item.relevance_reason)}</p>
                </div>
              )}
              {pastEditions.length > 0 && (
                <div>
                  <h4 className="font-semibold text-slate-900 mb-1">Past Editions</h4>
                  <ul className="list-disc pl-5 space-y-1">
                    {pastEditions.map((ed, idx) => (
                      <li key={idx}>
                        {String(ed.year || "")}: {String(ed.date || "")}{" "}
                        {ed.key_detail ? `— ${String(ed.key_detail)}` : ""}{" "}
                        <SafeLink url={String(ed.source_url || "")} label="Source" />
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <SafeLink url={officialUrl} label="Official Page" />
            </CardContent>
          </Card>
        )}

        {item && (
          <Card>
            <CardHeader>
              <CardTitle>Ask AI about this opportunity</CardTitle>
              <CardDescription>
                Answers are verified against cached and live official page data.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-3 max-h-80 overflow-y-auto">
                {messages.length === 0 && (
                  <p className="text-sm text-slate-500">
                    Ask about eligibility, preparation tips, scholarship waivers, or submission format.
                  </p>
                )}
                {messages.map((m, idx) => (
                  <div
                    key={idx}
                    className={`rounded-lg p-3 text-sm ${
                      m.role === "user" ? "bg-slate-900 text-white ml-8" : "bg-slate-100 text-slate-900 mr-8"
                    }`}
                  >
                    <p>{m.text}</p>
                    {m.sources && m.sources.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {m.sources.map((s, sIdx) => (
                          <SafeLink key={sIdx} url={s} label={`Source ${sIdx + 1}`} />
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
              <form onSubmit={handleAsk} className="flex gap-2">
                <Input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question about this item..."
                  disabled={asking}
                />
                <Button type="submit" disabled={asking || !question.trim()}>
                  <Send className="h-4 w-4" />
                  {asking ? "Checking..." : "Ask"}
                </Button>
              </form>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}

export default function StudentItemDetailPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-slate-500">Loading...</div>}>
      <ItemDetailInner />
    </Suspense>
  );
}
