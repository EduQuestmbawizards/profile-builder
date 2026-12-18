"use client";

import { ExternalLink, ShieldCheck } from "lucide-react";

export function DeadlineBadge({ badge, daysLeft }: { badge?: string; daysLeft?: number | null }) {
  const b = (badge || "Not announced").trim();
  let cls = "bg-slate-100 text-slate-700 border-slate-200";
  if (b === "Closing soon") cls = "bg-red-50 text-red-700 border-red-200";
  else if (b === "Open") cls = "bg-emerald-50 text-emerald-700 border-emerald-200";
  else if (b === "Rolling") cls = "bg-sky-50 text-sky-700 border-sky-200";
  else if (b === "Expected") cls = "bg-amber-50 text-amber-800 border-amber-200";
  else if (b === "Closed") cls = "bg-slate-200 text-slate-600 border-slate-300";

  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${cls}`}>
      {b}
      {typeof daysLeft === "number" && daysLeft >= 0 && (b === "Open" || b === "Closing soon") ? (
        <span>({daysLeft}d)</span>
      ) : null}
    </span>
  );
}

export function VerifiedBadge({ verifiedOn }: { verifiedOn?: string }) {
  if (!verifiedOn) return null;
  return (
    <span className="inline-flex items-center gap-1 text-xs text-teal-700 bg-teal-50 border border-teal-200 rounded-full px-2 py-0.5">
      <ShieldCheck className="h-3 w-3" />
      Verified {verifiedOn}
    </span>
  );
}

export function SourceLink({ url, label = "Official source" }: { url?: string; label?: string }) {
  const s = (url || "").trim();
  if (!s.startsWith("https://")) {
    return <span className="text-xs text-slate-500">Not found, check official page</span>;
  }
  return (
    <a
      href={s}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
    >
      {label}
      <ExternalLink className="h-3 w-3" />
    </a>
  );
}
