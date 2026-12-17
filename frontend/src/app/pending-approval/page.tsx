"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Clock } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, getDestinationForUser } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function PendingApprovalPage() {
  const router = useRouter();

  useEffect(() => {
    async function checkStatus() {
      const supabase = createSupabaseBrowserClient();
      const { data } = await supabase.auth.getSession();
      if (!data.session) {
        router.replace("/login");
        return;
      }
      try {
        const me = await api.me(data.session.access_token);
        if (me.role !== "counsellor" || me.counsellor_status === "approved") {
          router.replace(getDestinationForUser(me));
        }
      } catch {
        router.replace("/login");
      }
    }
    checkStatus();
  }, [router]);

  async function handleSignOut() {
    const supabase = createSupabaseBrowserClient();
    await supabase.auth.signOut();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <Clock className="h-8 w-8 text-amber-600 mb-2" />
          <CardTitle>Counsellor approval pending</CardTitle>
          <CardDescription>
            Your counsellor account is awaiting admin approval. Once approved, you can sign in to
            generate invite codes and manage assigned students.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="outline" className="w-full" onClick={handleSignOut}>
            Sign out
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
