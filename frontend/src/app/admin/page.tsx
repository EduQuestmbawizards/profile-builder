"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Search, Users, UserCheck, Clock, ShieldAlert, FileText } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import {
  AdminOverview,
  AdminUserRow,
  api,
  getDestinationForUser,
  UserMe,
} from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function AdminDashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loadingList, setLoadingList] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadUsers = useCallback(
    async (accessToken: string, targetPage: number, q: string, r: string, s: string) => {
      setLoadingList(true);
      try {
        const res = await api.adminUsers(accessToken, {
          search: q,
          role: r,
          status: s,
          page: targetPage,
          page_size: pageSize,
        });
        setUsers(res.items);
        setTotal(res.total);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load users");
      } finally {
        setLoadingList(false);
      }
    },
    []
  );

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
        setUser(me);
        setToken(accessToken);

        const [ov] = await Promise.all([
          api.adminOverview(accessToken),
          loadUsers(accessToken, 1, "", "", ""),
        ]);
        setOverview(ov);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load admin dashboard");
      }
    }
    init();
  }, [router, loadUsers]);

  function handleFilterSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setPage(1);
    loadUsers(token, 1, search, roleFilter, statusFilter);
  }

  function handlePageChange(nextPage: number) {
    if (!token) return;
    setPage(nextPage);
    loadUsers(token, nextPage, search, roleFilter, statusFilter);
  }

  if (error && !user) {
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
        Loading admin dashboard...
      </div>
    );
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview & Users", href: "/admin", active: true },
        { label: "Catalog Review Queue", href: "/admin/catalog" },
        { label: "Report v2 Content", href: "/admin/content" },
        { label: "CDS Library", href: "/admin/cds" },
      ]}
    >
      <div className="space-y-6">
        <div className="rounded-2xl bg-gradient-to-r from-[#0f172a] via-[#1B365D] to-[#0D7377] p-6 text-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-widest text-teal-200">
                EduQuest Admin Console
              </p>
              <h1 className="font-heading text-2xl font-bold mt-1">Admin Dashboard</h1>
              <p className="text-sm text-slate-200 mt-1">
                Manage users, counsellor approvals, opportunity catalog verification, and CDS library.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link href="/admin/catalog">
                <Button size="sm" className="bg-teal-500 text-[#0f172a] font-semibold hover:bg-teal-400">
                  Catalog Review Queue
                </Button>
              </Link>
              <Link href="/admin/cds">
                <Button size="sm" variant="outline" className="border-white/30 bg-white/10 text-white hover:bg-white/20">
                  CDS Library
                </Button>
              </Link>
            </div>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {overview && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <Card className="rounded-2xl border-[#e2e8f0] border-t-4 border-t-[#1B365D] shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center gap-1.5 text-slate-600 font-medium">
                  <Users className="h-4 w-4 text-[#1B365D]" /> Students
                </CardDescription>
                <CardTitle className="font-heading text-3xl text-[#0f172a]">{overview.total_students}</CardTitle>
              </CardHeader>
            </Card>
            <Card className="rounded-2xl border-[#e2e8f0] border-t-4 border-t-[#0D7377] shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center gap-1.5 text-slate-600 font-medium">
                  <UserCheck className="h-4 w-4 text-[#0D7377]" /> Counsellors
                </CardDescription>
                <CardTitle className="font-heading text-3xl text-[#0f172a]">{overview.total_counsellors}</CardTitle>
              </CardHeader>
            </Card>
            <Card className="rounded-2xl border-[#e2e8f0] border-t-4 border-t-amber-500 shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center gap-1.5 text-slate-600 font-medium">
                  <Clock className="h-4 w-4 text-amber-600" /> Pending Approvals
                </CardDescription>
                <CardTitle className="font-heading text-3xl text-[#0f172a]">{overview.pending_counsellor_approvals}</CardTitle>
              </CardHeader>
            </Card>
            <Card className="rounded-2xl border-[#e2e8f0] border-t-4 border-t-amber-500 shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center gap-1.5 text-slate-600 font-medium">
                  <ShieldAlert className="h-4 w-4 text-amber-600" /> Pending Consents
                </CardDescription>
                <CardTitle className="font-heading text-3xl text-[#0f172a]">{overview.pending_consents}</CardTitle>
              </CardHeader>
            </Card>
            <Card className="rounded-2xl border-[#e2e8f0] border-t-4 border-t-teal-500 shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center gap-1.5 text-slate-600 font-medium">
                  <FileText className="h-4 w-4 text-[#0D7377]" /> Reports
                </CardDescription>
                <CardTitle className="font-heading text-3xl text-[#0f172a]">{overview.total_reports}</CardTitle>
              </CardHeader>
            </Card>
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Users ({total})</CardTitle>
            <CardDescription>Only users registered in AI Profile Builder are listed.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleFilterSubmit} className="flex flex-wrap gap-3">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search by name or email..."
                  className="pl-9"
                />
              </div>

              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
                className="h-10 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900"
              >
                <option value="">All roles</option>
                <option value="student">Student</option>
                <option value="counsellor">Counsellor</option>
                <option value="admin">Admin</option>
              </select>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="h-10 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900"
              >
                <option value="">All statuses</option>
                <option value="active">Active</option>
                <option value="revoked">Revoked</option>
                <option value="pending">Counsellor Pending</option>
                <option value="approved">Counsellor Approved</option>
                <option value="rejected">Counsellor Rejected</option>
                <option value="consent_pending">Consent Pending</option>
              </select>

              <Button type="submit" disabled={loadingList}>
                {loadingList ? "Filtering..." : "Filter"}
              </Button>
            </form>

            {users.length === 0 ? (
              <p className="text-sm text-slate-500 py-6 text-center">No matching users found.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="py-2.5 pr-4">Name</th>
                      <th className="py-2.5 pr-4">Email</th>
                      <th className="py-2.5 pr-4">Role</th>
                      <th className="py-2.5 pr-4">Status</th>
                      <th className="py-2.5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {users.map((u) => (
                      <tr key={u.id} className="hover:bg-slate-50">
                        <td className="py-3 pr-4 font-medium text-slate-900">{u.name}</td>
                        <td className="py-3 pr-4 text-slate-600">{u.email}</td>
                        <td className="py-3 pr-4 capitalize text-slate-700">{u.role}</td>
                        <td className="py-3 pr-4">
                          <div className="flex flex-wrap gap-1.5">
                            <span
                              className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                                u.is_active
                                  ? "bg-emerald-50 text-emerald-700"
                                  : "bg-red-50 text-red-700"
                              }`}
                            >
                              {u.is_active ? "Active" : "Revoked"}
                            </span>
                            {u.counsellor_status && (
                              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 capitalize">
                                {u.counsellor_status}
                              </span>
                            )}
                            {u.role === "student" && u.is_minor && (
                              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800 capitalize">
                                Consent: {u.consent_status}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 text-right">
                          <Link href={`/admin/users/${u.id}`}>
                            <Button variant="outline" size="sm">
                              View
                            </Button>
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="flex items-center justify-between pt-2 text-sm text-slate-600">
              <span>
                Page {page} of {totalPages}
              </span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page <= 1 || loadingList}
                  onClick={() => handlePageChange(page - 1)}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page >= totalPages || loadingList}
                  onClick={() => handlePageChange(page + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
