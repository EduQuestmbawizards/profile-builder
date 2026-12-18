from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.config import Settings
from app.llm.gemini_client import call_gemini_json
from app.llm.profiler import ProfilerOutput


def _extract_grade_number(grade_str: str, stage_str: str) -> int:
    for src in (grade_str or "", stage_str or ""):
        m = re.search(r"\b(9|10|11|12)\b", src)
        if m:
            return int(m.group(1))
        low = src.lower()
        if "xii" in low:
            return 12
        if "xi" in low:
            return 11
        if "ix" in low:
            return 9
        if "x" in low:
            return 10
    return 11


def build_timeline_skeleton(
    *,
    profiler_output: ProfilerOutput,
    sanitized_profile: dict[str, Any],
    today: date | None = None,
) -> dict[str, Any]:
    """Deterministically build a grade- and country-aware month-wise timeline skeleton."""
    ref_today = today or date.today()
    sp = profiler_output.structured_profile
    grade_num = _extract_grade_number(
        sp.grade or str(sanitized_profile.get("class") or ""),
        sp.academic_stage,
    )
    countries = [c.strip() for c in (sp.target_countries or sanitized_profile.get("countries") or ["India"]) if str(c).strip()]
    countries_low = {c.lower() for c in countries}
    intake_year = sp.target_intake_year or (ref_today.year + max(1, 13 - grade_num))

    has_us = any(k in countries_low for k in ("us", "usa", "united states"))
    has_uk = any(k in countries_low for k in ("uk", "united kingdom"))
    has_india = "india" in countries_low

    if grade_num >= 12:
        stage_label = "12th Standard"
        milestones = [
            {"period": "June – July", "focus": "Shortlist max 12 colleges (5–6 Dream, 6–7 Target, 3–4 Safe) & scholarship sheet", "timing": "typical"},
            {"period": "August", "focus": "Applications open (Common App / Coalition / QuestBridge / UCAS / Indian portals)", "timing": "typical"},
            {"period": "September – October", "focus": "Collect predicted scores, LORs, draft early essays, and prepare financial aid forms (CSS Profile if US)", "timing": "typical"},
            {"period": "November", "focus": "Early Action / Early Decision / Oxbridge & early deadlines (typical Nov 1–30)", "timing": "typical"},
            {"period": "December", "focus": "Regular Decision & winter deadlines (typical Dec–Jan); balance 12th board prep", "timing": "typical"},
            {"period": "January – March", "focus": "Board exams & Indian entrance / university rounds (if applicable)", "timing": "typical"},
            {"period": "April", "focus": "Complete English proficiency tests (TOEFL / IELTS / PTE) if required", "timing": "typical"},
            {"period": "May – July", "focus": "Offers, fee deposit, visa documentation, and pre-departure orientation", "timing": "typical"},
            {"period": "August", "focus": "University matriculation & departure", "timing": "typical"},
        ]
    elif grade_num == 11:
        stage_label = "11th Standard"
        milestones = [
            {"period": "June – July", "focus": "Consolidate Grade 11 academic focus, launch flagship passion/research project", "timing": "typical"},
            {"period": "August – September", "focus": "Begin structured SAT/ACT diagnostic and AP/board-equivalent planning", "timing": "typical"},
            {"period": "October – November", "focus": "Enter international competitions & Olympiads aligned to intended major", "timing": "typical"},
            {"period": "December – January", "focus": "Apply to pre-college summer programs & virtual research internships", "timing": "typical"},
            {"period": "February – March", "focus": "Take first SAT/ACT attempt (March/May window) and complete Grade 11 finals", "timing": "typical"},
            {"period": "April – May", "focus": "Submit research paper/articles to high-school journals & build extracurricular binder", "timing": "typical"},
            {"period": "June – July (Rising 12th)", "focus": "Finalize 12-college list (Dream/Target/Safe) and begin personal statement drafting", "timing": "typical"},
        ]
    else:
        stage_label = f"{grade_num}th Standard"
        milestones = [
            {"period": "Quarter 1 (Jun – Aug)", "focus": "Explore core subject strengths, join 2–3 aligned school clubs, start reading/courses", "timing": "typical"},
            {"period": "Quarter 2 (Sep – Nov)", "focus": "Enter beginner/junior competitions and start a documented skill portfolio", "timing": "typical"},
            {"period": "Quarter 3 (Dec – Feb)", "focus": "Launch a community teaching or small self-driven project during school breaks", "timing": "typical"},
            {"period": "Quarter 4 (Mar – May)", "focus": "Apply to summer camps/online courses and plan smooth transition to Grade 11", "timing": "typical"},
        ]

    tips = [
        'Scholarship search tip: search `"<college name> international undergraduate student scholarships"` on official university financial-aid pages.',
    ]
    if has_us:
        tips.append("US Financial Aid tip: check whether your shortlisted US universities require the CSS Profile in addition to admissions forms.")
    if has_uk:
        tips.append("UK UCAS tip: track early UCAS deadlines if applying to Oxford, Cambridge, or medicine/veterinary courses.")
    if has_india:
        tips.append("India Admissions tip: track CUET, Ashoka/Krea rounds, and board exam schedules alongside global deadlines.")

    return {
        "grade": grade_num,
        "stage_label": stage_label,
        "target_intake_year": intake_year,
        "target_countries": countries,
        "college_sheet_guidance": {
            "max_colleges": 12,
            "dream": "5–6 Dream",
            "target": "6–7 Target",
            "safe": "3–4 Safe",
        },
        "milestones": milestones,
        "tips": tips,
        "sat_prep_note": "SAT test windows typically run in March, May, August, October, and December — confirm exact dates on College Board.",
    }


_TIMELINE_WORDING_PROMPT = """You are polishing the wording of an Academic Roadmap & Timeline skeleton for a student.
Input contains:
- `skeleton`: Python-built grade- and country-aware milestones (each marked timing: "typical")
- `profile`: anonymized student profile
- `verified_opportunities`: verified opportunities that may have real deadlines

RULES:
- Address the student directly as "you".
- Keep every milestone's `period` and `timing: "typical"` intact unless referencing an explicit verified item from `verified_opportunities`.
- NEVER invent deadlines, fees, or URLs.
- Return JSON:
{
  "intro": "1-2 sentences introducing this tentative planner tailored to your grade and target countries",
  "milestones": [
    {"period": "...", "action_items": ["...", "..."], "timing": "typical"}
  ]
}"""


def build_timeline_section(
    *,
    profiler_output: ProfilerOutput,
    sanitized_profile: dict[str, Any],
    verified_opportunities: list[dict[str, Any]],
    settings: Settings,
    today: date | None = None,
    llm_fn: Any = None,
) -> dict[str, Any]:
    """Build Class T Academic Roadmap & Timeline combining deterministic skeleton + AI wording."""
    skeleton = build_timeline_skeleton(
        profiler_output=profiler_output,
        sanitized_profile=sanitized_profile,
        today=today,
    )
    caller = llm_fn or call_gemini_json
    try:
        polished = caller(
            system_prompt=_TIMELINE_WORDING_PROMPT,
            user_payload={
                "skeleton": skeleton,
                "profile": sanitized_profile,
                "verified_opportunities": [
                    {
                        "name": v.get("name"),
                        "category": v.get("category"),
                        "deadline": v.get("deadline"),
                        "source_url": v.get("source_url"),
                    }
                    for v in verified_opportunities[:12]
                    if isinstance(v, dict)
                ],
            },
            settings=settings,
        )
        if isinstance(polished, dict) and isinstance(polished.get("milestones"), list):
            skeleton["intro"] = str(polished.get("intro") or "").strip()
            skeleton["milestones"] = polished["milestones"]
    except Exception:
        skeleton["intro"] = (
            f"This tentative planner is tailored for your {skeleton['stage_label']} year "
            f"targeting {skeleton['target_intake_year']} intake. Confirm exact dates on official portals."
        )
        for m in skeleton["milestones"]:
            m["action_items"] = [m.get("focus", "")]
    return skeleton
