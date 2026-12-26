"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ClipboardList,
  Compass,
  Database,
  FileDown,
  LayoutDashboard,
  List,
  LogOut,
  Maximize2,
  Menu,
  RefreshCw,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import {
  api,
  downloadReportPdf,
  generateBasicReportStream,
  getDestinationForUser,
  studentApi,
  StudentProfileData,
  StudentReportData,
  UserMe,
} from "@/lib/api";
import { ReportStudio } from "@/components/report-studio/report-studio";
import { ReportPdfView } from "@/components/eduquest-report/report-pdf-view";
import { buildOrderedSections } from "@/components/eduquest-report/report-utils";
import { EduQuestLogo } from "@/components/eduquest-report/eduquest-parts";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const MENU_ITEMS = [
  { label: "Overview", href: "/student", icon: LayoutDashboard, active: true },
  { label: "Onboarding", href: "/student/onboarding", icon: ClipboardList, active: false },
  { label: "Roadmap", href: "/student/roadmap", icon: Compass, active: false },
  { label: "College data", href: "/student/cds", icon: Database, active: false },
  { label: "Settings", href: "/student/settings", icon: Settings, active: false },
];

export default function StudentDashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<StudentProfileData | null>(null);
  const [reports, setReports] = useState<StudentReportData[]>([]);

  const [panelTab, setPanelTab] = useState<"index" | "menu">("index");
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [activeSecId, setActiveSecId] = useState<string>("cover");

  const [generating, setGenerating] = useState(false);
  const [liveStep, setLiveStep] = useState<string | null>(null);
  const [genError, setGenError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [studioOpen, setStudioOpen] = useState(false);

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

  const latestReport = reports[0] || null;

  const isV2 = Boolean(
    latestReport &&
      (latestReport.sections?.schema_version === 2 || latestReport.sections?.sections_v2)
  );

  const orderedSections = useMemo(
    () => (latestReport && isV2 ? buildOrderedSections(latestReport) : []),
    [latestReport, isV2]
  );

  useEffect(() => {
    if (orderedSections.length === 0) return;
    setActiveSecId((cur) =>
      orderedSections.some((s) => s.id === cur) ? cur : orderedSections[0].id
    );
    function onScroll() {
      for (const entry of orderedSections) {
        const el = document.getElementById(`sec-${entry.id}`);
        if (!el) continue;
        const rect = el.getBoundingClientRect();
        if (rect.top >= -40 && rect.top < 280) {
          setActiveSecId(entry.id);
          break;
        }
      }
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [orderedSections]);

  function scrollToSection(id: string) {
    setActiveSecId(id);
    setMobileDrawerOpen(false);
    const el = document.getElementById(`sec-${id}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function handleGenerate(sectionName?: string) {
    if (!token || !user) return;
    setGenerating(true);
    setGenError(null);
    setLiveStep(sectionName ? `Retrying ${sectionName.replace(/_/g, " ")}...` : "Starting...");
    try {
      const report = await generateBasicReportStream(
        token,
        user.id,
        (step) => setLiveStep(step),
        sectionName
      );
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

  async function handleSignOut() {
    const supabase = createSupabaseBrowserClient();
    await supabase.auth.signOut();
    router.replace("/login");
  }

  if (error) {
    return (
      <div className="min-h-screen bg-slate-100 flex items-center justify-center p-4">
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
      <div className="min-h-screen bg-slate-100 flex items-center justify-center text-sm text-slate-500">
        Loading student workspace...
      </div>
    );
  }

  const sidebarInner = (isMobile: boolean) => (
    <div className="flex h-full flex-col">
      {/* Brand top */}
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5 shrink-0">
        <Link href="/" className="hover:opacity-90">
          <EduQuestLogo />
        </Link>
        {isMobile && (
          <button
            type="button"
            onClick={() => setMobileDrawerOpen(false)}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
            aria-label="Close panel"
          >
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* Two tabs ONLY: Index (default) and Menu */}
      <div
        role="tablist"
        aria-label="Panel tabs"
        className="grid grid-cols-2 border-b border-slate-200 bg-slate-50 p-1.5 gap-1 shrink-0"
      >
        <button
          type="button"
          role="tab"
          aria-selected={panelTab === "index"}
          onClick={() => setPanelTab("index")}
          className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition-colors ${
            panelTab === "index"
              ? "bg-white text-blue-700 shadow-sm ring-1 ring-slate-200"
              : "text-slate-600 hover:text-slate-900"
          }`}
        >
          <List className="h-3.5 w-3.5" />
          Index
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={panelTab === "menu"}
          onClick={() => setPanelTab("menu")}
          className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition-colors ${
            panelTab === "menu"
              ? "bg-white text-blue-700 shadow-sm ring-1 ring-slate-200"
              : "text-slate-600 hover:text-slate-900"
          }`}
        >
          <Menu className="h-3.5 w-3.5" />
          Menu
        </button>
      </div>

      {/* Active tab content — NEVER both at once */}
      <div className="flex-1 overflow-y-auto p-3">
        {panelTab === "index" ? (
          orderedSections.length === 0 ? (
            <p className="px-2 py-6 text-xs text-slate-500 text-center">
              Generate a report to browse sections here.
            </p>
          ) : (
            <nav aria-label="Report index" className="space-y-0.5">
              {orderedSections.map((entry) => {
                const active = activeSecId === entry.id;
                return (
                  <button
                    key={entry.id}
                    type="button"
                    onClick={() => scrollToSection(entry.id)}
                    className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors ${
                      active
                        ? "bg-blue-50 text-blue-800 font-semibold border-l-2 border-blue-600"
                        : "text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <span className="min-w-[18px] text-[11px] font-mono text-slate-400">
                      {entry.number || "—"}
                    </span>
                    <span className="truncate">{entry.label}</span>
                  </button>
                );
              })}
            </nav>
          )
        ) : (
          <nav aria-label="Workspace menu" className="space-y-1">
            {MENU_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileDrawerOpen(false)}
                  className={`flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    item.active
                      ? "bg-blue-50 text-blue-800 ring-1 ring-inset ring-blue-100"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0 text-slate-500" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
            <div className="pt-4 mt-4 border-t border-slate-200 px-1 space-y-2">
              <div className="px-2">
                <p className="text-xs font-semibold text-slate-900 truncate">{user.name}</p>
                <p className="text-[11px] text-slate-500 capitalize">{user.role}</p>
              </div>
              <Button variant="outline" size="sm" className="w-full" onClick={handleSignOut}>
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </Button>
            </div>
          </nav>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#e2e8f0]/70 flex">
      {/* Desktop single left panel: 20% width, min 220px, sticky, full height, own scroll */}
      <aside className="no-print hidden md:block w-[20%] min-w-[220px] max-w-[300px] sticky top-0 h-screen bg-white border-r border-slate-300 shrink-0">
        {sidebarInner(false)}
      </aside>

      {/* Mobile slide-over drawer (<768px) */}
      {mobileDrawerOpen && (
        <div className="no-print fixed inset-0 z-50 md:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]"
            onClick={() => setMobileDrawerOpen(false)}
          />
          <aside className="relative z-10 w-72 max-w-[85vw] h-full bg-white shadow-2xl border-r border-slate-200">
            {sidebarInner(true)}
          </aside>
        </div>
      )}

      {/* Right 80% report column */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Compact header buttons above report */}
        <header className="no-print sticky top-0 z-20 border-b border-slate-300 bg-white/95 backdrop-blur px-4 py-3 sm:px-6">
          <div className="mx-auto max-w-[900px] flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setMobileDrawerOpen(true)}
                className="md:hidden inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                aria-label="Open index and menu"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="min-w-0">
                <p className="text-sm font-bold text-slate-900 truncate">{user.name}</p>
                <p className="text-[11px] text-slate-500 truncate">
                  {user.counsellor_name
                    ? `Counsellor: ${user.counsellor_name}`
                    : "EduQuest Profile Report"}
                  {latestReport ? ` · v${latestReport.version}` : ""}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Link href="/student/onboarding">
                <Button variant="outline" size="sm">
                  <ClipboardList className="h-3.5 w-3.5" />
                  Edit onboarding
                </Button>
              </Link>
              <Button size="sm" onClick={() => handleGenerate()} disabled={generating}>
                <Sparkles className="h-3.5 w-3.5" />
                {generating ? "Generating..." : "Generate report"}
              </Button>
              {latestReport && isV2 && (
                <Button variant="secondary" size="sm" onClick={() => setStudioOpen(true)}>
                  <Maximize2 className="h-3.5 w-3.5" />
                  Report studio
                </Button>
              )}
              {latestReport && token && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    downloadReportPdf(token, user.id, latestReport.id).catch(() =>
                      window.print()
                    )
                  }
                >
                  <FileDown className="h-3.5 w-3.5" />
                  Export PDF
                </Button>
              )}
            </div>
          </div>
        </header>

        {/* Report canvas */}
        <main className="flex-1 px-3 py-6 sm:px-6 sm:py-8 print:p-0">
          <div className="mx-auto max-w-[900px] space-y-5">
            {generating && liveStep && (
              <div className="no-print rounded-xl border border-blue-200 bg-white px-4 py-3 flex items-center gap-3 text-sm text-slate-800 shadow-sm">
                <span className="h-2.5 w-2.5 rounded-full bg-blue-600 animate-pulse" />
                <span>
                  <strong>Working:</strong> {liveStep}
                </span>
              </div>
            )}

            {genError && (
              <div className="no-print rounded-xl border border-red-200 bg-red-50 px-4 py-3 flex items-center justify-between gap-4">
                <p className="text-sm text-red-700">{genError}</p>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleGenerate()}
                  disabled={generating}
                >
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
                    Complete your onboarding profile and click &ldquo;Generate report&rdquo; to
                    build your personalised EduQuest Profile Building Guide.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Link href="/student/onboarding">
                    <Button>
                      <ClipboardList className="h-4 w-4" />
                      {profile?.board ? "Edit onboarding" : "Start onboarding"}
                    </Button>
                  </Link>
                </CardContent>
              </Card>
            ) : user.counsellor_id && latestReport.status === "draft" ? (
              <Card>
                <CardHeader>
                  <CardTitle>Report Awaiting Counsellor Review</CardTitle>
                  <CardDescription>
                    Your report is in draft pending review by{" "}
                    {user.counsellor_name || "your counsellor"}.
                  </CardDescription>
                </CardHeader>
              </Card>
            ) : isV2 ? (
              <>
                {studioOpen && token && (
                  <div className="no-print">
                    <ReportStudio
                      report={latestReport}
                      studentName={user.name}
                      accessToken={token}
                      studentId={user.id}
                      isGenerating={generating}
                      liveStep={liveStep}
                      onBack={() => setStudioOpen(false)}
                      onSwitchClassic={() => setStudioOpen(false)}
                      onGenerate={(secId) => handleGenerate(secId)}
                      onDownloadServerPdf={() =>
                        downloadReportPdf(token, user.id, latestReport.id).catch(() =>
                          window.print()
                        )
                      }
                    />
                  </div>
                )}
                <ReportPdfView
                  report={latestReport}
                  profile={profile}
                  studentName={user.name}
                  sections={orderedSections}
                  accessToken={token || ""}
                  studentId={user.id}
                  isGenerating={generating}
                  onRegenerateSection={(secId) => handleGenerate(secId)}
                />
              </>
            ) : (
              <Card>
                <CardHeader>
                  <CardTitle>Legacy Report (Version {latestReport.version})</CardTitle>
                  <CardDescription>
                    Click &ldquo;Generate report&rdquo; above to upgrade to the EduQuest PDF format.
                  </CardDescription>
                </CardHeader>
              </Card>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
