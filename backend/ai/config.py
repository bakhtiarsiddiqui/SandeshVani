"""AI Campaign Assistant configuration.

All values come from environment variables (via Pydantic Settings).
The module performs fail-fast validation at import time when the app starts.
No API keys are ever hard-coded here.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AISettings(BaseSettings):
    """Settings for the AI Campaign Assistant module.

    Loaded from the same .env file as the main app settings.
    Extra fields from the main app are silently ignored.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # Provider selection
    # ------------------------------------------------------------------
    # Routing priority is fixed by the approved Feature 1 design.  It is not a
    # user-selectable price switch: only models in providers.registry may run.
    ai_provider: Literal["gemini", "groq", "ollama"] = Field(default="gemini")

    # ------------------------------------------------------------------
    # API keys — read from env, never hard-coded
    # ------------------------------------------------------------------
    gemini_model: str = Field(
        default="gemini-3.1-flash-lite", pattern=r"^[A-Za-z0-9._-]{1,128}$"
    )
    groq_model: str = Field(
        default="openai/gpt-oss-120b", pattern=r"^[A-Za-z0-9._/-]{1,128}$"
    )
    groq_api_key: str = Field(
        default="",
        description="Groq API key (required when AI_PROVIDER=groq or as fallback).",
    )
    gemini_api_key: str = Field(
        default="",
        description="Gemini API key (required when AI_PROVIDER=gemini or as fallback).",
    )

    # ------------------------------------------------------------------
    # Ollama local settings (no key required)
    # ------------------------------------------------------------------
    ollama_base_url: str = Field(
        default="",
        description="Base URL for the Ollama server.",
    )
    ollama_model: str = Field(
        default="qwen2.5:7b",
        description="Model tag to use with Ollama.",
    )
    ollama_enabled: bool = Field(default=False)

    # ------------------------------------------------------------------
    # Service-to-service API key guard
    # ------------------------------------------------------------------
    ai_service_api_key: str = Field(
        default="",
        description=(
            "Secret key required in X-API-Key header for every AI endpoint. "
            "Must be set before the server starts."
        ),
    )

    # ------------------------------------------------------------------
    # Fail-fast validation
    # ------------------------------------------------------------------
    @model_validator(mode="after")
    def validate_provider_credentials(self) -> AISettings:
        if self.ollama_enabled and not self.ollama_base_url:
            raise ValueError("OLLAMA_BASE_URL is required when OLLAMA_ENABLED=true")
        return self


@lru_cache
def get_ai_settings() -> AISettings:
    """Return the cached AI settings instance."""
    return AISettings()
