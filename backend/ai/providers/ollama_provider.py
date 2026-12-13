"""Ollama local provider — development / air-gapped fallback.

Calls the Ollama REST API (http://localhost:11434 by default).
No API key required. Model defaults to qwen2.5:7b.
"""

from __future__ import annotations

import httpx

from ai.prompts.campaign import build_campaign_system_prompt
from ai.providers.base import LLMProvider, ProviderError

_DEFAULT_HOST = "http://localhost:11434"
_DEFAULT_MODEL = "qwen2.5:7b"
_TIMEOUT = 60.0  # Ollama may be slower on CPU


# Constrain only campaign jobs. Translation must still accept plain Unicode text.
_CAMPAIGN_FORMAT = {
    "type": "object",
    "required": ["text", "variations"],
    "properties": {
        "text": {"type": "string", "minLength": 1},
        "variations": {
            "type": "array",
            "minItems": 3,
            "maxItems": 3,
            "items": {
                "type": "object",
                "required": ["label", "text"],
                "properties": {
                    "label": {"type": "string"},
                    "text": {"type": "string", "minLength": 1},
                },
            },
        },
    },
}


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(
        self,
        host: str = _DEFAULT_HOST,
        model: str = _DEFAULT_MODEL,
    ) -> None:
        self._host = host.rstrip("/")
        self.model = model

    async def generate(self, prompt: str, system: str = "") -> str:
        payload: dict = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.1},
        }
        if system:
            payload["system"] = system
        if system == build_campaign_system_prompt():
            payload["format"] = _CAMPAIGN_FORMAT
            payload["options"] = {"temperature": 0.15, "num_predict": 1024}

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            try:
                response = await client.post(f"{self._host}/api/generate", json=payload)
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    self.name, "Ollama request timed out", None
                ) from exc
            except httpx.RequestError as exc:
                raise ProviderError(self.name, "Cannot reach Ollama", None) from exc

        if response.status_code != 200:
            raise ProviderError(
                self.name,
                f"Ollama returned HTTP {response.status_code}",
                response.status_code,
            )

        try:
            text = response.json().get("response", "").strip()
        except (AttributeError, ValueError) as exc:
            raise ProviderError(self.name, "Unexpected response shape") from exc
        if not text:
            raise ProviderError(self.name, "Empty response from Ollama")
        return text

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.post(
                    f"{self._host}/api/show", json={"model": self.model}
                )
            return r.status_code == 200
        except Exception:  # noqa: BLE001
            return False
