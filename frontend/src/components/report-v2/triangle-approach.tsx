"use client";

interface Pillar {
  label?: string;
  points?: string[];
}

export function TriangleApproach({
  triangle,
}: {
  triangle?: {
    center?: string;
    top?: Pillar;
    bottom_left?: Pillar;
    bottom_right?: Pillar;
  };
}) {
  const top = triangle?.top || { label: "EXTRACURRICULARS", points: ["Improving Current Activities", "Creating New Opportunities", "Building Strong Connections"] };
  const bl = triangle?.bottom_left || { label: "COLLEGE", points: ["Roadmap and Test Prep", "Aiming College", "Exploring Careers"] };
  const br = triangle?.bottom_right || { label: "ACADEMIC PROFILE", points: ["Choosing Strategically", "AP / Board Subjects & Schedule", "Other Academic Growth"] };

  return (
    <div className="rounded-xl border border-teal-200 bg-gradient-to-b from-teal-50/60 to-white p-5">
      <div className="max-w-md mx-auto text-center mb-3">
        <div className="text-xs font-bold tracking-wider uppercase text-red-700">{top.label}</div>
        <div className="text-xs text-slate-700 mt-1">{(top.points || []).join(" · ")}</div>
      </div>

      <div className="flex justify-center my-2">
        <svg width="280" height="150" viewBox="0 0 280 150" role="img" aria-label="EduQuest Proven 360° Approach">
          <polygon points="140,12 28,136 252,136" fill="#f0fdfa" stroke="#0f172a" strokeWidth="2" />
          <text x="140" y="84" textAnchor="middle" className="fill-slate-900 text-xs font-bold">
            Proven
          </text>
          <text x="140" y="102" textAnchor="middle" className="fill-teal-700 text-xs font-bold">
            360° Approach
          </text>
        </svg>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-2">
        <div className="rounded-lg bg-white border border-slate-200 p-3">
          <div className="text-xs font-bold tracking-wider uppercase text-emerald-700">{bl.label}</div>
          <ul className="mt-1.5 space-y-1 text-xs text-slate-700 list-disc pl-4">
            {(bl.points || []).map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </div>
        <div className="rounded-lg bg-white border border-slate-200 p-3">
          <div className="text-xs font-bold tracking-wider uppercase text-blue-800">{br.label}</div>
          <ul className="mt-1.5 space-y-1 text-xs text-slate-700 list-disc pl-4">
            {(br.points || []).map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
