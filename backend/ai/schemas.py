"""Pydantic v2 schemas for the AI Campaign Assistant."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

# ---------------------------------------------------------------------------
# Channel character / token limits
# ---------------------------------------------------------------------------

CHANNEL_LIMITS: dict[str, int] = {
    "sms": 160,
    "whatsapp": 1024,
    "email": 10_000,
    "push": 256,
}

SUPPORTED_LANGUAGES: set[str] = {"hi", "en", "mr", "pa", "ta", "te", "bn", "gu", "kn"}

LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "mr": "Marathi",
    "pa": "Punjabi",
    "ta": "Tamil",
    "te": "Telugu",
    "bn": "Bengali",
    "gu": "Gujarati",
    "kn": "Kannada",
}

SUPPORTED_CHANNELS = Literal["sms", "whatsapp", "email", "push"]

SUPPORTED_CONTENT_TYPES = Literal[
    "public_announcement",
    "emergency_notice",
    "event_invitation",
    "public_service_reminder",
    "awareness_campaign",
]

CONTENT_TYPE_LABELS: dict[str, str] = {
    "public_announcement": "Public Announcement",
    "emergency_notice": "Emergency / Urgent Public Notice",
    "event_invitation": "Event Invitation",
    "public_service_reminder": "Public Service Reminder",
    "awareness_campaign": "Awareness Campaign",
}


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------


class KeyFacts(BaseModel):
    """Mandatory facts the LLM must include verbatim in the generated draft."""

    event: str = Field(
        ..., min_length=1, max_length=200, description="Event or offer name"
    )
    date: str = Field(..., min_length=1, max_length=50, description="Date / deadline")
    venue: str = Field(..., min_length=1, max_length=200, description="Location or URL")
    cost: str = Field(..., min_length=1, max_length=50, description="Price or 'Free'")
    contact: str = Field(
        ..., min_length=1, max_length=100, description="Contact number or email"
    )


class CampaignBrief(BaseModel):
    """Structured brief submitted for campaign draft generation."""

    channel: SUPPORTED_CHANNELS
    language: str = Field(
        ...,
        min_length=2,
        max_length=5,
        description="BCP-47 language code (hi, en, mr, pa, ta, te, bn, gu, kn)",
    )
    tone: str = Field(
        default="professional",
        max_length=50,
        description=(
            "Desired tone, e.g. professional / official / "
            "urgent / informative / empathetic"
        ),
    )
    content_type: SUPPORTED_CONTENT_TYPES = Field(
        default="public_announcement",
        description="Campaign content type determining prompt structure and formatting",
    )
    campaign_name: str | None = Field(default=None, max_length=200)
    objective: str | None = Field(default=None, max_length=500)
    audience_profile: str | None = Field(
        default=None,
        max_length=150,
        description="Optional non-PII audience profile or segment summary",
    )
    regeneration_instructions: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional user guidance when regenerating an existing draft",
    )
    previous_text: str | None = Field(
        default=None,
        max_length=10_000,
        description="Original draft text preserved for comparison during regeneration",
    )
    key_facts: KeyFacts
    organization_id: uuid.UUID | None = Field(
        default=None,
        description="Tenant that will own the generated drafts (injected by router)",
    )

    @model_validator(mode="after")
    def validate_language(self) -> CampaignBrief:
        if self.language not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Unsupported language '{self.language}'. "
                f"Supported: {sorted(SUPPORTED_LANGUAGES)}"
            )
        return self


# ---------------------------------------------------------------------------
# Output schemas
# ---------------------------------------------------------------------------


class GeneratedVariation(BaseModel):
    """One variation produced during AI draft generation."""

    index: int
    label: str
    text: str
    char_count: int
    within_limit: bool
    validation_warnings: list[str] = Field(default_factory=list)


class GeneratedDraft(BaseModel):
    """A single AI-generated message draft for one language variant."""

    language: str
    channel: str
    text: str
    char_count: int
    within_limit: bool
    provider: str = Field(
        description="Provider that generated this draft (never published)"
    )
    model: str = Field(description="Model identifier used")

    @classmethod
    def build(
        cls,
        language: str,
        channel: str,
        text: str,
        provider: str,
        model: str,
    ) -> GeneratedDraft:
        limit = CHANNEL_LIMITS.get(channel, 10_000)
        return cls(
            language=language,
            channel=channel,
            text=text,
            char_count=len(text),
            within_limit=len(text) <= limit,
            provider=provider,
            model=model,
        )


class GenerateResponse(BaseModel):
    """Response envelope returned by POST /api/v1/ai/campaigns/generate."""

    request_id: uuid.UUID
    status: Literal["pending_approval"] = "pending_approval"
    drafts: list[GeneratedDraft]
    variations: list[GeneratedVariation] = Field(default_factory=list)
    content_type: str = "public_announcement"
    validation_warnings: list[str] = Field(default_factory=list)
    message: str = "Drafts generated and saved. Awaiting human approval before any use."

    model_config = {
        "json_schema_extra": {
            "example": {
                "request_id": "123e4567-e89b-12d3-a456-426614174000",
                "status": "pending_approval",
                "drafts": [],
                "variations": [],
                "validation_warnings": [],
                "message": (
                    "Drafts generated and saved. "
                    "Awaiting human approval before any use."
                ),
            }
        }
    }


# ---------------------------------------------------------------------------
# Approval / status schemas
# ---------------------------------------------------------------------------

ApprovalAction = Literal["approve", "reject"]


class ApprovalRequest(BaseModel):
    action: ApprovalAction
    reviewer_note: str = Field(default="", max_length=1000)


class ApprovalResponse(BaseModel):
    request_id: uuid.UUID
    action: ApprovalAction
    status: str
    reviewer_note: str


class GenerationJobCreate(BaseModel):
    brief: CampaignBrief
    idempotency_key: str = Field(min_length=8, max_length=128)
    redaction_override_confirmed: bool = False
    redaction_override_reason: str | None = Field(default=None, max_length=500)


class GenerationJobResponse(BaseModel):
    deadline_at: datetime | None = None
    attempt_count: int = 0
    recovery_count: int = 0
    lease_expires_at: datetime | None = None
    id: uuid.UUID
    status: str
    stage: str
    sensitive: bool = False
    error_code: str | None = None
    result: dict[str, Any] | None = None
    created_at: datetime | object
    updated_at: datetime | object | None = None
    completed_at: datetime | None = None


# ---------------------------------------------------------------------------
# Translation / Personalization / Sentiment / Quality schemas
# ---------------------------------------------------------------------------


class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10_000)
    source_language: str = Field(..., min_length=2, max_length=5)
    target_language: str = Field(..., min_length=2, max_length=5)
    channel: SUPPORTED_CHANNELS = "sms"
    redaction_override_confirmed: bool = False
    redaction_override_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_languages(self) -> TranslateRequest:
        for code in (self.source_language, self.target_language):
            if code not in SUPPORTED_LANGUAGES:
                raise ValueError(
                    f"Unsupported language '{code}'. Supported: "
                    f"{sorted(SUPPORTED_LANGUAGES)}"
                )
        return self


class TranslateResponse(BaseModel):
    original_text: str
    translated_text: str
    source_language: str
    target_language: str
    channel: str
    char_count: int
    within_limit: bool
    provider: str
    model: str
    preservation_warnings: list[str] = Field(default_factory=list)
    sensitive_masked: bool = False
    status: str = "translated_pending_review"


class PersonalizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10_000)
    channel: SUPPORTED_CHANNELS = "sms"
    language: str = Field(default="hi", min_length=2, max_length=5)
    tone: str = Field(default="professional", max_length=50)
    segment_id: uuid.UUID | None = None
    segment_version_id: uuid.UUID | None = None
    audience_profile: str | None = Field(default=None, max_length=150)
    purpose_code: str = Field(default="public_awareness", max_length=100)
    redaction_override_confirmed: bool = False
    redaction_override_reason: str | None = Field(default=None, max_length=500)


class PersonalizeResponse(BaseModel):
    original_text: str
    personalized_text: str
    variations: list[dict[str, Any]] = Field(default_factory=list)
    segment_summary: dict[str, Any] | None = None
    allowed_tokens: list[str]
    invalid_tokens: list[str] = Field(default_factory=list)
    provider: str
    model: str
    privacy_notice: str


class SentimentAnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10_000)
    target_tone: str = Field(default="Official", max_length=50)
    channel: SUPPORTED_CHANNELS = "sms"
    language: str = Field(default="en", min_length=2, max_length=5)


class SentimentAnalyzeResponse(BaseModel):
    analyzer_type: Literal["rule_based_deterministic"] = "rule_based_deterministic"
    detected_tone: str
    sentiment_polarity: str
    clarity_score: int
    urgency_level: str
    issues: list[dict[str, str]] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    original_text: str
    optimized_text: str


class RenderRequest(BaseModel):
    texts: dict[str, str] = Field(min_length=1, max_length=20)
    values: dict[str, str] = Field(default_factory=dict, max_length=12)

    @model_validator(mode="after")
    def bounded(self):
        from app.services.campaign_text import CAMPAIGN, INVALID

        if any(len(text) > 25000 for text in self.texts.values()) or any(
            k not in CAMPAIGN or len(v) > 500 or INVALID.search(v)
            for k, v in self.values.items()
        ):
            raise ValueError("Invalid campaign text or placeholder value")
        return self


class QualityCheckRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10_000)
    channel: SUPPORTED_CHANNELS = "sms"
    language: str = Field(default="en", min_length=2, max_length=5)
    tone: str = Field(default="professional", max_length=50)
    key_facts: KeyFacts | None = None
    source_text: str | None = Field(default=None, max_length=10_000)
    source_language: str | None = Field(default=None, max_length=5)


class QualityCheckItem(BaseModel):
    id: str
    label: str
    passed: bool
    severity: Literal["info", "warning", "error"]
    detail: str


class QualityCheckResponse(BaseModel):
    disclaimer: str = (
        "Automated heuristic pre-review checks only. Not "
        "legal certification or regulatory approval."
    )
    passed: bool
    score: int
    char_count: int
    char_limit: int
    checks: list[QualityCheckItem]
    warnings: list[str] = Field(default_factory=list)
