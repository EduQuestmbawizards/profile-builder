"use client";

import { ExternalLink, Star } from "lucide-react";
import { DecisionValue, PlannerStatus } from "@/types/planner";

export const DECISION_OPTIONS: DecisionValue[] = [
  "Pending Decision",
  "Watchlist",
  "Approved by Family",
  "Deferred",
];

const STATUS_LABEL: Record<PlannerStatus, string> = {
  generating: "Generating",
  draft: "Draft",
  pending_approval: "Pending Parental Approval",
  published: "Approved & Published",
};

export function ApprovalBadge({ status }: { status: PlannerStatus }) {
  const isPub = status === "published";
  return (
    <span
      className={`inline-flex items-center rounded-lg border px-2.5 py-1 text-[11px] font-semibold ${
        isPub
          ? "border-emerald-300 bg-emerald-50 text-emerald-800"
          : "border-amber-300 bg-amber-50 text-amber-800"
      }`}
    >
      {STATUS_LABEL[status] || "Pending Parental Approval"}
    </span>
  );
}

export function Panel({
  title,
  status,
  children,
  headerAction,
}: {
  title: string;
  status: PlannerStatus;
  children: React.ReactNode;
  headerAction?: React.ReactNode;
}) {
  return (
    <div className="mb-5 rounded-[16px] border border-[#e2e8f0] bg-white p-5 sm:p-6 shadow-[0_2px_5px_rgba(15,23,42,0.04)]">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-heading text-[21px] sm:text-[23px] font-bold text-[#0f172a]">
          {title}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          {headerAction}
          <ApprovalBadge status={status} />
        </div>
      </div>
      {children}
    </div>
  );
}

export function FlowChain({ steps }: { steps: string[] }) {
  return (
    <div className="my-4 rounded-lg border-l-4 border-[#0D7377] bg-[#f0fdfa] p-4 text-center font-bold text-[#1B365D]">
      {steps.map((step, i) => (
        <div key={i}>
          <div className="text-sm">{step}</div>
          {i < steps.length - 1 && (
            <div className="my-1 text-[#0D7377]" aria-hidden="true">
              ↓
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export function FormulaBox({ children }: { children: React.ReactNode }) {
  return (
    <div className="my-4 rounded-lg border-l-4 border-[#0D7377] bg-[#f0fdfa] p-4 font-heading text-base font-bold text-[#1B365D]">
      {children}
    </div>
  );
}

export function QuoteBox({ children }: { children: React.ReactNode }) {
  return (
    <blockquote className="my-4 rounded-lg border-l-4 border-[#0D7377] bg-[#f0fdfa] p-4 text-[14px] italic leading-relaxed text-[#1e293b]">
      {children}
    </blockquote>
  );
}

export function DecisionSelect({
  value,
  onChange,
  disabled,
  ariaLabel = "Family decision",
}: {
  value: DecisionValue;
  onChange: (next: DecisionValue) => void;
  disabled?: boolean;
  ariaLabel?: string;
}) {
  return (
    <select
      aria-label={ariaLabel}
      disabled={disabled}
      value={value}
      onChange={(e) => onChange(e.target.value as DecisionValue)}
      className="rounded-lg border border-amber-300 bg-amber-50 px-2 py-1 text-xs font-medium text-amber-900 focus:border-[#0D7377] focus:outline-none disabled:opacity-60"
    >
      {DECISION_OPTIONS.map((opt) => (
        <option key={opt} value={opt}>
          {opt}
        </option>
      ))}
    </select>
  );
}

export function StarRating({ value }: { value?: number | null }) {
  if (!value) return <span className="text-xs text-slate-400">—</span>;
  return (
    <span
      className="inline-flex items-center gap-0.5 text-amber-500"
      aria-label={`${value} out of 5 stars`}
    >
      {Array.from({ length: Math.min(5, Math.max(1, value)) }).map((_, i) => (
        <Star key={i} className="h-3.5 w-3.5 fill-amber-400 text-amber-500" />
      ))}
    </span>
  );
}

export function SourceLinkBadge({
  url,
  label = "Official source",
}: {
  url?: string | null;
  label?: string;
}) {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-[#0f766e] underline hover:text-[#0D7377]"
    >
      {label}
      <ExternalLink className="h-3 w-3 shrink-0" />
    </a>
  );
}
