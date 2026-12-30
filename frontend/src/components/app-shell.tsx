"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  BookOpen,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  Compass,
  Database,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { UserMe } from "@/lib/api";
import { Button } from "@/components/ui/button";

export interface NavItem {
  label: string;
  href: string;
  active?: boolean;
}

interface AppShellProps {
  user: UserMe;
  navItems: NavItem[];
  children: React.ReactNode;
}

function getNavIcon(label: string, href: string) {
  const key = `${label} ${href}`.toLowerCase();
  if (key.includes("overview") || key.includes("dashboard")) return LayoutDashboard;
  if (key.includes("onboarding") || key.includes("profile")) return Sparkles;
  if (key.includes("roadmap") || key.includes("plan")) return Compass;
  if (key.includes("college") || key.includes("cds")) return Database;
  if (key.includes("deadline") || key.includes("calendar")) return CalendarClock;
  if (key.includes("content") || key.includes("block") || key.includes("template")) return FileText;
  if (key.includes("student") || key.includes("user")) return Users;
  if (key.includes("setting")) return Settings;
  if (key.includes("admin")) return ShieldCheck;
  return BookOpen;
}

function getInitials(name: string): string {
  const parts = (name || "U").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

const ROLE_LABELS: Record<string, string> = {
  student: "Student Workspace",
  counsellor: "Counsellor Workspace",
  admin: "Admin Console",
};

export function AppShell({ user, navItems, children }: AppShellProps) {
  const router = useRouter();
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("pb_sidebar_collapsed");
      if (saved === "1") setCollapsed(true);
    } catch {
      // ignore storage errors
    }
  }, []);

  function toggleCollapsed() {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("pb_sidebar_collapsed", next ? "1" : "0");
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }

  useEffect(() => {
    setMobileOpen(false);
    setProfileOpen(false);
    setNotifOpen(false);
  }, [pathname]);

  async function handleSignOut() {
    const supabase = createSupabaseBrowserClient();
    await supabase.auth.signOut();
    router.replace("/login");
  }

  const activeItem = useMemo(
    () => navItems.find((item) => item.active) || navItems.find((item) => item.href === pathname),
    [navItems, pathname]
  );

  const pageTitle = activeItem?.label || ROLE_LABELS[user.role] || "Workspace";
  const roleLabel = ROLE_LABELS[user.role] || "Workspace";

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    // Match a sidebar route first, otherwise navigate to student CDS or keep focus
    const match = navItems.find((i) => i.label.toLowerCase().includes(q.toLowerCase()));
    if (match) {
      router.push(match.href);
      setSearchQuery("");
      return;
    }
    if (user.role === "student") {
      router.push(`/student/cds`);
      setSearchQuery("");
    }
  }

  const sidebarContent = (isMobile: boolean) => {
    const isCollapsed = !isMobile && collapsed;
    return (
      <div className="flex h-full flex-col justify-between">
        <div>
          {/* Brand */}
          <div
            className={`flex h-16 items-center border-b border-slate-800 px-4 ${
              isCollapsed ? "justify-center" : "justify-between"
            }`}
          >
            <Link
              href="/"
              className="flex items-center gap-2.5 overflow-hidden text-white transition-opacity hover:opacity-90"
              title="EduQuest — AI Profile Builder"
            >
              {isCollapsed ? (
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white p-1">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/favicon.png"
                    alt="EduQuest"
                    className="h-full w-full object-contain"
                  />
                </div>
              ) : (
                <div className="rounded-xl bg-white px-2.5 py-1 shadow-sm">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/eduquest-logo.png"
                    alt="EduQuest — Reimagining Education"
                    className="h-8 w-auto object-contain"
                  />
                </div>
              )}
            </Link>

            {isMobile && (
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white"
                aria-label="Close navigation"
              >
                <X className="h-5 w-5" />
              </button>
            )}
          </div>

          {/* Nav section */}
          <div className="px-3 py-4">
            {!isCollapsed && (
              <p className="mb-2 px-2.5 text-[10px] font-bold uppercase tracking-widest text-teal-300/80">
                Navigation
              </p>
            )}
            <nav className="space-y-1" aria-label="Primary">
              {navItems.map((item) => {
                const Icon = getNavIcon(item.label, item.href);
                const isActive = Boolean(item.active || pathname === item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    title={isCollapsed ? item.label : undefined}
                    className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-150 ${
                      isCollapsed ? "justify-center px-2" : ""
                    } ${
                      isActive
                        ? "bg-[#0D7377] text-white shadow-sm ring-1 ring-inset ring-teal-400/30"
                        : "text-slate-300 hover:bg-white/10 hover:text-white"
                    }`}
                  >
                    <Icon
                      className={`h-[18px] w-[18px] shrink-0 transition-colors ${
                        isActive
                          ? "text-teal-100"
                          : "text-slate-400 group-hover:text-teal-200"
                      }`}
                    />
                    {!isCollapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
              })}
            </nav>
          </div>
        </div>

        {/* Footer / Collapse + User */}
        <div className="border-t border-slate-800 p-3 space-y-2">
          {!isMobile && (
            <button
              type="button"
              onClick={toggleCollapsed}
              className={`flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-xs font-medium text-slate-400 transition-colors hover:bg-white/10 hover:text-white ${
                isCollapsed ? "justify-center" : ""
              }`}
              aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {isCollapsed ? (
                <ChevronRight className="h-4 w-4" />
              ) : (
                <>
                  <ChevronLeft className="h-4 w-4" />
                  <span>Collapse sidebar</span>
                </>
              )}
            </button>
          )}

          <div
            className={`flex items-center gap-2.5 rounded-xl bg-white/5 p-2 border border-white/10 ${
              isCollapsed ? "justify-center" : ""
            }`}
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#0D7377] text-xs font-bold text-white">
              {getInitials(user.name)}
            </div>
            {!isCollapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-white">{user.name}</p>
                <p className="truncate text-[11px] capitalize text-teal-200/80">{user.role}</p>
              </div>
            )}
          </div>

          <Button
            variant="outline"
            size="sm"
            className={`w-full border-white/15 bg-white/5 text-slate-200 hover:bg-white/15 hover:text-white ${isCollapsed ? "px-0 justify-center" : ""}`}
            onClick={handleSignOut}
            title="Sign out"
          >
            <LogOut className="h-4 w-4" />
            {!isCollapsed && <span>Sign out</span>}
          </Button>
        </div>
      </div>
    );
  };

  return (
    <div className="min-h-screen bg-[#f8fafc] flex">
      {/* Desktop collapsible sidebar */}
      <aside
        className={`hidden md:flex md:flex-col md:sticky md:top-0 md:h-screen shrink-0 border-r border-slate-800 bg-[#0f172a] transition-all duration-200 ease-out z-30 ${
          collapsed ? "w-[74px]" : "w-64"
        }`}
      >
        {sidebarContent(false)}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-[2px] transition-opacity"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-72 max-w-[85vw] bg-[#0f172a] h-full shadow-2xl border-r border-slate-800">
            {sidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top navigation bar */}
        <header className="sticky top-0 z-20 h-16 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
          <div className="flex h-full items-center justify-between gap-4 px-4 sm:px-6 lg:px-8 max-w-[1440px] mx-auto w-full">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="md:hidden inline-flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                aria-label="Open navigation menu"
              >
                <Menu className="h-5 w-5" />
              </button>

              <div className="min-w-0">
                <nav
                  aria-label="Breadcrumb"
                  className="flex items-center gap-1.5 text-[11px] font-medium text-slate-500"
                >
                  <span className="truncate">{roleLabel}</span>
                  <span className="text-slate-300">/</span>
                  <span className="truncate text-blue-600">{pageTitle}</span>
                </nav>
                <h1 className="truncate text-base sm:text-lg font-semibold tracking-tight text-slate-900 leading-tight">
                  {pageTitle}
                </h1>
              </div>
            </div>

            <div className="flex items-center gap-2 sm:gap-3 shrink-0">
              {/* Quick nav search */}
              <form
                onSubmit={handleSearchSubmit}
                className="relative hidden lg:block w-56 xl:w-64"
              >
                <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Jump to page…"
                  aria-label="Search pages"
                  className="h-9 w-full rounded-xl border border-slate-200 bg-slate-50/70 pl-9 pr-3 text-xs text-slate-800 placeholder:text-slate-400 transition-colors focus:bg-white focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                />
              </form>

              {/* Notifications */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen((o) => !o);
                    setProfileOpen(false);
                  }}
                  className="relative inline-flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200/90 bg-white text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900"
                  aria-label="Notifications"
                >
                  <Bell className="h-[18px] w-[18px]" />
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-72 rounded-2xl border border-slate-200 bg-white p-4 shadow-lg shadow-slate-900/5">
                    <div className="flex items-center justify-between mb-2">
                      <p className="text-xs font-semibold text-slate-900">Notifications</p>
                      <span className="text-[10px] font-medium text-slate-400 uppercase tracking-wide">
                        Live
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 leading-relaxed">
                      You&apos;re all caught up. Report updates and status alerts appear directly inside each workspace.
                    </p>
                  </div>
                )}
              </div>

              {/* User profile menu */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setProfileOpen((o) => !o);
                    setNotifOpen(false);
                  }}
                  className="flex items-center gap-2 rounded-xl border border-slate-200/90 bg-white py-1 pl-1 pr-2.5 transition-colors hover:bg-slate-50"
                  aria-label="User profile menu"
                >
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-slate-800 to-slate-900 text-[11px] font-semibold text-white">
                    {getInitials(user.name)}
                  </span>
                  <span className="hidden sm:block max-w-[120px] truncate text-xs font-medium text-slate-800">
                    {user.name}
                  </span>
                </button>

                {profileOpen && (
                  <div className="absolute right-0 mt-2 w-56 rounded-2xl border border-slate-200 bg-white p-2 shadow-lg shadow-slate-900/5">
                    <div className="px-3 py-2 border-b border-slate-100 mb-1">
                      <p className="text-xs font-semibold text-slate-900 truncate">{user.name}</p>
                      <p className="text-[11px] text-slate-500 capitalize">{user.role}</p>
                    </div>
                    {user.role === "student" && (
                      <Link
                        href="/student/settings"
                        className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Settings className="h-3.5 w-3.5 text-slate-400" />
                        Account settings
                      </Link>
                    )}
                    <button
                      type="button"
                      onClick={handleSignOut}
                      className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-red-600 hover:bg-red-50"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Sign out
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
        </header>

        {/* Main page content */}
        <main className="flex-1 w-full max-w-[1440px] mx-auto px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <div className="mx-auto max-w-6xl w-full">{children}</div>
        </main>
      </div>
    </div>
  );
}
