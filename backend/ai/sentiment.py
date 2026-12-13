"""Transparent deterministic rule-based sentiment, tone, and clarity analyzer.

Explicitly does NOT call an external ML/LLM model for scoring; provides reproducible,
heuristic linguistic signals and improvement suggestions suitable for prototype review.
"""

from __future__ import annotations

import re

from ai.schemas import CHANNEL_LIMITS, SentimentAnalyzeResponse

_AGGRESSIVE_PATTERNS = [
    (re.compile(r"!{2,}"), "Excessive exclamation marks can appear alarmist."),
    (
        re.compile(
            r"\b(?:act now|last chance|mandatory immediately|"
            r"severe penalty|or else|do not ignore)\b",
            re.I,
        ),
        "Coercive or alarmist phrasing detected; use calm, actionable guidance.",
    ),
    (
        re.compile(r"\b[A-Z]{5,}\b"),
        "All-caps words reduce readability and may feel aggressive.",
    ),
]

_JARGON_PATTERNS = [
    (
        re.compile(
            r"\b(?:pursuant to|hereby notified|aforementioned|"
            r"hereinafter|compliance thereof)\b",
            re.I,
        ),
        "Bureaucratic jargon reduces citizen comprehension; use plain language.",
    ),
]


def _detect_language_hint(text: str) -> str:
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "en"


def analyze_and_optimize_tone(
    *,
    text: str,
    target_tone: str = "Official",
    channel: str = "sms",
    language: str = "en",
) -> SentimentAnalyzeResponse:
    """Run deterministic rule-based sentiment/tone analysis and produce an
    optimized comparison."""
    clean = text.strip()
    issues: list[dict[str, str]] = []
    suggestions: list[str] = []

    # 1. Detect aggressive / alarmist patterns
    for pattern, detail in _AGGRESSIVE_PATTERNS:
        match = pattern.search(clean)
        if match:
            issues.append(
                {
                    "type": "tone_aggression",
                    "severity": "warning",
                    "detail": f"{detail} (matched '{match.group(0)}')",
                }
            )
            suggestions.append(detail)

    # 2. Detect bureaucratic jargon
    for pattern, detail in _JARGON_PATTERNS:
        match = pattern.search(clean)
        if match:
            issues.append(
                {
                    "type": "clarity_jargon",
                    "severity": "warning",
                    "detail": f"{detail} (matched '{match.group(0)}')",
                }
            )
            suggestions.append(detail)

    # 3. Clarity & sentence length heuristic
    words = clean.split()
    sentences = [s.strip() for s in re.split(r"[.!?।]+", clean) if s.strip()]
    avg_sentence_len = (len(words) / len(sentences)) if sentences else len(words)

    clarity_score = 92
    if avg_sentence_len > 28:
        clarity_score -= 15
        msg = "Long sentences detected; split into shorter, clearer action statements."
        issues.append({"type": "sentence_length", "severity": "warning", "detail": msg})
        suggestions.append(msg)
    if len(words) < 6:
        clarity_score -= 12
        msg = (
            "Message is very short; verify date, venue, and helpline context are clear."
        )
        issues.append({"type": "completeness", "severity": "warning", "detail": msg})
        suggestions.append(msg)
    clarity_score -= min(30, len(issues) * 8)
    clarity_score = max(35, min(100, clarity_score))

    # 4. Call-to-action / helpline check
    has_cta = bool(
        re.search(
            r"\b(?:visit|call|contact|helpline|register|bring|ensure|attend)\b|संपर्क|हेल्पलाइन|पिलाएं|जाएं",
            clean,
            re.I,
        )
    )
    if not has_cta:
        msg = "Add an explicit citizen call-to-action or contact reference."
        issues.append({"type": "missing_cta", "severity": "info", "detail": msg})
        suggestions.append(msg)

    # 5. Tone / polarity / urgency detection
    has_aggressive = any(i["type"] == "tone_aggression" for i in issues)
    if has_aggressive:
        detected_tone = "Overly Aggressive / Alarmist"
        sentiment_polarity = "Negative / High-Pressure"
        urgency_level = "Excessive"
    elif re.search(
        r"\b(?:emergency|urgent|alert|flood|warning)\b|आवश्यक|आपदा|चेतावनी", clean, re.I
    ):
        detected_tone = "Urgent Public Advisory"
        sentiment_polarity = "Neutral / Action-Oriented"
        urgency_level = "High (Actionable)"
    elif re.search(
        r"\b(?:dear|family|care|protect|support|free)\b|प्रिय|निःशुल्क|सुरक्षा", clean, re.I
    ):
        detected_tone = "Empathetic / Supportive"
        sentiment_polarity = "Positive / Constructive"
        urgency_level = "Medium (Encouraging)"
    else:
        detected_tone = "Direct / Administrative"
        sentiment_polarity = "Neutral / Informative"
        urgency_level = "Standard"

    # 6. Build rule-based optimized copy while preserving facts & channel budget
    optimized = re.sub(r"!{2,}", ".", clean)
    optimized = re.sub(r"\bACT NOW\b", "Please take action", optimized, flags=re.I)
    optimized = re.sub(r"\bLAST CHANCE\b", "Final reminder", optimized, flags=re.I)
    optimized = re.sub(r"\bPURSUANT TO\b", "Under", optimized, flags=re.I)
    optimized = re.sub(r"\bHEREBY NOTIFIED\b", "informed", optimized, flags=re.I)

    lang_hint = language if language in {"en", "hi"} else _detect_language_hint(clean)
    target_lower = target_tone.lower()
    limit = CHANNEL_LIMITS.get(channel.lower(), 10_000)

    prefix = ""
    suffix = ""
    if "urgent" in target_lower:
        prefix = (
            "जनहित आवश्यक सूचना: " if lang_hint == "hi" else "Urgent Public Advisory: "
        )
    elif "empathetic" in target_lower:
        prefix = "प्रिय नागरिक, " if lang_hint == "hi" else "Dear Citizen, "
        suffix = (
            " आपकी सुरक्षा हमारी प्राथमिकता है।"
            if lang_hint == "hi"
            else " Your wellbeing is our priority."
        )
    elif "official" in target_lower:
        prefix = (
            "आधिकारिक जनसूचना: " if lang_hint == "hi" else "Official Public Notice: "
        )
    elif "informative" in target_lower:
        prefix = (
            "जन-जागरूकता संदेश: " if lang_hint == "hi" else "Public Information Guidance: "
        )

    if prefix and not optimized.lower().startswith(prefix.lower().rstrip(": ")):
        candidate = f"{prefix}{optimized}"
    else:
        candidate = optimized
    if suffix and len(candidate) + len(suffix) <= limit:
        candidate = f"{candidate}{suffix}"

    # Avoid exceeding channel budget from deterministic decorators
    if len(candidate) > limit:
        candidate = optimized

    if not suggestions:
        suggestions.append(
            "Messaging is clear and non-alarmist; verify "
            "institutional attribution and helpline accuracy "
            "before submission."
        )

    return SentimentAnalyzeResponse(
        analyzer_type="rule_based_deterministic",
        detected_tone=detected_tone,
        sentiment_polarity=sentiment_polarity,
        clarity_score=clarity_score,
        urgency_level=urgency_level,
        issues=issues,
        suggestions=suggestions,
        original_text=clean,
        optimized_text=candidate.strip(),
    )
