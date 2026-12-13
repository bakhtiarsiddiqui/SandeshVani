"""R1 governed audience, campaign, approval, audit and mock-distribution models."""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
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


class ProcessingBasisEvent(Base, UUIDPrimaryKeyMixin):
    """Append-only record of a purpose-specific personal-data processing basis."""

    __tablename__ = "processing_basis_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('established', 'withdrawn')",
            name="ck_processing_basis_event_type",
        ),
        CheckConstraint(
            "basis_code IN ('consent', 'legitimate_use', 'contract', "
            "'legal_obligation', 'vital_interest', 'public_task', 'other')",
            name="ck_processing_basis_basis_code",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_processing_basis_events_owner_xor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "audience_member_id"],
            ["audience_members.organization_id", "audience_members.id"],
            name="fk_processing_basis_tenant_audience",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "audience_member_id"],
            ["audience_members.user_id", "audience_members.id"],
            name="fk_processing_basis_user_audience",
            ondelete="CASCADE",
        ),
        Index(
            "ix_processing_basis_current",
            "organization_id",
            "audience_member_id",
            "purpose_code",
            "created_at",
        ),
        Index(
            "ix_processing_basis_user_current",
            "user_id",
            "audience_member_id",
            "purpose_code",
            "created_at",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    audience_member_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    purpose_code: Mapped[str] = mapped_column(String(100), nullable=False)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    basis_code: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_source: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ChannelConsentEvent(Base, UUIDPrimaryKeyMixin):
    """Append-only channel- and purpose-specific permission evidence."""

    __tablename__ = "channel_consent_events"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_channel_consent_channel",
        ),
        CheckConstraint(
            "decision IN ('granted', 'withdrawn')",
            name="ck_channel_consent_decision",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_channel_consent_events_owner_xor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "audience_member_id"],
            ["audience_members.organization_id", "audience_members.id"],
            name="fk_channel_consent_tenant_audience",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "audience_member_id"],
            ["audience_members.user_id", "audience_members.id"],
            name="fk_channel_consent_user_audience",
            ondelete="CASCADE",
        ),
        Index(
            "ix_channel_consent_current",
            "organization_id",
            "audience_member_id",
            "channel",
            "purpose_code",
            "created_at",
        ),
        Index(
            "ix_channel_consent_user_current",
            "user_id",
            "audience_member_id",
            "channel",
            "purpose_code",
            "created_at",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    audience_member_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    purpose_code: Mapped[str] = mapped_column(String(100), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_source: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SuppressionEvent(Base, UUIDPrimaryKeyMixin):
    """Append-only channel suppression and explicit unsuppression evidence."""

    __tablename__ = "suppression_events"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_suppression_channel",
        ),
        CheckConstraint(
            "event_type IN ('suppressed', 'unsuppressed')",
            name="ck_suppression_event_type",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_suppression_events_owner_xor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "audience_member_id"],
            ["audience_members.organization_id", "audience_members.id"],
            name="fk_suppression_tenant_audience",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "audience_member_id"],
            ["audience_members.user_id", "audience_members.id"],
            name="fk_suppression_user_audience",
            ondelete="CASCADE",
        ),
        Index(
            "ix_suppression_current",
            "organization_id",
            "audience_member_id",
            "channel",
            "created_at",
        ),
        Index(
            "ix_suppression_user_current",
            "user_id",
            "audience_member_id",
            "channel",
            "created_at",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    audience_member_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_code: Mapped[str] = mapped_column(String(64), nullable=False)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AudienceSegment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Mutable segment identity; filter definitions live in immutable versions."""

    __tablename__ = "audience_segments"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_audience_segments_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_audience_segments_org_id"),
        UniqueConstraint("user_id", "id", name="uq_audience_segments_user_id"),
        UniqueConstraint("organization_id", "name", name="uq_audience_segments_name"),
        UniqueConstraint("user_id", "name", name="uq_audience_segments_user_name"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AudienceSegmentVersion(Base, UUIDPrimaryKeyMixin):
    """Immutable, allowlisted JSON filter AST."""

    __tablename__ = "audience_segment_versions"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_audience_segment_versions_owner_xor",
        ),
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_audience_segment_versions_org_id",
        ),
        UniqueConstraint(
            "user_id",
            "id",
            name="uq_audience_segment_versions_user_id",
        ),
        UniqueConstraint(
            "organization_id",
            "segment_id",
            "version_number",
            name="uq_audience_segment_versions_number",
        ),
        UniqueConstraint(
            "user_id",
            "segment_id",
            "version_number",
            name="uq_audience_segment_versions_user_number",
        ),
        ForeignKeyConstraint(
            ["organization_id", "segment_id"],
            ["audience_segments.organization_id", "audience_segments.id"],
            name="fk_audience_segment_versions_tenant_segment",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "segment_id"],
            ["audience_segments.user_id", "audience_segments.id"],
            name="fk_audience_segment_versions_user_segment",
            ondelete="CASCADE",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    segment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    filter_ast: Mapped[dict] = mapped_column(JSON, nullable=False)
    filter_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MessageTemplate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Reusable template identity."""

    __tablename__ = "message_templates"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_message_templates_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_message_templates_org_id"),
        UniqueConstraint("user_id", "id", name="uq_message_templates_user_id"),
        UniqueConstraint("organization_id", "name", name="uq_message_templates_name"),
        UniqueConstraint("user_id", "name", name="uq_message_templates_user_name"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class MessageTemplateVersion(Base, UUIDPrimaryKeyMixin):
    """Immutable language/channel-specific template content."""

    __tablename__ = "message_template_versions"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_message_template_versions_owner_xor",
        ),
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_message_template_versions_org_id",
        ),
        UniqueConstraint(
            "user_id",
            "id",
            name="uq_message_template_versions_user_id",
        ),
        UniqueConstraint(
            "organization_id",
            "template_id",
            "version_number",
            name="uq_message_template_versions_number",
        ),
        UniqueConstraint(
            "user_id",
            "template_id",
            "version_number",
            name="uq_message_template_versions_user_number",
        ),
        ForeignKeyConstraint(
            ["organization_id", "template_id"],
            ["message_templates.organization_id", "message_templates.id"],
            name="fk_message_template_versions_tenant_template",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "template_id"],
            ["message_templates.user_id", "message_templates.id"],
            name="fk_message_template_versions_user_template",
            ondelete="CASCADE",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    template_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    variants: Mapped[dict] = mapped_column(JSON, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Campaign(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Campaign identity and current workflow summary."""

    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_campaigns_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_campaigns_org_id"),
        UniqueConstraint("user_id", "id", name="uq_campaigns_user_id"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(String(500), nullable=False)
    purpose_code: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class CampaignVersion(Base, UUIDPrimaryKeyMixin):
    """Immutable campaign content snapshot; only workflow status may change."""

    __tablename__ = "campaign_versions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'changes_requested')",
            name="ck_campaign_versions_status",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_campaign_versions_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_campaign_versions_org_id"),
        UniqueConstraint("user_id", "id", name="uq_campaign_versions_user_id"),
        UniqueConstraint(
            "organization_id",
            "campaign_id",
            "version_number",
            name="uq_campaign_versions_number",
        ),
        UniqueConstraint(
            "user_id",
            "campaign_id",
            "version_number",
            name="uq_campaign_versions_user_number",
        ),
        ForeignKeyConstraint(
            ["organization_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.id"],
            name="fk_campaign_versions_tenant_campaign",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "campaign_id"],
            ["campaigns.user_id", "campaigns.id"],
            name="fk_campaign_versions_user_campaign",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "template_version_id"],
            [
                "message_template_versions.organization_id",
                "message_template_versions.id",
            ],
            name="fk_campaign_versions_tenant_template_version",
        ),
        ForeignKeyConstraint(
            ["user_id", "template_version_id"],
            [
                "message_template_versions.user_id",
                "message_template_versions.id",
            ],
            name="fk_campaign_versions_user_template_version",
        ),
        ForeignKeyConstraint(
            ["organization_id", "segment_version_id"],
            [
                "audience_segment_versions.organization_id",
                "audience_segment_versions.id",
            ],
        ),
        ForeignKeyConstraint(
            ["user_id", "segment_version_id"],
            [
                "audience_segment_versions.user_id",
                "audience_segment_versions.id",
            ],
            name="fk_campaign_versions_user_segment_version",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    purpose_code: Mapped[str] = mapped_column(String(100), nullable=False)
    channels: Mapped[list] = mapped_column(JSON, nullable=False)
    languages: Mapped[list] = mapped_column(JSON, nullable=False)
    content_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    template_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    segment_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CampaignApproval(Base, UUIDPrimaryKeyMixin):
    """Approval decision bound to a single immutable campaign version/hash."""

    __tablename__ = "campaign_approvals"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('approved', 'changes_requested')",
            name="ck_campaign_approvals_decision",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_campaign_approvals_owner_xor",
        ),
        UniqueConstraint(
            "organization_id",
            "campaign_version_id",
            name="uq_campaign_approvals_single_decision",
        ),
        UniqueConstraint(
            "user_id",
            "campaign_version_id",
            name="uq_campaign_approvals_user_single_decision",
        ),
        ForeignKeyConstraint(
            ["organization_id", "campaign_version_id"],
            ["campaign_versions.organization_id", "campaign_versions.id"],
            name="fk_campaign_approvals_tenant_version",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "campaign_version_id"],
            ["campaign_versions.user_id", "campaign_versions.id"],
            name="fk_campaign_approvals_user_version",
            ondelete="CASCADE",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    campaign_version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    rationale: Mapped[str] = mapped_column(String(2000), nullable=False)
    decided_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AuditEvent(Base, UUIDPrimaryKeyMixin):
    """Append-only tenant audit event without raw contact or message content."""

    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_audit_events_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_audit_events_org_id"),
        UniqueConstraint("user_id", "id", name="uq_audit_events_user_id"),
        Index("ix_audit_events_org_created", "organization_id", "created_at"),
        Index("ix_audit_events_user_created", "user_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    event_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CampaignExecution(Base, UUIDPrimaryKeyMixin):
    """Campaign execution record supporting R1 mock dispatch and M3 hybrid
    simulation."""

    __tablename__ = "campaign_executions"
    __table_args__ = (
        CheckConstraint(
            "execution_mode IN ('mock', 'hybrid_sim')",
            name="ck_campaign_executions_mode",
        ),
        CheckConstraint(
            "status IN ('queued', 'scheduled', 'processing', "
            "'paused', 'completed', 'failed', 'cancelled')",
            name="ck_campaign_executions_status",
        ),
        CheckConstraint(
            "execution_speed IN ('real_time', 'accelerated', 'instant')",
            name="ck_campaign_executions_speed",
        ),
        CheckConstraint(
            "audience_mode IN ('existing', 'synthetic', 'hybrid')",
            name="ck_campaign_executions_audience_mode",
        ),
        CheckConstraint(
            "target_audience_size >= 1", name="ck_campaign_executions_target_size"
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_campaign_executions_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_campaign_executions_org_id"),
        UniqueConstraint("user_id", "id", name="uq_campaign_executions_user_id"),
        UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_campaign_executions_org_idem",
        ),
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_campaign_executions_user_idem",
        ),
        ForeignKeyConstraint(
            ["organization_id", "campaign_version_id"],
            ["campaign_versions.organization_id", "campaign_versions.id"],
            name="fk_campaign_executions_tenant_version",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "campaign_version_id"],
            ["campaign_versions.user_id", "campaign_versions.id"],
            name="fk_campaign_executions_user_version",
            ondelete="CASCADE",
        ),
        Index(
            "ix_campaign_executions_org_status",
            "organization_id",
            "status",
            "created_at",
        ),
        Index("ix_campaign_executions_user_status", "user_id", "status", "created_at"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    campaign_version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    simulation_config_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    execution_mode: Mapped[str] = mapped_column(
        String(16), default="mock", nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    execution_speed: Mapped[str] = mapped_column(
        String(16), default="accelerated", nullable=False
    )
    audience_mode: Mapped[str] = mapped_column(
        String(24), default="hybrid", nullable=False
    )
    target_audience_size: Mapped[int] = mapped_column(
        Integer, default=10_000, nullable=False
    )
    channels: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    languages: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    deterministic_seed: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    config_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    initiated_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    target_recipients: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    eligible_recipients: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    excluded_recipients: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delivery_intents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accepted_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delivered_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retrying_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unknown_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExecutionRecipient(Base, UUIDPrimaryKeyMixin):
    """PII-minimal recipient snapshot reference for a single execution."""

    __tablename__ = "execution_recipients"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_execution_recipients_owner_xor",
        ),
        UniqueConstraint(
            "organization_id", "id", name="uq_execution_recipients_org_id"
        ),
        UniqueConstraint("user_id", "id", name="uq_execution_recipients_user_id"),
        UniqueConstraint(
            "organization_id",
            "execution_id",
            "audience_member_id",
            name="uq_execution_recipients_member",
        ),
        UniqueConstraint(
            "user_id",
            "execution_id",
            "audience_member_id",
            name="uq_execution_recipients_user_member",
        ),
        ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_execution_recipients_tenant_execution",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "execution_id"],
            ["campaign_executions.user_id", "campaign_executions.id"],
            name="fk_execution_recipients_user_execution",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "audience_member_id"],
            ["audience_members.organization_id", "audience_members.id"],
            name="fk_execution_recipients_tenant_audience",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["user_id", "audience_member_id"],
            ["audience_members.user_id", "audience_members.id"],
            name="fk_execution_recipients_user_audience",
            ondelete="RESTRICT",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    audience_member_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    eligibility_evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ChannelDelivery(Base, UUIDPrimaryKeyMixin):
    """Logical channel delivery, distinct from one or more attempts."""

    __tablename__ = "channel_deliveries"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_channel_deliveries_channel",
        ),
        CheckConstraint(
            "status IN ('intent', 'simulated_accepted', 'simulated_delivered', "
            "'failed', 'retrying', 'unknown')",
            name="ck_channel_deliveries_status",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_channel_deliveries_owner_xor",
        ),
        UniqueConstraint("organization_id", "id", name="uq_channel_deliveries_org_id"),
        UniqueConstraint("user_id", "id", name="uq_channel_deliveries_user_id"),
        UniqueConstraint(
            "organization_id",
            "recipient_id",
            "channel",
            name="uq_channel_deliveries_recipient_channel",
        ),
        UniqueConstraint(
            "user_id",
            "recipient_id",
            "channel",
            name="uq_channel_deliveries_user_recipient_channel",
        ),
        ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["execution_recipients.organization_id", "execution_recipients.id"],
            name="fk_channel_deliveries_tenant_recipient",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "recipient_id"],
            ["execution_recipients.user_id", "execution_recipients.id"],
            name="fk_channel_deliveries_user_recipient",
            ondelete="CASCADE",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    recipient_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="intent", nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DeliveryAttempt(Base, UUIDPrimaryKeyMixin):
    """An individual simulated delivery attempt."""

    __tablename__ = "delivery_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('simulated_accepted', 'simulated_delivered', "
            "'failed', 'unknown')",
            name="ck_delivery_attempts_status",
        ),
        CheckConstraint(
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
            name="ck_delivery_attempts_owner_xor",
        ),
        UniqueConstraint(
            "organization_id",
            "delivery_id",
            "attempt_number",
            name="uq_delivery_attempts_number",
        ),
        UniqueConstraint(
            "user_id",
            "delivery_id",
            "attempt_number",
            name="uq_delivery_attempts_user_number",
        ),
        ForeignKeyConstraint(
            ["organization_id", "delivery_id"],
            ["channel_deliveries.organization_id", "channel_deliveries.id"],
            name="fk_delivery_attempts_tenant_delivery",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "delivery_id"],
            ["channel_deliveries.user_id", "channel_deliveries.id"],
            name="fk_delivery_attempts_user_delivery",
            ondelete="CASCADE",
        ),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    __dual_owner__ = True
    user_id = personal_owner_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    delivery_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
