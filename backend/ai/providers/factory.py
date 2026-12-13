"""Provider factory — builds the primary + fallback chain at startup.

Gemini, then Groq, then optional Ollama. Sensitive jobs prefer local inference.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from ai.providers.base import LLMProvider, ProviderError

if TYPE_CHECKING:
    from ai.config import AISettings

logger = logging.getLogger(__name__)


class FallbackProvider(LLMProvider):
    """Wraps a primary provider with a single fallback.

    If the primary raises ProviderError the call is retried once on the
    fallback.  Any other exception propagates immediately.
    """

    name = "fallback-chain"

    def __init__(
        self,
        providers: list[LLMProvider] | None = None,
        *,
        primary: LLMProvider | None = None,
        fallback: LLMProvider | None = None,
    ) -> None:
        # Compatibility with the original two-provider constructor keeps
        # existing callers working while production routing uses providers.
        if providers is None:
            providers = [provider for provider in (primary, fallback) if provider]
        if not providers:
            raise ValueError("No eligible free AI providers are configured")
        self._providers = providers
        self.model = providers[0].model

    async def generate(self, prompt: str, system: str = "") -> str:
        last_error: ProviderError | None = None
        for provider in self._providers:
            for retry in range(3):  # initial attempt plus two retries
                try:
                    result = await provider.generate(prompt, system)
                    self.name, self.model = provider.name, provider.model
                    return result
                except ProviderError as error:
                    last_error = error
                    retryable = (
                        error.status_code is None
                        or error.status_code == 429
                        or error.status_code >= 500
                    )
                    if not retryable or retry == 2:
                        break
                    await asyncio.sleep(2**retry)
            logger.warning(
                "Eligible provider '%s' exhausted; trying next", provider.name
            )
        assert last_error is not None
        raise last_error

    async def health_check(self) -> bool:
        for provider in self._providers:
            if await provider.health_check():
                return True
        return False


def configured_providers(settings: AISettings) -> dict[str, LLMProvider]:  # type: ignore[name-defined]
    """Construct the provider chain from validated settings.

    Import is deferred to avoid circular imports at module load time.
    """
    from ai.config import AISettings  # noqa: PLC0415

    assert isinstance(settings, AISettings)

    providers: dict[str, LLMProvider] = {}
    if settings.gemini_api_key:
        from ai.providers.gemini_provider import GeminiProvider  # noqa: PLC0415

        providers["gemini"] = GeminiProvider(
            settings.gemini_api_key, model=settings.gemini_model
        )
    if settings.groq_api_key:
        from ai.providers.groq_provider import GroqProvider  # noqa: PLC0415

        providers["groq"] = GroqProvider(
            settings.groq_api_key, model=settings.groq_model
        )
    if settings.ollama_enabled:
        from ai.providers.ollama_provider import OllamaProvider  # noqa: PLC0415

        providers["ollama"] = OllamaProvider(
            host=settings.ollama_base_url, model=settings.ollama_model
        )
    return providers


def build_provider(settings: AISettings, *, sensitive: bool = False) -> LLMProvider:
    providers = configured_providers(settings)
    order = ("ollama", "gemini", "groq") if sensitive else ("gemini", "groq", "ollama")
    return FallbackProvider([providers[name] for name in order if name in providers])
