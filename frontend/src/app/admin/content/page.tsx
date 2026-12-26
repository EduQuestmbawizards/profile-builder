"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Save, Trash2 } from "lucide-react";
import { createSupabaseBrowserClient } from "@/lib/supabase";
import { api, getDestinationForUser, reportV2Api, UserMe } from "@/lib/api";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

interface ContentBlock {
  key: string;
  version: number;
  title: string;
  body: string;
}

interface CuratedResource {
  id: string;
  section_kind: string;
  name: string;
  url: string;
  provider_or_organizer: string;
  field_tags: string[];
}

export default function AdminContentPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserMe | null>(null);
  const [token, setToken] = useState("");
  const [blocks, setBlocks] = useState<ContentBlock[]>([]);
  const [resources, setResources] = useState<CuratedResource[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newKind, setNewKind] = useState("competitions");
  const [newUrl, setNewUrl] = useState("");
  const [newTags, setNewTags] = useState("economics,management");

  useEffect(() => {
    async function load() {
      const supabase = createSupabaseBrowserClient();
      const { data } = await supabase.auth.getSession();
      if (!data.session) {
        router.replace("/login");
        return;
      }
      const t = data.session.access_token;
      const me = await api.me(t);
      if (me.role !== "admin") {
        router.replace(getDestinationForUser(me));
        return;
      }
      setUser(me);
      setToken(t);
      const [bRes, rRes] = await Promise.all([
        reportV2Api.listContentBlocks(t),
        reportV2Api.listCuratedResources(t),
      ]);
      setBlocks(bRes.items as unknown as ContentBlock[]);
      setResources(rRes.items as unknown as CuratedResource[]);
    }
    load();
  }, [router]);

  async function saveBlock(b: ContentBlock) {
    if (!token) return;
    await reportV2Api.upsertContentBlock(token, b.key, { title: b.title, body: b.body });
    setStatusMsg(`Saved new version of "${b.key}".`);
  }

  async function addResource() {
    if (!token || !newName.trim()) return;
    const created = await reportV2Api.createCuratedResource(token, {
      section_kind: newKind,
      name: newName.trim(),
      url: newUrl.trim(),
      field_tags: newTags.split(",").map((s) => s.trim()).filter(Boolean),
    });
    setResources((prev) => [...prev, created as unknown as CuratedResource]);
    setNewName("");
    setNewUrl("");
    setStatusMsg("Added curated resource.");
  }

  async function removeResource(id: string) {
    if (!token) return;
    await reportV2Api.deleteCuratedResource(token, id);
    setResources((prev) => prev.filter((r) => r.id !== id));
  }

  if (!user) return <div className="p-8 text-sm text-slate-500">Loading admin content editor...</div>;

  return (
    <AppShell
      user={user}
      navItems={[
        { label: "Overview & Users", href: "/admin" },
        { label: "Catalog Review Queue", href: "/admin/catalog" },
        { label: "Report v2 Content", href: "/admin/content", active: true },
        { label: "CDS Library", href: "/admin/cds" },
      ]}
    >
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Report v2 Content &amp; Curated Resources</h1>
          <p className="text-sm text-slate-500">
            Edit Class S static EduQuest framework blocks and Class V curated seed candidates.
          </p>
        </div>

        {statusMsg && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">
            {statusMsg}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Static Content Blocks (Class S)</CardTitle>
            <CardDescription>Saving a block creates a new versioned entry in pb_content_blocks.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {blocks.map((b, idx) => (
              <div key={b.key} className="rounded-lg border border-slate-200 p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono font-semibold text-blue-900">{b.key} (v{b.version})</span>
                  <Button size="sm" variant="outline" onClick={() => saveBlock(b)}>
                    <Save className="h-3.5 w-3.5 mr-1" /> Save v{b.version + 1}
                  </Button>
                </div>
                <Input
                  value={b.title}
                  onChange={(e) =>
                    setBlocks((prev) => prev.map((x, i) => (i === idx ? { ...x, title: e.target.value } : x)))
                  }
                />
                <textarea
                  rows={3}
                  value={b.body}
                  onChange={(e) =>
                    setBlocks((prev) => prev.map((x, i) => (i === idx ? { ...x, body: e.target.value } : x)))
                  }
                  className="w-full rounded-md border border-slate-300 p-2 text-xs"
                />
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Curated Seed Registry (pb_curated_resources)</CardTitle>
            <CardDescription>Seed candidates only — all items still go through live verification.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
              <select
                value={newKind}
                onChange={(e) => setNewKind(e.target.value)}
                className="h-9 rounded-md border border-slate-300 px-2 text-xs"
              >
                <option value="competitions">competitions</option>
                <option value="internships">internships</option>
                <option value="summer_programs">summer_programs</option>
                <option value="online_courses">online_courses</option>
                <option value="journals_and_platforms">journals_and_platforms</option>
                <option value="portfolio_resources">portfolio_resources</option>
                <option value="colleges_and_scholarships">colleges_and_scholarships</option>
              </select>
              <Input placeholder="Name" value={newName} onChange={(e) => setNewName(e.target.value)} />
              <Input placeholder="https://..." value={newUrl} onChange={(e) => setNewUrl(e.target.value)} />
              <Input placeholder="field tags (csv)" value={newTags} onChange={(e) => setNewTags(e.target.value)} />
              <Button size="sm" onClick={addResource}>
                <Plus className="h-3.5 w-3.5 mr-1" /> Add
              </Button>
            </div>

            <div className="divide-y divide-slate-100 border rounded-lg">
              {resources.map((r) => (
                <div key={r.id} className="p-2.5 flex items-center justify-between text-xs gap-2">
                  <div>
                    <span className="font-semibold">{r.name}</span>{" "}
                    <span className="text-slate-500">({r.section_kind})</span>
                    <div className="text-slate-500">Tags: {(r.field_tags || []).join(", ")}</div>
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => removeResource(r.id)}>
                    <Trash2 className="h-3.5 w-3.5 text-red-600" />
                  </Button>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
