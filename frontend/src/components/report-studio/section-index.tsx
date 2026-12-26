"use client";

import { useMemo, useState } from "react";
import {
  Copy,
  Eye,
  EyeOff,
  GripVertical,
  Plus,
  Search,
  SeparatorHorizontal,
  Trash2,
  X,
} from "lucide-react";
import { StudioSection } from "./types";

interface SectionIndexProps {
  sections: StudioSection[];
  activeSectionId: string;
  editable: boolean;
  onJump: (id: string) => void;
  onAddSection: (afterId?: string, level?: 1 | 2) => void;
  onRename: (id: string, title: string) => void;
  onDuplicate: (id: string) => void;
  onDelete: (id: string) => void;
  onReorder: (fromId: string, toId: string) => void;
  onTogglePdf: (id: string) => void;
  onTogglePageBreak: (id: string) => void;
  onClose?: () => void;
}

export function SectionIndex({
  sections,
  activeSectionId,
  editable,
  onJump,
  onAddSection,
  onRename,
  onDuplicate,
  onDelete,
  onReorder,
  onTogglePdf,
  onTogglePageBreak,
  onClose,
}: SectionIndexProps) {
  const [query, setQuery] = useState("");
  const [dragId, setDragId] = useState<string | null>(null);
  const [overId, setOverId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");

  const numbered = useMemo(() => {
    let major = 0;
    let minor = 0;
    return sections.map((s) => {
      if (s.level === 2) {
        minor += 1;
        return { sec: s, num: `${major || 1}.${minor}` };
      }
      major += 1;
      minor = 0;
      return { sec: s, num: `${major}` };
    });
  }, [sections]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return numbered;
    return numbered.filter(
      ({ sec, num }) => sec.title.toLowerCase().includes(q) || num.includes(q)
    );
  }, [numbered, query]);

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Report Index</h2>
          <p className="text-[11px] text-slate-500">
            {sections.length} sections · {sections.filter((s) => s.includeInPdf).length} in PDF
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Close index"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      <div className="p-3 border-b border-slate-100">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search sections…"
            className="h-9 w-full rounded-xl border border-slate-200 bg-slate-50 pl-8 pr-3 text-xs text-slate-800 placeholder:text-slate-400 focus:bg-white focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-2 py-2 space-y-0.5">
        {filtered.length === 0 ? (
          <p className="px-3 py-8 text-center text-xs text-slate-400">No sections match &ldquo;{query}&rdquo;.</p>
        ) : (
          filtered.map(({ sec, num }) => {
            const isActive = sec.id === activeSectionId;
            const isOver = overId === sec.id && dragId !== sec.id;
            return (
              <div
                key={sec.id}
                draggable={editable}
                onDragStart={() => setDragId(sec.id)}
                onDragOver={(e) => {
                  e.preventDefault();
                  setOverId(sec.id);
                }}
                onDragLeave={() => setOverId((cur) => (cur === sec.id ? null : cur))}
                onDrop={(e) => {
                  e.preventDefault();
                  if (dragId && dragId !== sec.id) onReorder(dragId, sec.id);
                  setDragId(null);
                  setOverId(null);
                }}
                onDragEnd={() => {
                  setDragId(null);
                  setOverId(null);
                }}
                className={`group flex items-center gap-1.5 rounded-xl px-2 py-2 text-xs transition-all ${
                  sec.level === 2 ? "pl-6" : ""
                } ${
                  isOver
                    ? "ring-2 ring-blue-400 bg-blue-50"
                    : isActive
                    ? "bg-blue-50 text-blue-700 font-semibold ring-1 ring-inset ring-blue-100"
                    : "text-slate-700 hover:bg-slate-100/80"
                }`}
              >
                {editable && (
                  <GripVertical className="h-3.5 w-3.5 shrink-0 cursor-grab text-slate-300 group-hover:text-slate-500" />
                )}

                <span
                  className={`min-w-[24px] shrink-0 text-[11px] font-mono ${
                    isActive ? "text-blue-600 font-semibold" : "text-slate-400"
                  }`}
                >
                  {num}
                </span>

                {editingId === sec.id ? (
                  <input
                    autoFocus
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    onBlur={() => {
                      if (editTitle.trim()) onRename(sec.id, editTitle.trim());
                      setEditingId(null);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        if (editTitle.trim()) onRename(sec.id, editTitle.trim());
                        setEditingId(null);
                      } else if (e.key === "Escape") {
                        setEditingId(null);
                      }
                    }}
                    className="flex-1 min-w-0 rounded border border-blue-400 bg-white px-1.5 py-0.5 text-xs focus:outline-none"
                  />
                ) : (
                  <button
                    type="button"
                    onClick={() => onJump(sec.id)}
                    onDoubleClick={() => {
                      if (!editable) return;
                      setEditingId(sec.id);
                      setEditTitle(sec.title);
                    }}
                    className="flex-1 min-w-0 truncate text-left"
                    title={sec.title}
                  >
                    {sec.title}
                  </button>
                )}

                <div className="flex items-center gap-0.5 shrink-0 opacity-70 group-hover:opacity-100">
                  <button
                    type="button"
                    onClick={() => onTogglePdf(sec.id)}
                    className={`rounded p-1 ${
                      sec.includeInPdf ? "text-slate-400 hover:text-blue-600" : "text-amber-600 bg-amber-50"
                    }`}
                    title={sec.includeInPdf ? "Visible in PDF (click to hide)" : "Hidden from PDF (click to show)"}
                  >
                    {sec.includeInPdf ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
                  </button>
                  {editable && (
                    <>
                      <button
                        type="button"
                        onClick={() => onTogglePageBreak(sec.id)}
                        className={`rounded p-1 ${
                          sec.pageBreakBefore ? "text-blue-600 bg-blue-50" : "text-slate-400 hover:text-slate-700"
                        }`}
                        title={sec.pageBreakBefore ? "Page break before enabled" : "Add page break before"}
                      >
                        <SeparatorHorizontal className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDuplicate(sec.id)}
                        className="rounded p-1 text-slate-400 hover:text-blue-600"
                        title="Duplicate section"
                      >
                        <Copy className="h-3 w-3" />
                      </button>
                      {sections.length > 1 && (
                        <button
                          type="button"
                          onClick={() => onDelete(sec.id)}
                          className="rounded p-1 text-slate-400 hover:text-red-600"
                          title="Delete section"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>

      {editable && (
        <div className="border-t border-slate-200 p-3 flex gap-2">
          <button
            type="button"
            onClick={() => onAddSection(activeSectionId, 1)}
            className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2 text-xs font-medium text-white shadow-sm hover:bg-blue-700"
          >
            <Plus className="h-3.5 w-3.5" /> Add section
          </button>
          <button
            type="button"
            onClick={() => onAddSection(activeSectionId, 2)}
            className="inline-flex items-center justify-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" /> Sub
          </button>
        </div>
      )}
    </div>
  );
}
