"use client";

import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, CheckCircle2, RefreshCw, Save, Trash2 } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import {
  api,
  counsellorApi,
  CounsellorNoteData,
  getDestinationForUser,
  RoadmapTaskData,
  StudentReportData,
  UserMe,
} from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { CdsPanel } from "@/components/cds-panel";
import { CounsellorPlannerPanel } from "@/components/elite-planner/counsellor-planner-panel";
import { ReportV2Viewer } from "@/components/report-v2/report-v2-viewer";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function CounsellorStudentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: studentId } = use(params);
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState("");
  const [student, setStudent] = useState<Record<string, unknown> | null>(null);
  const [reports, setReports] = useState<StudentReportData[]>([]);
  const [notes, setNotes] = useState<CounsellorNoteData[]>([]);
  const [roadmap, setRoadmap] = useState<RoadmapTaskData[]>([]);
  const [noteBody, setNoteBody] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [regenSection, setRegenSection] = useState<string | null>(null);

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
        if (me.role !== "counsellor" || me.counsellor_status !== "approved") {
          router.replace(getDestinationForUser(me));
          return;
        }
        setUser(me);
        setToken(t);
        const detail = await counsellorApi.getStudentDetail(t, studentId);
        setStudent(detail.student);
        setReports(detail.reports);
        setNotes(detail.notes);
        setRoadmap(detail.roadmap);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load student workspace");
      }
    }
    load();
  }, [router, studentId]);

  const latestReport = reports[0] || null;

  async function handleRemoveItem(sectionKey: string, idx: number) {
    if (!latestReport || !token) return;
    const sections = { ...(latestReport.sections as Record<string, unknown>) };
    const list = Array.isArray(sections[sectionKey]) ? [...(sections[sectionKey] as unknown[])] : [];
    list.splice(idx, 1);
    sections[sectionKey] = list;
    const updated = await counsellorApi.updateReportSections(token, studentId, latestReport.id, sections);
    setReports((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    setStatusMsg("Removed item from report.");
  }

  async function handleSaveReport() {
    if (!latestReport || !token) return;
    const updated = await counsellorApi.updateReportSections(
      token,
      studentId,
      latestReport.id,
      latestReport.sections as Record<string, unknown>
    );
    setReports((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    setStatusMsg("Report changes saved.");
  }

  async function handlePublish() {
    if (!latestReport || !token) return;
    const published = await counsellorApi.publishReport(token, studentId, latestReport.id);
    setReports((prev) => prev.map((r) => (r.id === published.id ? published : r)));
    setStatusMsg("Report published! The student can now view it.");
  }

  async function handleRegenerateSection(sectionName: string) {
    if (!token) return;
    setRegenSection(sectionName);
    setError(null);
    setStatusMsg(null);
    try {
      const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const res = await fetch(
        `${apiBase}/api/students/${studentId}/reports/generate?mode=section&name=${encodeURIComponent(sectionName)}`,
        { method: "POST", headers: { Authorization: `Bearer ${token}` } }
      );
      if (!res.ok) throw new Error("Section regeneration failed");
      await res.text();
      const detail = await counsellorApi.getStudentDetail(token, studentId);
      setReports(detail.reports);
      setStatusMsg(`Regenerated ${sectionName.replace(/_/g, " ")}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to regenerate section");
    } finally {
      setRegenSection(null);
    }
  }

  async function handleAddNote(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !noteBody.trim()) return;
    const created = await counsellorApi.createNote(token, studentId, noteBody.trim());
    setNotes((prev) => [created, ...prev]);
    setNoteBody("");
  }

  async function handleDeleteNote(noteId: string) {
    if (!token) return;
    await counsellorApi.deleteNote(token, studentId, noteId);
    setNotes((prev) => prev.filter((n) => n.id !== noteId));
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        {error || "Loading student workspace..."}
      </div>
    );
  }

  const secNames = [
    "competitions",
    "internships",
    "summer_programs",
    "projects_and_research",
  ] as const;

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Students & Invites", href: "/counsellor", active: true },
        { label: "Upcoming Deadlines", href: "/counsellor/deadlines" },
      ]}
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="outline" size="sm" onClick={() => router.push("/counsellor")}>
            <ArrowLeft className="h-4 w-4" />
            Back to Students
          </Button>
          {latestReport && (
            <div className="flex gap-2">
              <Button variant="outline" size="sm" onClick={handleSaveReport}>
                <Save className="h-4 w-4" />
                Save Draft
              </Button>
              {latestReport.status !== "published" && (
                <Button size="sm" onClick={handlePublish}>
                  <CheckCircle2 className="h-4 w-4" />
                  Publish Report
                </Button>
              )}
            </div>
          )}
        </div>

        {statusMsg && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">
            {statusMsg}
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
            {error}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>{String(student?.name || "Student")}</CardTitle>
            <CardDescription>{String(student?.email || "")}</CardDescription>
          </CardHeader>
        </Card>

        {latestReport ? (
          <Card>
            <CardHeader>
              <CardTitle>
                Report Editor (v{latestReport.version} — {latestReport.status})
              </CardTitle>
              <CardDescription>
                Remove items, regenerate individual sections, or publish to the student.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              {latestReport.sections?.schema_version === 2 || latestReport.sections?.sections_v2 ? (
                <ReportV2Viewer
                  report={latestReport}
                  accessToken={token}
                  studentId={studentId}
                  isCounsellor={true}
                  onRegenerateSection={handleRegenerateSection}
                  onReportUpdated={(updatedSec, secId) => {
                    setReports((prev) =>
                      prev.map((r) => {
                        if (r.id !== latestReport.id) return r;
                        const nextV2 = { ...(r.sections.sections_v2 || {}), [secId]: updatedSec };
                        return { ...r, sections: { ...r.sections, sections_v2: nextV2 } };
                      })
                    );
                  }}
                />
              ) : null}
              {secNames.map((sec) => {
                const items = ((latestReport.sections as Record<string, unknown>)[sec] as Array<Record<string, unknown>>) || [];
                return (
                  <div key={sec} className="space-y-2 border-b border-slate-200 pb-4 last:border-b-0">
                    <div className="flex items-center justify-between">
                      <h4 className="font-semibold text-sm capitalize text-slate-900">
                        {sec.replace(/_/g, " ")} ({items.length})
                      </h4>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={regenSection === sec}
                        onClick={() => handleRegenerateSection(sec)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        {regenSection === sec ? "Regenerating..." : "Regenerate"}
                      </Button>
                    </div>
                    {items.length === 0 ? (
                      <p className="text-xs text-slate-500">No items in this section.</p>
                    ) : (
                      <div className="space-y-2">
                        {items.map((it, idx) => (
                          <div
                            key={idx}
                            className="flex items-center justify-between gap-3 rounded-md border border-slate-200 p-2.5 text-sm"
                          >
                            <div>
                              <p className="font-medium text-slate-900">{String(it.name || "")}</p>
                              <p className="text-xs text-slate-500">
                                Deadline: {String(it.deadline || "N/A")} · Fee: {String(it.fee || "N/A")}
                              </p>
                            </div>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleRemoveItem(sec, idx)}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </Button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardContent className="py-6 text-sm text-slate-500">
              No report generated for this student yet.
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Private Counsellor Notes</CardTitle>
            <CardDescription>Students can never see these notes.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleAddNote} className="flex gap-2">
              <Input
                value={noteBody}
                onChange={(e) => setNoteBody(e.target.value)}
                placeholder="Write a private note..."
              />
              <Button type="submit" disabled={!noteBody.trim()}>
                Add Note
              </Button>
            </form>
            {notes.length === 0 ? (
              <p className="text-sm text-slate-500">No private notes yet.</p>
            ) : (
              <div className="space-y-2">
                {notes.map((n) => (
                  <div
                    key={n.id}
                    className="flex items-start justify-between gap-3 rounded-md border border-slate-200 p-3 text-sm"
                  >
                    <p className="text-slate-700">{n.body}</p>
                    <Button variant="outline" size="sm" onClick={() => handleDeleteNote(n.id)}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Common Data Set</CardTitle>
            <CardDescription>
              Admissions numbers and C7 evaluation factors from official college Common Data Sets.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CdsPanel
              token={token}
              studentId={studentId}
              canUpload={true}
              suggestions={
                (latestReport?.sections?.colleges || [])
                  .map((c) => String(c?.name || "").trim())
                  .filter(Boolean)
              }
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>EduQuest Elite Planner (7 Tabs)</CardTitle>
            <CardDescription>
              Review unverified and unknown-eligibility counts before approving for the family.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CounsellorPlannerPanel token={token} studentId={studentId} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Student Roadmap ({roadmap.length})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {roadmap.length === 0 ? (
              <p className="text-slate-500">No roadmap tasks yet.</p>
            ) : (
              roadmap.map((t) => (
                <div key={t.id} className="flex justify-between border-b border-slate-100 py-2">
                  <span>{t.title}</span>
                  <span className="text-xs text-slate-500">
                    {t.status} {t.due_date ? `· ${t.due_date}` : ""}
                  </span>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
