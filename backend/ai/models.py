"""SQLAlchemy ORM models for the AI Campaign Assistant tables."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, personal_owner_column


class AIGenerationRequest(Base, UUIDPrimaryKeyMixin):
    """One row per POST /ai/campaigns/generate call."""

    __tablename__ = "ai_generation_requests"
    __table_args__ = (
        CheckConstraint(
            "NOT (organization_id IS NOT NULL AND user_id IS NOT NULL)",
            name="ck_ai_generation_requests_owner_exclusive",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    tone: Mapped[str] = mapped_column(
        String(50), nullable=False, default="professional"
    )
    content_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="public_announcement"
    )
    regeneration_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_request_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    key_facts: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending_approval"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class AIGeneratedContent(Base, UUIDPrimaryKeyMixin):
    """One draft per AIGenerationRequest — never auto-published."""

    __tablename__ = "ai_generated_content"
    __table_args__ = (
        CheckConstraint(
            "NOT (organization_id IS NOT NULL AND user_id IS NOT NULL)",
            name="ck_ai_generated_content_owner_exclusive",
        ),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_generation_requests.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    draft_text: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    within_limit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    validation_warnings: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    variations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AIApprovalRecord(Base, UUIDPrimaryKeyMixin):
    """Human approve/reject decision — immutable once written."""

    __tablename__ = "ai_approval_records"
    __table_args__ = (
        CheckConstraint(
            "NOT (organization_id IS NOT NULL AND user_id IS NOT NULL)",
            name="ck_ai_approval_records_owner_exclusive",
        ),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_generation_requests.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    reviewer_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AIUsageLog(Base, UUIDPrimaryKeyMixin):
    """Provider/model telemetry for cost tracking and auditing."""

    __tablename__ = "ai_usage_logs"
    __table_args__ = (
        CheckConstraint(
            "NOT (organization_id IS NOT NULL AND user_id IS NOT NULL)",
            name="ck_ai_usage_logs_owner_exclusive",
        ),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_generation_requests.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    logged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
