from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

DeadlineBadge = Literal["Closing soon", "Open", "Rolling", "Expected", "Closed", "Not announced"]

_MONTHS = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MDY_DATE_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
    re.IGNORECASE,
)
_DMY_DATE_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?,?\s+(\d{4})\b",
    re.IGNORECASE,
)


@dataclass
class DeadlineStatus:
    badge: DeadlineBadge
    days_left: int | None
    sort_bucket: int
    sort_days: int
    nearest_date: str | None = None


def extract_dates_from_text(text: str) -> list[date]:
    """Extract all valid calendar dates from a deadline string."""
    found: list[date] = []
    raw = text or ""

    for m in _ISO_DATE_RE.finditer(raw):
        try:
            found.append(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass

    for m in _MDY_DATE_RE.finditer(raw):
        mon = _MONTHS.get(m.group(1).lower().rstrip("."))
        if mon:
            try:
                found.append(date(int(m.group(3)), mon, int(m.group(2))))
            except ValueError:
                pass

    for m in _DMY_DATE_RE.finditer(raw):
        mon = _MONTHS.get(m.group(2).lower().rstrip("."))
        if mon:
            try:
                found.append(date(int(m.group(3)), mon, int(m.group(1))))
            except ValueError:
                pass

    # Deduplicate preserving chronological order
    return sorted(set(found))


def compute_deadline_status(
    deadline_value: str | None,
    *,
    next_edition: dict[str, Any] | None = None,
    today: date | None = None,
) -> DeadlineStatus:
    """Classify a verified deadline string into badge, days_left, and deterministic sort key."""
    ref_today = today or date.today()
    raw = (deadline_value or "").strip()
    low = raw.lower()

    if next_edition and isinstance(next_edition, dict):
        if str(next_edition.get("status") or "").strip().lower() == "expected":
            return DeadlineStatus(badge="Expected", days_left=None, sort_bucket=3, sort_days=9999)

    if not raw or low in (
        "not found, check official page",
        "not announced / not found",
        "not announced",
        "not specified",
        "tba",
        "tbd",
    ):
        return DeadlineStatus(badge="Not announced", days_left=None, sort_bucket=4, sort_days=9999)

    if any(k in low for k in ("rolling", "multiple deadlines", "multiple intakes", "flexible", "ongoing", "year-round")):
        return DeadlineStatus(badge="Rolling", days_left=None, sort_bucket=2, sort_days=9999)

    dates = extract_dates_from_text(raw)
    if not dates:
        return DeadlineStatus(badge="Not announced", days_left=None, sort_bucket=4, sort_days=9999)

    upcoming = [d for d in dates if d >= ref_today]
    if upcoming:
        nearest = upcoming[0]
        days_left = (nearest - ref_today).days
        if days_left < 30:
            return DeadlineStatus(
                badge="Closing soon",
                days_left=days_left,
                sort_bucket=0,
                sort_days=days_left,
                nearest_date=nearest.isoformat(),
            )
        return DeadlineStatus(
            badge="Open",
            days_left=days_left,
            sort_bucket=1,
            sort_days=days_left,
            nearest_date=nearest.isoformat(),
        )

    latest_past = dates[-1]
    return DeadlineStatus(
        badge="Closed",
        days_left=(latest_past - ref_today).days,
        sort_bucket=5,
        sort_days=99999,
        nearest_date=latest_past.isoformat(),
    )


def _parse_numeric_fee(fee_text: str) -> float | None:
    raw = (fee_text or "").replace(",", "").strip()
    low = raw.lower()
    if not raw or any(k in low for k in ("free", "no fee", "$0", "₹0", "funded", "full scholarship")):
        return 0.0
    m = re.search(r"(\$|usd|eur|gbp|inr|₹)?\s*(\d+(?:\.\d+)?)", low)
    if not m:
        return None
    val = float(m.group(2))
    cur = (m.group(1) or "$").lower()
    if cur in ("inr", "₹"):
        return val / 83.0
    return val


def _parse_budget_ceiling_usd(budget_str: str) -> float | None:
    low = (budget_str or "").replace(",", "").lower()
    if not low:
        return None
    if "full scholarship" in low or "need-based" in low or "zero" in low:
        return 500.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*(k|lakh|lakhs)?", low)
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "").lower()
    if unit == "k":
        num *= 1000.0
    elif "lakh" in unit:
        num = (num * 100000.0) / 83.0
    return num


def score_verified_opportunity_fit(
    item: dict[str, Any],
    *,
    target_fields: list[str] | None = None,
    countries: list[str] | None = None,
    budget_band: str = "",
    scholarship_need: str = "",
) -> tuple[int, str, str]:
    """
    Score a verified opportunity (0-100) against the student's fields, region, and budget.
    Returns (fit_score, why_it_fits_you, budget_fit).
    """
    score = 50
    reasons: list[str] = []
    hay = f"{item.get('name', '')} {item.get('summary', '')} {item.get('eligibility', '')}".lower()

    fields = [f.strip().lower() for f in (target_fields or []) if str(f).strip()]
    matched_fields = [f for f in fields if f in hay]
    if matched_fields:
        score += min(25, 12 * len(matched_fields))
        reasons.append(f"matches {', '.join(matched_fields[:2])}")

    c_list = [c.strip().lower() for c in (countries or []) if str(c).strip()]
    if any(k in hay for k in ("worldwide", "international", "global", "open to all")) or any(c in hay for c in c_list):
        score += 15
        reasons.append("open to your region")

    fee_usd = _parse_numeric_fee(str(item.get("fee") or ""))
    budget_usd = _parse_budget_ceiling_usd(budget_band)
    budget_fit = "unknown"
    has_aid = any(k in hay for k in ("financial aid", "scholarship", "fee waiver", "free"))
    if fee_usd == 0.0:
        score += 10
        budget_fit = "ok"
        reasons.append("free/funded")
    elif fee_usd is not None and budget_usd is not None:
        if fee_usd <= budget_usd * 0.25 or has_aid:
            score += 5
            budget_fit = "ok"
            if has_aid:
                reasons.append("financial aid noted")
        elif fee_usd > max(budget_usd * 0.5, 2500.0) and (
            "full" in scholarship_need.lower() or budget_usd <= 5000.0
        ):
            score -= 35
            budget_fit = "over_budget"
            reasons.append("fee may exceed budget unless aided")

    fit_score = max(0, min(100, score))
    existing_why = str(item.get("relevance_reason") or "").strip()
    if existing_why:
        why_str = existing_why
    elif reasons:
        why_str = f"Fits your profile ({'; '.join(reasons)})."
    else:
        why_str = "Verified match for your grade and academic track."
    return fit_score, why_str, budget_fit


def enrich_and_sort_opportunities(
    items: list[dict[str, Any]],
    *,
    today: date | None = None,
    hide_closed: bool = False,
    target_fields: list[str] | None = None,
    countries: list[str] | None = None,
    budget_band: str = "",
    scholarship_need: str = "",
    filter_unaffordable: bool = False,
) -> list[dict[str, Any]]:
    """Attach deadline_badge, days_left, fit_score, why_it_fits_you and sort by deadline bucket + fit."""
    ref_today = today or date.today()
    enriched: list[tuple[tuple[int, int, int, str], dict[str, Any]]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        dossier = item.get("dossier") if isinstance(item.get("dossier"), dict) else {}
        next_ed = dossier.get("next_edition") if isinstance(dossier, dict) else item.get("next_edition")
        dl_val = item.get("deadline")
        if isinstance(dl_val, dict):
            dl_val = dl_val.get("value")
        status = compute_deadline_status(str(dl_val or ""), next_edition=next_ed, today=ref_today)
        if hide_closed and status.badge == "Closed":
            continue
        fit_score, why_fits, budget_fit = score_verified_opportunity_fit(
            item,
            target_fields=target_fields,
            countries=countries,
            budget_band=budget_band,
            scholarship_need=scholarship_need,
        )
        if filter_unaffordable and budget_fit == "over_budget":
            continue
        item["deadline_badge"] = status.badge
        item["days_left"] = status.days_left
        item["nearest_deadline_iso"] = status.nearest_date
        item["fit_score"] = fit_score
        item["why_it_fits_you"] = why_fits
        item["budget_fit"] = budget_fit
        enriched.append(
            (
                (status.sort_bucket, status.sort_days, -fit_score, str(item.get("name") or "").lower()),
                item,
            )
        )

    enriched.sort(key=lambda pair: pair[0])
    return [pair[1] for pair in enriched]
