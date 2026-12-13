"""Translation helper.

Strategy:
  Uses the privacy-aware provider chain (Ollama when sensitive/local, else configured
  Gemini/Groq fallback chain) with explicit preservation instructions.
"""

from __future__ import annotations

import re
import unicodedata

from ai.prompts.translate import build_translation_prompt
from ai.providers.base import LLMProvider
from ai.structured_output import extract_text
from app.services.campaign_text import protect


async def translate_text(
    text: str,
    source_language: str,
    target_language: str,
    provider: LLMProvider,
) -> str:
    """Translate *text* from *source_language* to *target_language*.

    Uses the supplied provider's generate() method with a translation prompt.
    Returns the translated string cleanly even if a provider wraps output in JSON.
    """
    if source_language == target_language:
        return text

    masked, restore = protect(text)
    system, prompt = build_translation_prompt(
        text=masked,
        source_lang=source_language,
        target_lang=target_language,
    )
    system += (
        "\nCopy each __SVPH marker including digits and "
        "underscores exactly once. Never add slots."
    )
    raw = (await provider.generate(prompt=prompt, system=system)).strip()
    if raw.startswith("{"):
        try:
            raw = extract_text(raw)
        except Exception:  # noqa: BLE001
            pass
    # Some models localize digits despite explicit instructions. Only restore
    # numeric strings that match a source value, never infer a different date.
    numbers = set(re.findall(r"\d+(?:[-/:.]\d+)*", text))
    if numbers and all(number.isascii() for number in numbers):

        def restore_digits(match: re.Match[str]) -> str:
            token = match.group()
            ascii_token = "".join(
                str(unicodedata.decimal(c)) if c.isdecimal() else c for c in token
            )
            return ascii_token if ascii_token in numbers else token

        raw = re.sub(r"\d+(?:[-/:.]\d+)*", restore_digits, raw)
    return restore(raw)
