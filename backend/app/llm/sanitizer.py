import re
from typing import Any

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SCHOOL_RE = re.compile(
    r"\b(?:[A-Z][A-Za-z0-9&'.-]*\s+){1,5}"
    r"(?i:High\s+School|Public\s+School|International\s+School|Grammar\s+School|"
    r"Secondary\s+School|Senior\s+Secondary\s+School|Convent\s+School|"
    r"School|Academy|Vidyalaya|Vidya\s+Mandir|Kendriya\s+Vidyalaya)\b",
)

_FORBIDDEN_KEYS = frozenset(
    {
        "name",
        "student_name",
        "full_name",
        "email",
        "student_email",
        "school",
        "school_name",
        "guardian_name",
        "guardian_email",
        "parent_name",
        "parent_email",
        "date_of_birth",
        "dob",
        "citizenship",
    }
)


def _build_name_patterns(names: list[str]) -> list[re.Pattern[str]]:
    tokens: set[str] = set()
    for raw in names:
        cleaned = (raw or "").strip()
        if not cleaned:
            continue
        tokens.add(cleaned)
        for part in re.split(r"\s+", cleaned):
            if len(part) >= 3:
                tokens.add(part)
    # Longest first so full names match before partial tokens
    sorted_tokens = sorted(tokens, key=len, reverse=True)
    return [re.compile(rf"\b{re.escape(tok)}\b", re.IGNORECASE) for tok in sorted_tokens]


def redact_text(
    text: str,
    *,
    name_patterns: list[re.Pattern[str]],
    exact_emails: list[str],
) -> str:
    """Redact emails, school names, and known student/guardian names from free text."""
    result = _EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    for em in exact_emails:
        em_clean = (em or "").strip()
        if em_clean:
            result = re.sub(re.escape(em_clean), "[EMAIL_REDACTED]", result, flags=re.IGNORECASE)
    result = _SCHOOL_RE.sub("[SCHOOL_REDACTED]", result)
    for pat in name_patterns:
        result = pat.sub("[NAME_REDACTED]", result)
    return result


def _sanitize_value(
    value: Any,
    *,
    name_patterns: list[re.Pattern[str]],
    exact_emails: list[str],
) -> Any:
    if isinstance(value, str):
        return redact_text(value, name_patterns=name_patterns, exact_emails=exact_emails)
    if isinstance(value, list):
        return [
            _sanitize_value(item, name_patterns=name_patterns, exact_emails=exact_emails)
            for item in value
        ]
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            if str(k).strip().lower() in _FORBIDDEN_KEYS:
                continue
            sanitized[k] = _sanitize_value(v, name_patterns=name_patterns, exact_emails=exact_emails)
        return sanitized
    return value


def sanitize_profile_for_llm(
    profile: dict[str, Any],
    *,
    student_name: str = "",
    student_email: str = "",
    guardian_name: str = "",
    guardian_email: str = "",
    follow_up_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build a PII-redacted payload for the LLM.
    Best-effort name redaction across structured and free-text fields;
    never includes name, email, school name, or guardian details.
    """
    exact_school = str(profile.get("school") or profile.get("school_name") or "").strip()
    names = [student_name, guardian_name, exact_school]
    emails = [student_email, guardian_email]
    name_patterns = _build_name_patterns(names)

    payload = {
        "class": profile.get("class") or profile.get("class_name") or "",
        "board": profile.get("board") or "",
        "marks": profile.get("marks") or {},
        "hobbies": profile.get("hobbies") or [],
        "achievements": profile.get("achievements") or [],
        "goals": profile.get("goals") or {},
        "countries": profile.get("countries") or [],
        "budget": profile.get("budget") or "",
    }
    if follow_up_answers:
        payload["follow_up_answers"] = follow_up_answers

    return _sanitize_value(payload, name_patterns=name_patterns, exact_emails=emails)
