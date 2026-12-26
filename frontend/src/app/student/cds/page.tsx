"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { CdsPanel } from "@/components/cds-panel";
import { api, UserMe } from "@/lib/api";
import { createSupabaseBrowserClient } from "@/lib/supabase";

export default function CdsPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState("");

  useEffect(() => {
    createSupabaseBrowserClient().auth.getSession().then(async ({ data }) => {
      if (!data.session) return router.replace("/login");
      setUser(await api.me(data.session.access_token));
      setToken(data.session.access_token);
    }).catch(() => router.replace("/login"));
  }, [router]);

  if (!user) return <p className="p-8 text-sm text-slate-500">Loading…</p>;
  return (
    <AppShell user={user} navItems={[
      { label: "Overview", href: "/student" },
      { label: "Onboarding", href: "/student/onboarding" },
      { label: "Roadmap", href: "/student/roadmap" },
      { label: "College data", href: "/student/cds", active: true },
      { label: "Settings", href: "/student/settings" },
    ]}>
      <h1 className="mb-4 text-2xl font-semibold text-slate-900">College data (Common Data Set)</h1>
      <CdsPanel token={token} studentId={user.id} />
    </AppShell>
  );
}
