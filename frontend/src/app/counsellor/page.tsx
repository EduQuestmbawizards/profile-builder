"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Copy, Check } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import {
  api,
  AssignedStudent,
  getDestinationForUser,
  InviteCode,
  UserMe,
} from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function CounsellorDashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [codes, setCodes] = useState<InviteCode[]>([]);
  const [students, setStudents] = useState<AssignedStudent[]>([]);
  const [creating, setCreating] = useState(false);
  const [copiedCode, setCopiedCode] = useState<string | null>(null);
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
        if (me.role !== "counsellor" || me.counsellor_status !== "approved") {
          router.replace(getDestinationForUser(me));
          return;
        }
        setUser(me);
        setToken(accessToken);

        const [inviteList, studentList] = await Promise.all([
          api.listInviteCodes(accessToken),
          api.listAssignedStudents(accessToken),
        ]);
        setCodes(inviteList);
        setStudents(studentList);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load counsellor dashboard");
      }
    }
    load();
  }, [router]);

  async function handleCreateCode() {
    if (!token) return;
    setCreating(true);
    setError(null);
    try {
      const created = await api.createInviteCode(token);
      setCodes((prev) => [created, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create invite code");
    } finally {
      setCreating(false);
    }
  }

  async function handleCopy(code: string) {
    await navigator.clipboard.writeText(code);
    setCopiedCode(code);
    setTimeout(() => setCopiedCode(null), 2000);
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
        Loading counsellor workspace...
      </div>
    );
  }

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Students & Invites", href: "/counsellor", active: true },
        { label: "Upcoming Deadlines", href: "/counsellor/deadlines" },
      ]}
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Counsellor Dashboard</h1>
            <p className="text-sm text-slate-600 mt-1">
              Manage invite codes and view your assigned students.
            </p>
          </div>
          <Button onClick={handleCreateCode} disabled={creating}>
            <Plus className="h-4 w-4" />
            {creating ? "Generating..." : "New invite code"}
          </Button>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Invite Codes</CardTitle>
            <CardDescription>Share a code with students so they join under you.</CardDescription>
          </CardHeader>
          <CardContent>
            {codes.length === 0 ? (
              <p className="text-sm text-slate-500">No invite codes yet. Generate one above.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {codes.map((c) => (
                  <div key={c.id} className="py-3 flex items-center justify-between gap-4">
                    <div>
                      <p className="font-mono text-sm font-semibold text-slate-900">{c.code}</p>
                      <p className="text-xs text-slate-500">
                        Uses: {c.uses_count} / {c.max_uses} ·{" "}
                        {c.is_active ? "Active" : "Inactive"}
                      </p>
                    </div>
                    <Button variant="outline" size="sm" onClick={() => handleCopy(c.code)}>
                      {copiedCode === c.code ? (
                        <>
                          <Check className="h-3.5 w-3.5" />
                          Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          Copy
                        </>
                      )}
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Assigned Students</CardTitle>
            <CardDescription>Students who joined using your invite codes.</CardDescription>
          </CardHeader>
          <CardContent>
            {students.length === 0 ? (
              <p className="text-sm text-slate-500">No students assigned yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {students.map((s) => (
                  <div key={s.id} className="py-3 flex items-center justify-between">
                    <div>
                      <p className="text-sm font-medium text-slate-900">{s.name}</p>
                      <p className="text-xs text-slate-500">{s.email}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 capitalize">
                        Consent: {s.consent_status}
                      </span>
                      <Link
                        href={`/counsellor/students/${s.id}`}
                        className="text-xs font-medium text-blue-700 underline"
                      >
                        Open Workspace
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
