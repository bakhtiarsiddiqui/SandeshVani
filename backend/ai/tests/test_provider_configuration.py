import httpx
import pytest

from ai.config import AISettings
from ai.providers.factory import build_provider, configured_providers


@pytest.mark.asyncio
async def test_custom_models_and_safe_fallback(monkeypatch):
    settings = AISettings(
        _env_file=None,
        gemini_api_key="test-primary",
        groq_api_key="test-secondary",
        gemini_model="example-primary",
        groq_model="example-secondary",
        ollama_enabled=False,
    )
    calls = []

    async def respond(client, url, **kwargs):
        calls.append(url)
        assert "test-primary" not in url
        if "googleapis" in url:
            assert "example-primary" in url
            assert kwargs["headers"]["x-goog-api-key"] == "test-primary"
            return httpx.Response(404, text="unknown model")
        assert kwargs["json"]["model"] == "example-secondary"
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "test text"}}]}
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", respond)
    provider = build_provider(settings)
    assert await provider.generate("test") == "test text"
    assert len(calls) == 2
    assert provider.model == "example-secondary"


def test_no_provider_means_no_generation():
    settings = AISettings(
        _env_file=None, gemini_api_key="", groq_api_key="", ollama_enabled=False
    )
    assert not configured_providers(settings)
    with pytest.raises(ValueError, match="No eligible"):
        build_provider(settings)


@pytest.mark.asyncio
async def test_local_campaign_format_does_not_affect_translation(monkeypatch):
    from ai.prompts.campaign import build_campaign_system_prompt
    from ai.providers.ollama_provider import OllamaProvider

    requests = []

    async def respond(client, url, **kwargs):
        requests.append(kwargs["json"])
        return httpx.Response(200, json={"response": "test output"})

    monkeypatch.setattr(httpx.AsyncClient, "post", respond)
    local = OllamaProvider()
    await local.generate("brief", build_campaign_system_prompt())
    await local.generate("source", "translate")
    variants = requests[0]["format"]["properties"]["variations"]
    assert variants["minItems"] == variants["maxItems"] == 3
    assert "format" not in requests[1]


def test_translation_flags_date_drift_invented_year_and_missing_tokens():
    from ai.validators import check_translation_preservation

    source = "{{name}} 2026-12-15 at 10:00. Call 1075."
    assert not check_translation_preservation(
        source, "{{name}} 2026-12-15 10:00 पर 1075"
    )
    for changed in ("2026-12-16", "2026-12-15 2023", "2026-15-12"):
        assert check_translation_preservation(
            source, source.replace("2026-12-15", changed)
        )
    assert check_translation_preservation(source, source.replace("{{name}}", ""))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("source", "reply", "expected", "warn"),
    [
        ("15/12/2026 10:30", "१५/१२/२०२६ १०:३०", "15/12/2026 10:30", False),
        ("{{name}} 10:30", "{{name}} ১০:৩০", "{{name}} 10:30", False),
        ("15/12/2026", "૧૬/૧૨/૨૦૨૬", "૧૬/૧૨/૨૦૨૬", True),
        ("१५/१२/२०२६", "१५/१२/२०२६", "१५/१२/२०२६", False),
    ],
)
async def test_translation_preserves_numeric_facts(source, reply, expected, warn):
    from unittest.mock import AsyncMock

    from ai.providers.translator import translate_text
    from ai.validators import check_translation_preservation

    provider = AsyncMock()
    provider.generate.return_value = reply
    result = await translate_text(source, "en", "mr", provider)
    assert result == expected
    assert bool(check_translation_preservation(source, result)) == warn
