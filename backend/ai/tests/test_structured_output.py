"""Regression tests for linear-time provider envelope parsing."""

import pytest

from ai.providers.base import ProviderError
from ai.structured_output import extract_text, extract_variations


@pytest.mark.parametrize("language", ["", "json"])
def test_fenced_response_after_multiple_reasoning_blocks(language):
    raw = (
        '<think>analysis\n{"text":"ignore"}</think> <think>more</think>\n'
        f"```{language}\n"
        '  {"text":"नमस्ते {{district}}","variations":["Hello"]}\n'
        "```  "
    )
    assert extract_text(raw) == "नमस्ते {{district}}"
    primary, variants = extract_variations(raw)
    assert primary == "नमस्ते {{district}}"
    assert variants[0]["text"] == "Hello"


@pytest.mark.parametrize(
    "raw",
    [
        "<think>" * 50_000,
        "```" + " " * 500_000,
        "```json" + " " * 500_000 + "```",
    ],
    ids=["unclosed-reasoning", "unclosed-fence", "empty-fence"],
)
def test_large_invalid_responses_rejected(raw):
    with pytest.raises(ProviderError, match="valid JSON"):
        extract_text(raw)


def test_embedded_object_after_many_complete_blocks():
    raw = "<think>skip</think>" * 20_000 + 'Result: {"text":"OK"} done'
    assert extract_text(raw) == "OK"
