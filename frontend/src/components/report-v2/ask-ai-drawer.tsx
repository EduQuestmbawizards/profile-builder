"use client";

import { useState } from "react";
import { MessageSquare, Send, X, PlusCircle } from "lucide-react";
import { askScopedReportPointStream, studentApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SourceLink } from "./badges";

export interface AskAIScope {
  section_id: string;
  section_title: string;
  item_id?: string;
  point_title: string;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources?: string[];
}

export function AskAIButton({
  onClick,
  label = "Ask AI",
}: {
  onClick: () => void;
  label?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2 py-1 text-xs font-medium text-blue-800 hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
      aria-label={`Ask AI about ${label}`}
    >
      <MessageSquare className="h-3 w-3" />
      {label}
    </button>
  );
}

const QUICK_REPLIES = [
  "Explain in simple words",
  "Make a plan for this",
  "Is this right for my profile?",
];

export function AskAIDrawer({
  open,
  onClose,
  scope,
  accessToken,
  studentId,
  reportId,
  isCounsellor = false,
}: {
  open: boolean;
  onClose: () => void;
  scope: AskAIScope | null;
  accessToken: string;
  studentId: string;
  reportId: string;
  isCounsellor?: boolean;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [threadId, setThreadId] = useState<string | undefined>(undefined);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [stepMsg, setStepMsg] = useState<string | null>(null);
  const [roadmapAdded, setRoadmapAdded] = useState(false);

  if (!open || !scope) return null;

  async function sendQuestion(text: string) {
    const q = text.trim();
    if (!q || !scope || loading) return;
    setMessages((prev) => [...prev, { role: "user", content: q }]);
    setInput("");
    setLoading(true);
    setStepMsg("Searching report context...");
    try {
      const res = await askScopedReportPointStream(
        accessToken,
        studentId,
        reportId,
        {
          scope: {
            section_id: scope.section_id,
            item_id: scope.item_id || "",
            point_title: scope.point_title,
          },
          message: q,
          thread_id: threadId,
        },
        (step) => setStepMsg(step)
      );
      setThreadId(res.thread_id);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: res.answer, sources: res.sources || [] },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: err instanceof Error ? err.message : "Unable to answer right now. Please retry.",
        },
      ]);
    } finally {
      setLoading(false);
      setStepMsg(null);
    }
  }

  async function handleAddToRoadmap() {
    if (!scope || isCounsellor) return;
    try {
      await studentApi.createRoadmapTask(accessToken, studentId, {
        title: `${scope.section_title}: ${scope.point_title}`.slice(0, 220),
        status: "todo",
      });
      setRoadmapAdded(true);
    } catch {
      // ignore
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/30"
      role="dialog"
      aria-modal="true"
      aria-label="Ask AI Advisor"
    >
      <div className="w-full max-w-md bg-white h-full shadow-2xl flex flex-col border-l border-slate-200">
        <div className="p-4 border-b border-slate-200 flex items-start justify-between gap-2 bg-slate-50">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-teal-700">
              Ask AI · Scoped Advisor
            </div>
            <div className="mt-1 inline-flex items-center rounded-full bg-blue-100 text-blue-900 px-2.5 py-0.5 text-xs font-medium">
              {scope.section_title} &gt; {scope.point_title}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-500 hover:bg-slate-200"
            aria-label="Close Ask AI drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {messages.length === 0 && (
            <div className="text-xs text-slate-500 bg-slate-50 rounded-lg p-3 border border-slate-200">
              Ask anything about <strong>{scope.point_title}</strong>. Verified dates, fees, and links come strictly from
              fetched official sources.
            </div>
          )}
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`rounded-lg p-3 text-sm ${
                m.role === "user"
                  ? "bg-blue-900 text-white ml-8"
                  : "bg-slate-100 text-slate-900 mr-4 border border-slate-200"
              }`}
            >
              <div className="whitespace-pre-wrap">{m.content}</div>
              {m.sources && m.sources.length > 0 && (
                <div className="mt-2 pt-2 border-t border-slate-200 flex flex-wrap gap-2">
                  {m.sources.map((s, i) => (
                    <SourceLink key={i} url={s} label={`Source ${i + 1}`} />
                  ))}
                </div>
              )}
            </div>
          ))}
          {loading && (
            <div className="text-xs text-slate-500 animate-pulse">{stepMsg || "Thinking..."}</div>
          )}
        </div>

        <div className="p-3 border-t border-slate-200 space-y-2 bg-white">
          <div className="flex flex-wrap gap-1.5">
            {QUICK_REPLIES.map((qr) => (
              <button
                key={qr}
                type="button"
                disabled={loading}
                onClick={() => sendQuestion(qr)}
                className="text-xs rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 hover:bg-slate-100 text-slate-700"
              >
                {qr}
              </button>
            ))}
            {!isCounsellor && (
              <button
                type="button"
                onClick={handleAddToRoadmap}
                disabled={roadmapAdded}
                className="inline-flex items-center gap-1 text-xs rounded-full border border-teal-200 bg-teal-50 px-2.5 py-1 hover:bg-teal-100 text-teal-800"
              >
                <PlusCircle className="h-3 w-3" />
                {roadmapAdded ? "Added to Roadmap" : "Add to roadmap"}
              </button>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion(input);
            }}
            className="flex gap-2"
          >
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question about this point..."
              aria-label="Ask AI question"
              disabled={loading}
            />
            <Button type="submit" disabled={loading || !input.trim()} size="sm">
              <Send className="h-4 w-4" />
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}
