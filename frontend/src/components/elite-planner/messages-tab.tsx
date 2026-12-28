"use client";

import { useEffect, useRef, useState } from "react";
import { CheckCheck, Download, Loader2, Paperclip, Send, ShieldCheck, X } from "lucide-react";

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

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

function formatDayLabel(iso: string): string {
  try {
    const d = new Date(iso);
    const today = new Date();
    const sameDay = (a: Date, b: Date) =>
      a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
    if (sameDay(d, today)) return "Today";
    const yest = new Date(today);
    yest.setDate(today.getDate() - 1);
    if (sameDay(d, yest)) return "Yesterday";
    return d.toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
  } catch {
    return "";
  }
}

export function MessagesTab({
  studentId,
  token,
  currentUserId,
}: {
  studentId: string;
  token: string;
  currentUserId?: string;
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

  async function handleSend(e?: React.FormEvent) {
    e?.preventDefault();
    if ((!body.trim() && files.length === 0) || sending) return;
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

  let lastDay = "";

  return (
    <div className="overflow-hidden rounded-2xl border border-[#d1d7db] bg-white shadow-sm">
      {/* Chat Header */}
      <div className="flex items-center justify-between bg-[#0f172a] px-4 py-3 text-white">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#0D7377] text-xs font-bold">
            EQ
          </div>
          <div>
            <div className="text-sm font-bold leading-tight">EduQuest Messages</div>
            <div className="text-[11px] text-teal-200">Student &amp; Administration • Attachments enabled</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => loadMessages()}
          className="rounded-lg bg-white/10 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-white/20"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div className="border-b border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {/* WhatsApp-style scrollable chat canvas */}
      <div
        className="h-[440px] overflow-y-auto px-3 py-4 sm:px-5 space-y-2"
        style={{
          backgroundColor: "#efeae2",
          backgroundImage:
            "radial-gradient(rgba(15,23,42,0.04) 1px, transparent 1px)",
          backgroundSize: "18px 18px",
        }}
      >
        {loading ? (
          <div className="flex h-full items-center justify-center gap-2 text-sm text-slate-600">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading chat…
          </div>
        ) : messages.length === 0 ? (
          <div className="flex h-full items-center justify-center">
            <div className="rounded-xl bg-[#fef3c7]/90 px-4 py-2 text-center text-xs text-amber-900 shadow-sm">
              No messages yet. Send a message or attach a file below to start the chat.
            </div>
          </div>
        ) : (
          messages.map((m) => {
            const isAdmin = m.sender_role === "admin";
            const isCounsellor = m.sender_role === "counsellor";
            const isMine = currentUserId
              ? m.sender_id === currentUserId
              : m.sender_role === "student";
            const dayLabel = formatDayLabel(m.created_at);
            const showDay = dayLabel && dayLabel !== lastDay;
            if (showDay) lastDay = dayLabel;

            return (
              <div key={m.id}>
                {showDay && (
                  <div className="my-3 flex justify-center">
                    <span className="rounded-full bg-white/90 px-3 py-0.5 text-[11px] font-medium text-slate-600 shadow-sm">
                      {dayLabel}
                    </span>
                  </div>
                )}

                <div className={`flex ${isMine ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`relative max-w-[82%] sm:max-w-[70%] rounded-2xl px-3.5 py-2 shadow-sm ${
                      isMine
                        ? "rounded-tr-sm bg-[#d9fdd3] text-[#111b21]"
                        : "rounded-tl-sm bg-white text-[#111b21]"
                    }`}
                  >
                    {/* Sender label inside bubble */}
                    <div className="mb-1 flex items-center gap-1.5">
                      {isAdmin ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#1B365D] px-2 py-0.5 text-[10px] font-bold text-white">
                          <ShieldCheck className="h-2.5 w-2.5" /> Administration
                        </span>
                      ) : (
                        <span className={`text-[11px] font-bold ${isMine ? "text-[#0f766e]" : "text-[#1B365D]"}`}>
                          {m.sender_name}
                          {isCounsellor && (
                            <span className="ml-1 rounded-full bg-indigo-100 px-1.5 py-0.5 text-[9px] font-semibold text-indigo-800">
                              Counsellor
                            </span>
                          )}
                        </span>
                      )}
                    </div>

                    {m.body && (
                      <p className="whitespace-pre-wrap break-words text-[13.5px] leading-relaxed">
                        {m.body}
                      </p>
                    )}

                    {m.attachments && m.attachments.length > 0 && (
                      <div className="mt-2 space-y-1.5">
                        {m.attachments.map((att) => (
                          <button
                            key={att.id}
                            type="button"
                            onClick={() => handleDownload(att)}
                            className={`flex w-full items-center gap-2 rounded-lg border px-2.5 py-2 text-left text-xs transition ${
                              isMine
                                ? "border-[#b7e4b0] bg-[#c8f5c0]/70 hover:bg-[#baf0b1]"
                                : "border-slate-200 bg-slate-50 hover:bg-slate-100"
                            }`}
                          >
                            <Download className="h-4 w-4 shrink-0 text-[#0D7377]" />
                            <div className="min-w-0 flex-1">
                              <div className="truncate font-semibold text-[#0f172a]">{att.filename}</div>
                              <div className="text-[10px] text-slate-500">{formatBytes(att.size_bytes)}</div>
                            </div>
                          </button>
                        ))}
                      </div>
                    )}

                    {/* Time + checkmarks */}
                    <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-slate-500">
                      <span>{formatTime(m.created_at)}</span>
                      {isMine && <CheckCheck className="h-3.5 w-3.5 text-[#53bdeb]" />}
                    </div>
                  </div>
                </div>
              </div>
            );
          })
        )}
        <div ref={endRef} />
      </div>

      {/* Selected file previews above input bar */}
      {files.length > 0 && (
        <div className="flex flex-wrap gap-2 border-t border-slate-200 bg-[#f0f2f5] px-4 py-2">
          {files.map((f, idx) => (
            <span
              key={`${f.name}-${idx}`}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-700"
            >
              <Paperclip className="h-3 w-3 text-[#0D7377]" />
              <span className="max-w-[160px] truncate">{f.name}</span>
              <span className="text-[10px] text-slate-400">({formatBytes(f.size)})</span>
              <button
                type="button"
                aria-label={`Remove ${f.name}`}
                onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                className="text-slate-400 hover:text-red-600"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      )}

      {/* WhatsApp-style bottom composer bar */}
      <form
        onSubmit={handleSend}
        className="flex items-end gap-2 border-t border-slate-200 bg-[#f0f2f5] px-3 py-2.5 sm:px-4"
      >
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
        <button
          type="button"
          title="Attach files"
          onClick={() => fileRef.current?.click()}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-slate-600 hover:bg-slate-200"
        >
          <Paperclip className="h-5 w-5" />
        </button>

        <textarea
          rows={1}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSend();
            }
          }}
          placeholder="Type a message (Enter to send, Shift+Enter for new line)"
          className="max-h-28 min-h-[40px] flex-1 resize-none rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-[#111b21] focus:border-[#0D7377] focus:outline-none"
        />

        <button
          type="submit"
          title="Send message"
          disabled={sending || (!body.trim() && files.length === 0)}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#0D7377] text-white shadow-sm hover:bg-[#0f766e] disabled:opacity-40"
        >
          {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
        </button>
      </form>
    </div>
  );
}
