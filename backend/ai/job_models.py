"""Durable AI generation queue records; PostgreSQL is the source of truth."""
# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, personal_owner_column


class AIGenerationJob(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "ai_generation_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','preparing','generating','validating','saving','completed','failed','cancelled')",
            name="ck_ai_job_status",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_ai_generation_jobs_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_ai_job_org_id"),
        UniqueConstraint("user_id", "id", name="uq_ai_job_user_id"),
        UniqueConstraint(
            "organization_id",
            "requested_by_user_id",
            "idempotency_key",
            name="uq_ai_job_org_user_key",
        ),
        UniqueConstraint("user_id", "idempotency_key", name="uq_ai_job_personal_key"),
        Index("ix_ai_job_claim", "status", "lease_expires_at", "created_at"),
        Index(
            "ix_ai_job_org_creator",
            "organization_id",
            "requested_by_user_id",
            "created_at",
        ),
        Index("ix_ai_job_user_creator", "user_id", "created_at"),
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    stage: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    instructions: Mapped[dict] = mapped_column(JSON, nullable=False)
    sensitive: Mapped[bool] = mapped_column(nullable=False, default=False)
    redaction_override_reason: Mapped[str | None] = mapped_column(Text)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recovery_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    worker_token: Mapped[str | None] = mapped_column(String(64))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    error_code: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
