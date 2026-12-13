"""Milestone 3 ORM models for multichannel distribution, scheduling, hybrid
simulation, engagement, feedback, and analytics."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    personal_owner_column,
)


class SimulationProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Non-PII synthetic audience persona profile driving engagement and channel
    propensities."""

    __tablename__ = "simulation_profiles"
    __table_args__ = (
        CheckConstraint(
            "engagement_propensity >= 0.0 AND engagement_propensity <= 2.0",
            name="ck_sim_profile_engagement",
        ),
        CheckConstraint(
            "reachability_score >= 0.0 AND reachability_score <= 1.0",
            name="ck_sim_profile_reachability",
        ),
        CheckConstraint(
            "read_probability >= 0.0 AND read_probability <= 1.0",
            name="ck_sim_profile_read",
        ),
        CheckConstraint(
            "response_probability >= 0.0 AND response_probability <= 1.0",
            name="ck_sim_profile_response",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_simulation_profiles_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_simulation_profiles_org_id"),
        UniqueConstraint("user_id", "id", name="uq_simulation_profiles_user_id"),
        UniqueConstraint(
            "organization_id", "name", name="uq_simulation_profiles_org_name"
        ),
        UniqueConstraint("user_id", "name", name="uq_simulation_profiles_user_name"),
        Index("ix_simulation_profiles_org", "organization_id", "created_at"),
        Index("ix_simulation_profiles_user", "user_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    preferred_language: Mapped[str] = mapped_column(
        String(10), default="hi", nullable=False
    )
    preferred_channel: Mapped[str] = mapped_column(
        String(24), default="whatsapp", nullable=False
    )
    engagement_propensity: Mapped[float] = mapped_column(
        Float, default=1.0, nullable=False
    )
    reachability_score: Mapped[float] = mapped_column(
        Float, default=0.95, nullable=False
    )
    read_probability: Mapped[float] = mapped_column(Float, default=0.60, nullable=False)
    response_probability: Mapped[float] = mapped_column(
        Float, default=0.15, nullable=False
    )
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class SimulationConfig(Base, UUIDPrimaryKeyMixin):
    """Versioned hybrid simulation configuration per organization."""

    __tablename__ = "simulation_configs"
    __table_args__ = (
        CheckConstraint(
            "default_audience_size >= 1 AND default_audience_size <= 250000",
            name="ck_sim_cfg_audience_size",
        ),
        CheckConstraint(
            "audience_mode IN ('existing', 'synthetic', 'hybrid')",
            name="ck_sim_cfg_audience_mode",
        ),
        CheckConstraint(
            "simulation_speed IN ('real_time', 'accelerated', 'instant')",
            name="ck_sim_cfg_speed",
        ),
        CheckConstraint(
            "max_retries >= 0 AND max_retries <= 10", name="ck_sim_cfg_max_retries"
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_simulation_configs_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_simulation_configs_org_id"),
        UniqueConstraint("user_id", "id", name="uq_simulation_configs_user_id"),
        UniqueConstraint(
            "organization_id",
            "version_number",
            name="uq_simulation_configs_org_version",
        ),
        UniqueConstraint(
            "user_id", "version_number", name="uq_simulation_configs_user_version"
        ),
        Index("ix_simulation_configs_org_active", "organization_id", "is_active"),
        Index("ix_simulation_configs_user_active", "user_id", "is_active"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    name: Mapped[str] = mapped_column(
        String(150), default="Default Hybrid Simulation", nullable=False
    )
    default_audience_size: Mapped[int] = mapped_column(
        Integer, default=10_000, nullable=False
    )
    audience_mode: Mapped[str] = mapped_column(
        String(24), default="hybrid", nullable=False
    )
    simulation_speed: Mapped[str] = mapped_column(
        String(16), default="accelerated", nullable=False
    )
    channel_delivery_probs: Mapped[dict] = mapped_column(JSON, nullable=False)
    channel_engagement_rates: Mapped[dict] = mapped_column(JSON, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    retry_backoff_seconds: Mapped[list] = mapped_column(JSON, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CampaignSchedule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Campaign scheduling and recurring execution configuration (UTC stored)."""

    __tablename__ = "campaign_schedules"
    __table_args__ = (
        CheckConstraint(
            "schedule_type IN ('immediate', 'once', 'daily', 'weekly', 'monthly')",
            name="ck_campaign_schedules_type",
        ),
        CheckConstraint(
            "status IN ('active', 'paused', 'completed', 'cancelled')",
            name="ck_campaign_schedules_status",
        ),
        CheckConstraint(
            "simulation_speed IN ('real_time', 'accelerated', 'instant')",
            name="ck_campaign_schedules_speed",
        ),
        CheckConstraint(
            "audience_mode IN ('existing', 'synthetic', 'hybrid')",
            name="ck_campaign_schedules_audience_mode",
        ),
        CheckConstraint(
            "target_audience_size >= 1", name="ck_campaign_schedules_target_size"
        ),
        CheckConstraint(
            "occurrence_count >= 0", name="ck_campaign_schedules_occurrences"
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_campaign_schedules_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_campaign_schedules_org_id"),
        UniqueConstraint("user_id", "id", name="uq_campaign_schedules_user_id"),
        UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_campaign_schedules_idem"
        ),
        UniqueConstraint(
            "user_id", "idempotency_key", name="uq_campaign_schedules_user_idem"
        ),
        ForeignKeyConstraint(
            ["organization_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.id"],
            name="fk_campaign_schedules_tenant_campaign",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "campaign_id"],
            ["campaigns.user_id", "campaigns.id"],
            name="fk_campaign_schedules_user_campaign",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "campaign_version_id"],
            ["campaign_versions.organization_id", "campaign_versions.id"],
            name="fk_campaign_schedules_tenant_version",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "campaign_version_id"],
            ["campaign_versions.user_id", "campaign_versions.id"],
            name="fk_campaign_schedules_user_version",
            ondelete="CASCADE",
        ),
        Index(
            "ix_campaign_schedules_due", "organization_id", "status", "next_run_at_utc"
        ),
        Index("ix_campaign_schedules_user_due", "user_id", "status", "next_run_at_utc"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    campaign_version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    simulation_config_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    schedule_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    timezone_name: Mapped[str] = mapped_column(
        String(64), default="Asia/Kolkata", nullable=False
    )
    scheduled_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    next_run_at_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_run_at_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    recurrence_rule: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    channels: Mapped[list] = mapped_column(JSON, nullable=False)
    languages: Mapped[list] = mapped_column(JSON, nullable=False)
    audience_mode: Mapped[str] = mapped_column(
        String(24), default="hybrid", nullable=False
    )
    target_audience_size: Mapped[int] = mapped_column(
        Integer, default=10_000, nullable=False
    )
    simulation_speed: Mapped[str] = mapped_column(
        String(16), default="accelerated", nullable=False
    )
    deterministic_seed: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class DistributionJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Durable PostgreSQL-backed background queue job for campaign distribution &
    retries."""

    __tablename__ = "distribution_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'paused', "
            "'completed', 'failed', 'cancelled')",
            name="ck_distribution_jobs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_distribution_jobs_attempts"),
        CheckConstraint("max_attempts >= 1", name="ck_distribution_jobs_max_attempts"),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_distribution_jobs_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_distribution_jobs_org_id"),
        UniqueConstraint("user_id", "id", name="uq_distribution_jobs_user_id"),
        UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_distribution_jobs_idem"
        ),
        UniqueConstraint(
            "user_id", "idempotency_key", name="uq_distribution_jobs_user_idem"
        ),
        ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_distribution_jobs_tenant_exec",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "execution_id"],
            ["campaign_executions.user_id", "campaign_executions.id"],
            name="fk_distribution_jobs_user_exec",
            ondelete="CASCADE",
        ),
        Index(
            "ix_distribution_jobs_claim",
            "organization_id",
            "status",
            "scheduled_for",
            "lease_expires_at",
        ),
        Index(
            "ix_distribution_jobs_user_claim",
            "user_id",
            "status",
            "scheduled_for",
            "lease_expires_at",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    job_type: Mapped[str] = mapped_column(
        String(32), default="initial_dispatch", nullable=False
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    worker_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    scheduled_for: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DistributionMessage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-recipient, per-channel message delivery state record."""

    __tablename__ = "distribution_messages"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_distribution_messages_channel",
        ),
        CheckConstraint(
            "status IN ('queued', 'processing', 'delivered', "
            "'failed', 'pending', 'retrying', "
            "'permanently_failed', 'cancelled')",
            name="ck_distribution_messages_status",
        ),
        CheckConstraint(
            "retry_count >= 0", name="ck_distribution_messages_retry_count"
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_distribution_messages_owner_xor",
        ),
        UniqueConstraint(
            "organization_id", "id", name="uq_distribution_messages_org_id"
        ),
        UniqueConstraint("user_id", "id", name="uq_distribution_messages_user_id"),
        UniqueConstraint(
            "organization_id",
            "execution_id",
            "recipient_key",
            "channel",
            name="uq_distribution_messages_exec_recip_channel",
        ),
        UniqueConstraint(
            "user_id",
            "execution_id",
            "recipient_key",
            "channel",
            name="uq_distribution_messages_user_exec_recip_channel",
        ),
        ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_distribution_messages_tenant_exec",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "execution_id"],
            ["campaign_executions.user_id", "campaign_executions.id"],
            name="fk_distribution_messages_user_exec",
            ondelete="CASCADE",
        ),
        Index(
            "ix_dist_messages_exec_status", "organization_id", "execution_id", "status"
        ),
        Index("ix_dist_messages_user_exec_status", "user_id", "execution_id", "status"),
        Index(
            "ix_dist_messages_exec_channel",
            "organization_id",
            "execution_id",
            "channel",
        ),
        Index("ix_dist_messages_retry", "organization_id", "status", "next_retry_at"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    audience_member_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    synthetic_recipient_ref: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    recipient_key: Mapped[str] = mapped_column(String(80), nullable=False)
    simulation_profile_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failure_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    deterministic_seed: Mapped[str] = mapped_column(String(64), nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DeliveryEvent(Base, UUIDPrimaryKeyMixin):
    """Append-only delivery state transition log for each distribution message."""

    __tablename__ = "delivery_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'delivered', "
            "'failed', 'pending', 'retrying', "
            "'permanently_failed', 'cancelled')",
            name="ck_delivery_events_status",
        ),
        CheckConstraint("attempt_number >= 0", name="ck_delivery_events_attempt"),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_delivery_events_owner_xor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_delivery_events_tenant_exec",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "execution_id"],
            ["campaign_executions.user_id", "campaign_executions.id"],
            name="fk_delivery_events_user_exec",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "message_id"],
            ["distribution_messages.organization_id", "distribution_messages.id"],
            name="fk_delivery_events_tenant_msg",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "message_id"],
            ["distribution_messages.user_id", "distribution_messages.id"],
            name="fk_delivery_events_user_msg",
            ondelete="CASCADE",
        ),
        Index("ix_delivery_events_msg", "organization_id", "message_id", "occurred_at"),
        Index("ix_delivery_events_user_msg", "user_id", "message_id", "occurred_at"),
        Index(
            "ix_delivery_events_exec", "organization_id", "execution_id", "occurred_at"
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    message_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    adapter_name: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EngagementEvent(Base, UUIDPrimaryKeyMixin):
    """Append-only channel engagement event log (opens, clicks, reads, responses,
    participation)."""

    __tablename__ = "engagement_events"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_engagement_events_channel",
        ),
        CheckConstraint(
            "event_type IN ('open', 'click', 'link_click', "
            "'read', 'response', 'interaction', 'view', "
            "'participation')",
            name="ck_engagement_events_type",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_engagement_events_owner_xor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_engagement_events_tenant_exec",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "execution_id"],
            ["campaign_executions.user_id", "campaign_executions.id"],
            name="fk_engagement_events_user_exec",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "message_id"],
            ["distribution_messages.organization_id", "distribution_messages.id"],
            name="fk_engagement_events_tenant_msg",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "message_id"],
            ["distribution_messages.user_id", "distribution_messages.id"],
            name="fk_engagement_events_user_msg",
            ondelete="CASCADE",
        ),
        Index(
            "ix_engagement_events_exec_type",
            "organization_id",
            "execution_id",
            "event_type",
        ),
        Index(
            "ix_engagement_events_user_exec_type",
            "user_id",
            "execution_id",
            "event_type",
        ),
        Index(
            "ix_engagement_events_occurred",
            "organization_id",
            "execution_id",
            "occurred_at",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    message_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    recipient_key: Mapped[str] = mapped_column(String(80), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CampaignFeedback(Base, UUIDPrimaryKeyMixin):
    """Campaign audience feedback (explicitly distinguishing synthetic vs. real
    user submissions)."""

    __tablename__ = "campaign_feedback"
    __table_args__ = (
        CheckConstraint(
            "source IN ('synthetic', 'real')", name="ck_campaign_feedback_source"
        ),
        CheckConstraint(
            "sentiment_category IN ('positive', 'neutral', 'negative')",
            name="ck_campaign_feedback_sentiment",
        ),
        CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_campaign_feedback_channel",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_campaign_feedback_owner_xor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_campaign_feedback_tenant_exec",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "execution_id"],
            ["campaign_executions.user_id", "campaign_executions.id"],
            name="fk_campaign_feedback_user_exec",
            ondelete="CASCADE",
        ),
        Index(
            "ix_campaign_feedback_exec",
            "organization_id",
            "execution_id",
            "source",
            "sentiment_category",
        ),
        Index(
            "ix_campaign_feedback_user_exec",
            "user_id",
            "execution_id",
            "source",
            "sentiment_category",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    message_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    source: Mapped[str] = mapped_column(String(16), default="synthetic", nullable=False)
    feedback_text: Mapped[str] = mapped_column(Text, nullable=False)
    sentiment_category: Mapped[str] = mapped_column(String(16), nullable=False)
    sentiment_score: Mapped[int] = mapped_column(Integer, default=75, nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
