"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  Eye,
  EyeOff,
  FileDown,
  ListTree,
  Loader2,
  Maximize2,
  Pencil,
  Plus,
  Redo2,
  RefreshCw,
  RotateCcw,
  Search,
  SeparatorHorizontal,
  Sparkles,
  Trash2,
  Undo2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { StudentReportData } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { AddBlockMenu, BlockEditor } from "./block-editor";
import { PdfExportStudio } from "./pdf-export-studio";
import { SectionIndex } from "./section-index";
import { StudioSection } from "./types";
import { useStudioState } from "./use-studio-state";

interface ReportStudioProps {
  report: StudentReportData;
  studentName: string;
  accessToken: string;
  studentId: string;
  isCounsellor?: boolean;
  isGenerating?: boolean;
  liveStep?: string | null;
  onBack?: () => void;
  onGenerate?: (sectionName?: string) => void;
  onDownloadServerPdf?: () => Promise<void> | void;
  onSwitchClassic?: () => void;
}

export function ReportStudio({
  report,
  studentName,
  accessToken,
  studentId,
  isCounsellor = false,
  isGenerating = false,
  liveStep = null,
  onBack,
  onGenerate,
  onDownloadServerPdf,
  onSwitchClassic,
}: ReportStudioProps) {
  const state = useStudioState(report, studentName, accessToken, studentId, isCounsellor);
  const { doc } = state;

  const [editMode, setEditMode] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [indexOpen, setIndexOpen] = useState(false); // Desktop floating overlay
  const [mobileSheetOpen, setMobileSheetOpen] = useState(false); // Mobile bottom sheet
  const [mobileEditingSecId, setMobileEditingSecId] = useState<string | null>(null);
  const [tocOpen, setTocOpen] = useState(false);
  const [tocQuery, setTocQuery] = useState("");
  const [exportOpen, setExportOpen] = useState(false);
  const [activeSecId, setActiveSecId] = useState<string>(doc.sections[0]?.id || "");
  const [activePage, setActivePage] = useState(1);
  const canvasScrollRef = useRef<HTMLDivElement | null>(null);

  // Number sections hierarchically
  const numberedSections = useMemo(() => {
    let major = 0;
    let minor = 0;
    return doc.sections.map((s) => {
      if (s.level === 2) {
        minor += 1;
        return { sec: s, num: `${major || 1}.${minor}` };
      }
      major += 1;
      minor = 0;
      return { sec: s, num: `${major}` };
    });
  }, [doc.sections]);

  const activeIdx = Math.max(
    0,
    doc.sections.findIndex((s) => s.id === activeSecId)
  );
  const estTotalPages = Math.max(1, Math.ceil(doc.sections.length * 0.85));

  // Track active section and page number on scroll
  useEffect(() => {
    const scroller = canvasScrollRef.current;
    if (!scroller) return;
    function handleScroll() {
      if (!scroller) return;
      const pagePx = 1122 * zoom;
      setActivePage(Math.max(1, Math.min(estTotalPages, Math.floor(scroller.scrollTop / pagePx) + 1)));
      const containerTop = scroller.getBoundingClientRect().top;
      for (const s of doc.sections) {
        const el = document.getElementById(`studio-sec-${s.id}`);
        if (!el) continue;
        const rel = el.getBoundingClientRect().top - containerTop;
        if (rel >= -60 && rel < 260) {
          setActiveSecId(s.id);
          break;
        }
      }
    }
    scroller.addEventListener("scroll", handleScroll, { passive: true });
    return () => scroller.removeEventListener("scroll", handleScroll);
  }, [doc.sections, zoom, estTotalPages]);

  function jumpToSection(id: string) {
    setActiveSecId(id);
    setTocOpen(false);
    setMobileSheetOpen(false);
    const el = document.getElementById(`studio-sec-${id}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function fitToWidth() {
    const scroller = canvasScrollRef.current;
    if (!scroller) return setZoom(1);
    const available = scroller.clientWidth - 64;
    const a4Px = 794; // 210mm @ 96dpi
    const fitted = Math.max(0.65, Math.min(1.25, available / a4Px));
    setZoom(Number(fitted.toFixed(2)));
  }

  const tocFiltered = useMemo(() => {
    const q = tocQuery.trim().toLowerCase();
    if (!q) return numberedSections;
    return numberedSections.filter(
      ({ sec, num }) => sec.title.toLowerCase().includes(q) || num.includes(q)
    );
  }, [numberedSections, tocQuery]);

  const mobileEditingSec: StudioSection | undefined = mobileEditingSecId
    ? doc.sections.find((s) => s.id === mobileEditingSecId)
    : undefined;

  return (
    <div className="fixed inset-0 z-40 flex flex-col bg-[#eef2f6] text-slate-900">
      {/* Compact single-row top toolbar */}
      <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-slate-200/90 bg-white px-3 sm:px-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] z-30">
        {/* Left: Back + doc title + ToC dropdown */}
        <div className="flex items-center gap-2 min-w-0">
          {onBack && (
            <button
              type="button"
              onClick={onBack}
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900"
              title="Back to Workspace"
              aria-label="Back to Workspace"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
          )}

          <input
            value={doc.title}
            onChange={(e) => state.renameDocument(e.target.value)}
            className="hidden sm:block max-w-[200px] lg:max-w-[260px] truncate rounded-lg px-2 py-1 text-sm font-semibold text-slate-900 hover:bg-slate-100 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            aria-label="Document title"
          />

          {/* Searchable ToC dropdown */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setTocOpen((o) => !o)}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <ListTree className="h-3.5 w-3.5 text-blue-600" />
              <span className="hidden md:inline">
                Sec {activeIdx + 1}/{doc.sections.length}
              </span>
              <span className="hidden lg:inline text-slate-400">· Pg {activePage}/{estTotalPages}</span>
              <ChevronDown className="h-3 w-3 text-slate-400" />
            </button>

            {tocOpen && (
              <>
                <div className="fixed inset-0 z-20" onClick={() => setTocOpen(false)} />
                <div className="absolute left-0 z-30 mt-2 w-80 max-w-[90vw] rounded-2xl border border-slate-200 bg-white shadow-xl shadow-slate-900/10 overflow-hidden">
                  <div className="p-2.5 border-b border-slate-100">
                    <div className="relative">
                      <Search className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
                      <input
                        autoFocus
                        type="search"
                        value={tocQuery}
                        onChange={(e) => setTocQuery(e.target.value)}
                        placeholder="Jump to section…"
                        className="h-8 w-full rounded-lg border border-slate-200 bg-slate-50 pl-8 pr-2 text-xs focus:bg-white focus:border-blue-500 focus:outline-none"
                      />
                    </div>
                  </div>
                  <div className="max-h-72 overflow-y-auto p-1.5 space-y-0.5">
                    {tocFiltered.map(({ sec, num }) => (
                      <button
                        key={sec.id}
                        type="button"
                        onClick={() => jumpToSection(sec.id)}
                        className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs ${
                          sec.id === activeSecId
                            ? "bg-blue-50 text-blue-700 font-semibold"
                            : "text-slate-700 hover:bg-slate-100"
                        } ${sec.level === 2 ? "pl-6" : ""}`}
                      >
                        <span className="font-mono text-[10px] text-slate-400 w-6 shrink-0">{num}</span>
                        <span className="truncate flex-1">{sec.title}</span>
                        {!sec.includeInPdf && <EyeOff className="h-3 w-3 text-amber-500 shrink-0" />}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Center: Zoom + Undo/Redo + Autosave status (desktop) */}
        <div className="hidden md:flex items-center gap-1.5">
          <div className="flex items-center rounded-lg border border-slate-200 bg-slate-50 p-0.5">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.1).toFixed(2))))}
              className="rounded p-1 text-slate-600 hover:bg-white hover:text-slate-900"
              title="Zoom out"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="w-11 text-center text-[11px] font-medium text-slate-700">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(1.4, Number((z + 0.1).toFixed(2))))}
              className="rounded p-1 text-slate-600 hover:bg-white hover:text-slate-900"
              title="Zoom in"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={fitToWidth}
              className="rounded p-1 text-slate-600 hover:bg-white hover:text-slate-900"
              title="Fit to width"
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="h-5 w-px bg-slate-200 mx-1" />

          <button
            type="button"
            disabled={!state.canUndo}
            onClick={state.undo}
            className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
            title="Undo (Ctrl+Z)"
          >
            <Undo2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            disabled={!state.canRedo}
            onClick={state.redo}
            className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
            title="Redo (Ctrl+Shift+Z)"
          >
            <Redo2 className="h-4 w-4" />
          </button>

          <span className="ml-2 inline-flex items-center gap-1 text-[11px] text-slate-500">
            {state.saveState === "saving" ? (
              <>
                <Loader2 className="h-3 w-3 animate-spin text-blue-600" />
                Saving…
              </>
            ) : state.saveState === "saved" ? (
              <>
                <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                Saved {state.lastSavedAt || ""}
              </>
            ) : state.saveState === "error" ? (
              <span className="text-red-600">Save error</span>
            ) : (
              <span>v{doc.version}</span>
            )}
          </span>
        </div>

        {/* Right: Mode + Classic + Generate + Export PDF */}
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setEditMode((m) => !m)}
            className={`hidden sm:inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors ${
              editMode
                ? "border-blue-200 bg-blue-50 text-blue-700"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            {editMode ? <Pencil className="h-3.5 w-3.5" /> : <BookOpen className="h-3.5 w-3.5" />}
            <span>{editMode ? "Editing" : "Reading"}</span>
          </button>

          {onSwitchClassic && (
            <button
              type="button"
              onClick={onSwitchClassic}
              className="hidden lg:inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
              title="Open Classic View (Ask AI & CDS)"
            >
              Ask AI View
            </button>
          )}

          {onGenerate && (
            <Button
              size="sm"
              variant="outline"
              disabled={isGenerating}
              onClick={() => onGenerate()}
              className="hidden sm:inline-flex h-8"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {isGenerating ? "Generating…" : "Regenerate"}
            </Button>
          )}

          <Button size="sm" onClick={() => setExportOpen(true)} className="h-8">
            <FileDown className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Export PDF</span>
          </Button>
        </div>
      </header>

      {/* Live generation banner */}
      {isGenerating && liveStep && (
        <div className="shrink-0 border-b border-blue-200 bg-blue-50 px-4 py-2 text-xs text-blue-800 flex items-center justify-center gap-2">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />
          <span><strong>AI generating:</strong> {liveStep}</span>
        </div>
      )}

      {/* Main 90%+ document workspace */}
      <div className="relative flex-1 overflow-hidden">
        {/* Desktop centered A4 scrolling canvas */}
        <div
          ref={canvasScrollRef}
          className="h-full overflow-y-auto overflow-x-auto px-3 py-6 sm:px-8 sm:py-8 pb-28 md:pb-12"
        >
          <div
            className="mx-auto transition-transform duration-150 origin-top"
            style={{
              width: "100%",
              maxWidth: `${Math.round(794 * zoom)}px`,
            }}
          >
            {/* A4 Document Sheet */}
            <article className="mx-auto rounded-2xl border border-slate-200/90 bg-white shadow-[0_2px_8px_rgba(15,23,42,0.05),0_12px_32px_rgba(15,23,42,0.06)] overflow-hidden">
              {/* EduQuest Brand Header */}
              <div className="border-b border-slate-200 bg-gradient-to-r from-slate-900 via-slate-900 to-blue-950 px-6 py-8 sm:px-12 sm:py-10 text-white">
                <div className="flex items-center justify-between gap-4 flex-wrap">
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-sm font-extrabold">
                      E
                    </span>
                    <div>
                      <p className="text-sm font-bold tracking-tight">EduQuest Mentorship</p>
                      <p className="text-[11px] text-blue-200">Report Studio · Version {doc.version}</p>
                    </div>
                  </div>
                  {editMode && (
                    <button
                      type="button"
                      onClick={state.resetFromServer}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-white/10 px-2.5 py-1.5 text-[11px] font-medium text-white/90 hover:bg-white/20"
                      title="Reset local edits back to saved server report"
                    >
                      <RotateCcw className="h-3 w-3" /> Reset edits
                    </button>
                  )}
                </div>
                <h1 className="mt-6 text-2xl sm:text-3xl font-bold tracking-tight leading-tight">
                  {doc.title}
                </h1>
                <p className="mt-2 text-xs sm:text-sm text-slate-300">
                  {doc.studentName}
                  {doc.grade ? ` · ${doc.grade}` : ""}
                  {doc.intendedField ? ` · ${doc.intendedField}` : ""}
                </p>
              </div>

              {/* Dynamic Sections */}
              <div className="divide-y divide-slate-100 px-5 py-6 sm:px-12 sm:py-8">
                {numberedSections.map(({ sec, num }) => (
                  <section
                    key={sec.id}
                    id={`studio-sec-${sec.id}`}
                    className={`py-6 first:pt-0 scroll-mt-6 ${sec.level === 2 ? "pl-4 sm:pl-6 border-l-2 border-blue-100" : ""}`}
                  >
                    {sec.pageBreakBefore && (
                      <div className="mb-5 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-widest text-blue-500">
                        <span className="h-px flex-1 border-t border-dashed border-blue-200" />
                        Page break before
                        <span className="h-px flex-1 border-t border-dashed border-blue-200" />
                      </div>
                    )}

                    {/* Section Header */}
                    <div className="flex items-start justify-between gap-3 mb-3">
                      <div className="flex items-start gap-2 min-w-0 flex-1">
                        <button
                          type="button"
                          onClick={() => state.toggleCollapseSection(sec.id)}
                          className="mt-1 rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                          aria-label={sec.collapsed ? "Expand section" : "Collapse section"}
                        >
                          {sec.collapsed ? (
                            <ChevronRight className="h-4 w-4" />
                          ) : (
                            <ChevronDown className="h-4 w-4" />
                          )}
                        </button>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2 mb-0.5">
                            <span className="text-[11px] font-mono font-semibold text-blue-600">
                              Section {num}
                            </span>
                            {!sec.includeInPdf && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700 border border-amber-200">
                                <EyeOff className="h-2.5 w-2.5" /> Hidden in PDF
                              </span>
                            )}
                          </div>
                          {editMode ? (
                            <input
                              value={sec.title}
                              onChange={(e) => state.renameSection(sec.id, e.target.value)}
                              className={`w-full rounded-lg bg-transparent px-1 -ml-1 font-bold tracking-tight text-slate-900 focus:bg-blue-50/40 focus:outline-none focus:ring-2 focus:ring-blue-500/20 ${
                                sec.level === 2 ? "text-base" : "text-lg sm:text-xl"
                              }`}
                            />
                          ) : (
                            <h2
                              className={`font-bold tracking-tight text-slate-900 ${
                                sec.level === 2 ? "text-base" : "text-lg sm:text-xl"
                              }`}
                            >
                              {sec.title}
                            </h2>
                          )}
                        </div>
                      </div>

                      {/* Section quick actions */}
                      <div className="flex items-center gap-1 shrink-0">
                        {/* Mobile full-screen editor button */}
                        <button
                          type="button"
                          onClick={() => setMobileEditingSecId(sec.id)}
                          className="md:hidden rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-blue-600"
                        >
                          Edit
                        </button>

                        {onGenerate && sec.sourceSectionId && sec.sectionClass === "V" && (
                          <button
                            type="button"
                            disabled={isGenerating}
                            onClick={() => onGenerate(sec.sourceSectionId)}
                            className="hidden sm:inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-blue-50 hover:text-blue-700 hover:border-blue-200 disabled:opacity-40"
                            title="Re-fetch fresh data for this section only"
                          >
                            <RefreshCw className={`h-3 w-3 ${isGenerating ? "animate-spin" : ""}`} />
                            Try again
                          </button>
                        )}

                        {editMode && (
                          <div className="hidden md:flex items-center gap-0.5">
                            <button
                              type="button"
                              onClick={() => state.togglePdfInclude(sec.id)}
                              className={`rounded-lg p-1.5 ${
                                sec.includeInPdf
                                  ? "text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                                  : "bg-amber-50 text-amber-600"
                              }`}
                              title={sec.includeInPdf ? "Hide from PDF" : "Show in PDF"}
                            >
                              {sec.includeInPdf ? (
                                <Eye className="h-3.5 w-3.5" />
                              ) : (
                                <EyeOff className="h-3.5 w-3.5" />
                              )}
                            </button>
                            <button
                              type="button"
                              onClick={() => state.togglePageBreak(sec.id)}
                              className={`rounded-lg p-1.5 ${
                                sec.pageBreakBefore
                                  ? "bg-blue-50 text-blue-600"
                                  : "text-slate-400 hover:bg-slate-100"
                              }`}
                              title="Toggle page break before"
                            >
                              <SeparatorHorizontal className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => state.duplicateSection(sec.id)}
                              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                              title="Duplicate section"
                            >
                              <Copy className="h-3.5 w-3.5" />
                            </button>
                            {doc.sections.length > 1 && (
                              <button
                                type="button"
                                onClick={() => state.deleteSection(sec.id)}
                                className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                                title="Delete section"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Section Blocks */}
                    {!sec.collapsed && (
                      <div className="space-y-3 pl-6 sm:pl-7">
                        {sec.blocks.map((blk, bIdx) => (
                          <BlockEditor
                            key={blk.id}
                            block={blk}
                            editable={editMode}
                            isFirst={bIdx === 0}
                            isLast={bIdx === sec.blocks.length - 1}
                            onUpdate={(patch) => state.updateBlock(sec.id, blk.id, patch)}
                            onDelete={() => state.deleteBlock(sec.id, blk.id)}
                            onDuplicate={() => state.duplicateBlock(sec.id, blk.id)}
                            onMove={(dir) => state.moveBlock(sec.id, blk.id, dir)}
                          />
                        ))}
                        {editMode && (
                          <div className="pt-2">
                            <AddBlockMenu onAdd={(type) => state.addBlock(sec.id, type)} />
                          </div>
                        )}
                      </div>
                    )}
                  </section>
                ))}

                {editMode && (
                  <div className="pt-6 flex flex-wrap gap-2">
                    <Button variant="outline" onClick={() => state.addSection(undefined, 1)}>
                      <Plus className="h-4 w-4" /> Add new section
                    </Button>
                    <Button variant="ghost" onClick={() => state.addSection(activeSecId, 2)}>
                      <Plus className="h-4 w-4" /> Add subsection
                    </Button>
                  </div>
                )}
              </div>
            </article>
          </div>
        </div>

        {/* Desktop Floating Index button (keeps A4 width 100% stable!) */}
        <button
          type="button"
          onClick={() => setIndexOpen((o) => !o)}
          className="hidden md:inline-flex fixed bottom-6 left-6 z-30 items-center gap-2 rounded-full bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-slate-900/25 transition-transform hover:scale-105 hover:bg-blue-700"
        >
          <ListTree className="h-4 w-4" />
          Index ({doc.sections.length})
        </button>

        {/* Desktop Floating Overlay Drawer (does NOT resize A4 canvas) */}
        {indexOpen && (
          <div className="hidden md:flex fixed inset-y-14 left-0 z-30 w-80 shadow-2xl border-r border-slate-200 bg-white">
            <SectionIndex
              sections={doc.sections}
              activeSectionId={activeSecId}
              editable={editMode}
              onJump={jumpToSection}
              onAddSection={state.addSection}
              onRename={state.renameSection}
              onDuplicate={state.duplicateSection}
              onDelete={state.deleteSection}
              onReorder={state.reorderSections}
              onTogglePdf={state.togglePdfInclude}
              onTogglePageBreak={state.togglePageBreak}
              onClose={() => setIndexOpen(false)}
            />
          </div>
        )}
      </div>

      {/* Mobile bottom floating editing toolbar */}
      <nav
        aria-label="Mobile editor toolbar"
        className="md:hidden fixed bottom-3 inset-x-3 z-30 flex items-center justify-around rounded-2xl border border-slate-200 bg-white/95 backdrop-blur-md px-2 py-2 shadow-xl shadow-slate-900/15"
      >
        <button
          type="button"
          onClick={() => setMobileSheetOpen(true)}
          className="flex flex-col items-center gap-0.5 px-3 py-1 text-[10px] font-medium text-slate-700"
        >
          <ListTree className="h-4 w-4 text-blue-600" />
          Index
        </button>
        <button
          type="button"
          onClick={() => {
            const newId = state.addSection(activeSecId, 1);
            setMobileEditingSecId(newId);
          }}
          className="flex flex-col items-center gap-0.5 px-3 py-1 text-[10px] font-medium text-slate-700"
        >
          <Plus className="h-4 w-4 text-blue-600" />
          Add
        </button>
        <button
          type="button"
          onClick={() => setEditMode((m) => !m)}
          className="flex flex-col items-center gap-0.5 px-3 py-1 text-[10px] font-medium text-slate-700"
        >
          {editMode ? <Pencil className="h-4 w-4 text-blue-600" /> : <BookOpen className="h-4 w-4 text-slate-500" />}
          {editMode ? "Edit" : "Read"}
        </button>
        <button
          type="button"
          disabled={!state.canUndo}
          onClick={state.undo}
          className="flex flex-col items-center gap-0.5 px-3 py-1 text-[10px] font-medium text-slate-700 disabled:opacity-35"
        >
          <Undo2 className="h-4 w-4" />
          Undo
        </button>
        <button
          type="button"
          onClick={() => setExportOpen(true)}
          className="flex flex-col items-center gap-0.5 px-3 py-1 text-[10px] font-semibold text-blue-600"
        >
          <FileDown className="h-4 w-4" />
          PDF
        </button>
      </nav>

      {/* Mobile Index Bottom Sheet */}
      {mobileSheetOpen && (
        <div className="md:hidden fixed inset-0 z-50 flex flex-col justify-end">
          <div
            className="absolute inset-0 bg-slate-900/40 backdrop-blur-[2px]"
            onClick={() => setMobileSheetOpen(false)}
          />
          <div className="relative z-10 h-[78vh] rounded-t-3xl bg-white shadow-2xl overflow-hidden flex flex-col">
            <div className="mx-auto mt-2.5 h-1.5 w-12 rounded-full bg-slate-200" />
            <div className="flex-1 overflow-hidden">
              <SectionIndex
                sections={doc.sections}
                activeSectionId={activeSecId}
                editable={editMode}
                onJump={jumpToSection}
                onAddSection={state.addSection}
                onRename={state.renameSection}
                onDuplicate={state.duplicateSection}
                onDelete={state.deleteSection}
                onReorder={state.reorderSections}
                onTogglePdf={state.togglePdfInclude}
                onTogglePageBreak={state.togglePageBreak}
                onClose={() => setMobileSheetOpen(false)}
              />
            </div>
          </div>
        </div>
      )}

      {/* Mobile Full-screen Section Editor Panel */}
      {mobileEditingSec && (
        <div className="md:hidden fixed inset-0 z-50 flex flex-col bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <div className="min-w-0 flex-1 pr-3">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-blue-600">
                Editing Section
              </p>
              <input
                value={mobileEditingSec.title}
                onChange={(e) => state.renameSection(mobileEditingSec.id, e.target.value)}
                className="w-full text-base font-bold text-slate-900 focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={() => setMobileEditingSecId(null)}
              className="rounded-xl bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white"
            >
              Done
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {mobileEditingSec.blocks.map((blk, bIdx) => (
              <BlockEditor
                key={blk.id}
                block={blk}
                editable={true}
                isFirst={bIdx === 0}
                isLast={bIdx === mobileEditingSec.blocks.length - 1}
                onUpdate={(patch) => state.updateBlock(mobileEditingSec.id, blk.id, patch)}
                onDelete={() => state.deleteBlock(mobileEditingSec.id, blk.id)}
                onDuplicate={() => state.duplicateBlock(mobileEditingSec.id, blk.id)}
                onMove={(dir) => state.moveBlock(mobileEditingSec.id, blk.id, dir)}
              />
            ))}
            <AddBlockMenu onAdd={(type) => state.addBlock(mobileEditingSec.id, type)} />
          </div>
        </div>
      )}

      {/* PDF Export Studio Modal */}
      {exportOpen && (
        <PdfExportStudio
          doc={doc}
          onClose={() => setExportOpen(false)}
          onDownloadServerPdf={onDownloadServerPdf}
          onReorderSection={state.reorderSections}
        />
      )}
    </div>
  );
}
