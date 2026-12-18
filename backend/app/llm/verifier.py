import logging
import re
import time
from datetime import date, datetime
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel

from app.llm.planner import ResearchCategory
from app.llm.researcher import CandidateOpportunity

logger = logging.getLogger("pb.verifier")

_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_GRADE_RE = re.compile(r"\b(\d{1,2})\b")
_GLOBAL_MARKERS = {"global", "international", "worldwide", "all", "any"}
_ELIGIBILITY_REQUIRED_CATEGORIES = frozenset(
    {"competitions", "internships", "summer_programs", "colleges"}
)
_ROLLING_OR_TBA_MARKERS = (
    "rolling",
    "not announced",
    "yet to be announced",
    "not yet announced",
    "tba",
    "tbd",
)


class VerifiedOpportunity(BaseModel):
    category: ResearchCategory
    name: str
    source_url: str
    verified_on: str
    deadline: str
    fee: str
    eligibility: str
    summary: str
    relevance_reason: str = ""
    dossier: dict[str, Any] | None = None


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _parse_student_grade(class_name: str) -> int | None:
    m = _GRADE_RE.search(class_name or "")
    if not m:
        return None
    val = int(m.group(1))
    return val if 1 <= val <= 12 else None


def _is_deadline_expired(deadline: str, today: date) -> bool:
    cleaned = (deadline or "").strip()
    if not cleaned or cleaned.lower() == "not announced / not found":
        return False

    iso_match = _ISO_DATE_RE.search(cleaned)
    if iso_match:
        try:
            parsed = date.fromisoformat(iso_match.group(1))
            return parsed < today
        except ValueError:
            return False

    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%Y/%m/%d"):
        try:
            parsed = datetime.strptime(cleaned, fmt).date()
            return parsed < today
        except ValueError:
            continue

    return False


def _eligibility_backed_by_quote(cand: CandidateOpportunity, elig_quote: str) -> bool:
    """Verify eligible_countries and eligible_grades are backed by elig_quote."""
    if cand.eligible_countries:
        matched_country = any(
            _contains_exact_normalized(elig_quote, c)
            for c in cand.eligible_countries
            if c.strip()
        )
        if not matched_country:
            return False

    if cand.eligible_grades:
        norm_quote = _normalize_ws(elig_quote)
        matched_grade = any(_contains_exact_normalized(elig_quote, str(g)) for g in cand.eligible_grades)
        if not matched_grade and any(9 <= g <= 12 for g in cand.eligible_grades):
            matched_grade = any(
                phrase in norm_quote for phrase in ("high school", "secondary school", "school students")
            )
        if not matched_grade and cand.category == "colleges":
            matched_grade = any(
                phrase in norm_quote for phrase in ("undergraduate", "bachelor", "first-year", "freshman")
            )
        if not matched_grade:
            return False

    return True


def _check_student_eligibility(
    candidate: CandidateOpportunity,
    student_profile: dict[str, Any],
    elig_quote: str,
) -> str | None:
    """Return 'region_mismatch', 'ineligible', or None if eligible."""
    student_countries = {
        str(c).strip().lower()
        for c in (student_profile.get("countries") or [])
        if str(c).strip()
    }
    if candidate.eligible_countries:
        allowed_lower = {c.strip().lower() for c in candidate.eligible_countries if c.strip()}
        if allowed_lower and not (allowed_lower & _GLOBAL_MARKERS):
            if student_countries and not (allowed_lower & student_countries):
                return "region_mismatch"

    norm_elig = _normalize_ws(elig_quote)
    if ("uk-only" in norm_elig or "uk only" in norm_elig or "uk residents only" in norm_elig) and "uk" not in student_countries and "united kingdom" not in student_countries:
        return "region_mismatch"
    if ("us-only" in norm_elig or "us only" in norm_elig or "u.s. citizens only" in norm_elig or "us citizens only" in norm_elig) and "usa" not in student_countries and "united states" not in student_countries:
        return "region_mismatch"

    student_grade = _parse_student_grade(
        str(student_profile.get("class") or student_profile.get("class_name") or "")
    )
    if candidate.eligible_grades and student_grade is not None:
        if student_grade not in candidate.eligible_grades:
            return "ineligible"

    if student_grade is not None and 1 <= student_grade <= 12:
        if "graduates only" in norm_elig or "postgraduate only" in norm_elig:
            return "ineligible"

    return None


def _has_current_or_upcoming_year(candidate: CandidateOpportunity, today_date: date) -> bool:
    """Require 2026 or 2027 (today.year or today.year + 1) in title/name, deadline_quote, or supporting_quote."""
    text = f"{candidate.name} {candidate.deadline_quote} {candidate.supporting_quote}"
    years = {int(y) for y in _YEAR_RE.findall(text)}
    if not years:
        return False
    valid_years = {today_date.year, today_date.year + 1}
    return bool(years & valid_years)


def _contains_exact_normalized(haystack: str, needle: str) -> bool:
    """Exact normalized substring match at word boundaries (no scattered or sub-word matches)."""
    norm_haystack = _normalize_ws(haystack)
    norm_needle = _normalize_ws(needle)
    if not norm_needle:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(norm_needle)}(?!\w)", norm_haystack))


def verify_candidates(
    candidates: list[CandidateOpportunity],
    *,
    student_profile: dict[str, Any],
    today: date | None = None,
) -> list[VerifiedOpportunity]:
    """
    Enforce Section 6.5 and Section 8 rules:
    - Drop missing source_url or dead/unreachable links
    - Drop facts not supported by field-wise quotes in page_content
    - Require explicit eligibility (with eligibility_quote backing) for competitions, internships, summer_programs, colleges
    - Require current/upcoming year (2026/2027) in title, deadline_quote, or supporting_quote
    - Drop expired deadlines, region mismatches, ineligible students, and irrelevant items
    - Stamp verified_on date on every surviving opportunity
    """
    t0 = time.monotonic()
    today_date = today or date.today()
    verified: list[VerifiedOpportunity] = []
    dropped_count = 0
    drop_counts: dict[str, int] = {}

    for cand in candidates:
        url = (cand.source_url or "").strip()
        host = urlparse(url).netloc if url else "none"
        drop_reason: str | None = None

        if not url.startswith(("http://", "https://")):
            drop_reason = "missing_source"
        elif not cand.is_reachable:
            drop_reason = "dead_link"
        elif not cand.page_content or not cand.supporting_quote:
            drop_reason = "quote_not_found"
        elif not _contains_exact_normalized(cand.page_content, cand.supporting_quote):
            drop_reason = "quote_not_found"
        else:
            # Field-wise quote checks
            d_quote = (cand.deadline_quote or "").strip() or cand.supporting_quote
            f_quote = (cand.fee_quote or "").strip() or cand.supporting_quote
            e_quote = (cand.eligibility_quote or "").strip() or cand.supporting_quote

            if cand.deadline_quote and not _contains_exact_normalized(cand.page_content, cand.deadline_quote):
                drop_reason = "deadline_fee_or_eligibility_not_in_quote"
            elif cand.fee_quote and not _contains_exact_normalized(cand.page_content, cand.fee_quote):
                drop_reason = "deadline_fee_or_eligibility_not_in_quote"
            elif cand.eligibility_quote and not _contains_exact_normalized(cand.page_content, cand.eligibility_quote):
                drop_reason = "deadline_fee_or_eligibility_not_in_quote"

            # Deadline value inside deadline_quote (allowing rolling/not announced only when quote states so)
            if drop_reason is None:
                d_val = (cand.deadline or "").strip()
                if d_val and d_val.lower() != "not announced / not found":
                    d_low = d_val.lower()
                    if any(m in d_low for m in _ROLLING_OR_TBA_MARKERS):
                        dq_low = _normalize_ws(d_quote)
                        if not any(m in dq_low for m in _ROLLING_OR_TBA_MARKERS):
                            drop_reason = "deadline_fee_or_eligibility_not_in_quote"
                    elif not _contains_exact_normalized(d_quote, d_val):
                        drop_reason = "deadline_fee_or_eligibility_not_in_quote"

            # Fee value inside fee_quote
            if drop_reason is None:
                f_val = (cand.fee or "").strip()
                if f_val and f_val.lower() != "not announced / not found":
                    if not _contains_exact_normalized(f_quote, f_val):
                        drop_reason = "deadline_fee_or_eligibility_not_in_quote"

            # Eligibility gate & eligibility_quote backing
            if drop_reason is None:
                e_val = (cand.eligibility_summary or "").strip()
                elig_required = cand.category in _ELIGIBILITY_REQUIRED_CATEGORIES
                if elig_required and (not e_val or e_val.lower() == "not announced / not found"):
                    drop_reason = "eligibility_missing"
                elif e_val and e_val.lower() != "not announced / not found":
                    if not _contains_exact_normalized(e_quote, e_val):
                        drop_reason = "deadline_fee_or_eligibility_not_in_quote"
                if drop_reason is None and (elig_required or cand.eligible_countries or cand.eligible_grades):
                    if not _eligibility_backed_by_quote(cand, e_quote):
                        drop_reason = "eligibility_missing"

            # Expiry, recency, region/student eligibility, relevance
            if drop_reason is None:
                if _is_deadline_expired(cand.deadline, today_date):
                    drop_reason = "expired"
                elif not _has_current_or_upcoming_year(cand, today_date):
                    drop_reason = "outdated"
                else:
                    elig_err = _check_student_eligibility(cand, student_profile, e_quote)
                    if elig_err is not None:
                        drop_reason = elig_err
                    elif not cand.is_relevant:
                        drop_reason = "irrelevant"

        if drop_reason is not None:
            dropped_count += 1
            drop_counts[drop_reason] = drop_counts.get(drop_reason, 0) + 1
            logger.info(
                "Funnel verifier dropped: category=%s host=%s reason=%s",
                cand.category,
                host,
                drop_reason,
            )
            continue

        deadline_val = (cand.deadline or "").strip() or "Not announced / not found"
        fee_val = (cand.fee or "").strip() or "Not announced / not found"
        elig_val = (cand.eligibility_summary or "").strip() or "Not announced / not found"

        verified.append(
            VerifiedOpportunity(
                category=cand.category,
                name=cand.name,
                source_url=url,
                verified_on=today_date.isoformat(),
                deadline=deadline_val,
                fee=fee_val,
                eligibility=elig_val,
                summary=cand.summary,
                relevance_reason=cand.relevance_reason,
            )
        )

    logger.info(
        "Funnel verifier: input=%d kept=%d dropped=%d drops=%s elapsed_s=%.2f",
        len(candidates),
        len(verified),
        dropped_count,
        drop_counts,
        time.monotonic() - t0,
    )
    return verified
