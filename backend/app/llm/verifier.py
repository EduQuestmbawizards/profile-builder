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
_GRADE_RE = re.compile(r"\b(\d{1,2})\b")
_GLOBAL_MARKERS = {"global", "international", "worldwide", "all", "any"}


class VerifiedOpportunity(BaseModel):
    category: ResearchCategory
    name: str
    source_url: str
    verified_on: str
    deadline: str
    fee: str
    eligibility: str
    summary: str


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


def _is_student_eligible(candidate: CandidateOpportunity, student_profile: dict[str, Any]) -> bool:
    student_grade = _parse_student_grade(str(student_profile.get("class") or student_profile.get("class_name") or ""))
    if candidate.eligible_grades and student_grade is not None:
        if student_grade not in candidate.eligible_grades:
            return False

    if candidate.eligible_countries:
        allowed_lower = {c.strip().lower() for c in candidate.eligible_countries if c.strip()}
        if allowed_lower and not (allowed_lower & _GLOBAL_MARKERS):
            student_countries = {
                str(c).strip().lower()
                for c in (student_profile.get("countries") or [])
                if str(c).strip()
            }
            if student_countries and not (allowed_lower & student_countries):
                return False

    return True


def _contains_exact_normalized(haystack: str, needle: str) -> bool:
    """Exact normalized substring match at word boundaries (no scattered or sub-word matches)."""
    norm_haystack = _normalize_ws(haystack)
    norm_needle = _normalize_ws(needle)
    if not norm_needle:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(norm_needle)}(?!\w)", norm_haystack))


def _page_supports_candidate(candidate: CandidateOpportunity) -> bool:
    if not candidate.page_content or not candidate.supporting_quote:
        return False
    if not _contains_exact_normalized(candidate.page_content, candidate.supporting_quote):
        return False

    # Any stated deadline, fee, or eligibility must appear inside the supporting quote itself
    for val in (candidate.deadline, candidate.fee, candidate.eligibility_summary):
        cleaned = (val or "").strip()
        if not cleaned or cleaned.lower() == "not announced / not found":
            continue
        if not _contains_exact_normalized(candidate.supporting_quote, cleaned):
            return False

    return True


def verify_candidates(
    candidates: list[CandidateOpportunity],
    *,
    student_profile: dict[str, Any],
    today: date | None = None,
) -> list[VerifiedOpportunity]:
    """
    Enforce Section 6.5 and Section 8 rules:
    - Drop missing source_url
    - Drop dead/unreachable links
    - Drop facts not supported by page content
    - Drop expired deadlines
    - Drop ineligible students
    - Stamp verified_on date on every surviving opportunity
    """
    t0 = time.monotonic()
    today_date = today or date.today()
    verified: list[VerifiedOpportunity] = []
    dropped_count = 0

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
            for val in (cand.deadline, cand.fee, cand.eligibility_summary):
                cleaned = (val or "").strip()
                if cleaned and cleaned.lower() != "not announced / not found":
                    if not _contains_exact_normalized(cand.supporting_quote, cleaned):
                        drop_reason = "deadline_fee_or_eligibility_not_in_quote"
                        break
            if drop_reason is None:
                if _is_deadline_expired(cand.deadline, today_date):
                    drop_reason = "expired"
                elif not _is_student_eligible(cand, student_profile):
                    drop_reason = "ineligible"

        if drop_reason is not None:
            dropped_count += 1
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
            )
        )

    logger.info(
        "Funnel verifier: input=%d kept=%d dropped=%d elapsed_s=%.2f",
        len(candidates),
        len(verified),
        dropped_count,
        time.monotonic() - t0,
    )
    return verified
