"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { LogOut, GraduationCap } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { UserMe } from "@/lib/api";
import { Button } from "@/components/ui/button";

interface AppShellProps {
  user: UserMe;
  navItems: { label: string; href: string; active?: boolean }[];
  children: React.ReactNode;
}

export function AppShell({ user, navItems, children }: AppShellProps) {
  const router = useRouter();

  async function handleSignOut() {
    const supabase = createSupabaseBrowserClient();
    await supabase.auth.signOut();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col md:flex-row">
      <aside className="w-full md:w-64 border-b md:border-b-0 md:border-r border-slate-200 bg-white flex flex-col justify-between p-4">
        <div>
          <Link href="/" className="flex items-center gap-2 font-semibold text-slate-900 mb-6 px-2">
            <GraduationCap className="h-5 w-5 text-slate-900" />
            <span>AI Profile Builder</span>
          </Link>
          <nav className="space-y-1">
            {navItems.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={`block rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  item.active
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </div>

        <div className="mt-6 border-t border-slate-200 pt-4 px-2">
          <p className="text-sm font-medium text-slate-900 truncate">{user.name}</p>
          <p className="text-xs text-slate-500 capitalize mb-3">{user.role}</p>
          <Button variant="outline" size="sm" className="w-full" onClick={handleSignOut}>
            <LogOut className="h-4 w-4" />
            Sign out
          </Button>
        </div>
      </aside>

      <main className="flex-1 p-6 md:p-8 max-w-5xl w-full mx-auto">{children}</main>
    </div>
  );
}
