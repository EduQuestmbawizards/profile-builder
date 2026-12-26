"""Parse reference HTML strictly as shared general opportunity catalog data.

Rules enforced:
- NEVER imports student personal details (name, strengths, fit notes, "Academic fit: YES", etc.).
- Strips tracking query parameters (utm_*, fbclid, gclid).
- Marks verification_status='verified' ONLY when an official source URL AND check date/official
  confirmation are present for that row. Social-media/third-party sources stay 'unverified'.
- Missing organizer or watchlist rows stay 'watchlist'.
- Past cycles stay 'previous_cycle'.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from psycopg.rows import dict_row

from app.planner_schema import strip_tracking_params

DEFAULT_REFERENCE_HTML = Path(r"c:\Users\priya\Downloads\eduquest_shreya_corrected_planner.html")

_STUDENT_LEAK_PATTERNS = [
    re.compile(r"\bshreya\b", re.IGNORECASE),
    re.compile(r"\bher\s+(debate|accountancy|intended|interest|strengths?|profile|leadership)\b", re.IGNORECASE),
    re.compile(r"\bshe\s+(can|is|will|has|wants?)\b", re.IGNORECASE),
    re.compile(r"academic\s+fit\s*:\s*yes[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"graduation\s+fit\s*:\s*yes[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"particularly\s+relevant\s+because[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"excellent\s+intersection\s+of[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"directly\s+aligned\s+with[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"extremely\s+relevant\s+to\s+the\s+proposed[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"expected\s+class\s+of\s+2028[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"\bconfirm\s+dob\b[^.;]*[.;]?", re.IGNORECASE),
    re.compile(r"\(confirmed\s+by\s+eduquest\)", re.IGNORECASE),
]

_THIRD_PARTY_MARKERS = ("instagram", "@lumiere_edu", "third-party", "not yet checked against organizer")
_WATCHLIST_MARKERS = ("verification pending", "exact offering, cycle or local eligibility")
_LAST_CYCLE_MARKERS = ("last cycle", "2027 dates not verified", "2027 deadline not verified")

DEFAULT_LEARNING_PLATFORMS = [
    {
        "platform": "Aptech Learning",
        "role": "Advanced instructor-led technical development — structured learning, faculty interaction, practical implementation and substantial project work.",
    },
    {
        "platform": "Coursera",
        "role": "Advanced self-paced global learning — university and industry-led courses to deepen domain-specific quantitative and technical skills.",
    },
    {
        "platform": "edX",
        "role": "Advanced academic exploration — university-level coursework in quantitative, scientific, business, and interdisciplinary fields.",
    },
]


def scrub_student_text(text: str) -> str:
    """Remove any student-specific commentary, keeping only general programme facts."""
    cleaned = re.sub(r"[↗\u2197]+", "", (text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    for pat in _STUDENT_LEAK_PATTERNS:
        cleaned = pat.sub("", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned)
    return cleaned.strip(" •-,;")


class _TableExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_section: str | None = None
        self.in_table = False
        self.in_tr = False
        self.in_cell = False
        self.in_h2 = False
        self.cur_h2 = ""
        self.cur_heading = ""
        self.cur_cell_text: list[str] = []
        self.cur_cell_links: list[str] = []
        self.cur_row: list[tuple[str, list[str]]] = []
        self.cur_table_rows: list[list[tuple[str, list[str]]]] = []
        self.tables: list[tuple[str, str, list[list[tuple[str, list[str]]]]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: v or "" for k, v in attrs}
        if tag == "section" and attr_map.get("id") in ("competition", "enrichment", "summer"):
            self.in_section = attr_map["id"]
        elif tag == "h2" and self.in_section:
            self.in_h2 = True
            self.cur_h2 = ""
        elif tag == "table" and self.in_section:
            self.in_table = True
            self.cur_table_rows = []
        elif tag == "tr" and self.in_table:
            self.in_tr = True
            self.cur_row = []
        elif tag in ("th", "td") and self.in_tr:
            self.in_cell = True
            self.cur_cell_text = []
            self.cur_cell_links = []
        elif tag == "a" and self.in_cell and attr_map.get("href"):
            self.cur_cell_links.append(attr_map["href"])

    def handle_data(self, data: str) -> None:
        if self.in_h2:
            self.cur_h2 += data
        if self.in_cell:
            self.cur_cell_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h2" and self.in_h2:
            self.in_h2 = False
            self.cur_heading = re.sub(r"\s+", " ", self.cur_h2).strip()
        elif tag in ("th", "td") and self.in_cell:
            self.in_cell = False
            txt = re.sub(r"\s+", " ", " ".join(self.cur_cell_text)).strip()
            self.cur_row.append((txt, list(self.cur_cell_links)))
        elif tag == "tr" and self.in_tr:
            self.in_tr = False
            if self.cur_row:
                self.cur_table_rows.append(self.cur_row)
        elif tag == "table" and self.in_table:
            self.in_table = False
            if self.in_table is False and self.in_section and self.cur_table_rows:
                self.tables.append((self.in_section, self.cur_heading, self.cur_table_rows))
        elif tag == "section" and self.in_section:
            self.in_section = None


def _classify_source_and_status(
    combined_text: str,
    links: list[str],
    section_heading: str,
    kind: str,
) -> tuple[str | None, str, str, str | None]:
    low = combined_text.lower()
    head_low = section_heading.lower()

    cleaned_url: str | None = None
    for raw_u in links:
        u = strip_tracking_params(raw_u)
        if u:
            cleaned_url = u
            break

    if "watchlist" in head_low or any(m in low for m in _WATCHLIST_MARKERS):
        return cleaned_url, "none" if not cleaned_url else "third_party", "watchlist", "Verification pending — confirm organizer, cycle and eligibility."

    if any(m in low for m in _THIRD_PARTY_MARKERS) or "independent recheck" in low or "recheck pending" in low:
        return cleaned_url, ("third_party" if cleaned_url else "none"), "unverified", "Independent recheck of current course, eligibility, and deadlines pending."

    if any(m in low for m in _LAST_CYCLE_MARKERS):
        return (
            cleaned_url,
            "official" if cleaned_url else "none",
            "previous_cycle",
            "Last cycle reference only; upcoming cycle dates not yet verified.",
        )

    has_official_claim = ("official:" in low or "official 2027" in low or "official course page" in low) and bool(cleaned_url)
    if has_official_claim:
        return cleaned_url, "official", "auto_checked", "Official source cited in reference audit. Pending admin approval to mark verified."

    if cleaned_url and kind == "enrichment":
        return cleaned_url, "official", "unverified", "Reference source link preserved; confirm current eligibility and session."

    return cleaned_url, ("third_party" if cleaned_url else "none"), "unverified", "Not yet verified against current official organizer page."


def _infer_fields(category_text: str, name: str) -> list[str]:
    low = f"{category_text} {name}".lower()
    fields: list[str] = []
    for kw, tag in [
        ("finance", "finance"),
        ("invest", "finance"),
        ("econom", "economics"),
        ("business", "business"),
        ("entrepreneur", "entrepreneurship"),
        ("data science", "data_science"),
        ("analytics", "data_science"),
        ("essay", "writing"),
        ("writing", "writing"),
        ("speaking", "communication"),
        ("science", "science"),
        ("genetics", "biology"),
        ("tutor", "education"),
    ]:
        if kw in low and tag not in fields:
            fields.append(tag)
    return fields or ["general"]


def _infer_stars(raw: str) -> int | None:
    cnt = raw.count("⭐")
    return cnt if 1 <= cnt <= 5 else None


def _parse_grades(elig: str) -> list[int]:
    m = re.search(r"grades?(?:\s+ranges?)?\s*\(?\s*(\d{1,2})\s*[-–]\s*(\d{1,2})", elig.lower())
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        if 1 <= lo <= hi <= 12:
            return list(range(lo, hi + 1))
    return []


def _parse_grad_years(elig_raw: str) -> list[int]:
    """Extract real graduation-year eligibility rules (e.g., 2028-2030, Class of 2028) BEFORE scrubbing."""
    low = elig_raw.lower()
    # Range like 2028–2030 or 2028-2030
    m = re.search(r"\b(202[6-9]|203[0-5])\s*[-–]\s*(202[6-9]|203[0-5])\b", low)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        if lo <= hi and (hi - lo) <= 6:
            return list(range(lo, hi + 1))
    # Explicit "Class of 2028" or "Graduation fit: YES (2028)"
    m2 = re.search(r"(?:class\s+of|graduation\s+fit[^0-9]{0,20})\s*\(?(202[6-9]|203[0-5])\)?", low)
    if m2:
        return [int(m2.group(1))]
    return []


_MONTH_NUMS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def _parse_age_as_of(elig_raw: str) -> str | None:
    """Extract cutoff date from rules like '15-18 on Aug 31, 2027' or 'at least 16 by Jun 13, 2027'."""
    m = re.search(
        r"(?:on|by)\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(20\d{2})",
        elig_raw,
        re.I,
    )
    if not m:
        return None
    mon = _MONTH_NUMS.get(m.group(1).lower())
    if not mon:
        return None
    try:
        from datetime import date as _d
        return _d(int(m.group(3)), mon, int(m.group(2))).isoformat()
    except ValueError:
        return None


def _parse_ages(elig: str) -> tuple[int | None, int | None]:
    m = re.search(r"(?:ages?|ideal)\s*(\d{1,2})\s*[-–]\s*(\d{1,2})", elig.lower())
    if m:
        return int(m.group(1)), int(m.group(2))
    m_least = re.search(r"at\s+least\s+(\d{1,2})", elig.lower())
    if m_least:
        m_not = re.search(r"not\s+(\d{1,2})", elig.lower())
        return int(m_least.group(1)), (int(m_not.group(1)) - 1 if m_not else None)
    m_plain = re.search(r"(?<!grade )(?<!grades )\b(1[3-9])\s*[-–]\s*(1[3-9]|2[0-2])\b", elig.lower())
    if m_plain:
        return int(m_plain.group(1)), int(m_plain.group(2))
    m2 = re.search(r"(\d{1,2})\s*\+", elig)
    if m2:
        return int(m2.group(1)), None
    return None, None


def _infer_provider_type(text: str) -> str:
    low = text.lower()
    if "online" in low:
        return "online"
    if "university-led" in low or "university of " in low or "harvard" in low or "wharton" in low or "tufts" in low or "oxford saïd" in low:
        return "university_led"
    return "independent"


_OFFICIAL_PROVIDER_OVERRIDES: dict[str, dict[str, Any]] = {
    "harvard summer school": {
        "eligible_grad_years": [2027, 2028, 2029],
        "min_age": 16,
        "max_age": 18,
        "age_as_of": "2027-06-13",
        "deadline_text": (
            "Opens 1 Dec 2026; Early 13 Jan 2027; Regular 10 Feb 2027; Late 31 Mar 2027 (or earlier if full). "
            "International F-1/I-20 (admitted): course load 12 Apr 2027; ISQ 15 Apr 2027; I-20 docs 23 Apr 2027."
        ),
        "eligibility": (
            "Scheduled to graduate high school and enter college in 2027, 2028, or 2029. "
            "At least 16 by 13 Jun 2027 and not 19 before 31 Jul 2027. International on-campus students require F-1/I-20 (for-credit, non-online)."
        ),
        "verification_status": "auto_checked",
        "verification_note": "Checked against summer.harvard.edu official 2027 admissions & I-20 pages (26 Dec 2026). Pending admin approval to mark verified.",
    },
    "tufts pre-college – finance essentials": {
        "grades": [11, 12],
        "min_age": 15,
        "max_age": 19,
        "eligibility": "Entering Grades 11–12 (or Spring 2027 graduates). Residential students: ages 15–19.",
        "deadline_text": "Opens 14 Dec 2026; Deadline 1 May 2027.",
        "programme_dates": "26–30 Jul 2027 (1-week intensive; residential or commuter).",
        "verification_status": "auto_checked",
        "verification_note": "Checked against universitycollege.tufts.edu official 2027 Finance Essentials page (26 Dec 2026). Pending admin approval to mark verified.",
    },
}


def parse_reference_catalog(html_path: Path = DEFAULT_REFERENCE_HTML) -> list[dict[str, Any]]:
    """Extract general opportunity catalog records from the reference HTML (ZERO student PII)."""
    raw_html = html_path.read_text(encoding="utf-8")
    parser = _TableExtractor()
    parser.feed(raw_html)

    records: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, int]] = set()
    ref_checked_at = datetime(2026, 11, 27, tzinfo=timezone.utc)

    for sec_id, heading, rows in parser.tables:
        if not rows or len(rows) < 2:
            continue
        header_low = " | ".join(c[0].lower() for c in rows[0])
        if "academic fit" in header_low or "proposed action" in header_low:
            continue
        if sec_id == "summer" and "action / deadline" in header_low:
            continue

        for row in rows[1:]:
            if len(row) < 4:
                continue
            if sec_id == "competition":
                raw_name, _ = row[0]
                name = re.sub(r"Verification pending.*$", "", raw_name, flags=re.I).strip()
                name = scrub_student_text(name)
                if not name:
                    continue
                cat_text = scrub_student_text(row[1][0])
                elig_text = scrub_student_text(row[2][0])
                dl_text, dl_links = row[3]
                ev_text = scrub_student_text(row[4][0]) if len(row) > 4 else ""
                stars = _infer_stars(row[5][0]) if len(row) > 5 else None
                source_url, source_type, ver_status, ver_note = _classify_source_and_status(
                    f"{raw_name} {dl_text} {ev_text}", dl_links, heading, "competition"
                )
                cycle_year = 2027
                min_age, max_age = _parse_ages(elig_text)
                rec = {
                    "kind": "competition",
                    "name": name,
                    "organizer": None,
                    "fields": _infer_fields(cat_text, name),
                    "category": scrub_student_text(heading) or cat_text or "general",
                    "provider_type": None,
                    "location": None,
                    "eligibility": elig_text or "Not verified, check official page",
                    "min_age": min_age,
                    "max_age": max_age,
                    "grades": _parse_grades(elig_text),
                    "cycle_year": cycle_year,
                    "deadline_text": scrub_student_text(dl_text) or "Not verified, check official page",
                    "event_timeline": ev_text or "Not verified, check official page",
                    "programme_dates": None,
                    "fees_text": None,
                    "why_it_matters": None,
                    "profile_value": stars,
                    "source_url": source_url,
                    "source_type": source_type,
                    "verification_status": ver_status,
                    "verification_note": ver_note,
                    "checked_at": ref_checked_at if ver_status in ("auto_checked", "verified") else None,
                }
            elif sec_id == "enrichment":
                name = scrub_student_text(row[0][0])
                if not name:
                    continue
                cat_text = scrub_student_text(row[1][0])
                elig_text = scrub_student_text(row[2][0])
                dl_text = scrub_student_text(row[3][0])
                why_text, why_links = row[4] if len(row) > 4 else ("", [])
                source_url, source_type, ver_status, ver_note = _classify_source_and_status(
                    f"{name} {why_text}", why_links, heading, "enrichment"
                )
                min_age, max_age = _parse_ages(elig_text)
                rec = {
                    "kind": "enrichment",
                    "name": name,
                    "organizer": None,
                    "fields": _infer_fields(cat_text, name),
                    "category": cat_text or "enrichment",
                    "provider_type": "online",
                    "location": "Online / Global",
                    "eligibility": elig_text or "Not verified, check official page",
                    "min_age": min_age,
                    "max_age": max_age,
                    "grades": _parse_grades(elig_text),
                    "cycle_year": 2027,
                    "deadline_text": dl_text or "Not verified, check official page",
                    "event_timeline": None,
                    "programme_dates": None,
                    "fees_text": None,
                    "why_it_matters": scrub_student_text(why_text),
                    "profile_value": None,
                    "source_url": source_url,
                    "source_type": source_type,
                    "verification_status": ver_status,
                    "verification_note": ver_note,
                    "checked_at": ref_checked_at if ver_status in ("auto_checked", "verified") else None,
                }
            elif sec_id == "summer" and len(row) >= 8:
                raw_name = re.sub(r"^\d+\.\s*", "", row[0][0])
                name = scrub_student_text(
                    re.sub(
                        r"(University-led summer programme|Independent pre-university provider|Online finance summer programme).*$",
                        "",
                        raw_name,
                        flags=re.I,
                    )
                )
                if not name:
                    continue
                focus_raw = row[1][0]
                # Keep only general subject area before personalized commentary sentence
                focus_general = scrub_student_text(focus_raw.split("Strong ")[0].split("Very strong")[0].split("Useful ")[0].split("Hands-on ")[0])
                dates_text = scrub_student_text(row[2][0])
                elig_raw = row[3][0]
                min_age, max_age = _parse_ages(elig_raw)
                age_as_of = _parse_age_as_of(elig_raw)
                grad_years = _parse_grad_years(elig_raw)
                grades_parsed = _parse_grades(elig_raw)
                elig_text = scrub_student_text(elig_raw)
                opens_text = scrub_student_text(row[4][0])
                dl_text = scrub_student_text(row[5][0])
                fees_text = scrub_student_text(row[6][0])
                ver_text, ver_links = row[7]
                source_url, source_type, ver_status, ver_note = _classify_source_and_status(
                    f"{dates_text} {dl_text} {ver_text}", ver_links, heading, "summer"
                )
                rec = {
                    "kind": "summer",
                    "name": name,
                    "organizer": None,
                    "fields": _infer_fields(focus_general, name),
                    "category": "summer_program",
                    "provider_type": _infer_provider_type(raw_name),
                    "location": scrub_student_text(raw_name),
                    "eligibility": elig_text or "Not verified, check official page",
                    "min_age": min_age,
                    "max_age": max_age,
                    "age_as_of": age_as_of,
                    "grades": grades_parsed,
                    "eligible_grad_years": grad_years,
                    "cycle_year": 2027,
                    "deadline_text": f"Opens: {opens_text}; Deadline: {dl_text}" if opens_text else dl_text,
                    "event_timeline": None,
                    "programme_dates": dates_text or "Not verified, check official page",
                    "fees_text": fees_text or "Not verified, check official page",
                    "why_it_matters": focus_general or None,
                    "profile_value": None,
                    "source_url": source_url,
                    "source_type": source_type,
                    "verification_status": ver_status,
                    "verification_note": ver_note,
                    "checked_at": datetime(2026, 11, 26, tzinfo=timezone.utc) if ver_status in ("auto_checked", "verified") else None,
                }
            else:
                continue

            dedup_key = (rec["kind"], rec["name"].lower(), int(rec["cycle_year"] or 0))
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            low_name = rec["name"].lower()
            for match_prefix, override in _OFFICIAL_PROVIDER_OVERRIDES.items():
                if match_prefix in low_name:
                    rec.update(override)
                    rec["source_type"] = "official"
                    rec["checked_at"] = datetime(2026, 12, 26, tzinfo=timezone.utc)
                    break
            records.append(rec)

    return records


def seed_opportunity_catalog(conn, html_path: Path = DEFAULT_REFERENCE_HTML) -> int:
    """Idempotently upsert parsed catalog records and learning platforms block."""
    records = parse_reference_catalog(html_path)
    inserted = 0
    with conn.transaction():
        with conn.cursor(row_factory=dict_row) as cur:
            for r in records:
                cur.execute(
                    """
                    INSERT INTO pb_opportunity_catalog (
                      kind, name, organizer, fields, category, provider_type, location,
                      eligibility, min_age, max_age, age_as_of, grades, eligible_grad_years, cycle_year,
                      deadline_text, event_timeline, programme_dates, fees_text,
                      why_it_matters, profile_value, source_url, source_type,
                      verification_status, verification_note, checked_at
                    )
                    VALUES (
                      %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s,
                      %s, %s, %s, %s,
                      %s, %s, %s
                    )
                    ON CONFLICT (kind, lower(name), COALESCE(cycle_year, 0))
                    DO UPDATE SET
                      fields = EXCLUDED.fields,
                      category = EXCLUDED.category,
                      provider_type = EXCLUDED.provider_type,
                      eligibility = EXCLUDED.eligibility,
                      min_age = EXCLUDED.min_age,
                      max_age = EXCLUDED.max_age,
                      age_as_of = EXCLUDED.age_as_of,
                      grades = EXCLUDED.grades,
                      eligible_grad_years = EXCLUDED.eligible_grad_years,
                      deadline_text = EXCLUDED.deadline_text,
                      event_timeline = EXCLUDED.event_timeline,
                      programme_dates = EXCLUDED.programme_dates,
                      fees_text = EXCLUDED.fees_text,
                      why_it_matters = EXCLUDED.why_it_matters,
                      profile_value = EXCLUDED.profile_value,
                      source_url = EXCLUDED.source_url,
                      source_type = EXCLUDED.source_type,
                      verification_status = EXCLUDED.verification_status,
                      verification_note = EXCLUDED.verification_note,
                      checked_at = EXCLUDED.checked_at,
                      updated_at = now()
                    """,
                    (
                        r["kind"], r["name"], r["organizer"], r["fields"], r["category"],
                        r["provider_type"], r["location"], r["eligibility"], r["min_age"],
                        r["max_age"], r.get("age_as_of"), r["grades"], r.get("eligible_grad_years") or [], r["cycle_year"], r["deadline_text"],
                        r["event_timeline"], r["programme_dates"], r["fees_text"],
                        r["why_it_matters"], r["profile_value"], r["source_url"],
                        r["source_type"], r["verification_status"], r["verification_note"],
                        r["checked_at"],
                    ),
                )
                inserted += 1

            # Seed admin-editable learning platforms block if pb_content_blocks exists
            cur.execute(
                """
                SELECT EXISTS (
                  SELECT 1 FROM information_schema.tables
                  WHERE table_schema = 'public' AND table_name = 'pb_content_blocks'
                ) AS has_tbl
                """
            )
            if cur.fetchone()["has_tbl"]:
                import json
                cur.execute(
                    """
                    INSERT INTO pb_content_blocks (key, version, locale, title, body, is_active)
                    VALUES ('elite_learning_platforms', 1, 'en', 'Technical Learning Platforms', %s, true)
                    ON CONFLICT (key, version, locale) DO NOTHING
                    """,
                    (json.dumps(DEFAULT_LEARNING_PLATFORMS),),
                )
    return inserted
