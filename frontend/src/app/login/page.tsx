"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, getDestinationForUser } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // First-login registration for users already in shared auth.users without a pb_users row
  const [needsBootstrap, setNeedsBootstrap] = useState(false);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [role, setRole] = useState<"student" | "counsellor">("student");
  const [name, setName] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [isMinor, setIsMinor] = useState(true);
  const [guardianName, setGuardianName] = useState("");
  const [guardianEmail, setGuardianEmail] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const supabase = createSupabaseBrowserClient();
      const { data, error: signInError } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (signInError || !data.session) {
        throw new Error(signInError?.message || "Unable to sign in");
      }

      const token = data.session.access_token;
      try {
        const me = await api.me(token);
        router.replace(getDestinationForUser(me));
      } catch (meErr) {
        const msg = meErr instanceof Error ? meErr.message : "";
        if (msg.toLowerCase().includes("not registered")) {
          setAccessToken(token);
          setNeedsBootstrap(true);
          return;
        }
        throw meErr;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleBootstrap(e: React.FormEvent) {
    e.preventDefault();
    if (!accessToken) return;
    setError(null);

    if (role === "student" && isMinor) {
      if (!guardianName.trim() || !guardianEmail.trim()) {
        setError("Guardian name and email are required for students under 18.");
        return;
      }
      if (guardianEmail.trim().toLowerCase() === email.trim().toLowerCase()) {
        setError("Guardian email must be different from your student email.");
        return;
      }
    }

    setLoading(true);
    try {
      const me = await api.bootstrap(accessToken, {
        role,
        name: name.trim(),
        is_minor: role === "student" ? isMinor : false,
        guardian_name: role === "student" && isMinor ? guardianName.trim() : undefined,
        guardian_email: role === "student" && isMinor ? guardianEmail.trim() : undefined,
        invite_code: role === "student" && inviteCode.trim() ? inviteCode.trim() : undefined,
      });
      router.replace(getDestinationForUser(me));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  if (needsBootstrap) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <Card className="w-full max-w-lg">
          <CardHeader>
            <CardTitle>Complete your AI Profile Builder setup</CardTitle>
            <CardDescription>
              Your email is verified. Choose your role to create your AI Profile Builder profile.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleBootstrap} className="space-y-4">
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setRole("student")}
                  className={`rounded-lg border px-4 py-2.5 text-sm font-medium transition-colors ${
                    role === "student"
                      ? "border-slate-900 bg-slate-900 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  Student
                </button>
                <button
                  type="button"
                  onClick={() => setRole("counsellor")}
                  className={`rounded-lg border px-4 py-2.5 text-sm font-medium transition-colors ${
                    role === "counsellor"
                      ? "border-slate-900 bg-slate-900 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  Counsellor
                </button>
              </div>

              <div className="space-y-1.5">
                <label className="text-sm font-medium text-slate-700" htmlFor="bootstrapName">
                  Full name
                </label>
                <Input
                  id="bootstrapName"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your full name"
                />
              </div>

              {role === "student" && (
                <>
                  <div className="space-y-1.5">
                    <label className="text-sm font-medium text-slate-700" htmlFor="bootstrapInvite">
                      Counsellor invite code (optional)
                    </label>
                    <Input
                      id="bootstrapInvite"
                      value={inviteCode}
                      onChange={(e) => setInviteCode(e.target.value)}
                      placeholder="PB-XXXXXXXX"
                    />
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
                    <label className="flex items-center gap-2 text-sm font-medium text-slate-800 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={isMinor}
                        onChange={(e) => setIsMinor(e.target.checked)}
                        className="h-4 w-4 rounded border-slate-300"
                      />
                      I am under 18 (requires guardian email verification)
                    </label>

                    {isMinor && (
                      <div className="space-y-3 pt-1">
                        <Input
                          required
                          value={guardianName}
                          onChange={(e) => setGuardianName(e.target.value)}
                          placeholder="Parent / Guardian name"
                        />
                        <Input
                          type="email"
                          required
                          value={guardianEmail}
                          onChange={(e) => setGuardianEmail(e.target.value)}
                          placeholder="Parent / Guardian email"
                        />
                      </div>
                    )}
                  </div>
                </>
              )}

              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {error}
                </div>
              )}

              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Saving..." : "Continue"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 via-[#f8fafc] to-blue-50/40 flex items-center justify-center p-4">
      <Card className="w-full max-w-md border-slate-200/90 shadow-lg shadow-slate-900/5">
        <CardHeader className="space-y-3 pb-4">
          <Link href="/" className="inline-flex items-center w-fit">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/eduquest-logo.png"
              alt="EduQuest — Reimagining Education"
              className="h-11 w-auto object-contain"
            />
          </Link>
          <div>
            <CardTitle className="text-xl">Welcome back</CardTitle>
            <CardDescription className="mt-1">
              Sign in with your student, counsellor, or admin account.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-sm font-medium text-slate-700" htmlFor="email">
                Email
              </label>
              <Input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-sm font-medium text-slate-700" htmlFor="password">
                Password
              </label>
              <Input
                id="password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </div>

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                {error}
              </div>
            )}

            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Signing in..." : "Sign in"}
            </Button>
          </form>

          <p className="mt-4 text-center text-sm text-slate-600">
            Don&apos;t have an account?{" "}
            <Link href="/signup" className="font-medium text-slate-900 underline">
              Sign up
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
