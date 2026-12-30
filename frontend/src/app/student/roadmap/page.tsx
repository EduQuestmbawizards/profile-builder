"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Trash2 } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, RoadmapTaskData, studentApi, UserMe } from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function StudentRoadmapPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState("");
  const [tasks, setTasks] = useState<RoadmapTaskData[]>([]);
  const [title, setTitle] = useState("");
  const [dueDate, setDueDate] = useState("");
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
        setUser(me);
        setToken(t);
        const list = await studentApi.listRoadmap(t, me.id);
        setTasks(list);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load roadmap");
      }
    }
    load();
  }, [router]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    if (!user || !token || !title.trim()) return;
    setError(null);
    try {
      const created = await studentApi.createRoadmapTask(token, user.id, {
        title: title.trim(),
        due_date: dueDate || null,
        status: "todo",
      });
      setTasks((prev) => [...prev, created]);
      setTitle("");
      setDueDate("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add task");
    }
  }

  async function handleStatusChange(taskId: string, newStatus: "todo" | "in_progress" | "done") {
    if (!user || !token) return;
    try {
      const updated = await studentApi.updateRoadmapTask(token, user.id, taskId, { status: newStatus });
      setTasks((prev) => prev.map((t) => (t.id === taskId ? updated : t)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update task");
    }
  }

  async function handleDelete(taskId: string) {
    if (!user || !token) return;
    try {
      await studentApi.deleteRoadmapTask(token, user.id, taskId);
      setTasks((prev) => prev.filter((t) => t.id !== taskId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete task");
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        Loading roadmap...
      </div>
    );
  }

  const doneCount = tasks.filter((t) => t.status === "done").length;
  const pct = tasks.length > 0 ? Math.round((doneCount / tasks.length) * 100) : 0;

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview", href: "/student" },
        { label: "Onboarding", href: "/student/onboarding" },
        { label: "Roadmap", href: "/student/roadmap", active: true },
        { label: "College data", href: "/student/cds" },
        { label: "Settings", href: "/student/settings" },
      ]}
    >
      <div className="space-y-6">
        <div className="rounded-2xl bg-gradient-to-r from-[#0f172a] via-[#1B365D] to-[#0D7377] p-6 text-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-widest text-teal-200">
                EduQuest Elite Planner • Action Tracker
              </p>
              <h1 className="font-heading text-2xl font-bold mt-1">Your Roadmap</h1>
              <p className="text-sm text-slate-200 mt-1">
                Track deadlines, application steps, and your overall progress.
              </p>
            </div>
            <div className="rounded-xl bg-white/10 px-4 py-2.5 text-right backdrop-blur-sm">
              <div className="font-heading text-2xl font-bold text-teal-200">{pct}%</div>
              <div className="text-[11px] text-slate-200">{doneCount} / {tasks.length} completed</div>
            </div>
          </div>
          <div className="mt-4 h-2.5 w-full rounded-full bg-white/15 overflow-hidden">
            <div
              className="h-full rounded-full bg-teal-400 transition-all duration-300"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>

        <Card className="hidden">
          <CardHeader>
            <CardTitle>Progress: {pct}%</CardTitle>
            <CardDescription>
              {doneCount} of {tasks.length} tasks completed
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-2.5 w-full rounded-full bg-slate-200 overflow-hidden">
              <div className="h-full bg-slate-900 transition-all" style={{ width: `${pct}%` }} />
            </div>
          </CardContent>
        </Card>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
            {error}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Add Task</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAdd} className="flex flex-col sm:flex-row gap-2">
              <Input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Task title (e.g. Submit Wharton essay)"
              />
              <Input
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="sm:w-44"
              />
              <Button type="submit" disabled={!title.trim()}>
                <Plus className="h-4 w-4" />
                Add
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Tasks</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {tasks.length === 0 ? (
              <p className="text-sm text-slate-500">
                No roadmap tasks yet. Add a task above or click &quot;Add to Roadmap&quot; on any report item.
              </p>
            ) : (
              tasks.map((t) => (
                <div
                  key={t.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3"
                >
                  <div>
                    <p className="font-medium text-sm text-slate-900">{t.title}</p>
                    <p className="text-xs text-slate-500">
                      {t.due_date ? `Due: ${t.due_date}` : "No due date"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <select
                      value={t.status}
                      onChange={(e) =>
                        handleStatusChange(t.id, e.target.value as "todo" | "in_progress" | "done")
                      }
                      className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="todo">To do</option>
                      <option value="in_progress">In progress</option>
                      <option value="done">Done</option>
                    </select>
                    <Button variant="outline" size="sm" onClick={() => handleDelete(t.id)}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
