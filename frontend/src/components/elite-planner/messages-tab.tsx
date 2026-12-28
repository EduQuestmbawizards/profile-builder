"use client";

import { useEffect, useRef, useState } from "react";
import { Download, Loader2, Paperclip, Send, ShieldCheck, User, X } from "lucide-react";
import { Button } from "@/components/ui/button";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface MessageAttachment {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  url: string;
}

export interface PlannerMessage {
  id: string;
  student_id: string;
  sender_id: string;
  sender_name: string;
  sender_role: "student" | "admin" | "counsellor";
  body: string;
  attachments: MessageAttachment[];
  created_at: string;
}

function formatBytes(bytes: number): string {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDateTime(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function MessagesTab({
  studentId,
  token,
}: {
  studentId: string;
  token: string;
}) {
  const [messages, setMessages] = useState<PlannerMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [body, setBody] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  async function loadMessages() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API}/api/students/${studentId}/planner/messages`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || `Failed to load messages (${res.status})`);
      }
      const data = (await res.json()) as PlannerMessage[];
      setMessages(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load messages");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (studentId && token) loadMessages();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [studentId, token]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    if (!body.trim() && files.length === 0) return;
    setSending(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("body", body.trim());
      for (const f of files) fd.append("files", f);
      const res = await fetch(`${API}/api/students/${studentId}/planner/messages`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: fd,
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || `Failed to send message (${res.status})`);
      }
      const created = (await res.json()) as PlannerMessage;
      setMessages((prev) => [...prev, created]);
      setBody("");
      setFiles([]);
      if (fileRef.current) fileRef.current.value = "";
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to send message");
    } finally {
      setSending(false);
    }
  }

  async function handleDownload(att: MessageAttachment) {
    try {
      const res = await fetch(`${API}${att.url}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Download failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = att.filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to download attachment");
    }
  }

  return (
    <div className="space-y-4">
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="max-h-[460px] overflow-y-auto space-y-3 rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4">
        {loading ? (
          <div className="flex items-center justify-center py-10 text-sm text-slate-500 gap-2">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading messages…
          </div>
        ) : messages.length === 0 ? (
          <div className="py-10 text-center text-sm text-slate-500">
            No messages yet. Start a conversation with your counsellor or Administration below.
          </div>
        ) : (
          messages.map((m) => {
            const isAdmin = m.sender_role === "admin";
            const isCounsellor = m.sender_role === "counsellor";
            return (
              <div
                key={m.id}
                className={`rounded-xl border p-3.5 shadow-sm ${
                  isAdmin
                    ? "border-teal-200 bg-[#f0fdfa]"
                    : isCounsellor
                    ? "border-indigo-200 bg-indigo-50/50"
                    : "border-slate-200 bg-white"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                  <div className="flex items-center gap-2">
                    {isAdmin ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#1B365D] px-2.5 py-0.5 text-[11px] font-bold text-white">
                        <ShieldCheck className="h-3 w-3" /> Administration
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs font-bold text-[#0f172a]">
                        <User className="h-3.5 w-3.5 text-[#0D7377]" /> {m.sender_name}
                        {isCounsellor && (
                          <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold text-indigo-800">
                            Counsellor
                          </span>
                        )}
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-slate-500">{formatDateTime(m.created_at)}</span>
                </div>

                {m.body && (
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-[#1e293b]">{m.body}</p>
                )}

                {m.attachments && m.attachments.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-2">
                    {m.attachments.map((att) => (
                      <button
                        key={att.id}
                        type="button"
                        onClick={() => handleDownload(att)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-[#1B365D] hover:bg-slate-50"
                      >
                        <Download className="h-3.5 w-3.5 text-[#0D7377]" />
                        <span>{att.filename}</span>
                        <span className="text-[10px] text-slate-400">({formatBytes(att.size_bytes)})</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            );
          })
        )}
        <div ref={endRef} />
      </div>

      <form onSubmit={handleSend} className="space-y-3 rounded-xl border border-[#e2e8f0] bg-white p-4">
        <textarea
          rows={3}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          placeholder="Write a message, question, or update…"
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#0D7377] focus:outline-none"
        />

        {files.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {files.map((f, idx) => (
              <span
                key={`${f.name}-${idx}`}
                className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700"
              >
                <Paperclip className="h-3 w-3" />
                {f.name} ({formatBytes(f.size)})
                <button
                  type="button"
                  aria-label={`Remove ${f.name}`}
                  onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                  className="text-slate-500 hover:text-red-600"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <input
              ref={fileRef}
              type="file"
              multiple
              accept=".pdf,.png,.jpg,.jpeg,.webp,.txt,.csv,.doc,.docx,.xlsx"
              className="hidden"
              onChange={(e) => {
                const picked = Array.from(e.target.files || []);
                if (picked.length > 0) setFiles((prev) => [...prev, ...picked]);
              }}
            />
            <Button type="button" size="sm" variant="outline" onClick={() => fileRef.current?.click()}>
              <Paperclip className="h-3.5 w-3.5" /> Attach files
            </Button>
          </div>
          <Button
            type="submit"
            size="sm"
            disabled={sending || (!body.trim() && files.length === 0)}
            className="bg-[#0D7377] text-white hover:bg-[#0f766e]"
          >
            {sending ? (
              <><Loader2 className="h-3.5 w-3.5 animate-spin" /> Sending…</>
            ) : (
              <><Send className="h-3.5 w-3.5" /> Send Message</>
            )}
          </Button>
        </div>
      </form>
    </div>
  );
}
