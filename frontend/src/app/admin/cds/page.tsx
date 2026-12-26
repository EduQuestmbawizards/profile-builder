"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Save, Upload } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, getDestinationForUser, UserMe } from "@/lib/api";
import { createSupabaseBrowserClient } from "@/lib/supabase";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface AdminCdsRow {
  college_key: string;
  college_name: string;
  year_label: string | null;
  source_url: string | null;
  is_verified: boolean;
  uploaded_filename?: string | null;
  data: Record<string, unknown>;
}

const EDITABLE_FIELDS: [string, string][] = [
  ["applicants", "Applicants"],
  ["admitted", "Admitted"],
  ["enrolled", "Enrolled"],
  ["acceptance_rate", "Acceptance Rate"],
  ["sat_composite", "SAT Middle 50%"],
  ["act_composite", "ACT Middle 50%"],
  ["test_policy", "CDS Test Policy"],
  ["app_fee", "Application Fee"],
  ["deadline", "Regular Deadline"],
  ["early", "Early Deadline"],
  ["admissions_test_policy", "Current Admissions Policy"],
];

export default function AdminCdsLibraryPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState("");
  const [rows, setRows] = useState<AdminCdsRow[]>([]);
  const [selected, setSelected] = useState<AdminCdsRow | null>(null);
  const [editYear, setEditYear] = useState("");
  const [editSource, setEditSource] = useState("");
  const [editFields, setEditFields] = useState<Record<string, string>>({});

  const [college, setCollege] = useState("");
  const [yearLabel, setYearLabel] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function loadAll(accessToken: string) {
    const res = await fetch(`${API}/api/admin/cds`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    if (!res.ok) throw new Error("Failed to load CDS library");
    const list: AdminCdsRow[] = await res.json();
    setRows(list);
  }

  useEffect(() => {
    createSupabaseBrowserClient()
      .auth.getSession()
      .then(async ({ data }) => {
        if (!data.session) return router.replace("/login");
        const t = data.session.access_token;
        const me = await api.me(t);
        if (me.role !== "admin") return router.replace(getDestinationForUser(me));
        setUser(me);
        setToken(t);
        await loadAll(t);
      })
      .catch((e) => setErr(e instanceof Error ? e.message : "Auth error"));
  }, [router]);

  function openEditor(row: AdminCdsRow) {
    setSelected(row);
    setEditYear(row.year_label || "");
    setEditSource(row.source_url || "");
    const next: Record<string, string> = {};
    for (const [k] of EDITABLE_FIELDS) {
      next[k] = String(row.data?.[k] || "");
    }
    setEditFields(next);
    setMsg(null);
    setErr(null);
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !file || college.trim().length < 3) return;
    setUploading(true);
    setErr(null);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append("college", college.trim());
      if (yearLabel.trim()) fd.append("year_label", yearLabel.trim());
      fd.append("file", file);
      const res = await fetch(`${API}/api/admin/cds/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: fd,
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) throw new Error(typeof body?.detail === "string" ? body.detail : "Upload failed");
      await loadAll(token);
      openEditor(body as AdminCdsRow);
      setCollege("");
      setYearLabel("");
      setFile(null);
      setMsg("Uploaded and extracted. Review the fields below and mark Verified when ready.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function handleSave(markVerified?: boolean) {
    if (!selected || !token) return;
    setSaving(true);
    setErr(null);
    setMsg(null);
    try {
      const updatedData: Record<string, unknown> = { ...(selected.data || {}) };
      for (const [k] of EDITABLE_FIELDS) {
        const v = (editFields[k] || "").trim();
        if (v) updatedData[k] = v;
        else delete updatedData[k];
      }
      const res = await fetch(`${API}/api/admin/cds/${encodeURIComponent(selected.college_key)}`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          year_label: editYear.trim(),
          source_url: editSource.trim(),
          data: updatedData,
          is_verified: markVerified === undefined ? selected.is_verified : markVerified,
        }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) throw new Error(typeof body?.detail === "string" ? body.detail : "Save failed");
      const updatedRow = body as AdminCdsRow;
      setSelected(updatedRow);
      setRows((prev) => prev.map((r) => (r.college_key === updatedRow.college_key ? updatedRow : r)));
      setMsg(markVerified ? "Marked as Verified. Students will now see this data first." : "Saved draft edits.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  if (!user) return <p className="p-8 text-sm text-slate-500">Loading…</p>;

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview & Users", href: "/admin" },
        { label: "Catalog Review Queue", href: "/admin/catalog" },
        { label: "Report v2 Content", href: "/admin/content" },
        { label: "CDS Library", href: "/admin/cds", active: true },
      ]}
    >
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Verified CDS Library</h1>
          <p className="text-sm text-slate-600">
            Upload official CDS PDF/XLSX files, review extracted fields, and mark entries Verified.
          </p>
        </div>

        {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{msg}</div>}
        {err && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">{err}</div>}

        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Upload className="h-4 w-4" /> Upload Official CDS (PDF or XLSX)
            </CardTitle>
            <CardDescription>New uploads start as Unverified until you review and approve them.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpload} className="grid gap-3 md:grid-cols-4 items-end">
              <div>
                <label className="text-xs font-medium text-slate-700">College Name</label>
                <Input value={college} onChange={(e) => setCollege(e.target.value)} placeholder="e.g. Yale University" />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Academic Year (optional)</label>
                <Input value={yearLabel} onChange={(e) => setYearLabel(e.target.value)} placeholder="e.g. 2025-26" />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">CDS File (.pdf / .xlsx)</label>
                <input
                  type="file"
                  accept=".pdf,.xlsx,.xlsm,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-600 py-1.5"
                />
              </div>
              <Button type="submit" disabled={uploading || !file || college.trim().length < 3}>
                {uploading ? "Extracting…" : "Upload & Extract"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle className="text-base">Colleges ({rows.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 max-h-[540px] overflow-y-auto">
              {rows.map((r) => (
                <button
                  key={r.college_key}
                  onClick={() => openEditor(r)}
                  className={`w-full text-left rounded-lg border p-3 text-sm transition ${
                    selected?.college_key === r.college_key ? "border-blue-600 bg-blue-50/50" : "border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{r.college_name}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        r.is_verified ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {r.is_verified ? "Verified" : "Unverified"}
                    </span>
                  </div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    {r.year_label || "Year not set"} {r.uploaded_filename ? `· ${r.uploaded_filename}` : ""}
                  </div>
                </button>
              ))}
            </CardContent>
          </Card>

          <Card className="lg:col-span-7">
            <CardHeader>
              <CardTitle className="text-base">
                {selected ? `Review & Edit: ${selected.college_name}` : "Select a college to review"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {!selected ? (
                <p className="text-sm text-slate-500">Pick a college from the list or upload a new CDS file.</p>
              ) : (
                <div className="space-y-4">
                  <div className="grid gap-3 md:grid-cols-2">
                    <div>
                      <label className="text-xs font-medium text-slate-700">Year Label</label>
                      <Input value={editYear} onChange={(e) => setEditYear(e.target.value)} />
                    </div>
                    <div>
                      <label className="text-xs font-medium text-slate-700">Source URL</label>
                      <Input value={editSource} onChange={(e) => setEditSource(e.target.value)} />
                    </div>
                    {EDITABLE_FIELDS.map(([k, lbl]) => (
                      <div key={k}>
                        <label className="text-xs font-medium text-slate-700">{lbl}</label>
                        <Input
                          value={editFields[k] || ""}
                          onChange={(e) => setEditFields((p) => ({ ...p, [k]: e.target.value }))}
                        />
                      </div>
                    ))}
                  </div>
                  <div className="flex flex-wrap gap-2 pt-2">
                    <Button variant="outline" onClick={() => handleSave()} disabled={saving}>
                      <Save className="h-4 w-4 mr-1" /> Save Edits
                    </Button>
                    <Button onClick={() => handleSave(true)} disabled={saving}>
                      <CheckCircle2 className="h-4 w-4 mr-1" />
                      {selected.is_verified ? "Save Verified" : "Mark Verified"}
                    </Button>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
