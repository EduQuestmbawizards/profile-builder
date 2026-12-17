import Link from "next/link";
import { GraduationCap, ShieldCheck, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="max-w-5xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold text-slate-900">
            <GraduationCap className="h-5 w-5" />
            <span>AI Profile Builder</span>
          </div>
          <div className="flex items-center gap-3">
            <Link href="/login">
              <Button variant="ghost">Log in</Button>
            </Link>
            <Link href="/signup">
              <Button>Get started</Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-5xl mx-auto px-6 py-16 w-full">
        <div className="max-w-2xl mb-12">
          <h1 className="text-4xl font-bold tracking-tight text-slate-900 mb-4">
            Personalised college-profile reports and roadmaps
          </h1>
          <p className="text-lg text-slate-600 mb-6">
            Built for school students and counsellors. Every opportunity is verified with live
            sources and tailored to your academic goals.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/signup">
              <Button size="lg">Create account</Button>
            </Link>
            <Link href="/login">
              <Button size="lg" variant="outline">
                Sign in
              </Button>
            </Link>
          </div>
        </div>

        <div className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <ShieldCheck className="h-6 w-6 text-slate-700 mb-2" />
              <CardTitle>For Students</CardTitle>
              <CardDescription>
                Join independently or with your counsellor&apos;s invite code.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-sm text-slate-600">
              Your profile, roadmap, and reports are private to you and your assigned counsellor.
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <Users className="h-6 w-6 text-slate-700 mb-2" />
              <CardTitle>For Counsellors</CardTitle>
              <CardDescription>
                Manage assigned students, review draft reports, and publish guidance.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-sm text-slate-600">
              Generate invite codes to onboard students and keep private notes securely isolated.
            </CardContent>
          </Card>
        </div>
      </main>
    </div>
  );
}
