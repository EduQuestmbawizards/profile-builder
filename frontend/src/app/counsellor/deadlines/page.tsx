"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import {
  api,
  counsellorApi,
  getDestinationForUser,
  UpcomingDeadlineData,
  UserMe,
} from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function CounsellorDeadlinesPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [deadlines, setDeadlines] = useState<UpcomingDeadlineData[]>([]);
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
        const t = data.session.access_token;
        const me = await api.me(t);
        if (me.role !== "counsellor" || me.counsellor_status !== "approved") {
          router.replace(getDestinationForUser(me));
          return;
        }
        setUser(me);
        setDeadlines(await counsellorApi.listDeadlines(t));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load deadlines");
      }
    }
    load();
  }, [router]);

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        {error || "Loading deadlines..."}
      </div>
    );
  }

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Students & Invites", href: "/counsellor" },
        { label: "Upcoming Deadlines", href: "/counsellor/deadlines", active: true },
      ]}
    >
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Upcoming Deadlines</h1>
          <p className="text-sm text-slate-500">
            Deadlines across all your active, consented students.
          </p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Timeline ({deadlines.length})</CardTitle>
            <CardDescription>Sorted by nearest due date.</CardDescription>
          </CardHeader>
          <CardContent>
            {deadlines.length === 0 ? (
              <p className="text-sm text-slate-500">No upcoming deadlines found.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {deadlines.map((d, idx) => (
                  <div key={idx} className="py-3 flex flex-wrap items-center justify-between gap-2 text-sm">
                    <div>
                      <p className="font-medium text-slate-900">{d.title}</p>
                      <p className="text-xs text-slate-500">
                        Student:{" "}
                        <Link
                          href={`/counsellor/students/${d.student_id}`}
                          className="underline text-blue-700"
                        >
                          {d.student_name}
                        </Link>{" "}
                        · Source: {d.source}
                      </p>
                    </div>
                    <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-800">
                      {d.due_date}
                    </span>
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
