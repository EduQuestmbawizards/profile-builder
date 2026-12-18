"use client";

export interface TimelineMilestone {
  period?: string;
  focus?: string;
  action_items?: string[];
  timing?: string;
}

export function TimelineView({
  stageLabel,
  intakeYear,
  intro,
  milestones,
  tips,
  satPrepNote,
}: {
  stageLabel?: string;
  intakeYear?: number;
  intro?: string;
  milestones: TimelineMilestone[];
  tips?: string[];
  satPrepNote?: string;
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-sm font-semibold text-blue-900">
          {stageLabel || "Academic"} Timeline {intakeYear ? `· Target Intake ${intakeYear}` : ""}
        </div>
        <span className="text-xs bg-amber-50 text-amber-800 border border-amber-200 rounded-full px-2.5 py-0.5 font-medium">
          Tentative Planner (typical windows)
        </span>
      </div>
      {intro && <p className="text-sm text-slate-700">{intro}</p>}

      <div className="relative border-l-2 border-teal-500 pl-5 space-y-4 ml-2">
        {milestones.map((m, idx) => (
          <div key={idx} className="relative rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
            <span className="absolute -left-[27px] top-4 h-3 w-3 rounded-full bg-blue-900 ring-4 ring-teal-50" />
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold text-slate-900">{m.period}</span>
              <span className="text-[11px] uppercase tracking-wide px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                {m.timing || "typical"}
              </span>
            </div>
            {m.focus && <p className="text-sm text-slate-700 mt-1">{m.focus}</p>}
            {Array.isArray(m.action_items) && m.action_items.length > 0 && (
              <ul className="mt-1.5 list-disc pl-4 space-y-1 text-sm text-slate-700">
                {m.action_items.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>

      {tips && tips.length > 0 && (
        <div className="rounded-lg bg-sky-50 border border-sky-200 p-3 text-xs text-sky-900 space-y-1">
          {tips.map((t, i) => (
            <div key={i}>• {t}</div>
          ))}
        </div>
      )}
      {satPrepNote && <p className="text-xs text-slate-500">{satPrepNote}</p>}
    </div>
  );
}
