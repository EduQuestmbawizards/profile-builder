"use client";

import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, ExternalLink, Loader2, Search, Trash2, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface Cds {
  college_key: string;
  college_name: string;
  year_label: string | null;
  source_url: string | null;
  is_verified?: boolean;
  data: Record<string, unknown> & {
    factors?: Record<string, string>;
    sections_a_j?: Record<string, Record<string, string>>;
  };
}

const SECTION_A_J_META: { key: string; title: string; labels: Record<string, string> }[] = [
  {
    key: "A_general_info",
    title: "Section A: General Information",
    labels: {
      A0: "Respondent info",
      A1: "University details & admissions contact",
      A2: "Institutional control",
      A3: "Classification",
      A4: "Academic year calendar",
      A5: "Degrees offered",
      A6: "DEI office / contact",
    },
  },
  {
    key: "B_enrollment_persistence",
    title: "Section B: Enrollment & Persistence",
    labels: {
      B1: "Enrollment by gender (FT/PT)",
      B2: "Enrollment by race / ethnicity",
      B3: "Degrees / certificates awarded",
      B4_B21: "Graduation rates (4 / 5 / 6 yr)",
      B22: "Retention rate",
    },
  },
  {
    key: "C_freshman_admission",
    title: "Section C: First-Time, First-Year Admission",
    labels: {
      C1: "Applicants, admitted, enrolled & yield",
      C2: "Waitlist data",
      C3_C5: "HS completion & required units",
      C6: "Basis for selection",
      C7: "Admission factors summary",
      C8: "SAT / ACT policy & superscoring",
      C9: "SAT / ACT 25th, 50th, 75th percentiles",
      C10: "High school class rank",
      C11_C12: "High school GPA distribution",
      C13_C16: "Fees, deadlines & notification",
      C17_C20: "Deferred / early & Common App",
      C21_C22: "ED / EA applicants & admits",
    },
  },
  {
    key: "D_transfer_admission",
    title: "Section D: Transfer Admission",
    labels: {
      D1_D2: "Transfer apps, admits, enrolled",
      D3_D11: "Terms, min credits, GPA & docs",
      D12_D17: "Transfer credit policy",
      D18_D21: "Transfer deadlines & aid",
    },
  },
  {
    key: "E_academic_offerings",
    title: "Section E: Academic Offerings & Policies",
    labels: {
      E1: "Special study options",
      E3: "Graduation coursework requirements",
    },
  },
  {
    key: "F_student_life",
    title: "Section F: Student Life",
    labels: {
      F1: "Out-of-state, Greek, housing, 25+, PT %",
      F2: "Activities offered",
      F3: "ROTC programs",
      F4: "Housing types",
    },
  },
  {
    key: "G_annual_expenses",
    title: "Section G: Annual Expenses",
    labels: {
      G0: "Net price calculator URL",
      G1: "Tuition, fees, room & board",
      G2_G4: "Credits per term & per-credit cost",
      G5: "Books, transport & personal",
      G6: "Public per-credit charges",
    },
  },
  {
    key: "H_financial_aid",
    title: "Section H: Financial Aid",
    labels: {
      H1_H2: "Need & merit aid, avg package",
      H2A: "Non-need merit scholarships",
      H4_H5: "Graduating class debt",
      H6: "International / nonresident aid",
      H7: "International aid forms (CSS/ISFAA)",
      H8_H11: "FAFSA / CSS deadlines",
      H12_H15: "Aid types & external scholarships",
    },
  },
  {
    key: "I_faculty_class_size",
    title: "Section I: Faculty & Class Size",
    labels: {
      I1: "Instructional faculty counts",
      I2: "Student-to-faculty ratio",
      I3: "Undergraduate class sizes",
    },
  },
  {
    key: "J_degrees_conferred",
    title: "Section J: Degrees Conferred",
    labels: {
      J1: "Degrees conferred by major (CIP)",
    },
  },
];

const STATS: [string, string][] = [
  ["acceptance_rate", "Acceptance rate"],
  ["applicants", "Applicants"],
  ["admitted", "Admitted"],
  ["enrolled", "Enrolled"],
  ["sat_composite", "SAT middle 50%"],
  ["act_composite", "ACT middle 50%"],
  ["test_policy", "Test policy"],
  ["deadline", "Regular deadline"],
  ["early", "Early deadline"],
  ["app_fee", "Application fee"],
];
const LEVELS = ["Very important", "Important", "Considered", "Not considered"];
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function cleanCollegeName(raw: string): string {
  return raw
    .replace(/(?:\(\s*)?(?:20\d{2}\s*[-–/]\s*(?:20)?\d{2}|20\d{2})(?:\s*\))?/g, " ")
    .replace(/\s+/g, " ")
    .replace(/^[\s,;-]+|[\s,;-]+$/g, "");
}

export function CdsPanel({
  token,
  studentId,
  suggestions = [],
  canUpload = false,
}: {
  token: string;
  studentId: string;
  suggestions?: string[];
  canUpload?: boolean;
}) {
  const [rows, setRows] = useState<Cds[]>([]);
  const [college, setCollege] = useState("");
  const [uploadCollege, setUploadCollege] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function call(init?: RequestInit, suffix = "") {
    const res = await fetch(`${API}/api/students/${studentId}/cds${suffix}`, {
      ...init,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    });
    const body = await res.json().catch(() => null);
    if (!res.ok) throw new Error(typeof body?.detail === "string" ? body.detail : "Request failed. Check the college name.");
    return body;
  }

  useEffect(() => {
    if (token) call().then(setRows).catch((e) => setError(e.message));
  }, [token, studentId]);

  async function add(name: string) {
    const cleaned = cleanCollegeName(name);
    if (cleaned.length < 3 || busy) return;
    setBusy(cleaned);
    setError("");
    try {
      const row: Cds = await call({ method: "POST", body: JSON.stringify({ college: cleaned }) });
      setRows((r) => [...r.filter((x) => x.college_key !== row.college_key), row]);
      setCollege("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Search failed");
    } finally {
      setBusy("");
    }
  }

  async function remove(collegeKey: string) {
    setError("");
    try {
      await call({ method: "DELETE" }, `/${encodeURIComponent(collegeKey)}`);
      setRows((r) => r.filter((x) => x.college_key !== collegeKey));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to remove college");
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = cleanCollegeName(uploadCollege);
    if (cleaned.length < 3 || !uploadFile || uploading) return;
    setUploading(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("college", cleaned);
      fd.append("file", uploadFile);
      const res = await fetch(`${API}/api/students/${studentId}/cds/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: fd,
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) throw new Error(typeof body?.detail === "string" ? body.detail : "Upload failed");
      const row = body as Cds;
      setRows((r) => [...r.filter((x) => x.college_key !== row.college_key), row]);
      setUploadCollege("");
      setUploadFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  return (
    <section className="space-y-5">
      {/* Search bar */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="flex flex-col sm:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <Input
              value={college}
              onChange={(e) => setCollege(e.target.value)}
              placeholder="Search college, e.g. Carnegie Mellon University"
              aria-label="College name"
              className="pl-10"
              onKeyDown={(e) => e.key === "Enter" && add(college)}
            />
          </div>
          <Button onClick={() => add(college)} disabled={!!busy}>
            {busy ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Searching…
              </>
            ) : (
              "Find data"
            )}
          </Button>
        </div>

        {suggestions.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Suggested:
            </span>
            {suggestions.map((s) => (
              <button
                key={s}
                type="button"
                disabled={!!busy}
                onClick={() => add(s)}
                className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 transition-colors hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-50"
              >
                {s}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Counsellor/Admin PDF upload */}
      {canUpload && (
        <form
          onSubmit={handleUpload}
          className="flex flex-wrap items-center gap-3 rounded-2xl border border-dashed border-slate-300 bg-slate-50/80 p-4 text-xs"
        >
          <div className="flex items-center gap-2 font-semibold text-slate-700">
            <Upload className="h-4 w-4 text-blue-600" />
            Manual CDS PDF upload
          </div>
          <Input
            value={uploadCollege}
            onChange={(e) => setUploadCollege(e.target.value)}
            placeholder="College name"
            className="h-9 w-52 text-xs"
          />
          <input
            type="file"
            accept="application/pdf"
            onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
            className="text-xs text-slate-600 file:mr-2.5 file:rounded-lg file:border-0 file:bg-blue-50 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-blue-700 hover:file:bg-blue-100"
          />
          <Button
            type="submit"
            size="sm"
            variant="outline"
            disabled={uploading || !uploadFile || uploadCollege.trim().length < 3}
          >
            {uploading ? "Uploading…" : "Upload PDF"}
          </Button>
        </form>
      )}

      {/* Loading & Error states */}
      {busy && (
        <div className="flex items-center gap-2.5 rounded-2xl border border-blue-100 bg-blue-50/70 px-4 py-3 text-sm text-blue-800">
          <Loader2 className="h-4 w-4 animate-spin text-blue-600 shrink-0" />
          <span>Reading {busy}&apos;s Common Data Set. This can take a minute.</span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Empty state */}
      {!rows.length && !busy && (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white px-6 py-12 text-center">
          <Search className="mx-auto h-8 w-8 text-slate-300 mb-3" />
          <p className="text-sm font-medium text-slate-700">No colleges tracked yet</p>
          <p className="mt-1 text-xs text-slate-500">
            Search any college above to view its latest Common Data Set admissions numbers.
          </p>
        </div>
      )}

      {/* Cards */}
      {rows.map((r) => (
        <article
          key={r.college_key}
          className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-[0_1px_2px_rgba(15,23,42,0.04),0_4px_12px_rgba(15,23,42,0.03)] transition-shadow hover:shadow-[0_4px_16px_rgba(15,23,42,0.06)]"
        >
          <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-4">
            <div className="flex flex-wrap items-center gap-2.5">
              <h3 className="text-lg font-semibold tracking-tight text-slate-900">
                {cleanCollegeName(r.college_name)}
              </h3>
              {r.year_label && (
                <span className="rounded-lg bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                  {r.year_label}
                </span>
              )}
              {r.source_url && (
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                    r.is_verified
                      ? "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200"
                      : "bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-200"
                  }`}
                >
                  {r.is_verified && <CheckCircle2 className="h-3 w-3" />}
                  {r.is_verified ? "Verified" : "Unverified"}
                </span>
              )}
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => remove(r.college_key)}
              className="text-slate-500 hover:bg-red-50 hover:text-red-600"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Remove
            </Button>
          </div>

          {Boolean(r.data.newer_unreadable_year || r.data.newer_unreadable_url) && (
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-800">
              Latest ({String(r.data.newer_unreadable_year || "newer")}) could not be read, showing{" "}
              {r.year_label || "older"}.
              {Boolean(r.data.newer_unreadable_url) && (
                <>
                  {" "}
                  <a
                    href={String(r.data.newer_unreadable_url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline font-semibold hover:text-amber-950"
                  >
                    Open latest link
                  </a>
                </>
              )}
            </div>
          )}

          {!r.source_url ? (
            <p className="mt-4 text-sm text-slate-500 leading-relaxed">
              {r.data.status_reason === "outdated"
                ? `Only an older CDS (${String(r.data.previous_year || "previous year")}) is cached; current/upcoming year data is not available yet. An admin can upload the latest CDS manually.`
                : r.data.status_reason === "could_not_be_read"
                ? "Official Common Data Set was found, but could not be read. A counsellor can upload the PDF manually."
                : `Official Common Data Set not published${r.data.domain ? ` on ${String(r.data.domain)}` : ""}. A counsellor can upload the PDF manually if available.`}
            </p>
          ) : (
            <>
              <dl className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {STATS.map(([k, label]) => {
                  const displayLabel =
                    k === "test_policy" ? `Test policy (${r.year_label || "CDS"})` : label;
                  const val = r.data[k];
                  return (
                    <div
                      key={k}
                      className="rounded-xl border border-slate-100 bg-slate-50/70 p-3"
                    >
                      <dt className="text-[11px] font-medium text-slate-500">{displayLabel}</dt>
                      <dd
                        className={`mt-1 text-sm ${
                          val ? "font-semibold text-slate-900" : "text-slate-400 font-normal"
                        }`}
                      >
                        {val ? String(val) : "Not found"}
                        {k === "early" && Boolean(r.data.early_source_url) && (
                          <a
                            href={String(r.data.early_source_url)}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="ml-1.5 inline-flex items-center gap-0.5 text-[11px] font-medium text-blue-600 hover:underline"
                          >
                            Source
                          </a>
                        )}
                      </dd>
                    </div>
                  );
                })}
              </dl>

              {Boolean(r.data.admissions_test_policy && r.data.admissions_test_policy_url) && (
                <div className="mt-4 rounded-xl border border-blue-100 bg-blue-50/50 px-3.5 py-2.5 text-xs text-slate-700 leading-relaxed">
                  <strong className="text-slate-900">Current admissions test policy:</strong>{" "}
                  {String(r.data.admissions_test_policy)}{" "}
                  <a
                    href={String(r.data.admissions_test_policy_url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium text-blue-600 hover:underline"
                  >
                    Admissions source
                  </a>
                </div>
              )}

              {Object.keys(r.data.factors ?? {}).length > 0 && (
                <div className="mt-6">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">
                    What this college weighs (CDS C7)
                  </h4>
                  <ul className="grid gap-x-8 gap-y-1 md:grid-cols-2">
                    {Object.entries(r.data.factors!)
                      .sort((a, b) => LEVELS.indexOf(a[1]) - LEVELS.indexOf(b[1]))
                      .map(([name, level]) => (
                        <li
                          key={name}
                          className="flex items-center justify-between gap-4 border-b border-slate-100 py-2 text-sm"
                        >
                          <span className="text-slate-700">{name}</span>
                          <span
                            className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                              level === LEVELS[0]
                                ? "bg-blue-50 text-blue-700 ring-1 ring-inset ring-blue-100 font-semibold"
                                : level === LEVELS[1]
                                ? "bg-slate-100 text-slate-700"
                                : "text-slate-500"
                            }`}
                          >
                            {level}
                          </span>
                        </li>
                      ))}
                  </ul>
                </div>
              )}

              {r.data.sections_a_j && Object.keys(r.data.sections_a_j).length > 0 && (
                <div className="mt-6 space-y-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Complete CDS Details (Sections A–J)
                  </h4>
                  <div className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-slate-50/40 overflow-hidden">
                    {SECTION_A_J_META.map((sec) => {
                      const secData = r.data.sections_a_j?.[sec.key];
                      if (!secData || Object.keys(secData).length === 0) return null;
                      return (
                        <details key={sec.key} className="group bg-white">
                          <summary className="flex cursor-pointer items-center justify-between px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50">
                            <span>{sec.title}</span>
                            <span className="text-xs font-normal text-blue-600 group-open:hidden">Show</span>
                            <span className="text-xs font-normal text-slate-400 hidden group-open:inline">Hide</span>
                          </summary>
                          <dl className="grid grid-cols-1 gap-2 border-t border-slate-100 bg-slate-50/50 px-4 py-3 sm:grid-cols-2">
                            {Object.entries(sec.labels).map(([code, lbl]) => {
                              const val = secData[code] || "Not found";
                              const isMissing = val.toLowerCase() === "not found";
                              return (
                                <div key={code} className="rounded-lg border border-slate-200/80 bg-white p-2.5">
                                  <dt className="text-[11px] font-semibold text-slate-600">
                                    <span className="font-mono text-blue-700 mr-1">{code.replace("_", "–")}:</span>
                                    {lbl}
                                  </dt>
                                  <dd className={`mt-1 text-xs leading-relaxed ${isMissing ? "text-slate-400 italic" : "text-slate-900"}`}>
                                    {val}
                                  </dd>
                                </div>
                              );
                            })}
                          </dl>
                        </details>
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="mt-4 pt-3 border-t border-slate-100">
                <a
                  href={r.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:text-blue-700 hover:underline"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  Source: {new URL(r.source_url).hostname}
                </a>
              </div>
            </>
          )}
        </article>
      ))}
    </section>
  );
}
