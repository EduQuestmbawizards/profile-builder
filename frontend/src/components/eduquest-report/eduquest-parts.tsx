"use client";

import { ExternalLink, Sparkles } from "lucide-react";
import { cellText, cleanText, isDeadlinePast, isValidHttpsUrl, shortLinkLabel } from "./report-utils";

export function EduQuestLogo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center select-none ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/eduquest-logo.png"
        alt="EduQuest — Reimagining Education"
        className="h-10 w-auto object-contain"
      />
    </span>
  );
}

export function EduQuestSheet({
  id,
  children,
  className = "",
  isCover = false,
}: {
  id?: string;
  children: React.ReactNode;
  className?: string;
  isCover?: boolean;
}) {
  return (
    <section
      id={id}
      className={`eduquest-sheet relative mx-auto w-full max-w-[900px] scroll-mt-6 p-[6px] shadow-[0_2px_14px_rgba(15,23,42,0.08)] print:shadow-none print:max-w-none ${
        isCover ? "bg-[#dbeafe]" : "bg-white"
      } ${className}`}
    >
      {/* Thin double black border matching the EduQuest PDF */}
      <div className="border-[1.5px] border-black p-[3px] min-h-[240px]">
        <div
          className={`border border-black px-6 py-7 sm:px-10 sm:py-9 ${
            isCover ? "bg-[#e0f2fe]" : "bg-white"
          }`}
        >
          <div className="mb-6 flex items-center justify-between">
            <EduQuestLogo />
          </div>
          {children}
        </div>
      </div>
    </section>
  );
}

export function CoverSheet({
  studentName,
  studentClass,
  intendedMajor,
  dateLabel,
}: {
  studentName: string;
  studentClass: string;
  intendedMajor: string;
  dateLabel: string;
}) {
  return (
    <EduQuestSheet id="sec-cover" isCover>
      <div className="flex flex-col items-center text-center py-8 sm:py-14">
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-[#1e3a8a] mb-3">
          EduQuest Mentorship Services
        </p>
        <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-[#0f172a] leading-[1.12] max-w-xl">
          The Ultimate Guide to Profile Building
        </h1>
        <p className="mt-4 text-[15px] text-slate-700 max-w-md leading-relaxed">
          A personalised 1-to-1 mentorship and college readiness blueprint.
        </p>

        {/* Clean academic illustration */}
        <div className="my-10" aria-hidden="true">
          <svg width="260" height="150" viewBox="0 0 260 150" className="mx-auto">
            <rect x="40" y="96" width="180" height="12" rx="3" fill="#1e3a8a" />
            <rect x="52" y="80" width="156" height="16" rx="3" fill="#0d9488" />
            <rect x="64" y="64" width="132" height="16" rx="3" fill="#2563eb" />
            <polygon points="130,18 68,46 130,70 192,46" fill="#0f172a" />
            <polygon points="130,24 80,46 130,64 180,46" fill="#1e40af" />
            <line x1="192" y1="46" x2="192" y2="76" stroke="#f59e0b" strokeWidth="3" />
            <circle cx="192" cy="78" r="4" fill="#f59e0b" />
            <circle cx="32" cy="40" r="6" fill="#fbbf24" opacity="0.85" />
            <circle cx="228" cy="36" r="5" fill="#e11d48" opacity="0.8" />
            <circle cx="22" cy="112" r="4" fill="#0d9488" opacity="0.8" />
            <circle cx="236" cy="116" r="6" fill="#2563eb" opacity="0.7" />
          </svg>
        </div>

        <div className="w-full max-w-md rounded-xl border border-black/20 bg-white/85 px-6 py-4 text-left space-y-1.5 text-[15px]">
          <div className="flex justify-between gap-4">
            <span className="font-semibold text-slate-600">Student</span>
            <span className="font-bold text-slate-900">{studentName}</span>
          </div>
          {studentClass && (
            <div className="flex justify-between gap-4">
              <span className="font-semibold text-slate-600">Class / Grade</span>
              <span className="font-bold text-slate-900">{studentClass}</span>
            </div>
          )}
          {intendedMajor && (
            <div className="flex justify-between gap-4">
              <span className="font-semibold text-slate-600">Intended Field</span>
              <span className="font-bold text-slate-900 text-right">{intendedMajor}</span>
            </div>
          )}
          {dateLabel && (
            <div className="flex justify-between gap-4 pt-1 border-t border-slate-200 text-xs text-slate-500">
              <span>Prepared on</span>
              <span>{dateLabel}</span>
            </div>
          )}
        </div>
      </div>
    </EduQuestSheet>
  );
}

export function TriangleDiagram({
  topPoints,
  leftPoints,
  rightPoints,
}: {
  topPoints?: string[];
  leftPoints?: string[];
  rightPoints?: string[];
}) {
  const ec = topPoints && topPoints.length > 0 ? topPoints : ["Improving Current Activities", "Creating New Opportunities", "Building Strong Connections"];
  const col = leftPoints && leftPoints.length > 0 ? leftPoints : ["Roadmap & Test Prep", "Aiming Colleges", "Exploring Careers"];
  const acad = rightPoints && rightPoints.length > 0 ? rightPoints : ["Choosing Strategically", "AP / Board Subjects", "External Academic Growth"];

  return (
    <div className="my-6 rounded-xl border border-slate-300 bg-slate-50/60 p-5 break-inside-avoid">
      {/* Top node: Extracurriculars */}
      <div className="mx-auto max-w-sm rounded-lg border-2 border-[#dc2626] bg-white px-4 py-3 text-center">
        <div className="text-xs font-extrabold uppercase tracking-wider text-[#dc2626]">
          Extracurriculars
        </div>
        <ul className="mt-1.5 space-y-0.5 text-[13px] text-slate-700">
          {ec.map((p, i) => (
            <li key={i}>{cleanText(p)}</li>
          ))}
        </ul>
      </div>

      {/* Center triangle */}
      <div className="flex justify-center my-2">
        <svg width="260" height="132" viewBox="0 0 260 132" role="img" aria-label="360 Degree Approach">
          <polygon points="130,8 18,124 242,124" fill="#e0f2fe" stroke="#0f172a" strokeWidth="2" />
          <text x="130" y="76" textAnchor="middle" fontSize="13" fontWeight="800" fill="#0f172a">
            360°
          </text>
          <text x="130" y="95" textAnchor="middle" fontSize="12" fontWeight="700" fill="#1e3a8a">
            Approach
          </text>
        </svg>
      </div>

      {/* Bottom nodes: College (left) + Academic Profile (right) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="rounded-lg border-2 border-[#0d9488] bg-white px-4 py-3 text-left">
          <div className="text-xs font-extrabold uppercase tracking-wider text-[#0f766e]">
            College
          </div>
          <ul className="mt-1.5 list-disc pl-4 space-y-0.5 text-[13px] text-slate-700">
            {col.map((p, i) => (
              <li key={i}>{cleanText(p)}</li>
            ))}
          </ul>
        </div>
        <div className="rounded-lg border-2 border-[#1e3a8a] bg-white px-4 py-3 text-left">
          <div className="text-xs font-extrabold uppercase tracking-wider text-[#1e3a8a]">
            Academic Profile
          </div>
          <ul className="mt-1.5 list-disc pl-4 space-y-0.5 text-[13px] text-slate-700">
            {acad.map((p, i) => (
              <li key={i}>{cleanText(p)}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

export function YellowTimeline({
  milestones,
  title,
}: {
  milestones: { period?: string; focus?: string; action_items?: string[]; timing?: string }[];
  title?: string;
}) {
  return (
    <div className="my-5 rounded-xl border border-amber-300 bg-[#fef9c3] p-5 sm:p-6 break-inside-avoid">
      {title && (
        <h3 className="text-sm font-extrabold uppercase tracking-wide text-slate-900 mb-4 underline underline-offset-4">
          {title}
        </h3>
      )}
      <div className="relative border-l-2 border-slate-900 pl-6 space-y-5 ml-2">
        {milestones.map((m, idx) => (
          <div key={idx} className="relative break-inside-avoid">
            <span className="absolute -left-[31px] top-1 h-3.5 w-3.5 rounded-full bg-[#1e3a8a] border-2 border-white shadow-sm" />
            <div className="text-sm font-bold text-slate-900">
              {cleanText(m.period || `Step ${idx + 1}`)}
              {m.timing && (
                <span className="ml-2 text-[11px] font-medium uppercase tracking-wide text-slate-600">
                  ({cleanText(m.timing)})
                </span>
              )}
            </div>
            {m.focus && <p className="mt-0.5 text-[14px] text-slate-800 leading-relaxed">{cleanText(m.focus)}</p>}
            {Array.isArray(m.action_items) && m.action_items.length > 0 && (
              <ul className="mt-1 list-disc pl-5 space-y-0.5 text-[14px] text-slate-800">
                {m.action_items.map((a, i) => (
                  <li key={i}>{cleanText(a)}</li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export function PdfTable({
  headers,
  rows,
  caption,
}: {
  headers: string[];
  rows: (string | { url: string; label?: string } | { text: string; closed?: boolean })[][];
  caption?: string;
}) {
  if (rows.length === 0) return null;
  return (
    <div className="my-4 overflow-x-auto">
      <table className="w-full border-collapse border border-slate-900 text-left text-[13.5px] leading-snug">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="bg-slate-100">
          <tr>
            {headers.map((h, i) => (
              <th
                key={i}
                className="border border-slate-900 px-3 py-2 font-bold text-slate-900 align-top"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, ri) => (
            <tr key={ri} className="even:bg-slate-50/70 break-inside-avoid">
              {r.map((cell, ci) => (
                <td key={ci} className="border border-slate-800 px-3 py-2 text-slate-800 align-top">
                  {typeof cell === "string" ? (
                    cell || <span className="text-slate-400">Not listed</span>
                  ) : "url" in cell ? (
                    <a
                      href={cell.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-blue-700 underline hover:text-blue-900"
                    >
                      {cell.label || shortLinkLabel(cell.url)}
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  ) : (
                    <span>
                      {cell.text || "Not listed"}
                      {cell.closed && (
                        <span className="ml-1.5 inline-block rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-700">
                          Closed
                        </span>
                      )}
                    </span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Build a clean PdfTable from verified V-class opportunity items. */
export function VerifiedItemsTable({
  items,
  caption,
  onAskItem,
}: {
  items: Record<string, unknown>[];
  caption: string;
  onAskItem?: (itemName: string, idx: number) => void;
}) {
  const activeRows = items.filter((it) => it && typeof it === "object");
  if (activeRows.length === 0) return null;
  return (
    <div className="my-4 overflow-x-auto">
      <table className="w-full border-collapse border border-slate-900 text-left text-[13.5px] leading-snug">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-slate-100">
          <tr>
            <th className="border border-slate-900 px-3 py-2 font-bold text-slate-900">Program</th>
            <th className="border border-slate-900 px-3 py-2 font-bold text-slate-900">Details</th>
            <th className="border border-slate-900 px-3 py-2 font-bold text-slate-900">Eligibility</th>
            <th className="border border-slate-900 px-3 py-2 font-bold text-slate-900">Deadline</th>
            <th className="border border-slate-900 px-3 py-2 font-bold text-slate-900">Link</th>
            {onAskItem && (
              <th className="no-print border border-slate-900 px-3 py-2 font-bold text-slate-900">AI</th>
            )}
          </tr>
        </thead>
        <tbody>
          {activeRows.map((it, idx) => {
            const name = cellText(it.name) || "Program";
            const details = cellText(it.summary || it.relevance_reason || it.why_it_fits_you);
            const eligibility = cellText(it.eligibility) || "Check official site";
            const deadlineRaw = cellText(it.deadline) || "Check official site";
            const past = isDeadlinePast(it.deadline, it.deadline_badge);
            const url = it.source_url;
            return (
              <tr key={idx} className="even:bg-slate-50/70 break-inside-avoid">
                <td className="border border-slate-800 px-3 py-2 font-semibold text-slate-900 align-top">
                  {name}
                </td>
                <td className="border border-slate-800 px-3 py-2 text-slate-800 align-top">
                  {details || <span className="text-slate-400">Not listed</span>}
                </td>
                <td className="border border-slate-800 px-3 py-2 text-slate-800 align-top">
                  {eligibility}
                </td>
                <td className="border border-slate-800 px-3 py-2 text-slate-800 align-top">
                  {deadlineRaw}
                  {past && (
                    <span className="ml-1.5 inline-block rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-700">
                      Closed
                    </span>
                  )}
                </td>
                <td className="border border-slate-800 px-3 py-2 align-top">
                  {isValidHttpsUrl(url) ? (
                    <a
                      href={url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-blue-700 underline hover:text-blue-900"
                    >
                      Official site
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  ) : (
                    <span className="text-slate-400">Check official site</span>
                  )}
                </td>
                {onAskItem && (
                  <td className="no-print border border-slate-800 px-2 py-2 align-top">
                    <button
                      type="button"
                      onClick={() => onAskItem(name, idx)}
                      className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] font-semibold text-blue-700 hover:bg-blue-100"
                    >
                      <Sparkles className="h-3 w-3" />
                      Ask AI
                    </button>
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function HighlightNote({ children }: { children: React.ReactNode }) {
  return (
    <div className="my-4 rounded-lg border-l-4 border-amber-500 bg-[#fef9c3] px-4 py-3 text-[14px] leading-relaxed text-slate-900 break-inside-avoid">
      {children}
    </div>
  );
}
