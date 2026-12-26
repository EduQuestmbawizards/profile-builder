"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, Trash2 } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, deleteOwnAccount, UserMe } from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function StudentSettingsPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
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
        setToken(t);
        setUser(await api.me(t));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load settings");
      }
    }
    load();
  }, [router]);

  async function handleDelete() {
    if (!token) return;
    setDeleting(true);
    setError(null);
    try {
      await deleteOwnAccount(token);
      const supabase = createSupabaseBrowserClient();
      await supabase.auth.signOut();
      router.replace("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete account data");
      setDeleting(false);
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        {error || "Loading settings..."}
      </div>
    );
  }

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview", href: "/student" },
        { label: "Onboarding", href: "/student/onboarding" },
        { label: "Roadmap", href: "/student/roadmap" },
        { label: "College data", href: "/student/cds" },
        { label: "Settings", href: "/student/settings", active: true },
      ]}
    >
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Account Settings</h1>
          <p className="text-sm text-slate-500">Manage your AI Profile Builder data.</p>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
            {error}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Your Profile</CardTitle>
          </CardHeader>
          <CardContent className="text-sm space-y-1">
            <p><strong>Name:</strong> {user.name}</p>
            <p><strong>Email:</strong> {user.email}</p>
            <p><strong>Role:</strong> {user.role}</p>
          </CardContent>
        </Card>

        <Card className="border-red-200">
          <CardHeader>
            <CardTitle className="text-red-700 flex items-center gap-2">
              <AlertTriangle className="h-5 w-5" />
              Delete AI Profile Builder Data
            </CardTitle>
            <CardDescription>
              Deletes your profile, reports, and roadmap from AI Profile Builder only.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!confirmOpen ? (
              <Button variant="outline" className="border-red-300 text-red-700" onClick={() => setConfirmOpen(true)}>
                <Trash2 className="h-4 w-4" />
                Delete My Data
              </Button>
            ) : (
              <div className="space-y-3 rounded-lg border border-red-200 bg-red-50 p-4">
                <p className="text-sm text-red-800">
                  Are you sure? This permanently removes all your AI Profile Builder data and cannot be undone.
                </p>
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" onClick={() => setConfirmOpen(false)} disabled={deleting}>
                    Cancel
                  </Button>
                  <Button
                    size="sm"
                    className="bg-red-700 hover:bg-red-800 text-white"
                    onClick={handleDelete}
                    disabled={deleting}
                  >
                    {deleting ? "Deleting..." : "Confirm Delete"}
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
