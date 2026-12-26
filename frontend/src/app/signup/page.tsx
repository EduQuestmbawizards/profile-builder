"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, getDestinationForUser } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function SignupPage() {
  const router = useRouter();
  const [role, setRole] = useState<"student" | "counsellor">("student");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [isMinor, setIsMinor] = useState(true);
  const [guardianName, setGuardianName] = useState("");
  const [guardianEmail, setGuardianEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);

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
      const me = await api.instantSignup({
        role,
        name: name.trim(),
        email: email.trim(),
        password,
        is_minor: role === "student" ? isMinor : false,
        guardian_name: role === "student" && isMinor ? guardianName.trim() : undefined,
        guardian_email: role === "student" && isMinor ? guardianEmail.trim() : undefined,
        invite_code: role === "student" && inviteCode.trim() ? inviteCode.trim() : undefined,
      });

      const supabase = createSupabaseBrowserClient();
      const { error: signInError } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (signInError) {
        throw new Error(signInError.message);
      }

      router.replace(getDestinationForUser(me));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signup failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 via-[#f8fafc] to-blue-50/40 flex items-center justify-center p-4 py-10">
      <Card className="w-full max-w-lg border-slate-200/90 shadow-lg shadow-slate-900/5">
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
            <CardTitle className="text-xl">Create your account</CardTitle>
            <CardDescription className="mt-1">Choose your role to get started.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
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
              <label className="text-sm font-medium text-slate-700" htmlFor="name">
                Full name
              </label>
              <Input
                id="name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Aarav Sharma"
              />
            </div>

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
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
              />
            </div>

            {role === "student" && (
              <>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium text-slate-700" htmlFor="inviteCode">
                    Counsellor invite code (optional)
                  </label>
                  <Input
                    id="inviteCode"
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
                      <div className="space-y-1.5">
                        <label className="text-xs font-medium text-slate-700" htmlFor="guardianName">
                          Parent / Guardian name
                        </label>
                        <Input
                          id="guardianName"
                          required
                          value={guardianName}
                          onChange={(e) => setGuardianName(e.target.value)}
                          placeholder="Meera Sharma"
                        />
                      </div>
                      <div className="space-y-1.5">
                        <label
                          className="text-xs font-medium text-slate-700"
                          htmlFor="guardianEmail"
                        >
                          Parent / Guardian email (must differ from student email)
                        </label>
                        <Input
                          id="guardianEmail"
                          type="email"
                          required
                          value={guardianEmail}
                          onChange={(e) => setGuardianEmail(e.target.value)}
                          placeholder="parent@example.com"
                        />
                      </div>
                    </div>
                  )}
                </div>
              </>
            )}

            {role === "counsellor" && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                Counsellor accounts require admin approval before accessing student features.
              </div>
            )}

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                {error}
              </div>
            )}

            {info && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                {info}
              </div>
            )}

            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Creating account..." : "Create account"}
            </Button>
          </form>

          <p className="mt-4 text-center text-sm text-slate-600">
            Already have an account?{" "}
            <Link href="/login" className="font-medium text-slate-900 underline">
              Log in
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
