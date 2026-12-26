"use client";

import { useState } from "react";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  Copy,
  ExternalLink,
  ImageIcon,
  Lightbulb,
  Link2,
  List,
  ListOrdered,
  Plus,
  Table2,
  Trash2,
  Type,
  Heading2,
  Heading3,
  Clock,
  FolderKanban,
  Microscope,
} from "lucide-react";
import { BlockType, StudioBlock } from "./types";

const BLOCK_CATALOG: { type: BlockType; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { type: "paragraph", label: "Paragraph", icon: Type },
  { type: "heading", label: "Heading", icon: Heading2 },
  { type: "subheading", label: "Subheading", icon: Heading3 },
  { type: "bullets", label: "Bullet list", icon: List },
  { type: "numbered", label: "Numbered list", icon: ListOrdered },
  { type: "table", label: "Dynamic table", icon: Table2 },
  { type: "project_card", label: "Project card", icon: FolderKanban },
  { type: "research_topic", label: "Research topic", icon: Microscope },
  { type: "timeline", label: "Timeline", icon: Clock },
  { type: "callout", label: "Callout box", icon: Lightbulb },
  { type: "link", label: "Link", icon: Link2 },
  { type: "image", label: "Image", icon: ImageIcon },
];

export function AddBlockMenu({ onAdd }: { onAdd: (type: BlockType) => void }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 rounded-xl border border-dashed border-slate-300 bg-slate-50/80 px-3 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:border-blue-400 hover:bg-blue-50 hover:text-blue-700"
      >
        <Plus className="h-3.5 w-3.5" />
        Add block
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-20" onClick={() => setOpen(false)} />
          <div className="absolute left-0 z-30 mt-2 w-56 rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl shadow-slate-900/10">
            <p className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Insert content block
            </p>
            <div className="grid grid-cols-1 gap-0.5">
              {BLOCK_CATALOG.map(({ type, label, icon: Icon }) => (
                <button
                  key={type}
                  type="button"
                  onClick={() => {
                    onAdd(type);
                    setOpen(false);
                  }}
                  className="flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-left text-xs font-medium text-slate-700 transition-colors hover:bg-blue-50 hover:text-blue-700"
                >
                  <Icon className="h-3.5 w-3.5 text-slate-400" />
                  {label}
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

const CALLOUT_STYLES: Record<string, string> = {
  blue: "border-blue-200 bg-blue-50/70 text-blue-900",
  amber: "border-amber-200 bg-amber-50/80 text-amber-900",
  emerald: "border-emerald-200 bg-emerald-50/80 text-emerald-900",
  slate: "border-slate-200 bg-slate-50 text-slate-800",
};

interface BlockEditorProps {
  block: StudioBlock;
  editable: boolean;
  isFirst: boolean;
  isLast: boolean;
  onUpdate: (patch: Partial<StudioBlock>) => void;
  onDelete: () => void;
  onDuplicate: () => void;
  onMove: (dir: -1 | 1) => void;
}

export function BlockEditor({
  block,
  editable,
  isFirst,
  isLast,
  onUpdate,
  onDelete,
  onDuplicate,
  onMove,
}: BlockEditorProps) {
  function renderContent() {
    if (block.type === "heading") {
      return editable ? (
        <input
          value={block.content}
          onChange={(e) => onUpdate({ content: e.target.value })}
          className="w-full bg-transparent text-xl font-bold tracking-tight text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 rounded-lg px-1 -mx-1"
          placeholder="Heading"
        />
      ) : (
        <h3 className="text-xl font-bold tracking-tight text-slate-900 break-after-avoid">{block.content}</h3>
      );
    }

    if (block.type === "subheading") {
      return editable ? (
        <input
          value={block.content}
          onChange={(e) => onUpdate({ content: e.target.value })}
          className="w-full bg-transparent text-sm font-semibold uppercase tracking-wide text-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500/20 rounded-lg px-1 -mx-1"
          placeholder="Subheading"
        />
      ) : (
        <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-700 pt-2 break-after-avoid">
          {block.content}
        </h4>
      );
    }

    if (block.type === "paragraph" || block.type === "richtext") {
      return editable ? (
        <textarea
          value={block.content}
          rows={Math.max(2, Math.ceil((block.content || "").length / 95))}
          onChange={(e) => onUpdate({ content: e.target.value })}
          className="w-full resize-y rounded-lg bg-transparent px-1 -mx-1 py-0.5 text-[14px] leading-relaxed text-slate-700 focus:bg-blue-50/30 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
          placeholder="Write content…"
        />
      ) : (
        <p className="text-[14px] leading-relaxed text-slate-700 whitespace-pre-wrap">{block.content}</p>
      );
    }

    if (block.type === "callout") {
      const tone = CALLOUT_STYLES[block.tone || "blue"] || CALLOUT_STYLES.blue;
      return (
        <div className={`rounded-xl border px-4 py-3 text-[13px] leading-relaxed break-inside-avoid ${tone}`}>
          <div className="flex items-start gap-2.5">
            {block.tone === "amber" ? (
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 opacity-80" />
            ) : (
              <Lightbulb className="h-4 w-4 mt-0.5 shrink-0 opacity-80" />
            )}
            {editable ? (
              <textarea
                value={block.content}
                rows={Math.max(1, Math.ceil((block.content || "").length / 80))}
                onChange={(e) => onUpdate({ content: e.target.value })}
                className="w-full resize-y bg-transparent focus:outline-none"
              />
            ) : (
              <span className="whitespace-pre-wrap">{block.content}</span>
            )}
          </div>
        </div>
      );
    }

    if (block.type === "bullets" || block.type === "numbered") {
      const items = block.items || [];
      const Tag = block.type === "numbered" ? "ol" : "ul";
      const listStyle = block.type === "numbered" ? "list-decimal" : "list-disc";
      return (
        <div className="space-y-1.5">
          <Tag className={`${listStyle} pl-5 space-y-1.5 text-[14px] text-slate-700 leading-relaxed`}>
            {items.map((item, idx) => (
              <li key={idx} className="group/li">
                {editable ? (
                  <div className="flex items-start gap-1.5">
                    <input
                      value={item}
                      onChange={(e) => {
                        const next = [...items];
                        next[idx] = e.target.value;
                        onUpdate({ items: next });
                      }}
                      className="flex-1 rounded bg-transparent px-1 -ml-1 focus:bg-blue-50/40 focus:outline-none focus:ring-1 focus:ring-blue-400/40"
                    />
                    <button
                      type="button"
                      onClick={() => onUpdate({ items: items.filter((_, i) => i !== idx) })}
                      className="opacity-0 group-hover/li:opacity-100 text-slate-400 hover:text-red-600 p-0.5"
                      aria-label="Remove item"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                ) : (
                  <span>{item}</span>
                )}
              </li>
            ))}
          </Tag>
          {editable && (
            <button
              type="button"
              onClick={() => onUpdate({ items: [...items, ""] })}
              className="ml-5 text-xs font-medium text-blue-600 hover:text-blue-700 inline-flex items-center gap-1"
            >
              <Plus className="h-3 w-3" /> Add item
            </button>
          )}
        </div>
      );
    }

    if (block.type === "table" && block.table) {
      const { headers, rows } = block.table;
      return (
        <div className="space-y-2 break-inside-avoid">
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="saas-table">
              <thead>
                <tr>
                  {headers.map((h, ci) => (
                    <th key={ci}>
                      {editable ? (
                        <div className="flex items-center gap-1">
                          <input
                            value={h}
                            onChange={(e) => {
                              const nh = [...headers];
                              nh[ci] = e.target.value;
                              onUpdate({ table: { headers: nh, rows } });
                            }}
                            className="w-full min-w-[90px] bg-transparent font-semibold uppercase text-[11px] focus:outline-none"
                          />
                          {headers.length > 1 && (
                            <button
                              type="button"
                              onClick={() => {
                                const nh = headers.filter((_, i) => i !== ci);
                                const nr = rows.map((r) => r.filter((_, i) => i !== ci));
                                onUpdate({ table: { headers: nh, rows: nr } });
                              }}
                              className="text-slate-300 hover:text-red-600"
                              aria-label="Remove column"
                            >
                              ×
                            </button>
                          )}
                        </div>
                      ) : (
                        h
                      )}
                    </th>
                  ))}
                  {editable && <th className="w-8" />}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, ri) => (
                  <tr key={ri} className="break-inside-avoid">
                    {headers.map((_, ci) => {
                      const cell = row[ci] ?? "";
                      const isUrl = !editable && /^https?:\/\//i.test(cell.trim());
                      return (
                        <td key={ci} className="text-xs leading-relaxed">
                          {editable ? (
                            <textarea
                              value={cell}
                              rows={Math.max(1, Math.ceil(cell.length / 28))}
                              onChange={(e) => {
                                const nr = rows.map((r, rIdx) =>
                                  rIdx === ri ? r.map((v, cIdx) => (cIdx === ci ? e.target.value : v)) : r
                                );
                                onUpdate({ table: { headers, rows: nr } });
                              }}
                              className="w-full min-w-[90px] resize-none bg-transparent text-xs focus:bg-blue-50/40 focus:outline-none rounded px-1 -mx-1"
                            />
                          ) : isUrl ? (
                            <a
                              href={cell.trim()}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-blue-600 hover:underline font-medium"
                            >
                              Link <ExternalLink className="h-3 w-3" />
                            </a>
                          ) : (
                            cell || <span className="text-slate-300">—</span>
                          )}
                        </td>
                      );
                    })}
                    {editable && (
                      <td className="w-8 text-center">
                        <button
                          type="button"
                          onClick={() => onUpdate({ table: { headers, rows: rows.filter((_, i) => i !== ri) } })}
                          className="text-slate-300 hover:text-red-600"
                          aria-label="Delete row"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {editable && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() =>
                  onUpdate({ table: { headers, rows: [...rows, headers.map(() => "")] } })
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-blue-50 hover:text-blue-700 hover:border-blue-200"
              >
                <Plus className="h-3 w-3" /> Add row
              </button>
              <button
                type="button"
                onClick={() =>
                  onUpdate({
                    table: {
                      headers: [...headers, `Column ${headers.length + 1}`],
                      rows: rows.map((r) => [...r, ""]),
                    },
                  })
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-blue-50 hover:text-blue-700 hover:border-blue-200"
              >
                <Plus className="h-3 w-3" /> Add column
              </button>
            </div>
          )}
        </div>
      );
    }

    if (block.type === "project_card" && block.project) {
      const p = block.project;
      return (
        <div className="rounded-xl border border-slate-200 bg-gradient-to-br from-white to-slate-50/70 p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] break-inside-avoid space-y-2">
          {editable ? (
            <>
              <input
                value={p.title}
                onChange={(e) => onUpdate({ project: { ...p, title: e.target.value } })}
                className="w-full bg-transparent text-sm font-semibold text-slate-900 focus:outline-none"
                placeholder="Project title"
              />
              <textarea
                value={p.description}
                rows={2}
                onChange={(e) => onUpdate({ project: { ...p, description: e.target.value } })}
                className="w-full resize-y bg-transparent text-xs text-slate-600 focus:outline-none"
                placeholder="Description"
              />
              <div className="grid sm:grid-cols-2 gap-2 pt-1 border-t border-slate-100">
                <input
                  value={p.impact}
                  onChange={(e) => onUpdate({ project: { ...p, impact: e.target.value } })}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                  placeholder="Impact / outcome"
                />
                <input
                  value={p.howToPublicize}
                  onChange={(e) => onUpdate({ project: { ...p, howToPublicize: e.target.value } })}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                  placeholder="How to publicize"
                />
              </div>
            </>
          ) : (
            <>
              <h4 className="text-sm font-semibold text-slate-900">{p.title}</h4>
              {p.description && <p className="text-xs leading-relaxed text-slate-600">{p.description}</p>}
              {(p.impact || p.howToPublicize) && (
                <div className="grid sm:grid-cols-2 gap-3 pt-2 border-t border-slate-100 text-xs">
                  {p.impact && (
                    <div>
                      <span className="font-semibold text-slate-500 uppercase text-[10px] tracking-wider">Impact</span>
                      <p className="text-slate-700 mt-0.5">{p.impact}</p>
                    </div>
                  )}
                  {p.howToPublicize && (
                    <div>
                      <span className="font-semibold text-slate-500 uppercase text-[10px] tracking-wider">How to publicize</span>
                      <p className="text-slate-700 mt-0.5">{p.howToPublicize}</p>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      );
    }

    if (block.type === "research_topic" && block.research) {
      const r = block.research;
      return (
        <div className="rounded-xl border border-blue-100 bg-blue-50/40 p-4 break-inside-avoid space-y-1.5">
          {editable ? (
            <>
              <input
                value={r.area}
                onChange={(e) => onUpdate({ research: { ...r, area: e.target.value } })}
                className="w-full bg-transparent text-[11px] font-semibold uppercase tracking-wider text-blue-700 focus:outline-none"
                placeholder="Research area"
              />
              <textarea
                value={r.topics}
                rows={2}
                onChange={(e) => onUpdate({ research: { ...r, topics: e.target.value } })}
                className="w-full bg-transparent text-sm font-medium text-slate-900 focus:outline-none"
                placeholder="Suggested topics"
              />
              <input
                value={r.whyItStandsOut}
                onChange={(e) => onUpdate({ research: { ...r, whyItStandsOut: e.target.value } })}
                className="w-full bg-transparent text-xs text-slate-600 focus:outline-none"
                placeholder="Why it stands out"
              />
            </>
          ) : (
            <>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-blue-700">{r.area}</p>
              <p className="text-sm font-medium text-slate-900">{r.topics}</p>
              {r.whyItStandsOut && <p className="text-xs text-slate-600">{r.whyItStandsOut}</p>}
            </>
          )}
        </div>
      );
    }

    if (block.type === "timeline" && block.timeline) {
      const items = block.timeline;
      return (
        <div className="space-y-3 border-l-2 border-blue-200 pl-4 ml-1 break-inside-avoid">
          {items.map((m, idx) => (
            <div key={idx} className="relative">
              <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-blue-600 ring-4 ring-white" />
              {editable ? (
                <div className="space-y-1 rounded-xl border border-slate-200 bg-white p-3">
                  <div className="flex gap-2">
                    <input
                      value={m.period}
                      onChange={(e) => {
                        const next = [...items];
                        next[idx] = { ...m, period: e.target.value };
                        onUpdate({ timeline: next });
                      }}
                      className="w-32 text-xs font-semibold text-blue-700 bg-blue-50 rounded px-2 py-0.5"
                    />
                    <input
                      value={m.title}
                      onChange={(e) => {
                        const next = [...items];
                        next[idx] = { ...m, title: e.target.value };
                        onUpdate({ timeline: next });
                      }}
                      className="flex-1 text-xs font-semibold text-slate-900 bg-transparent focus:outline-none"
                      placeholder="Milestone title"
                    />
                    <button
                      type="button"
                      onClick={() => onUpdate({ timeline: items.filter((_, i) => i !== idx) })}
                      className="text-slate-300 hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <textarea
                    value={m.detail}
                    rows={2}
                    onChange={(e) => {
                      const next = [...items];
                      next[idx] = { ...m, detail: e.target.value };
                      onUpdate({ timeline: next });
                    }}
                    className="w-full text-xs text-slate-600 bg-transparent focus:outline-none resize-none"
                  />
                </div>
              ) : (
                <div>
                  <span className="inline-block rounded-md bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                    {m.period}
                  </span>
                  {m.title && <h4 className="text-sm font-semibold text-slate-900 mt-1">{m.title}</h4>}
                  {m.detail && <p className="text-xs leading-relaxed text-slate-600 mt-0.5">{m.detail}</p>}
                </div>
              )}
            </div>
          ))}
          {editable && (
            <button
              type="button"
              onClick={() =>
                onUpdate({ timeline: [...items, { period: "Next Month", title: "Milestone", detail: "" }] })
              }
              className="text-xs font-medium text-blue-600 hover:text-blue-700 inline-flex items-center gap-1"
            >
              <Plus className="h-3 w-3" /> Add milestone
            </button>
          )}
        </div>
      );
    }

    if (block.type === "link") {
      return editable ? (
        <div className="flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-slate-50 p-2.5">
          <input
            value={block.content}
            onChange={(e) => onUpdate({ content: e.target.value })}
            className="flex-1 min-w-[140px] rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
            placeholder="Link label"
          />
          <input
            value={block.url || ""}
            onChange={(e) => onUpdate({ url: e.target.value })}
            className="flex-[2] min-w-[180px] rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
            placeholder="https://example.com"
          />
        </div>
      ) : (
        <a
          href={block.url && /^https?:\/\//i.test(block.url) ? block.url : "#"}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-600 hover:underline"
        >
          <ExternalLink className="h-3.5 w-3.5" />
          {block.content || block.url}
        </a>
      );
    }

    if (block.type === "image") {
      return (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-2 break-inside-avoid">
          {editable && (
            <div className="flex flex-wrap gap-2">
              <input
                value={block.url || ""}
                onChange={(e) => onUpdate({ url: e.target.value })}
                className="flex-1 min-w-[180px] rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                placeholder="Image URL (https://…)"
              />
              <input
                value={block.alt || ""}
                onChange={(e) => onUpdate({ alt: e.target.value })}
                className="flex-1 min-w-[140px] rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                placeholder="Caption / alt text"
              />
            </div>
          )}
          {block.url && /^https?:\/\//i.test(block.url) ? (
            <figure>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={block.url} alt={block.alt || "Report image"} className="max-h-72 rounded-lg object-contain mx-auto" />
              {block.alt && <figcaption className="mt-1.5 text-center text-xs text-slate-500">{block.alt}</figcaption>}
            </figure>
          ) : (
            <div className="flex items-center justify-center gap-2 py-6 text-xs text-slate-400">
              <ImageIcon className="h-4 w-4" /> Paste an HTTPS image URL above
            </div>
          )}
        </div>
      );
    }

    return null;
  }

  return (
    <div
      className={`group/blk relative rounded-xl transition-all ${
        editable ? "hover:ring-1 hover:ring-blue-200/80 hover:bg-slate-50/40 px-2.5 py-1.5 -mx-2.5" : "py-1"
      }`}
    >
      {editable && (
        <div className="absolute -top-3 right-2 z-10 flex items-center gap-0.5 rounded-lg border border-slate-200 bg-white px-1 py-0.5 shadow-sm opacity-0 transition-opacity group-hover/blk:opacity-100">
          <button
            type="button"
            disabled={isFirst}
            onClick={() => onMove(-1)}
            className="p-1 text-slate-500 hover:text-slate-900 disabled:opacity-30"
            title="Move up"
          >
            <ArrowUp className="h-3 w-3" />
          </button>
          <button
            type="button"
            disabled={isLast}
            onClick={() => onMove(1)}
            className="p-1 text-slate-500 hover:text-slate-900 disabled:opacity-30"
            title="Move down"
          >
            <ArrowDown className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={onDuplicate}
            className="p-1 text-slate-500 hover:text-blue-600"
            title="Duplicate block"
          >
            <Copy className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={onDelete}
            className="p-1 text-slate-500 hover:text-red-600"
            title="Delete block"
          >
            <Trash2 className="h-3 w-3" />
          </button>
        </div>
      )}
      {renderContent()}
    </div>
  );
}
