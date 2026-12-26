"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import {
  AdminUserDetail,
  AdminUserRow,
  api,
  getDestinationForUser,
  UserMe,
} from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { CounsellorPlannerPanel } from "@/components/elite-planner/counsellor-planner-panel";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface PendingConfirm {
  title: string;
  description: string;
  confirmLabel: string;
  destructive?: boolean;
  run: () => Promise<void>;
}

export default function AdminUserDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const userId = params.id;

  const [adminUser, setAdminUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [counsellors, setCounsellors] = useState<AdminUserRow[]>([]);
  const [selectedCounsellorId, setSelectedCounsellorId] = useState("");
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirm | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDetail = useCallback(async (accessToken: string) => {
    const [d, cList] = await Promise.all([
      api.adminUserDetail(accessToken, userId),
      api.adminUsers(accessToken, { role: "counsellor", status: "approved", page_size: 100 }),
    ]);
    setDetail(d);
    setCounsellors(cList.items.filter((c) => c.is_active));
  }, [userId]);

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
        if (me.role !== "admin") {
          router.replace(getDestinationForUser(me));
          return;
        }
        setAdminUser(me);
        setToken(accessToken);
        await loadDetail(accessToken);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load user details");
      }
    }
    init();
  }, [router, loadDetail]);

  async function executeConfirmed() {
    if (!pendingConfirm || !token) return;
    setBusy(true);
    setError(null);
    try {
      await pendingConfirm.run();
      setPendingConfirm(null);
      await loadDetail(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
      setPendingConfirm(null);
    } finally {
      setBusy(false);
    }
  }

  if (error && !detail) {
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

  if (!adminUser || !detail || !token) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        Loading user details...
      </div>
    );
  }

  const target = detail.user;
  const isSelf = target.id === adminUser.id;

  return (
    <AppShell
      user={adminUser}
      navItems={[
        { label: "Overview & Users", href: "/admin", active: true },
        { label: "Catalog Review Queue", href: "/admin/catalog" },
        { label: "Report v2 Content", href: "/admin/content" },
        { label: "CDS Library", href: "/admin/cds" },
      ]}
    >
      <div className="space-y-6">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div className="flex items-center gap-3">
            <Link href="/admin">
              <Button variant="outline" size="sm">
                <ArrowLeft className="h-4 w-4" />
                Back
              </Button>
            </Link>
            <div>
              <h1 className="text-2xl font-bold text-slate-900">{target.name}</h1>
              <p className="text-sm text-slate-600">{target.email}</p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {target.role === "counsellor" && target.counsellor_status !== "approved" && (
              <Button
                onClick={() =>
                  setPendingConfirm({
                    title: "Approve Counsellor",
                    description: `Approve ${target.name} to access counsellor tools and invite students?`,
                    confirmLabel: "Approve",
                    run: async () => {
                      await api.adminApproveCounsellor(token, target.id);
                    },
                  })
                }
              >
                Approve Counsellor
              </Button>
            )}

            {target.role === "counsellor" && target.counsellor_status !== "rejected" && (
              <Button
                variant="outline"
                onClick={() =>
                  setPendingConfirm({
                    title: "Reject Counsellor",
                    description: `Reject ${target.name}'s counsellor application?`,
                    confirmLabel: "Reject",
                    destructive: true,
                    run: async () => {
                      await api.adminRejectCounsellor(token, target.id);
                    },
                  })
                }
              >
                Reject Counsellor
              </Button>
            )}

            {target.is_active ? (
              <Button
                variant="destructive"
                disabled={isSelf}
                title={isSelf ? "Admins cannot revoke themselves" : undefined}
                onClick={() =>
                  setPendingConfirm({
                    title: "Revoke Access",
                    description: `Revoke app access for ${target.name}? They will be blocked immediately across all endpoints and RLS.`,
                    confirmLabel: "Revoke Access",
                    destructive: true,
                    run: async () => {
                      await api.adminRevokeUser(token, target.id);
                    },
                  })
                }
              >
                Revoke Access
              </Button>
            ) : (
              <Button
                onClick={() =>
                  setPendingConfirm({
                    title: "Restore Access",
                    description: `Restore app access for ${target.name}?`,
                    confirmLabel: "Restore Access",
                    run: async () => {
                      await api.adminRestoreUser(token, target.id);
                    },
                  })
                }
              >
                Restore Access
              </Button>
            )}
          </div>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Account Information</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2 md:grid-cols-3 text-sm">
            <div>
              <p className="text-slate-500">Role</p>
              <p className="font-medium capitalize text-slate-900">{target.role}</p>
            </div>
            <div>
              <p className="text-slate-500">Access Status</p>
              <p className={`font-medium ${target.is_active ? "text-emerald-700" : "text-red-700"}`}>
                {target.is_active ? "Active" : "Revoked"}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Joined</p>
              <p className="font-medium text-slate-900">
                {new Date(target.created_at).toLocaleDateString()}
              </p>
            </div>
            {target.role === "counsellor" && (
              <div>
                <p className="text-slate-500">Counsellor Approval</p>
                <p className="font-medium capitalize text-slate-900">
                  {target.counsellor_status || "—"}
                </p>
              </div>
            )}
            {target.role === "student" && (
              <>
                <div>
                  <p className="text-slate-500">Minor Account</p>
                  <p className="font-medium text-slate-900">{target.is_minor ? "Yes" : "No"}</p>
                </div>
                <div>
                  <p className="text-slate-500">Guardian Consent</p>
                  <p className="font-medium capitalize text-slate-900">{target.consent_status}</p>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        {target.role === "student" && (
          <>
            <Card>
              <CardHeader>
                <CardTitle>Counsellor Assignment</CardTitle>
                <CardDescription>Assign or unassign this student to an approved counsellor.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-sm">
                {detail.linked_counsellor ? (
                  <div className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 p-3">
                    <div>
                      <p className="font-medium text-slate-900">{detail.linked_counsellor.name}</p>
                      <p className="text-xs text-slate-500">{detail.linked_counsellor.email}</p>
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        setPendingConfirm({
                          title: "Unassign Counsellor",
                          description: `Remove ${detail.linked_counsellor?.name} from ${target.name}?`,
                          confirmLabel: "Unassign",
                          destructive: true,
                          run: async () => {
                            if (detail.linked_counsellor) {
                              await api.adminUnassignStudent(
                                token,
                                target.id,
                                detail.linked_counsellor.id
                              );
                            }
                          },
                        })
                      }
                    >
                      Unassign
                    </Button>
                  </div>
                ) : (
                  <p className="text-slate-500">Independent student (no counsellor assigned).</p>
                )}

                <div className="flex flex-wrap gap-2">
                  <select
                    value={selectedCounsellorId}
                    onChange={(e) => setSelectedCounsellorId(e.target.value)}
                    className="h-10 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 min-w-[240px]"
                  >
                    <option value="">Select approved counsellor...</option>
                    {counsellors.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.email})
                      </option>
                    ))}
                  </select>
                  <Button
                    disabled={!selectedCounsellorId}
                    onClick={() => {
                      const chosen = counsellors.find((c) => c.id === selectedCounsellorId);
                      setPendingConfirm({
                        title: "Assign Counsellor",
                        description: `Assign ${target.name} to ${chosen?.name || "selected counsellor"}?`,
                        confirmLabel: "Assign",
                        run: async () => {
                          await api.adminAssignStudent(token, target.id, selectedCounsellorId);
                          setSelectedCounsellorId("");
                        },
                      });
                    }}
                  >
                    Assign Student
                  </Button>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Student Profile</CardTitle>
              </CardHeader>
              <CardContent className="text-sm">
                {!detail.profile ? (
                  <p className="text-slate-500">Profile has not been filled yet.</p>
                ) : (
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <p className="text-slate-500">Class &amp; Board</p>
                      <p className="font-medium text-slate-900">
                        {detail.profile.class_name || "—"} · {detail.profile.board || "—"}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">Budget</p>
                      <p className="font-medium text-slate-900">{detail.profile.budget || "—"}</p>
                    </div>
                    <div>
                      <p className="text-slate-500">Target Countries</p>
                      <p className="font-medium text-slate-900">
                        {detail.profile.countries.length > 0
                          ? detail.profile.countries.map(String).join(", ")
                          : "—"}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">Hobbies</p>
                      <p className="font-medium text-slate-900">
                        {detail.profile.hobbies.length > 0
                          ? detail.profile.hobbies.map(String).join(", ")
                          : "—"}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">Achievements</p>
                      {detail.profile.achievements.length > 0 ? (
                        <ul className="list-disc pl-4 text-slate-900">
                          {detail.profile.achievements.map((a, i) => (
                            <li key={i}>{String(a)}</li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-slate-900">—</p>
                      )}
                    </div>
                    <div>
                      <p className="text-slate-500">Marks</p>
                      {Object.keys(detail.profile.marks).length > 0 ? (
                        <ul className="space-y-1 text-slate-900">
                          {Object.entries(detail.profile.marks).map(([k, v]) => (
                            <li key={k}>
                              <span className="font-medium">{k}:</span> {String(v)}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-slate-900">—</p>
                      )}
                    </div>
                    <div className="sm:col-span-2">
                      <p className="text-slate-500">Goals</p>
                      {Object.keys(detail.profile.goals).length > 0 ? (
                        <ul className="space-y-1 text-slate-900">
                          {Object.entries(detail.profile.goals).map(([k, v]) => (
                            <li key={k}>
                              <span className="font-medium capitalize">{k}:</span> {String(v)}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-slate-900">—</p>
                      )}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            <div className="grid gap-6 md:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Reports ({detail.reports.length})</CardTitle>
                </CardHeader>
                <CardContent className="text-sm">
                  {detail.reports.length === 0 ? (
                    <p className="text-slate-500">No reports generated yet.</p>
                  ) : (
                    <ul className="divide-y divide-slate-100">
                      {detail.reports.map((r) => (
                        <li key={r.id} className="py-2 flex items-center justify-between">
                          <span>Version {r.version}</span>
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs capitalize">
                            {r.status}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Roadmap Tasks ({detail.roadmap_tasks.length})</CardTitle>
                </CardHeader>
                <CardContent className="text-sm">
                  {detail.roadmap_tasks.length === 0 ? (
                    <p className="text-slate-500">No roadmap tasks yet.</p>
                  ) : (
                    <ul className="divide-y divide-slate-100">
                      {detail.roadmap_tasks.map((t) => (
                        <li key={t.id} className="py-2 flex items-center justify-between">
                          <span>{t.title}</span>
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs capitalize">
                            {t.status}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </div>

            {detail.consent_records.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle>Guardian Consent History</CardTitle>
                </CardHeader>
                <CardContent className="text-sm">
                  <ul className="divide-y divide-slate-100">
                    {detail.consent_records.map((c) => (
                      <li key={c.id} className="py-2 flex items-center justify-between">
                        <div>
                          <p className="font-medium text-slate-900">{c.guardian_name}</p>
                          <p className="text-xs text-slate-500">{c.guardian_email}</p>
                        </div>
                        <span className="text-xs text-slate-600">
                          {c.verified_at
                            ? `Verified ${new Date(c.verified_at).toLocaleDateString()}`
                            : "Pending"}
                        </span>
                      </li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            )}
          </>
        )}

        {target.role === "counsellor" && (
          <Card>
            <CardHeader>
              <CardTitle>Assigned Students ({detail.assigned_students.length})</CardTitle>
            </CardHeader>
            <CardContent className="text-sm">
              {detail.assigned_students.length === 0 ? (
                <p className="text-slate-500">No students assigned to this counsellor.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {detail.assigned_students.map((s) => (
                    <li key={s.id} className="py-2 flex items-center justify-between">
                      <div>
                        <p className="font-medium text-slate-900">{s.name}</p>
                        <p className="text-xs text-slate-500">{s.email}</p>
                      </div>
                      <Link href={`/admin/users/${s.id}`}>
                        <Button variant="outline" size="sm">
                          View
                        </Button>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        )}
        {token && detail?.user?.role === "student" && (
          <Card>
            <CardHeader>
              <CardTitle>EduQuest Elite Planner (Complete 7-Tab Report)</CardTitle>
              <CardDescription>
                View, edit, manually add rows (debounced autosave to Supabase), download HTML/PDF, or approve.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <CounsellorPlannerPanel token={token} studentId={userId} />
            </CardContent>
          </Card>
        )}
      </div>

      {pendingConfirm && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <Card className="w-full max-w-md">
            <CardHeader>
              <CardTitle>{pendingConfirm.title}</CardTitle>
              <CardDescription>{pendingConfirm.description}</CardDescription>
            </CardHeader>
            <CardContent className="flex justify-end gap-2">
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => setPendingConfirm(null)}
              >
                Cancel
              </Button>
              <Button
                variant={pendingConfirm.destructive ? "destructive" : "default"}
                disabled={busy}
                onClick={executeConfirmed}
              >
                {busy ? "Working..." : pendingConfirm.confirmLabel}
              </Button>
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
