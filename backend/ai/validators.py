"""Pure-function draft validators — no I/O, fully testable offline."""

from __future__ import annotations

import re
from collections import Counter

from ai.facts import ANCHOR, fact_warnings, normalize
from ai.privacy import contains_direct_identifier
from ai.schemas import (
    CHANNEL_LIMITS,
    GeneratedDraft,
    QualityCheckItem,
    QualityCheckResponse,
)
from app.services.campaign_text import REGISTRY, TOKEN, render

ALLOWED_PERSONALIZATION_TOKENS = {"{{" + key + "}}" for key in REGISTRY}

# ---------------------------------------------------------------------------
# Individual validator functions
# Each returns a list of human-readable warning strings (empty = no issue).
# ---------------------------------------------------------------------------


def check_length(draft: GeneratedDraft) -> list[str]:
    """Warn when the draft exceeds the channel character limit."""
    limit = CHANNEL_LIMITS.get(draft.channel, 10_000)
    if len(draft.text) > limit:
        return [
            f"Draft exceeds {draft.channel} limit: "
            f"{len(draft.text)} chars > {limit} allowed."
        ]
    return []


def check_key_facts_present(
    draft: GeneratedDraft, key_facts: dict[str, str]
) -> list[str]:
    """Warn when any required key fact is missing from the draft text."""
    return fact_warnings(draft.text, key_facts)


def check_no_placeholders(
    draft: GeneratedDraft, *, allow_personalization_tokens: bool = False
) -> list[str]:
    """Warn when the draft still contains unfilled template placeholders."""
    text = draft.text
    if allow_personalization_tokens:
        missing = render(text, {})["missing"]
        if missing:
            return [f"Pending {scope} value: {key}" for key, scope in missing.items()]
    markers = ["{", "}", "{{", "}}", "[FILL", "[INSERT", "___", "XXX"]
    found = [m for m in markers if m in text]
    if found:
        return [f"Draft contains unfilled placeholder(s): {found}"]
    return []


def check_no_pii_patterns(draft: GeneratedDraft) -> list[str]:
    """Heuristic: warn on obvious PII placeholder tokens or raw direct identifiers."""
    warnings: list[str] = []
    # Detect things like <name>, <phone>, [email] that slipped through
    if re.search(r"<[a-z_]+>|\[[a-z_]+\]", draft.text, re.IGNORECASE):
        warnings.append("Draft may contain unresolved PII placeholder tokens.")
    if re.search(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b", draft.text):
        warnings.append("Draft contains a 12-digit identifier matching Aadhaar format.")
    return warnings


def check_tone_signal(draft: GeneratedDraft, expected_tone: str) -> list[str]:
    """Heuristic: flag obviously aggressive or alarmist language when unwarranted."""
    expected = expected_tone.lower()
    aggressive = ["urgent!!!", "act now!!!", "last chance!!!", "panic", "do or die"]
    text_lower = draft.text.lower()
    if expected in {"professional", "official", "informative", "empathetic"}:
        hits = [a for a in aggressive if a in text_lower]
        if hits:
            return [f"Draft tone may not match '{expected_tone}': found '{hits[0]}'."]
    return []


def check_unverified_claims(
    draft: GeneratedDraft, key_facts: dict[str, str]
) -> list[str]:
    """Flag external URLs or numeric contact strings not anchored in key_facts."""
    warnings: list[str] = []
    facts_blob = " ".join(str(v) for v in key_facts.values() if v).lower()
    urls = re.findall(r"https?://\S+", draft.text, re.IGNORECASE)
    for url in urls:
        if url.lower() not in facts_blob:
            warnings.append(
                f"Unverified external URL not found in campaign facts: {url}"
            )
    known = set(ANCHOR.findall(normalize(facts_blob)))
    for token in sorted(
        set(ANCHOR.findall(normalize(TOKEN.sub("", draft.text)))) - known
    ):
        warnings.append(
            "Number or date outside the supplied facts: "
            f"{token}. Verify before approval."
        )
    for label in re.findall(
        r"(?:venue|location|स्थान|स्थल)\s*[:：]\s*([^,.।;\n]+)", draft.text, re.I
    ):
        if normalize(label.strip()) not in normalize(facts_blob):
            warnings.append("Verify additional venue against the approved brief.")
    # Check long digit sequences (6+ digits) not in key facts
    draft_numbers = re.findall(r"\b\d{6,}\b", draft.text)
    for num in draft_numbers:
        if normalize(num) not in normalize(facts_blob):
            warnings.append(
                f"Numeric code/phone '{num}' does not match "
                "supplied key facts; verify before approval."
            )
    return warnings


def check_translation_preservation(
    source_text: str,
    translated_text: str,
    key_facts: dict[str, str] | None = None,
) -> list[str]:
    """Verify dates, helpline numbers, and numeric anchors survive translation."""
    warnings: list[str] = []

    # Include short day/month values, full dates, times, and named placeholders.
    # Compare counts too so duplicate and newly invented details are surfaced.
    def anchors(value):
        return Counter(TOKEN.findall(value)) + Counter(
            ANCHOR.findall(normalize(TOKEN.sub(" ", value)))
        )

    original = anchors(source_text)
    translated = anchors(translated_text)
    if original - translated:
        warnings.append("Missing or changed numbers, dates, times or placeholders.")
    if translated - original:
        warnings.append(
            "Translation introduced new numbers, dates, times or placeholders."
        )
    if key_facts and key_facts.get("contact"):
        contact = key_facts["contact"].strip()
        contact_nums = re.findall(r"\d{3,}", contact)
        for num in contact_nums:
            if normalize(num) not in normalize(translated_text):
                warnings.append(
                    f"Helpline number '{num}' missing from translated copy."
                )
    return warnings


# ---------------------------------------------------------------------------
# Aggregate validator
# ---------------------------------------------------------------------------


def validate_draft(
    draft: GeneratedDraft,
    key_facts: dict[str, str],
    tone: str = "professional",
) -> list[str]:
    """Run all validators and aggregate warnings for one draft."""
    warnings: list[str] = []
    warnings.extend(check_length(draft))
    warnings.extend(check_key_facts_present(draft, key_facts))
    warnings.extend(check_unverified_claims(draft, key_facts))
    warnings.extend(check_no_placeholders(draft))
    warnings.extend(check_no_pii_patterns(draft))
    warnings.extend(check_tone_signal(draft, tone))
    return warnings


def evaluate_quality_checks(
    *,
    text: str,
    channel: str,
    language: str,
    tone: str = "professional",
    key_facts: dict[str, str] | None = None,
    source_text: str | None = None,
) -> QualityCheckResponse:
    """Produce structured heuristic quality & compliance check results."""
    draft = GeneratedDraft.build(
        language=language,
        channel=channel,
        text=text,
        provider="heuristic",
        model="validator",
    )
    limit = CHANNEL_LIMITS.get(channel, 10_000)

    length_warnings = check_length(draft)
    fact_warnings = check_key_facts_present(draft, key_facts) if key_facts else []
    placeholder_warnings = check_no_placeholders(
        draft, allow_personalization_tokens=True
    )
    pii_warnings = check_no_pii_patterns(draft)
    scrubbed_for_pii = text
    for val in (key_facts or {}).values():
        if val:
            scrubbed_for_pii = scrubbed_for_pii.replace(str(val), "")
    # Exclude ISO dates (YYYY-MM-DD) from triggering phone-number false positives
    scrubbed_for_pii = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", scrubbed_for_pii)
    if not pii_warnings and contains_direct_identifier(scrubbed_for_pii):
        pii_warnings.append(
            "Message includes a direct email/phone/token "
            "outside supplied campaign contact."
        )
    tone_warnings = check_tone_signal(draft, tone)
    unverified_warnings = check_unverified_claims(draft, key_facts) if key_facts else []
    translation_warnings = (
        check_translation_preservation(source_text, text, key_facts)
        if source_text
        else []
    )

    checks = [
        QualityCheckItem(
            id="channel_limit",
            label="Channel Character Budget",
            passed=len(length_warnings) == 0,
            severity="info" if not length_warnings else "error",
            detail=(
                f"{len(text)} / {limit} characters ({channel})."
                if not length_warnings
                else length_warnings[0]
            ),
        ),
        QualityCheckItem(
            id="required_facts",
            label="Required Campaign Facts",
            passed=len(fact_warnings) == 0,
            severity="info" if not fact_warnings else "warning",
            detail=(
                "All supplied key facts matched."
                if key_facts and not fact_warnings
                else (
                    "; ".join(fact_warnings)
                    if fact_warnings
                    else "No campaign key facts provided for exact matching."
                )
            ),
        ),
        QualityCheckItem(
            id="placeholders",
            label="Unfilled Placeholder Scan",
            passed=len(placeholder_warnings) == 0,
            severity="info" if not placeholder_warnings else "error",
            detail=(
                "No unresolved template placeholders detected."
                if not placeholder_warnings
                else placeholder_warnings[0]
            ),
        ),
        QualityCheckItem(
            id="pii_privacy",
            label="PII & Direct Identifier Screen",
            passed=len(pii_warnings) == 0,
            severity="info" if not pii_warnings else "error",
            detail=(
                "No unauthorized personal identifiers detected."
                if not pii_warnings
                else "; ".join(pii_warnings)
            ),
        ),
        QualityCheckItem(
            id="tone_suitability",
            label="Tone & Non-Alarmist Calibration",
            passed=len(tone_warnings) == 0,
            severity="info" if not tone_warnings else "warning",
            detail=(
                f"Heuristic check consistent with '{tone}' tone."
                if not tone_warnings
                else tone_warnings[0]
            ),
        ),
        QualityCheckItem(
            id="unverified_claims",
            label="Fabricated URL / Number Check",
            passed=len(unverified_warnings) == 0,
            severity="info" if not unverified_warnings else "warning",
            detail=(
                "No ungrounded external URLs or extra numeric contacts detected."
                if not unverified_warnings
                else "; ".join(unverified_warnings)
            ),
        ),
    ]

    if source_text:
        checks.append(
            QualityCheckItem(
                id="translation_consistency",
                label="Translation Numeric Anchor Consistency",
                passed=len(translation_warnings) == 0,
                severity="info" if not translation_warnings else "warning",
                detail=(
                    "Numeric dates and helplines preserved from source."
                    if not translation_warnings
                    else "; ".join(translation_warnings)
                ),
            )
        )

    all_warnings = (
        length_warnings
        + fact_warnings
        + placeholder_warnings
        + pii_warnings
        + tone_warnings
        + unverified_warnings
        + translation_warnings
    )
    passed_count = sum(1 for item in checks if item.passed)
    score = round((passed_count / len(checks)) * 100) if checks else 100
    hard_failure = any(not c.passed and c.severity == "error" for c in checks)

    return QualityCheckResponse(
        passed=not hard_failure,
        score=score,
        char_count=len(text),
        char_limit=limit,
        checks=checks,
        warnings=all_warnings,
    )
