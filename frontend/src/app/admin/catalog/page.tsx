"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { api, getDestinationForUser, UserMe } from "@/lib/api";
import { createSupabaseBrowserClient } from "@/lib/supabase";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function apiFetch<T = unknown>(path: string, init?: RequestInit): Promise<T> {
  const supabase = createSupabaseBrowserClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token || "";
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

interface CatalogRow {
  id: string;
  kind: string;
  name: string;
  organizer?: string | null;
  category: string;
  eligibility?: string | null;
  deadline_text?: string | null;
  fees_text?: string | null;
  source_url?: string | null;
  source_type?: string | null;
  verification_status: string;
  verification_note?: string | null;
  confirmed_fields?: string[] | null;
  eligibility_quote?: string | null;
  deadline_quote?: string | null;
  reviewed_at?: string | null;
}

const STATUS_STYLE: Record<string, { label: string; cls: string }> = {
  verified: { label: "Verified (Admin)", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  auto_checked: { label: "Auto-checked", cls: "bg-sky-100 text-sky-800 border-sky-200" },
  partially_confirmed: { label: "Partially confirmed", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  unverified: { label: "Unverified", cls: "bg-slate-100 text-slate-700 border-slate-200" },
  watchlist: { label: "Watchlist", cls: "bg-amber-50 text-amber-900 border-amber-300" },
  rejected: { label: "Rejected", cls: "bg-rose-100 text-rose-800 border-rose-200" },
};

export default function AdminCatalogReviewPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [rows, setRows] = useState<CatalogRow[]>([]);
  const [filter, setFilter] = useState<"review_queue" | "all" | "verified" | "rejected">("review_queue");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<Partial<CatalogRow>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [tavilyUsage, setTavilyUsage] = useState<{
    month_key: string;
    credits_used: number;
    calls_count: number;
    monthly_limit: number;
    percent_used: number;
    warning_80_pct: boolean;
  } | null>(null);

  async function loadRows(nextFilter = filter) {
    setLoading(true);
    setError(null);
    try {
      const qs = nextFilter === "all" ? "" : `?status=${nextFilter}`;
      const data = await apiFetch<CatalogRow[]>(`/api/admin/catalog${qs}`);
      setRows(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load catalog review queue");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    async function init() {
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!data.session) {
          router.replace("/login");
          return;
        }
        const me = await api.me(data.session.access_token);
        if (me.role !== "admin") {
          router.replace(getDestinationForUser(me));
          return;
        }
        setUser(me);
        await Promise.all([
          loadRows(filter),
          apiFetch<typeof tavilyUsage>("/api/admin/catalog/usage/tavily")
            .then((u) => setTavilyUsage(u))
            .catch(() => null),
        ]);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load admin session");
        setLoading(false);
      }
    }
    init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  useEffect(() => {
    if (user) loadRows(filter);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);

  async function review(id: string, action: "approve" | "reject") {
    setBusyId(id);
    setError(null);
    try {
      await apiFetch(`/api/admin/catalog/${id}/review`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      await loadRows(filter);
    } catch (e) {
      setError(e instanceof Error ? e.message : `Failed to ${action} item`);
    } finally {
      setBusyId(null);
    }
  }

  async function saveEdit(id: string) {
    setBusyId(id);
    setError(null);
    try {
      await apiFetch(`/api/admin/catalog/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editDraft.name,
          eligibility: editDraft.eligibility,
          deadline_text: editDraft.deadline_text,
          fees_text: editDraft.fees_text,
          source_url: editDraft.source_url,
        }),
      });
      setEditingId(null);
      setEditDraft({});
      await loadRows(filter);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save changes");
    } finally {
      setBusyId(null);
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        {error || "Loading catalog review queue..."}
      </div>
    );
  }

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview & Users", href: "/admin" },
        { label: "Catalog Review Queue", href: "/admin/catalog", active: true },
        { label: "Report v2 Content", href: "/admin/content" },
        { label: "CDS Library", href: "/admin/cds" },
      ]}
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-heading text-2xl font-bold text-[#1B365D]">
              Opportunity Catalog Review Queue
            </h1>
            <p className="text-sm text-slate-600 mt-1">
              Automatic results are labelled <strong>Auto-checked</strong>. Only rows approved here become{" "}
              <strong>Verified</strong>.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["review_queue", "Review queue"],
                ["verified", "Verified"],
                ["rejected", "Rejected"],
                ["all", "All"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setFilter(k)}
                className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${
                  filter === k
                    ? "border-[#0D7377] bg-[#0D7377] text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {tavilyUsage && (
          <div className={`rounded-xl border p-4 ${tavilyUsage.warning_80_pct ? "border-amber-300 bg-amber-50" : "border-slate-200 bg-white"}`}>
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <div className="font-semibold text-[#1B365D]">
                Tavily Monthly Credits ({tavilyUsage.month_key}) — 1 credit per basic search
              </div>
              <div className="font-mono text-xs text-slate-700">
                {tavilyUsage.credits_used} / {tavilyUsage.monthly_limit} credits ({tavilyUsage.percent_used}%)
              </div>
            </div>
            <div className="mt-2 h-2 w-full rounded-full bg-slate-200 overflow-hidden">
              <div
                className={`h-full ${tavilyUsage.warning_80_pct ? "bg-amber-500" : "bg-[#0D7377]"}`}
                style={{ width: `${Math.min(100, tavilyUsage.percent_used)}%` }}
              />
            </div>
            {tavilyUsage.warning_80_pct && (
              <p className="mt-2 text-xs font-semibold text-amber-900">
                Warning: Monthly Tavily usage has reached {tavilyUsage.percent_used}% (80%+ threshold).
              </p>
            )}
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Loading catalog items…
          </div>
        ) : rows.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            No catalog items match this filter.
          </div>
        ) : (
          <div className="space-y-3">
            {rows.map((row) => {
              const badge = STATUS_STYLE[row.verification_status] || {
                label: row.verification_status,
                cls: "bg-slate-100 text-slate-700 border-slate-200",
              };
              const isEditing = editingId === row.id;
              return (
                <div key={row.id} className="rounded-xl border border-[#e2e8f0] bg-white p-4 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1 max-w-3xl">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold uppercase tracking-wide text-[#0f766e]">
                          {row.kind}
                        </span>
                        <span className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${badge.cls}`}>
                          {badge.label}
                        </span>
                      </div>
                      <h2 className="text-base font-bold text-[#0f172a]">{row.name}</h2>
                      <div className="text-xs text-slate-600">
                        Organizer: <strong>{row.organizer || "Unknown"}</strong> · Source:{" "}
                        {row.source_url ? (
                          <a
                            href={row.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-[#0f766e] underline break-all"
                          >
                            {row.source_url}
                          </a>
                        ) : (
                          <span className="text-amber-700">None</span>
                        )}
                      </div>
                      <div className="text-xs text-slate-600">
                        Confirmed fields:{" "}
                        {row.confirmed_fields && row.confirmed_fields.length > 0 ? (
                          <span className="font-semibold text-[#0f766e]">
                            {row.confirmed_fields.join(", ")}
                          </span>
                        ) : (
                          <span className="text-slate-400">none</span>
                        )}
                      </div>
                      <div className="mt-1.5 grid gap-1.5 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700">
                        <div>
                          <span className="font-semibold text-[#1B365D]">Eligibility quote:</span>{" "}
                          {row.eligibility_quote ? (
                            <span className="italic">&ldquo;{row.eligibility_quote}&rdquo;</span>
                          ) : (
                            <span className="text-slate-400">No quote captured yet</span>
                          )}
                        </div>
                        <div>
                          <span className="font-semibold text-[#1B365D]">Deadline quote:</span>{" "}
                          {row.deadline_quote ? (
                            <span className="italic">&ldquo;{row.deadline_quote}&rdquo;</span>
                          ) : (
                            <span className="text-slate-400">No quote captured yet</span>
                          )}
                        </div>
                      </div>
                      {row.verification_note && (
                        <p className="text-xs text-slate-500">{row.verification_note}</p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={busyId === row.id}
                        onClick={() => review(row.id, "approve")}
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        Approve (Verify)
                      </button>
                      <button
                        type="button"
                        disabled={busyId === row.id}
                        onClick={() => review(row.id, "reject")}
                        className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
                      >
                        Reject
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(isEditing ? null : row.id);
                          setEditDraft({ ...row });
                        }}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        {isEditing ? "Cancel" : "Edit"}
                      </button>
                    </div>
                  </div>

                  {isEditing && (
                    <div className="mt-4 grid gap-3 border-t border-slate-200 pt-4 sm:grid-cols-2">
                      <label className="text-xs font-medium text-slate-700">
                        Name
                        <input
                          className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
                          value={editDraft.name || ""}
                          onChange={(e) => setEditDraft({ ...editDraft, name: e.target.value })}
                        />
                      </label>
                      <label className="text-xs font-medium text-slate-700">
                        Source URL
                        <input
                          className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
                          value={editDraft.source_url || ""}
                          onChange={(e) => setEditDraft({ ...editDraft, source_url: e.target.value })}
                        />
                      </label>
                      <label className="text-xs font-medium text-slate-700 sm:col-span-2">
                        Eligibility
                        <input
                          className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
                          value={editDraft.eligibility || ""}
                          onChange={(e) => setEditDraft({ ...editDraft, eligibility: e.target.value })}
                        />
                      </label>
                      <label className="text-xs font-medium text-slate-700">
                        Deadline
                        <input
                          className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
                          value={editDraft.deadline_text || ""}
                          onChange={(e) => setEditDraft({ ...editDraft, deadline_text: e.target.value })}
                        />
                      </label>
                      <label className="text-xs font-medium text-slate-700">
                        Fees
                        <input
                          className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
                          value={editDraft.fees_text || ""}
                          onChange={(e) => setEditDraft({ ...editDraft, fees_text: e.target.value })}
                        />
                      </label>
                      <div className="sm:col-span-2 flex justify-end gap-2">
                        <button
                          type="button"
                          disabled={busyId === row.id}
                          onClick={() => saveEdit(row.id)}
                          className="rounded-lg bg-[#1B365D] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#0f172a] disabled:opacity-50"
                        >
                          Save changes
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
