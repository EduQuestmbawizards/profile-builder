"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

function ConsentVerifyContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";
  const [status, setStatus] = useState<"idle" | "submitting" | "verified" | "error">("idle");
  const [message, setMessage] = useState<string | null>(null);

  async function handleConfirm() {
    if (!token) {
      setStatus("error");
      setMessage("Missing verification token in link.");
      return;
    }
    setStatus("submitting");
    setMessage(null);
    try {
      const res = await api.verifyConsent(token, true);
      setStatus("verified");
      setMessage(res.message);
    } catch (err) {
      setStatus("error");
      setMessage(err instanceof Error ? err.message : "Verification failed");
    }
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <ShieldCheck className="h-8 w-8 text-slate-800 mb-2" />
        <CardTitle>Parental / Guardian Consent</CardTitle>
        <CardDescription>
          Confirm that you give permission for your child to use AI Profile Builder.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {status === "verified" ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
              {message}
            </div>
            <Link href="/login" className="block">
              <Button className="w-full">Continue to Log in</Button>
            </Link>
          </div>
        ) : (
          <>
            <p className="text-sm text-slate-600">
              To protect against automated link scanners, consent is only recorded when you click
              the button below.
            </p>
            {status === "error" && message && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                {message}
              </div>
            )}
            <Button
              className="w-full"
              onClick={handleConfirm}
              disabled={status === "submitting" || !token}
            >
              {status === "submitting" ? "Confirming..." : "I give consent"}
            </Button>
          </>
        )}
      </CardContent>
    </Card>
  );
}

export default function ConsentVerifyPage() {
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <Suspense fallback={<div className="text-sm text-slate-500">Loading...</div>}>
        <ConsentVerifyContent />
      </Suspense>
    </div>
  );
}
