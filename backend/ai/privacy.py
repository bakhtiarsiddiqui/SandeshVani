"""PII classification and irreversible provider-input masking."""

from __future__ import annotations

import re

_DATE_PATTERN = re.compile(
    r"^(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})$"
)

_PATTERNS = (
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    re.compile(r"(?<!\w)(?:\+?\d[\d\s()-]{7,}\d)(?!\w)"),
    re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b"),  # Aadhaar-like
    re.compile(r"\b(?:sk|api)[_-][A-Za-z0-9_-]{16,}\b", re.I),
    re.compile(r"\b(?:password|secret|token)\s*[:=]\s*\S+", re.I),
)


def _is_calendar_date(match_text: str) -> bool:
    return bool(_DATE_PATTERN.match(match_text.strip()))


def contains_direct_identifier(value: str) -> bool:
    for pattern in _PATTERNS:
        for match in pattern.finditer(value):
            if not _is_calendar_date(match.group(0)):
                return True
    return False


def mask_direct_identifiers(value: str) -> str:
    """Mask recognized direct identifiers; originals are never retained here."""
    for pattern in _PATTERNS:
        value = pattern.sub(
            lambda match: (
                match.group(0)
                if _is_calendar_date(match.group(0))
                else "*" * len(match.group(0))
            ),
            value,
        )
    return value


def classify_sensitive(value: str, *, authorized_override: bool | None = None) -> bool:
    """Only an authorized explicit override can change automatic classification."""
    if authorized_override is not None:
        return authorized_override
    return contains_direct_identifier(value)
