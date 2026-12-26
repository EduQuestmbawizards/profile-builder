"use client";

import { useEffect, useMemo, useState } from "react";
import { Check, Pencil, Plus, RefreshCw, RotateCcw, Trash2, X } from "lucide-react";
import { StudentProfileData, StudentReportData, reportV2Api } from "@/lib/api";
import { CdsPanel } from "@/components/cds-panel";
import { AskAIButton, AskAIDrawer, AskAIScope } from "@/components/report-v2/ask-ai-drawer";
import { Button } from "@/components/ui/button";
import {
  CoverSheet,
  EduQuestSheet,
  HighlightNote,
  PdfTable,
  TriangleDiagram,
  VerifiedItemsTable,
  YellowTimeline,
} from "./eduquest-parts";
import {
  ReportSectionEntry,
  cellText,
  cleanText,
  extractStudentMeta,
  filterJournalsOnly,
  friendlyLabel,
  isValidHttpsUrl,
} from "./report-utils";

const EDITS_STORAGE_PREFIX = "eduquest_manual_edits_";
const CUSTOM_SECTIONS_PREFIX = "eduquest_custom_sections_";

interface CustomSectionData {
  id: string;
  title: string;
  intro: string;
  bullets: string[];
  important_note: string;
  rows: { col1: string; col2: string; col3: string }[];
  headers: [string, string, string];
}

function SectionHeaderRow({
  number,
  title,
  isEdited,
  isEditing,
  onAsk,
  onEdit,
}: {
  number: string;
  title: string;
  isEdited?: boolean;
  isEditing?: boolean;
  onAsk?: () => void;
  onEdit?: () => void;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-[19px] font-extrabold uppercase tracking-wide text-slate-900 underline decoration-2 underline-offset-[6px] break-after-avoid">
          {number ? `${number}. ` : ""}
          {title}
        </h2>
        {isEdited && (
          <span className="no-print rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-blue-700 border border-blue-200">
            Edited
          </span>
        )}
      </div>
      <div className="no-print flex items-center gap-1.5 shrink-0">
        {onEdit && !isEditing && (
          <button
            type="button"
            onClick={onEdit}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            title="Edit this section manually"
          >
            <Pencil className="h-3 w-3" />
            Edit
          </button>
        )}
        {onAsk && <AskAIButton onClick={onAsk} />}
      </div>
    </div>
  );
}

function renderStructuredObject(payload: Record<string, unknown>, sectionNumber: string) {
  const skip = new Set([
    "profile_link",
    "why_you",
    "assumed",
    "_failed",
    "_error",
    "empty_reason",
    "status",
    "triangle",
    "milestones",
    "items",
    "rows",
  ]);
  let subIdx = 0;

  return (
    <div className="space-y-4 text-[15px] leading-[1.6] text-left text-slate-800">
      {Object.entries(payload).map(([k, v]) => {
        if (skip.has(k) || v === null || v === undefined || v === "") return null;
        if (k === "note" || k === "important_note" || k === "tip") {
          return <HighlightNote key={k}>{cellText(v)}</HighlightNote>;
        }
        if (k === "intro" || k === "body" || k === "text") {
          return (
            <p key={k} className="whitespace-pre-wrap">
              {cleanText(v)}
            </p>
          );
        }
        subIdx += 1;
        const headingText = `${sectionNumber}.${subIdx} ${friendlyLabel(k)}`;

        if (Array.isArray(v)) {
          const cleanItems = v.map((it) => cellText(it)).filter(Boolean);
          if (cleanItems.length === 0) return null;
          return (
            <div key={k} className="space-y-1.5">
              <h3 className="text-[15px] font-bold text-slate-900 break-after-avoid">{headingText}</h3>
              <ul className="list-disc pl-6 space-y-1">
                {cleanItems.map((it, i) => (
                  <li key={i}>{it}</li>
                ))}
              </ul>
            </div>
          );
        }

        if (typeof v === "object") {
          const subEntries = Object.entries(v as Record<string, unknown>).filter(
            ([sk, sv]) => !skip.has(sk) && sv !== null && sv !== undefined && sv !== ""
          );
          if (subEntries.length === 0) return null;
          return (
            <div key={k} className="space-y-1.5">
              <h3 className="text-[15px] font-bold text-slate-900 break-after-avoid">{headingText}</h3>
              <ul className="list-disc pl-6 space-y-1">
                {subEntries.map(([sk, sv]) => (
                  <li key={sk}>
                    <strong className="text-slate-900">{friendlyLabel(sk)}:</strong> {cellText(sv)}
                  </li>
                ))}
              </ul>
            </div>
          );
        }

        return (
          <div key={k} className="space-y-1">
            <h3 className="text-[15px] font-bold text-slate-900 break-after-avoid">{headingText}</h3>
            <p>{cleanText(v)}</p>
          </div>
        );
      })}
    </div>
  );
}

/** Friendly inline editor for any report section (text fields, lists, rows/items tables). */
function InlineSectionEditor({
  initialPayload,
  onSave,
  onCancel,
  onReset,
  hasOverride,
}: {
  initialPayload: Record<string, unknown>;
  onSave: (nextPayload: Record<string, unknown>) => void;
  onCancel: () => void;
  onReset?: () => void;
  hasOverride?: boolean;
}) {
  const [draft, setDraft] = useState<Record<string, unknown>>(() =>
    JSON.parse(JSON.stringify(initialPayload || {}))
  );
  const [rawMode, setRawMode] = useState(false);
  const [rawText, setRawText] = useState(() => JSON.stringify(initialPayload || {}, null, 2));
  const [rawError, setRawError] = useState<string | null>(null);

  const skip = new Set(["profile_link", "why_you", "assumed", "_failed", "_error", "status"]);

  function updateField(key: string, value: unknown) {
    setDraft((prev) => ({ ...prev, [key]: value }));
  }

  function handleSaveClick() {
    if (rawMode) {
      try {
        const parsed = JSON.parse(rawText);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          setRawError("JSON must be an object.");
          return;
        }
        onSave(parsed as Record<string, unknown>);
      } catch {
        setRawError("Invalid JSON syntax.");
      }
      return;
    }
    onSave(draft);
  }

  function renderArrayOfObjects(key: string, arr: Record<string, unknown>[]) {
    const sampleKeys = arr.length > 0 ? Object.keys(arr[0]).filter((k) => !skip.has(k)) : ["name", "summary"];
    return (
      <div key={key} className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-600">
            {friendlyLabel(key)} ({arr.length})
          </span>
          <button
            type="button"
            onClick={() => {
              const blank: Record<string, unknown> = {};
              for (const sk of sampleKeys) blank[sk] = "";
              updateField(key, [...arr, blank]);
            }}
            className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-white px-2 py-1 text-[11px] font-semibold text-blue-700 hover:bg-blue-50"
          >
            <Plus className="h-3 w-3" /> Add row
          </button>
        </div>

        <div className="space-y-2.5">
          {arr.map((row, idx) => (
            <div key={idx} className="rounded-lg border border-slate-200 bg-white p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-slate-500">Row {idx + 1}</span>
                <button
                  type="button"
                  onClick={() => updateField(key, arr.filter((_, i) => i !== idx))}
                  className="inline-flex items-center gap-1 text-[11px] text-red-600 hover:underline"
                >
                  <Trash2 className="h-3 w-3" /> Remove
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {Object.keys(row)
                  .filter((k) => !skip.has(k))
                  .map((rk) => {
                    const val = row[rk];
                    const strVal =
                      typeof val === "string" || typeof val === "number" ? String(val) : cellText(val);
                    return (
                      <div key={rk} className={strVal.length > 60 ? "sm:col-span-2" : ""}>
                        <label className="block text-[11px] font-medium text-slate-600 mb-0.5">
                          {friendlyLabel(rk)}
                        </label>
                        {strVal.length > 60 ? (
                          <textarea
                            rows={2}
                            value={strVal}
                            onChange={(e) => {
                              const next = arr.map((r, ri) =>
                                ri === idx ? { ...r, [rk]: e.target.value } : r
                              );
                              updateField(key, next);
                            }}
                            className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                          />
                        ) : (
                          <input
                            value={strVal}
                            onChange={(e) => {
                              const next = arr.map((r, ri) =>
                                ri === idx ? { ...r, [rk]: e.target.value } : r
                              );
                              updateField(key, next);
                            }}
                            className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                          />
                        )}
                      </div>
                    );
                  })}
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="no-print rounded-xl border-2 border-blue-200 bg-blue-50/40 p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-blue-200 pb-2.5">
        <p className="text-xs font-bold uppercase tracking-wider text-blue-800">
          Manual Section Editor
        </p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              if (!rawMode) setRawText(JSON.stringify(draft, null, 2));
              setRawError(null);
              setRawMode((m) => !m);
            }}
            className="text-[11px] font-medium text-blue-700 underline"
          >
            {rawMode ? "Visual editor" : "Advanced JSON"}
          </button>
        </div>
      </div>

      {rawMode ? (
        <div className="space-y-2">
          <textarea
            rows={12}
            value={rawText}
            onChange={(e) => setRawText(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white p-3 font-mono text-xs focus:border-blue-500 focus:outline-none"
          />
          {rawError && <p className="text-xs text-red-600">{rawError}</p>}
        </div>
      ) : (
        <div className="space-y-3">
          {Object.entries(draft).map(([k, v]) => {
            if (skip.has(k) || k === "triangle") return null;
            if (typeof v === "string" || typeof v === "number") {
              const s = String(v);
              return (
                <div key={k}>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {friendlyLabel(k)}
                  </label>
                  <textarea
                    rows={Math.max(2, Math.ceil(s.length / 90))}
                    value={s}
                    onChange={(e) => updateField(k, e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
              );
            }
            if (Array.isArray(v)) {
              const allObj = v.length > 0 && v.every((x) => x && typeof x === "object");
              if (allObj || k === "items" || k === "rows" || k === "milestones") {
                return renderArrayOfObjects(k, v as Record<string, unknown>[]);
              }
              return (
                <div key={k} className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-slate-700">{friendlyLabel(k)}</label>
                    <button
                      type="button"
                      onClick={() => updateField(k, [...v, ""])}
                      className="text-[11px] font-semibold text-blue-700 hover:underline inline-flex items-center gap-0.5"
                    >
                      <Plus className="h-3 w-3" /> Add bullet
                    </button>
                  </div>
                  {(v as unknown[]).map((it, idx) => (
                    <div key={idx} className="flex gap-2">
                      <input
                        value={cellText(it)}
                        onChange={(e) => {
                          const next = [...v];
                          next[idx] = e.target.value;
                          updateField(k, next);
                        }}
                        className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => updateField(k, v.filter((_, i) => i !== idx))}
                        className="rounded-lg border border-slate-200 bg-white px-2 text-slate-400 hover:text-red-600"
                        aria-label="Remove bullet"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              );
            }
            return null;
          })}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Important Note (yellow highlight)
            </label>
            <textarea
              rows={2}
              value={typeof draft.important_note === "string" ? draft.important_note : ""}
              onChange={(e) => updateField("important_note", e.target.value)}
              placeholder="Optional note shown in yellow highlight box…"
              className="w-full rounded-lg border border-amber-300 bg-[#fefce8] px-3 py-2 text-sm focus:border-amber-500 focus:outline-none"
            />
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-blue-200">
        <div>
          {hasOverride && onReset && (
            <Button type="button" variant="ghost" size="sm" onClick={onReset} className="text-slate-600">
              <RotateCcw className="h-3.5 w-3.5" />
              Reset to original
            </Button>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={onCancel}>
            <X className="h-3.5 w-3.5" />
            Cancel
          </Button>
          <Button type="button" size="sm" onClick={handleSaveClick}>
            <Check className="h-3.5 w-3.5" />
            Save changes
          </Button>
        </div>
      </div>
    </div>
  );
}

export function ReportPdfView({
  report,
  profile,
  studentName,
  sections,
  accessToken = "",
  studentId = "",
  isCounsellorOrAdmin = false,
  isGenerating = false,
  onRegenerateSection,
}: {
  report: StudentReportData;
  profile: StudentProfileData | null;
  studentName: string;
  sections: ReportSectionEntry[];
  accessToken?: string;
  studentId?: string;
  isCounsellorOrAdmin?: boolean;
  isGenerating?: boolean;
  onRegenerateSection?: (sectionId: string) => void;
}) {
  const meta = extractStudentMeta(report, profile, studentName);
  const storageKey = `${EDITS_STORAGE_PREFIX}${report.id}_v${report.version}`;
  const customKey = `${CUSTOM_SECTIONS_PREFIX}${report.id}_v${report.version}`;
  const [askScope, setAskScope] = useState<AskAIScope | null>(null);
  const [editingSecId, setEditingSecId] = useState<string | null>(null);
  const [overrides, setOverrides] = useState<Record<string, Record<string, unknown>>>({});
  const [customSections, setCustomSections] = useState<CustomSectionData[]>([]);
  const [addingCustom, setAddingCustom] = useState(false);
  const [newSec, setNewSec] = useState<CustomSectionData>({
    id: "",
    title: "",
    intro: "",
    bullets: [],
    important_note: "",
    rows: [],
    headers: ["Item", "Details", "Notes"],
  });
  const [saveNotice, setSaveNotice] = useState<string | null>(null);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(storageKey);
      if (saved) setOverrides(JSON.parse(saved));
      else setOverrides({});
    } catch {
      setOverrides({});
    }
    try {
      const savedCustom = window.localStorage.getItem(customKey);
      if (savedCustom) setCustomSections(JSON.parse(savedCustom));
      else setCustomSections([]);
    } catch {
      setCustomSections([]);
    }
  }, [storageKey, customKey]);

  function persistCustom(next: CustomSectionData[], notice: string) {
    setCustomSections(next);
    try {
      window.localStorage.setItem(customKey, JSON.stringify(next));
    } catch {
      // ignore
    }
    setSaveNotice(notice);
    setTimeout(() => setSaveNotice(null), 2500);
  }

  function saveNewCustomSection() {
    if (!newSec.title.trim()) return;
    const item: CustomSectionData = {
      ...newSec,
      id: `custom-${Date.now().toString(36)}`,
      title: newSec.title.trim(),
      bullets: newSec.bullets.filter((b) => b.trim()),
      rows: newSec.rows.filter((r) => r.col1.trim() || r.col2.trim() || r.col3.trim()),
    };
    persistCustom([...customSections, item], "New section added.");
    setAddingCustom(false);
    setNewSec({
      id: "",
      title: "",
      intro: "",
      bullets: [],
      important_note: "",
      rows: [],
      headers: ["Item", "Details", "Notes"],
    });
  }

  function deleteCustomSection(id: string) {
    persistCustom(customSections.filter((c) => c.id !== id), "Custom section deleted.");
  }

  async function saveSectionEdit(secId: string, nextPayload: Record<string, unknown>) {
    const updated = { ...overrides, [secId]: nextPayload };
    setOverrides(updated);
    setEditingSecId(null);
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(updated));
    } catch {
      // ignore storage quota errors
    }
    if (isCounsellorOrAdmin && accessToken && studentId) {
      try {
        await reportV2Api.editCounsellorSection(accessToken, studentId, report.id, secId, {
          payload: nextPayload,
        });
        setSaveNotice("Changes saved to server.");
      } catch {
        setSaveNotice("Saved locally in this browser.");
      }
    } else {
      setSaveNotice("Changes saved.");
    }
    setTimeout(() => setSaveNotice(null), 2500);
  }

  function resetSectionEdit(secId: string) {
    const updated = { ...overrides };
    delete updated[secId];
    setOverrides(updated);
    setEditingSecId(null);
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(updated));
    } catch {
      // ignore
    }
    setSaveNotice("Section reset to original.");
    setTimeout(() => setSaveNotice(null), 2500);
  }

  const collegeNames = useMemo(() => {
    const names: string[] = [];
    const colPayload = report.sections?.sections_v2?.colleges_and_scholarships?.payload as
      | { items?: { name?: string }[] }
      | undefined;
    for (const item of colPayload?.items || []) {
      const nm = cleanText(item?.name);
      if (nm && !names.includes(nm)) names.push(nm);
    }
    for (const c of report.sections?.colleges || []) {
      const nm = cleanText(c?.name);
      if (nm && !names.includes(nm)) names.push(nm);
    }
    return names;
  }, [report.sections]);

  function openAsk(section_id: string, section_title: string, point_title: string, item_id = "") {
    setAskScope({ section_id, section_title, point_title, item_id });
  }

  function renderEmptyBox(entry: ReportSectionEntry) {
    const p = (entry.data.payload || {}) as Record<string, unknown>;
    const msg =
      typeof p.empty_reason === "string" && p.empty_reason.trim()
        ? p.empty_reason.trim()
        : "No verified items returned for this section yet.";
    return (
      <div className="rounded-lg border border-dashed border-slate-400 bg-slate-50 px-4 py-4 flex flex-wrap items-center justify-between gap-3 text-sm text-slate-600">
        <span>{msg}</span>
        <div className="no-print flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setEditingSecId(entry.id)}>
            <Pencil className="h-3.5 w-3.5" />
            Add manually
          </Button>
          {onRegenerateSection && (
            <Button
              variant="outline"
              size="sm"
              disabled={isGenerating}
              onClick={() => onRegenerateSection(entry.id)}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isGenerating ? "animate-spin" : ""}`} />
              {isGenerating ? "Generating..." : "Try again"}
            </Button>
          )}
        </div>
      </div>
    );
  }

  function renderSectionBody(entry: ReportSectionEntry) {
    const { id, number, data } = entry;
    const title = data.title || entry.label;
    const payload = (overrides[id] || data.payload || {}) as Record<string, unknown>;
    const isEditing = editingSecId === id;
    const isEdited = Boolean(overrides[id] || data.edited_by_counsellor);
    const askHeader = accessToken ? () => openAsk(id, title, title) : undefined;
    const editHeader = () => setEditingSecId(id);

    if (isEditing) {
      return (
        <>
          <SectionHeaderRow
            number={number}
            title={title}
            isEdited={isEdited}
            isEditing={true}
            onAsk={askHeader}
          />
          <InlineSectionEditor
            initialPayload={payload}
            hasOverride={Boolean(overrides[id])}
            onCancel={() => setEditingSecId(null)}
            onSave={(next) => saveSectionEdit(id, next)}
            onReset={() => resetSectionEdit(id)}
          />
        </>
      );
    }

    if (id === "mentorship_intro") {
      const tri = (payload.triangle || {}) as {
        top?: { points?: string[] };
        bottom_left?: { points?: string[] };
        bottom_right?: { points?: string[] };
      };
      return (
        <>
          <SectionHeaderRow
            number={number}
            title="EduQuest Mentorship & 360° Approach"
            isEdited={isEdited}
            onAsk={askHeader}
            onEdit={editHeader}
          />
          {renderStructuredObject(payload, number)}
          <TriangleDiagram
            topPoints={tri.top?.points}
            leftPoints={tri.bottom_left?.points}
            rightPoints={tri.bottom_right?.points}
          />
        </>
      );
    }

    if (id === "academic_roadmap_timeline") {
      const milestones = Array.isArray(payload.milestones)
        ? (payload.milestones as { period?: string; focus?: string; action_items?: string[]; timing?: string }[])
        : [];
      return (
        <>
          <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
          {typeof payload.intro === "string" && payload.intro && (
            <p className="text-[15px] leading-[1.6] text-left text-slate-800 mb-3">
              {cleanText(payload.intro)}
            </p>
          )}
          {milestones.length > 0 ? (
            <YellowTimeline title="Grade 12 / Target Intake Timeline" milestones={milestones} />
          ) : (
            renderEmptyBox(entry)
          )}
          {Array.isArray(payload.tips) && payload.tips.length > 0 && (
            <HighlightNote>
              <strong>Important Notes:</strong>
              <ul className="mt-1 list-disc pl-5 space-y-0.5">
                {(payload.tips as unknown[]).map((t, i) => (
                  <li key={i}>{cellText(t)}</li>
                ))}
              </ul>
            </HighlightNote>
          )}
          {typeof payload.important_note === "string" && payload.important_note.trim() && (
            <HighlightNote>{cleanText(payload.important_note)}</HighlightNote>
          )}
        </>
      );
    }

    if (id === "project_ideas") {
      const rows = Array.isArray(payload.rows)
        ? (payload.rows as Record<string, unknown>[]).map((r) => [
            cellText(r.project_title || r.title || r.theme || "Project"),
            cellText(r.description || r.summary),
            cellText(r.impact || r.outcome || r.public_impact),
            cellText(r.how_to_publicize || r.publishability),
          ])
        : [];
      return (
        <>
          <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
          {rows.length > 0 ? (
            <PdfTable
              caption="High-Impact Project Ideas"
              headers={["Project Title", "Description", "Impact / Outcome", "How to Publicize"]}
              rows={rows}
            />
          ) : (
            renderEmptyBox(entry)
          )}
        </>
      );
    }

    if (id === "research_topics") {
      const rows = Array.isArray(payload.rows)
        ? (payload.rows as Record<string, unknown>[]).map((r) => [
            cellText(r.research_area || r.area || "Research Area"),
            cellText(r.suggested_topics || r.topics),
            cellText(r.why_it_stands_out || r.outcome),
          ])
        : [];
      return (
        <>
          <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
          {rows.length > 0 ? (
            <PdfTable
              caption="Research Topics"
              headers={["Research Area", "Suggested Topics", "Why It Stands Out"]}
              rows={rows}
            />
          ) : (
            renderEmptyBox(entry)
          )}
        </>
      );
    }

    if (id === "article_ideas") {
      const rows = Array.isArray(payload.rows)
        ? (payload.rows as Record<string, unknown>[]).map((r) => [
            cellText(r.theme || r.area || "Theme"),
            cellText(r.article_title || r.title || "Article"),
            cellText(r.what_it_showcases || r.angle || r.outcome),
          ])
        : [];
      return (
        <>
          <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
          {rows.length > 0 ? (
            <PdfTable
              caption="Article Ideas"
              headers={["Theme", "Article Title", "What It Showcases"]}
              rows={rows}
            />
          ) : (
            renderEmptyBox(entry)
          )}
        </>
      );
    }

    if (id === "how_to_research") {
      const items = Array.isArray(payload.items)
        ? filterJournalsOnly(payload.items as Record<string, unknown>[])
        : [];
      return (
        <>
          <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
          {renderStructuredObject(payload, number)}
          {items.length > 0 && (
            <PdfTable
              caption="Journals and Publications"
              headers={["Journal / Publication", "Best For", "Submission Link"]}
              rows={items.map((it) => [
                cellText(it.name),
                cellText(it.summary || it.eligibility || it.relevance_reason),
                isValidHttpsUrl(it.source_url)
                  ? { url: it.source_url, label: "Submit / Visit" }
                  : "Check official site",
              ])}
            />
          )}
        </>
      );
    }

    if (Array.isArray(payload.items)) {
      return (
        <>
          <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
          {payload.items.length > 0 ? (
            <VerifiedItemsTable
              caption={title}
              items={payload.items as Record<string, unknown>[]}
              onAskItem={
                accessToken
                  ? (itemName, idx) => openAsk(id, title, itemName, `${itemName || idx}`)
                  : undefined
              }
            />
          ) : (
            renderEmptyBox(entry)
          )}
        </>
      );
    }

    if (Array.isArray(payload.rows)) {
      const objRows = (payload.rows as unknown[]).filter(
        (r): r is Record<string, unknown> => Boolean(r) && typeof r === "object"
      );
      if (objRows.length > 0) {
        const cols = Object.keys(objRows[0]).filter(
          (k) => !["profile_link", "why_you", "assumed", "_failed", "_error"].includes(k)
        );
        return (
          <>
            <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
            <PdfTable
              caption={title}
              headers={cols.map(friendlyLabel)}
              rows={objRows.map((r) => cols.map((c) => cellText(r[c])))}
            />
          </>
        );
      }
      return (
        <>
          <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
          {renderEmptyBox(entry)}
        </>
      );
    }

    return (
      <>
        <SectionHeaderRow number={number} title={title} isEdited={isEdited} onAsk={askHeader} onEdit={editHeader} />
        {renderStructuredObject(payload, number)}
      </>
    );
  }

  return (
    <div className="space-y-8 print:space-y-0">
      {saveNotice && (
        <div className="no-print fixed bottom-5 right-5 z-50 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-lg">
          {saveNotice}
        </div>
      )}

      {sections.map((entry) => {
        if (entry.id === "cover") {
          return (
            <CoverSheet
              key={entry.id}
              studentName={meta.name}
              studentClass={meta.grade}
              intendedMajor={meta.major}
              dateLabel={meta.dateLabel}
            />
          );
        }
        return (
          <EduQuestSheet key={entry.id} id={`sec-${entry.id}`}>
            {renderSectionBody(entry)}
          </EduQuestSheet>
        );
      })}

      {/* User/Admin custom sections */}
      {customSections.map((cs, cIdx) => (
        <EduQuestSheet key={cs.id} id={`sec-${cs.id}`}>
          <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
            <div className="flex items-center gap-2">
              <h2 className="text-[19px] font-extrabold uppercase tracking-wide text-slate-900 underline decoration-2 underline-offset-[6px] break-after-avoid">
                {sections.length + cIdx}. {cs.title}
              </h2>
              <span className="no-print rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-bold uppercase text-blue-700 border border-blue-200">
                Custom
              </span>
            </div>
            <button
              type="button"
              onClick={() => deleteCustomSection(cs.id)}
              className="no-print inline-flex items-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50"
            >
              <Trash2 className="h-3 w-3" /> Delete
            </button>
          </div>
          <div className="space-y-4 text-[15px] leading-[1.6] text-left text-slate-800">
            {cs.intro && <p className="whitespace-pre-wrap">{cs.intro}</p>}
            {cs.bullets.length > 0 && (
              <ul className="list-disc pl-6 space-y-1">
                {cs.bullets.map((b, i) => (
                  <li key={i}>{b}</li>
                ))}
              </ul>
            )}
            {cs.rows.length > 0 && (
              <PdfTable
                caption={cs.title}
                headers={cs.headers}
                rows={cs.rows.map((r) => [r.col1, r.col2, r.col3])}
              />
            )}
            {cs.important_note && <HighlightNote>{cs.important_note}</HighlightNote>}
          </div>
        </EduQuestSheet>
      ))}

      {/* Add new custom section form / button */}
      <div className="no-print mx-auto max-w-[900px]">
        {!addingCustom ? (
          <button
            type="button"
            onClick={() => setAddingCustom(true)}
            className="w-full rounded-xl border-2 border-dashed border-slate-400 bg-white/80 py-4 text-sm font-bold text-slate-700 hover:border-blue-600 hover:bg-blue-50 hover:text-blue-700 transition-colors inline-flex items-center justify-center gap-2"
          >
            <Plus className="h-4 w-4" />
            Add new section to report
          </button>
        ) : (
          <EduQuestSheet id="sec-add-custom">
            <h2 className="text-[17px] font-extrabold uppercase tracking-wide text-slate-900 underline decoration-2 underline-offset-[5px] mb-4">
              Add New Custom Section
            </h2>
            <div className="space-y-3 text-sm">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Section Title *</label>
                <input
                  value={newSec.title}
                  onChange={(e) => setNewSec((s) => ({ ...s, title: e.target.value }))}
                  placeholder="e.g. Scholarship Checklist, Counsellor Recommendations"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Body Text</label>
                <textarea
                  rows={3}
                  value={newSec.intro}
                  onChange={(e) => setNewSec((s) => ({ ...s, intro: e.target.value }))}
                  placeholder="Write your paragraphs here…"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-slate-700">Bullet Points</label>
                  <button
                    type="button"
                    onClick={() => setNewSec((s) => ({ ...s, bullets: [...s.bullets, ""] }))}
                    className="text-xs font-semibold text-blue-700 hover:underline inline-flex items-center gap-1"
                  >
                    <Plus className="h-3 w-3" /> Add bullet
                  </button>
                </div>
                {newSec.bullets.map((b, idx) => (
                  <div key={idx} className="flex gap-2">
                    <input
                      value={b}
                      onChange={(e) => {
                        const next = [...newSec.bullets];
                        next[idx] = e.target.value;
                        setNewSec((s) => ({ ...s, bullets: next }));
                      }}
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                    />
                    <button
                      type="button"
                      onClick={() => setNewSec((s) => ({ ...s, bullets: s.bullets.filter((_, i) => i !== idx) }))}
                      className="rounded-lg border border-slate-200 px-2 text-slate-400 hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-slate-700">Table (Optional)</label>
                  <button
                    type="button"
                    onClick={() => setNewSec((s) => ({ ...s, rows: [...s.rows, { col1: "", col2: "", col3: "" }] }))}
                    className="text-xs font-semibold text-blue-700 hover:underline inline-flex items-center gap-1"
                  >
                    <Plus className="h-3 w-3" /> Add row
                  </button>
                </div>
                {newSec.rows.length > 0 && (
                  <div className="grid grid-cols-3 gap-2">
                    {([0, 1, 2] as const).map((hi) => (
                      <input
                        key={hi}
                        value={newSec.headers[hi]}
                        onChange={(e) => {
                          const nh = [...newSec.headers] as [string, string, string];
                          nh[hi] = e.target.value;
                          setNewSec((s) => ({ ...s, headers: nh }));
                        }}
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-bold"
                      />
                    ))}
                  </div>
                )}
                {newSec.rows.map((r, ri) => (
                  <div key={ri} className="grid grid-cols-3 gap-2 items-center">
                    <input
                      value={r.col1}
                      onChange={(e) => {
                        const nr = [...newSec.rows];
                        nr[ri] = { ...r, col1: e.target.value };
                        setNewSec((s) => ({ ...s, rows: nr }));
                      }}
                      placeholder={newSec.headers[0]}
                      className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                    />
                    <input
                      value={r.col2}
                      onChange={(e) => {
                        const nr = [...newSec.rows];
                        nr[ri] = { ...r, col2: e.target.value };
                        setNewSec((s) => ({ ...s, rows: nr }));
                      }}
                      placeholder={newSec.headers[1]}
                      className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                    />
                    <div className="flex gap-1">
                      <input
                        value={r.col3}
                        onChange={(e) => {
                          const nr = [...newSec.rows];
                          nr[ri] = { ...r, col3: e.target.value };
                          setNewSec((s) => ({ ...s, rows: nr }));
                        }}
                        placeholder={newSec.headers[2]}
                        className="flex-1 min-w-0 rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => setNewSec((s) => ({ ...s, rows: s.rows.filter((_, i) => i !== ri) }))}
                        className="text-slate-400 hover:text-red-600 px-1"
                      >
                        ×
                      </button>
                    </div>
                  </div>
                ))}
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Important Note (Optional yellow highlight)</label>
                <textarea
                  rows={2}
                  value={newSec.important_note}
                  onChange={(e) => setNewSec((s) => ({ ...s, important_note: e.target.value }))}
                  className="w-full rounded-lg border border-amber-300 bg-[#fefce8] px-3 py-2 text-sm focus:outline-none"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button variant="outline" size="sm" onClick={() => setAddingCustom(false)}>Cancel</Button>
                <Button size="sm" disabled={!newSec.title.trim()} onClick={saveNewCustomSection}>
                  <Check className="h-3.5 w-3.5" /> Add section
                </Button>
              </div>
            </div>
          </EduQuestSheet>
        )}
      </div>

      {accessToken && studentId && (
        <EduQuestSheet id="sec-cds" className="no-print">
          <SectionHeaderRow number="" title="Common Data Set (College Admissions Data)" />
          <CdsPanel token={accessToken} studentId={studentId} suggestions={collegeNames} />
        </EduQuestSheet>
      )}

      {askScope && accessToken && studentId && (
        <AskAIDrawer
          open={Boolean(askScope)}
          scope={askScope}
          accessToken={accessToken}
          studentId={studentId}
          reportId={report.id}
          onClose={() => setAskScope(null)}
        />
      )}
    </div>
  );
}
