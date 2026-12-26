"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { StudentReportData, reportV2Api } from "@/lib/api";
import {
  BlockType,
  StudioBlock,
  StudioDocument,
  StudioSection,
  defaultBlock,
  reportToStudioDocument,
  uid,
} from "./types";

export type SaveState = "idle" | "saving" | "saved" | "error";

const STORAGE_PREFIX = "eduquest_studio_v1_";
const MAX_HISTORY = 40;

export function useStudioState(
  report: StudentReportData,
  studentName: string,
  accessToken: string,
  studentId: string,
  isCounsellor: boolean
) {
  const storageKey = `${STORAGE_PREFIX}${report.id}_v${report.version}`;

  const [doc, setDoc] = useState<StudioDocument>(() => {
    if (typeof window !== "undefined") {
      try {
        const raw = window.localStorage.getItem(storageKey);
        if (raw) {
          const parsed = JSON.parse(raw) as StudioDocument;
          if (parsed && Array.isArray(parsed.sections) && parsed.sections.length > 0) {
            return parsed;
          }
        }
      } catch {
        // fall through to fresh conversion
      }
    }
    return reportToStudioDocument(report, studentName);
  });

  const [history, setHistory] = useState<StudioDocument[]>([]);
  const [future, setFuture] = useState<StudioDocument[]>([]);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(null);
  const autosaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const prevReportKey = useRef(`${report.id}_v${report.version}`);

  // Reset cleanly if user switches to a newly generated report version
  useEffect(() => {
    const nextKey = `${report.id}_v${report.version}`;
    if (prevReportKey.current !== nextKey) {
      prevReportKey.current = nextKey;
      setDoc(reportToStudioDocument(report, studentName));
      setHistory([]);
      setFuture([]);
    }
  }, [report, studentName]);

  const scheduleAutosave = useCallback(
    (nextDoc: StudioDocument, changedSectionId?: string) => {
      setSaveState("saving");
      if (autosaveTimer.current) clearTimeout(autosaveTimer.current);
      autosaveTimer.current = setTimeout(async () => {
        try {
          if (typeof window !== "undefined") {
            window.localStorage.setItem(storageKey, JSON.stringify(nextDoc));
          }
          // If counsellor edits a section backed by the server, persist edited marker/content
          if (isCounsellor && changedSectionId && accessToken) {
            const sec = nextDoc.sections.find((s) => s.id === changedSectionId);
            if (sec && sec.sourceSectionId && report.sections.sections_v2?.[sec.sourceSectionId]) {
              const orig = report.sections.sections_v2[sec.sourceSectionId];
              await reportV2Api
                .editCounsellorSection(accessToken, studentId, report.id, sec.sourceSectionId, {
                  hidden: !sec.includeInPdf,
                  payload: {
                    ...(orig.payload || {}),
                    studio_blocks: sec.blocks,
                  },
                })
                .catch(() => {
                  // Keep local autosave intact even if remote save is unavailable
                });
            }
          }
          setSaveState("saved");
          setLastSavedAt(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
        } catch {
          setSaveState("error");
        }
      }, 650);
    },
    [storageKey, isCounsellor, accessToken, studentId, report]
  );

  const commit = useCallback(
    (updater: (prev: StudioDocument) => StudioDocument, changedSectionId?: string) => {
      setDoc((prev) => {
        const next = { ...updater(prev), updatedAt: new Date().toISOString() };
        setHistory((h) => [...h.slice(-(MAX_HISTORY - 1)), prev]);
        setFuture([]);
        scheduleAutosave(next, changedSectionId);
        return next;
      });
    },
    [scheduleAutosave]
  );

  const undo = useCallback(() => {
    setHistory((h) => {
      if (h.length === 0) return h;
      const previous = h[h.length - 1];
      setFuture((f) => [doc, ...f.slice(0, MAX_HISTORY - 1)]);
      setDoc(previous);
      scheduleAutosave(previous);
      return h.slice(0, -1);
    });
  }, [doc, scheduleAutosave]);

  const redo = useCallback(() => {
    setFuture((f) => {
      if (f.length === 0) return f;
      const next = f[0];
      setHistory((h) => [...h.slice(-(MAX_HISTORY - 1)), doc]);
      setDoc(next);
      scheduleAutosave(next);
      return f.slice(1);
    });
  }, [doc, scheduleAutosave]);

  // Global keyboard shortcuts (Ctrl/Cmd+Z, Ctrl/Cmd+Shift+Z)
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea") return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [undo, redo]);

  // Section operations
  const renameDocument = (title: string) => commit((d) => ({ ...d, title }));

  const addSection = (afterId?: string, level: 1 | 2 = 1) => {
    const newSec: StudioSection = {
      id: uid("sec"),
      title: level === 2 ? "New Subsection" : "New Section",
      sectionClass: "CUSTOM",
      level,
      collapsed: false,
      includeInPdf: true,
      pageBreakBefore: false,
      blocks: [defaultBlock("paragraph")],
      edited: true,
    };
    commit((d) => {
      if (!afterId) return { ...d, sections: [...d.sections, newSec] };
      const idx = d.sections.findIndex((s) => s.id === afterId);
      if (idx === -1) return { ...d, sections: [...d.sections, newSec] };
      const copy = [...d.sections];
      copy.splice(idx + 1, 0, newSec);
      return { ...d, sections: copy };
    }, newSec.id);
    return newSec.id;
  };

  const renameSection = (id: string, title: string) =>
    commit(
      (d) => ({
        ...d,
        sections: d.sections.map((s) => (s.id === id ? { ...s, title, edited: true } : s)),
      }),
      id
    );

  const deleteSection = (id: string) =>
    commit((d) => ({ ...d, sections: d.sections.filter((s) => s.id !== id) }));

  const duplicateSection = (id: string) =>
    commit((d) => {
      const idx = d.sections.findIndex((s) => s.id === id);
      if (idx === -1) return d;
      const orig = d.sections[idx];
      const dup: StudioSection = {
        ...orig,
        id: uid("sec"),
        title: `${orig.title} (Copy)`,
        sourceSectionId: undefined,
        blocks: orig.blocks.map((b) => ({ ...JSON.parse(JSON.stringify(b)), id: uid("blk") })),
        edited: true,
      };
      const copy = [...d.sections];
      copy.splice(idx + 1, 0, dup);
      return { ...d, sections: copy };
    });

  const reorderSections = (fromId: string, toId: string) => {
    if (fromId === toId) return;
    commit((d) => {
      const fromIdx = d.sections.findIndex((s) => s.id === fromId);
      const toIdx = d.sections.findIndex((s) => s.id === toId);
      if (fromIdx === -1 || toIdx === -1) return d;
      const copy = [...d.sections];
      const [moved] = copy.splice(fromIdx, 1);
      copy.splice(toIdx, 0, moved);
      return { ...d, sections: copy };
    });
  };

  const toggleCollapseSection = (id: string) =>
    setDoc((d) => ({
      ...d,
      sections: d.sections.map((s) => (s.id === id ? { ...s, collapsed: !s.collapsed } : s)),
    }));

  const togglePdfInclude = (id: string) =>
    commit(
      (d) => ({
        ...d,
        sections: d.sections.map((s) =>
          s.id === id ? { ...s, includeInPdf: !s.includeInPdf, edited: true } : s
        ),
      }),
      id
    );

  const togglePageBreak = (id: string) =>
    commit(
      (d) => ({
        ...d,
        sections: d.sections.map((s) =>
          s.id === id ? { ...s, pageBreakBefore: !s.pageBreakBefore } : s
        ),
      }),
      id
    );

  // Block operations
  const addBlock = (sectionId: string, type: BlockType, afterBlockId?: string) =>
    commit((d) => {
      const blk = defaultBlock(type);
      return {
        ...d,
        sections: d.sections.map((s) => {
          if (s.id !== sectionId) return s;
          if (!afterBlockId) return { ...s, blocks: [...s.blocks, blk], edited: true };
          const idx = s.blocks.findIndex((b) => b.id === afterBlockId);
          const copy = [...s.blocks];
          copy.splice(idx === -1 ? copy.length : idx + 1, 0, blk);
          return { ...s, blocks: copy, edited: true };
        }),
      };
    }, sectionId);

  const updateBlock = (sectionId: string, blockId: string, patch: Partial<StudioBlock>) =>
    commit(
      (d) => ({
        ...d,
        sections: d.sections.map((s) =>
          s.id !== sectionId
            ? s
            : {
                ...s,
                edited: true,
                blocks: s.blocks.map((b) => (b.id === blockId ? { ...b, ...patch } : b)),
              }
        ),
      }),
      sectionId
    );

  const deleteBlock = (sectionId: string, blockId: string) =>
    commit(
      (d) => ({
        ...d,
        sections: d.sections.map((s) =>
          s.id !== sectionId
            ? s
            : { ...s, edited: true, blocks: s.blocks.filter((b) => b.id !== blockId) }
        ),
      }),
      sectionId
    );

  const duplicateBlock = (sectionId: string, blockId: string) =>
    commit(
      (d) => ({
        ...d,
        sections: d.sections.map((s) => {
          if (s.id !== sectionId) return s;
          const idx = s.blocks.findIndex((b) => b.id === blockId);
          if (idx === -1) return s;
          const dup = { ...JSON.parse(JSON.stringify(s.blocks[idx])), id: uid("blk") };
          const copy = [...s.blocks];
          copy.splice(idx + 1, 0, dup);
          return { ...s, blocks: copy, edited: true };
        }),
      }),
      sectionId
    );

  const moveBlock = (sectionId: string, blockId: string, dir: -1 | 1) =>
    commit(
      (d) => ({
        ...d,
        sections: d.sections.map((s) => {
          if (s.id !== sectionId) return s;
          const idx = s.blocks.findIndex((b) => b.id === blockId);
          const nextIdx = idx + dir;
          if (idx === -1 || nextIdx < 0 || nextIdx >= s.blocks.length) return s;
          const copy = [...s.blocks];
          const [moved] = copy.splice(idx, 1);
          copy.splice(nextIdx, 0, moved);
          return { ...s, blocks: copy, edited: true };
        }),
      }),
      sectionId
    );

  const resetFromServer = () => {
    try {
      window.localStorage.removeItem(storageKey);
    } catch {
      // ignore
    }
    const fresh = reportToStudioDocument(report, studentName);
    setDoc(fresh);
    setHistory([]);
    setFuture([]);
    setSaveState("idle");
  };

  return {
    doc,
    saveState,
    lastSavedAt,
    canUndo: history.length > 0,
    canRedo: future.length > 0,
    undo,
    redo,
    renameDocument,
    addSection,
    renameSection,
    deleteSection,
    duplicateSection,
    reorderSections,
    toggleCollapseSection,
    togglePdfInclude,
    togglePageBreak,
    addBlock,
    updateBlock,
    deleteBlock,
    duplicateBlock,
    moveBlock,
    resetFromServer,
  };
}
