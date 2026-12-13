"""Strict, non-generative extraction of the required AI response envelope."""

from __future__ import annotations

import json
from typing import Any

from ai.providers.base import ProviderError


def _strip_thinking(raw: str) -> str:
    """Skip complete reasoning blocks in one forward pass."""
    parts = []
    cursor = 0
    while (start := raw.find("<think>", cursor)) != -1:
        end = raw.find("</think>", start + len("<think>"))
        if end == -1:
            # No later opening tag can have a matching close either.
            break
        parts.append(raw[cursor:start])
        cursor = end + len("</think>")
    parts.append(raw[cursor:])
    return "".join(parts)


def _parse_json_envelope(raw: str) -> dict[str, Any]:
    candidate = _strip_thinking(raw).strip()
    if (
        len(candidate) >= 6
        and candidate.startswith("```")
        and candidate.endswith("```")
    ):
        candidate = candidate[3:-3].removeprefix("json").strip()
    if not candidate.startswith("{"):
        start, end = candidate.find("{"), candidate.rfind("}")
        if start >= 0 and end > start:
            candidate = candidate[start : end + 1]
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ProviderError(
            "structured-output", "Model did not return valid JSON"
        ) from exc
    if not isinstance(payload, dict):
        raise ProviderError(
            "structured-output", "Model JSON envelope must be an object"
        )
    return payload


def extract_text(raw: str) -> str:
    """Return text from ``{"text": "..."}`` without inventing content.

    A fenced response or an embedded JSON object is tolerated. Repair is
    deliberately limited to locating an existing JSON object; malformed or
    missing values fail closed.
    """
    payload = _parse_json_envelope(raw)
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        variations = payload.get("variations")
        if isinstance(variations, list) and variations:
            first = variations[0]
            if (
                isinstance(first, dict)
                and isinstance(first.get("text"), str)
                and first["text"].strip()
            ):
                return first["text"].strip()
        raise ProviderError("structured-output", "Model returned empty or invalid text")
    return text.strip()


def extract_variations(raw: str) -> tuple[str, list[dict[str, str]]]:
    """Return primary text plus up to 3 structured variations from the model JSON."""
    payload = _parse_json_envelope(raw)
    primary_raw = payload.get("text")
    variations: list[dict[str, str]] = []

    raw_variations = payload.get("variations")
    if isinstance(raw_variations, list):
        default_labels = [
            "Direct & Concise",
            "Detailed & Structured",
            "Community-Friendly",
        ]
        for idx, item in enumerate(raw_variations[:3]):
            if isinstance(item, dict):
                v_text = str(item.get("text") or "").strip()
                v_label = str(
                    item.get("label") or default_labels[idx % len(default_labels)]
                ).strip()
            elif isinstance(item, str):
                v_text = item.strip()
                v_label = default_labels[idx % len(default_labels)]
            else:
                continue
            if v_text:
                variations.append({"label": v_label, "text": v_text})

    if isinstance(primary_raw, str) and primary_raw.strip():
        primary_text = primary_raw.strip()
    elif variations:
        primary_text = variations[0]["text"]
    else:
        raise ProviderError("structured-output", "Model returned empty or invalid text")

    if not variations:
        variations = [{"label": "Primary Draft", "text": primary_text}]

    return primary_text, variations
