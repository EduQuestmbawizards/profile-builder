"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Sparkles, RefreshCw, ClipboardList } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import {
  api,
  generateBasicReportStream,
  getDestinationForUser,
  studentApi,
  StudentProfileData,
  StudentReportData,
  UserMe,
} from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function StudentDashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<StudentProfileData | null>(null);
  const [reports, setReports] = useState<StudentReportData[]>([]);

  const [generating, setGenerating] = useState(false);
  const [liveStep, setLiveStep] = useState<string | null>(null);
  const [genError, setGenError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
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
        setUser(me);
        setToken(accessToken);

        const [prof, reps] = await Promise.all([
          studentApi.getProfile(accessToken, me.id),
          studentApi.listReports(accessToken, me.id),
        ]);
        setProfile(prof);
        setReports(reps);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load student dashboard");
      }
    }
    load();
  }, [router]);

  async function handleGenerate() {
    if (!token || !user) return;
    setGenerating(true);
    setGenError(null);
    setLiveStep("Starting...");
    try {
      const report = await generateBasicReportStream(token, user.id, (step) => {
        setLiveStep(step);
      });
      const updatedReports = await studentApi.listReports(token, user.id);
      setReports(updatedReports.length > 0 ? updatedReports : [report]);
      setLiveStep(null);
    } catch (err) {
      setGenError(err instanceof Error ? err.message : "Report generation failed. Please retry.");
      setLiveStep(null);
    } finally {
      setGenerating(false);
    }
  }

  if (error) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <Card className="max-w-md w-full">
          <CardHeader>
            <CardTitle>Unable to load</CardTitle>
            <CardDescription>{error}</CardDescription>
          </CardHeader>
        </Card>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        Loading student workspace...
      </div>
    );
  }

  const latestReport = reports[0] || null;
  const overview = latestReport?.sections?.field_overview;
  const analysis = latestReport?.sections?.profile_analysis;

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview", href: "/student", active: true },
        { label: "Onboarding", href: "/student/onboarding" },
      ]}
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Welcome, {user.name}</h1>
            <p className="text-sm text-slate-600 mt-1">
              {user.counsellor_name
                ? `Counsellor-managed account (assigned to ${user.counsellor_name})`
                : "Independent student account"}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link href="/student/onboarding">
              <Button variant="outline">
                <ClipboardList className="h-4 w-4" />
                {profile?.board ? "Edit Onboarding" : "Start Onboarding"}
              </Button>
            </Link>
            <Button onClick={handleGenerate} disabled={generating}>
              <Sparkles className="h-4 w-4" />
              {generating ? "Generating..." : "Generate Basic Report"}
            </Button>
          </div>
        </div>

        {generating && liveStep && (
          <Card className="border-slate-300 bg-white">
            <CardContent className="py-4 flex items-center gap-3 text-sm text-slate-700">
              <span className="h-2.5 w-2.5 rounded-full bg-slate-900 animate-pulse" />
              <span>
                <strong>Agent step:</strong> {liveStep}
              </span>
            </CardContent>
          </Card>
        )}

        {genError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 flex items-center justify-between gap-4">
            <p className="text-sm text-red-700">{genError}</p>
            <Button variant="outline" size="sm" onClick={handleGenerate} disabled={generating}>
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </Button>
          </div>
        )}

        {!latestReport ? (
          <Card>
            <CardHeader>
              <CardTitle>No Report Yet</CardTitle>
              <CardDescription>
                Complete your onboarding profile and click &ldquo;Generate Basic Report&rdquo; to
                create your Field Overview and Profile Analysis.
              </CardDescription>
            </CardHeader>
          </Card>
        ) : user.counsellor_id && latestReport.status === "draft" ? (
          <Card>
            <CardHeader>
              <CardTitle>Report Awaiting Counsellor Review</CardTitle>
              <CardDescription>
                Your report has been generated and is currently in draft pending review by{" "}
                {user.counsellor_name || "your counsellor"}.
              </CardDescription>
            </CardHeader>
          </Card>
        ) : (
          <div className="space-y-6">
            {overview && (
              <Card>
                <CardHeader>
                  <CardTitle>{overview.title || "Field Overview"}</CardTitle>
                  <CardDescription>Version {latestReport.version}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 text-sm text-slate-700">
                  <div>
                    <h4 className="font-semibold text-slate-900 mb-1">Theory &amp; Foundations</h4>
                    <p>{overview.theory}</p>
                  </div>
                  <div>
                    <h4 className="font-semibold text-slate-900 mb-1">Scope</h4>
                    <p>{overview.scope}</p>
                  </div>
                  {overview.careers && overview.careers.length > 0 && (
                    <div>
                      <h4 className="font-semibold text-slate-900 mb-1">Career Paths</h4>
                      <ul className="list-disc pl-5 space-y-1">
                        {overview.careers.map((c, idx) => (
                          <li key={idx}>{c}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </CardContent>
              </Card>
            )}

            {analysis && (
              <Card>
                <CardHeader>
                  <CardTitle>{analysis.title || "Profile Analysis"}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4 text-sm text-slate-700">
                  {analysis.summary && <p>{analysis.summary}</p>}
                  <div className="grid gap-4 md:grid-cols-2">
                    <div>
                      <h4 className="font-semibold text-slate-900 mb-1">Strengths</h4>
                      <ul className="list-disc pl-5 space-y-1">
                        {(analysis.strengths || []).map((s, idx) => (
                          <li key={idx}>{s}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <h4 className="font-semibold text-slate-900 mb-1">Gaps to Address</h4>
                      <ul className="list-disc pl-5 space-y-1">
                        {(analysis.gaps || []).map((g, idx) => (
                          <li key={idx}>{g}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
