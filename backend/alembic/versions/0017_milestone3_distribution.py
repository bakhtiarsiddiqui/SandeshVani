"""Milestone 3 multichannel distribution, scheduling, hybrid simulation, engagement, and analytics.

Revision ID: 0017_milestone3_distribution
Revises: 0016_ai_campaign_enhancements
"""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_milestone3_distribution"
down_revision: str | None = "0016_ai_campaign_enhancements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TENANT_TABLES = (
    "simulation_profiles",
    "simulation_configs",
    "campaign_schedules",
    "distribution_jobs",
    "distribution_messages",
    "delivery_events",
    "engagement_events",
    "campaign_feedback",
)


def _enable_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON {table_name}
        USING (
            organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
        )
        """
    )


def upgrade() -> None:
    # 1. Support 5th channel ('web_broadcast') on existing governance tables
    for table, constraint_name in (
        ("channel_consent_events", "ck_channel_consent_channel"),
        ("suppression_events", "ck_suppression_channel"),
        ("channel_deliveries", "ck_channel_deliveries_channel"),
    ):
        op.drop_constraint(constraint_name, table, type_="check")
        op.create_check_constraint(
            constraint_name,
            table,
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
        )

    # 2. Evolve campaign_executions cleanly while staying backward compatible with R1 MockCampaignWorker
    op.drop_constraint(
        "uq_campaign_executions_version", "campaign_executions", type_="unique"
    )
    op.drop_constraint(
        "ck_campaign_executions_mock_only", "campaign_executions", type_="check"
    )
    op.drop_constraint(
        "ck_campaign_executions_status", "campaign_executions", type_="check"
    )

    op.alter_column(
        "campaign_executions",
        "execution_mode",
        type_=sa.String(length=16),
        existing_type=sa.String(length=8),
        existing_nullable=False,
    )
    op.add_column(
        "campaign_executions", sa.Column("campaign_id", sa.UUID(), nullable=True)
    )
    op.add_column(
        "campaign_executions", sa.Column("schedule_id", sa.UUID(), nullable=True)
    )
    op.add_column(
        "campaign_executions",
        sa.Column("simulation_config_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "campaign_executions",
        sa.Column(
            "execution_speed",
            sa.String(length=16),
            server_default="accelerated",
            nullable=False,
        ),
    )
    op.add_column(
        "campaign_executions",
        sa.Column(
            "audience_mode",
            sa.String(length=24),
            server_default="hybrid",
            nullable=False,
        ),
    )
    op.add_column(
        "campaign_executions",
        sa.Column(
            "target_audience_size", sa.Integer(), server_default="10000", nullable=False
        ),
    )
    op.add_column(
        "campaign_executions",
        sa.Column("channels", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column(
        "campaign_executions",
        sa.Column("languages", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column(
        "campaign_executions",
        sa.Column("deterministic_seed", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "campaign_executions",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "campaign_executions", sa.Column("config_snapshot", sa.JSON(), nullable=True)
    )
    op.add_column(
        "campaign_executions",
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "campaign_executions",
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "campaign_executions",
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "campaign_executions",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_check_constraint(
        "ck_campaign_executions_mode",
        "campaign_executions",
        "execution_mode IN ('mock', 'hybrid_sim')",
    )
    op.create_check_constraint(
        "ck_campaign_executions_status",
        "campaign_executions",
        "status IN ('queued', 'scheduled', 'processing', 'paused', 'completed', 'failed', 'cancelled')",
    )
    op.create_check_constraint(
        "ck_campaign_executions_speed",
        "campaign_executions",
        "execution_speed IN ('real_time', 'accelerated', 'instant')",
    )
    op.create_check_constraint(
        "ck_campaign_executions_audience_mode",
        "campaign_executions",
        "audience_mode IN ('existing', 'synthetic', 'hybrid')",
    )
    op.create_check_constraint(
        "ck_campaign_executions_target_size",
        "campaign_executions",
        "target_audience_size >= 1",
    )
    op.create_unique_constraint(
        "uq_campaign_executions_org_idem",
        "campaign_executions",
        ["organization_id", "idempotency_key"],
    )
    op.create_index(
        "ix_campaign_executions_org_status",
        "campaign_executions",
        ["organization_id", "status", "created_at"],
    )

    # 3. Create simulation_profiles
    op.create_table(
        "simulation_profiles",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "preferred_language",
            sa.String(length=10),
            server_default="hi",
            nullable=False,
        ),
        sa.Column(
            "preferred_channel",
            sa.String(length=24),
            server_default="whatsapp",
            nullable=False,
        ),
        sa.Column(
            "engagement_propensity", sa.Float(), server_default="1.0", nullable=False
        ),
        sa.Column(
            "reachability_score", sa.Float(), server_default="0.95", nullable=False
        ),
        sa.Column(
            "read_probability", sa.Float(), server_default="0.60", nullable=False
        ),
        sa.Column(
            "response_probability", sa.Float(), server_default="0.15", nullable=False
        ),
        sa.Column("metadata_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "engagement_propensity >= 0.0 AND engagement_propensity <= 2.0",
            name="ck_sim_profile_engagement",
        ),
        sa.CheckConstraint(
            "reachability_score >= 0.0 AND reachability_score <= 1.0",
            name="ck_sim_profile_reachability",
        ),
        sa.CheckConstraint(
            "read_probability >= 0.0 AND read_probability <= 1.0",
            name="ck_sim_profile_read",
        ),
        sa.CheckConstraint(
            "response_probability >= 0.0 AND response_probability <= 1.0",
            name="ck_sim_profile_response",
        ),
        sa.UniqueConstraint(
            "organization_id", "id", name="uq_simulation_profiles_org_id"
        ),
        sa.UniqueConstraint(
            "organization_id", "name", name="uq_simulation_profiles_org_name"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_simulation_profiles_org",
        "simulation_profiles",
        ["organization_id", "created_at"],
    )

    # 4. Create simulation_configs
    op.create_table(
        "simulation_configs",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("version_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "name",
            sa.String(length=150),
            server_default="Default Hybrid Simulation",
            nullable=False,
        ),
        sa.Column(
            "default_audience_size",
            sa.Integer(),
            server_default="10000",
            nullable=False,
        ),
        sa.Column(
            "audience_mode",
            sa.String(length=24),
            server_default="hybrid",
            nullable=False,
        ),
        sa.Column(
            "simulation_speed",
            sa.String(length=16),
            server_default="accelerated",
            nullable=False,
        ),
        sa.Column("channel_delivery_probs", sa.JSON(), nullable=False),
        sa.Column("channel_engagement_rates", sa.JSON(), nullable=False),
        sa.Column("max_retries", sa.Integer(), server_default="3", nullable=False),
        sa.Column("retry_backoff_seconds", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "default_audience_size >= 1 AND default_audience_size <= 250000",
            name="ck_sim_cfg_audience_size",
        ),
        sa.CheckConstraint(
            "audience_mode IN ('existing', 'synthetic', 'hybrid')",
            name="ck_sim_cfg_audience_mode",
        ),
        sa.CheckConstraint(
            "simulation_speed IN ('real_time', 'accelerated', 'instant')",
            name="ck_sim_cfg_speed",
        ),
        sa.CheckConstraint(
            "max_retries >= 0 AND max_retries <= 10", name="ck_sim_cfg_max_retries"
        ),
        sa.UniqueConstraint(
            "organization_id", "id", name="uq_simulation_configs_org_id"
        ),
        sa.UniqueConstraint(
            "organization_id",
            "version_number",
            name="uq_simulation_configs_org_version",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_simulation_configs_org_active",
        "simulation_configs",
        ["organization_id", "is_active"],
    )

    # 5. Create campaign_schedules
    op.create_table(
        "campaign_schedules",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("campaign_id", sa.UUID(), nullable=False),
        sa.Column("campaign_version_id", sa.UUID(), nullable=False),
        sa.Column("simulation_config_id", sa.UUID(), nullable=True),
        sa.Column("schedule_type", sa.String(length=24), nullable=False),
        sa.Column(
            "status", sa.String(length=24), server_default="active", nullable=False
        ),
        sa.Column(
            "timezone_name",
            sa.String(length=64),
            server_default="Asia/Kolkata",
            nullable=False,
        ),
        sa.Column("scheduled_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_run_at_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recurrence_rule", sa.JSON(), nullable=True),
        sa.Column("channels", sa.JSON(), nullable=False),
        sa.Column("languages", sa.JSON(), nullable=False),
        sa.Column(
            "audience_mode",
            sa.String(length=24),
            server_default="hybrid",
            nullable=False,
        ),
        sa.Column(
            "target_audience_size", sa.Integer(), server_default="10000", nullable=False
        ),
        sa.Column(
            "simulation_speed",
            sa.String(length=16),
            server_default="accelerated",
            nullable=False,
        ),
        sa.Column("deterministic_seed", sa.String(length=64), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("occurrence_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "schedule_type IN ('immediate', 'once', 'daily', 'weekly', 'monthly')",
            name="ck_campaign_schedules_type",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'paused', 'completed', 'cancelled')",
            name="ck_campaign_schedules_status",
        ),
        sa.CheckConstraint(
            "simulation_speed IN ('real_time', 'accelerated', 'instant')",
            name="ck_campaign_schedules_speed",
        ),
        sa.CheckConstraint(
            "audience_mode IN ('existing', 'synthetic', 'hybrid')",
            name="ck_campaign_schedules_audience_mode",
        ),
        sa.CheckConstraint(
            "target_audience_size >= 1", name="ck_campaign_schedules_target_size"
        ),
        sa.CheckConstraint(
            "occurrence_count >= 0", name="ck_campaign_schedules_occurrences"
        ),
        sa.UniqueConstraint(
            "organization_id", "id", name="uq_campaign_schedules_org_id"
        ),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_campaign_schedules_idem"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.id"],
            name="fk_campaign_schedules_tenant_campaign",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "campaign_version_id"],
            ["campaign_versions.organization_id", "campaign_versions.id"],
            name="fk_campaign_schedules_tenant_version",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_campaign_schedules_due",
        "campaign_schedules",
        ["organization_id", "status", "next_run_at_utc"],
    )

    # 6. Create distribution_jobs
    op.create_table(
        "distribution_jobs",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("execution_id", sa.UUID(), nullable=False),
        sa.Column("schedule_id", sa.UUID(), nullable=True),
        sa.Column(
            "job_type",
            sa.String(length=32),
            server_default="initial_dispatch",
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column(
            "status", sa.String(length=24), server_default="queued", nullable=False
        ),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("worker_token", sa.String(length=64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "scheduled_for",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'paused', 'completed', 'failed', 'cancelled')",
            name="ck_distribution_jobs_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_distribution_jobs_attempts"),
        sa.CheckConstraint(
            "max_attempts >= 1", name="ck_distribution_jobs_max_attempts"
        ),
        sa.UniqueConstraint(
            "organization_id", "id", name="uq_distribution_jobs_org_id"
        ),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_distribution_jobs_idem"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_distribution_jobs_tenant_exec",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_distribution_jobs_claim",
        "distribution_jobs",
        ["organization_id", "status", "scheduled_for", "lease_expires_at"],
    )

    # 7. Create distribution_messages
    op.create_table(
        "distribution_messages",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("execution_id", sa.UUID(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=True),
        sa.Column("audience_member_id", sa.UUID(), nullable=True),
        sa.Column("synthetic_recipient_ref", sa.String(length=64), nullable=True),
        sa.Column("recipient_key", sa.String(length=80), nullable=False),
        sa.Column("simulation_profile_id", sa.UUID(), nullable=True),
        sa.Column(
            "is_synthetic", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column(
            "language", sa.String(length=10), server_default="en", nullable=False
        ),
        sa.Column(
            "status", sa.String(length=24), server_default="queued", nullable=False
        ),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_reason", sa.String(length=120), nullable=True),
        sa.Column("deterministic_seed", sa.String(length=64), nullable=False),
        sa.Column("simulated", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_distribution_messages_channel",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'delivered', 'failed', 'pending', 'retrying', 'permanently_failed', 'cancelled')",
            name="ck_distribution_messages_status",
        ),
        sa.CheckConstraint(
            "retry_count >= 0", name="ck_distribution_messages_retry_count"
        ),
        sa.UniqueConstraint(
            "organization_id", "id", name="uq_distribution_messages_org_id"
        ),
        sa.UniqueConstraint(
            "organization_id",
            "execution_id",
            "recipient_key",
            "channel",
            name="uq_distribution_messages_exec_recip_channel",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_distribution_messages_tenant_exec",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_dist_messages_exec_status",
        "distribution_messages",
        ["organization_id", "execution_id", "status"],
    )
    op.create_index(
        "ix_dist_messages_exec_channel",
        "distribution_messages",
        ["organization_id", "execution_id", "channel"],
    )
    op.create_index(
        "ix_dist_messages_retry",
        "distribution_messages",
        ["organization_id", "status", "next_retry_at"],
    )

    # 8. Create delivery_events
    op.create_table(
        "delivery_events",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("execution_id", sa.UUID(), nullable=False),
        sa.Column("message_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attempt_number", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failure_reason", sa.String(length=120), nullable=True),
        sa.Column("adapter_name", sa.String(length=64), nullable=False),
        sa.Column("metadata_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("simulated", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'delivered', 'failed', 'pending', 'retrying', 'permanently_failed', 'cancelled')",
            name="ck_delivery_events_status",
        ),
        sa.CheckConstraint("attempt_number >= 0", name="ck_delivery_events_attempt"),
        sa.ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_delivery_events_tenant_exec",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "message_id"],
            ["distribution_messages.organization_id", "distribution_messages.id"],
            name="fk_delivery_events_tenant_msg",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_delivery_events_msg",
        "delivery_events",
        ["organization_id", "message_id", "occurred_at"],
    )
    op.create_index(
        "ix_delivery_events_exec",
        "delivery_events",
        ["organization_id", "execution_id", "occurred_at"],
    )

    # 9. Create engagement_events
    op.create_table(
        "engagement_events",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("execution_id", sa.UUID(), nullable=False),
        sa.Column("message_id", sa.UUID(), nullable=False),
        sa.Column("recipient_key", sa.String(length=80), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column(
            "language", sa.String(length=10), server_default="en", nullable=False
        ),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("metadata_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("simulated", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_engagement_events_channel",
        ),
        sa.CheckConstraint(
            "event_type IN ('open', 'click', 'link_click', 'read', 'response', 'interaction', 'view', 'participation')",
            name="ck_engagement_events_type",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_engagement_events_tenant_exec",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "message_id"],
            ["distribution_messages.organization_id", "distribution_messages.id"],
            name="fk_engagement_events_tenant_msg",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_engagement_events_exec_type",
        "engagement_events",
        ["organization_id", "execution_id", "event_type"],
    )
    op.create_index(
        "ix_engagement_events_occurred",
        "engagement_events",
        ["organization_id", "execution_id", "occurred_at"],
    )

    # 10. Create campaign_feedback
    op.create_table(
        "campaign_feedback",
        sa.Column("id", sa.UUID(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("execution_id", sa.UUID(), nullable=False),
        sa.Column("message_id", sa.UUID(), nullable=True),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column(
            "language", sa.String(length=10), server_default="en", nullable=False
        ),
        sa.Column(
            "source", sa.String(length=16), server_default="synthetic", nullable=False
        ),
        sa.Column("feedback_text", sa.Text(), nullable=False),
        sa.Column("sentiment_category", sa.String(length=16), nullable=False),
        sa.Column("sentiment_score", sa.Integer(), server_default="75", nullable=False),
        sa.Column("simulated", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("submitted_by_user_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source IN ('synthetic', 'real')", name="ck_campaign_feedback_source"
        ),
        sa.CheckConstraint(
            "sentiment_category IN ('positive', 'neutral', 'negative')",
            name="ck_campaign_feedback_sentiment",
        ),
        sa.CheckConstraint(
            "channel IN ('email', 'sms', 'whatsapp', 'push', 'web_broadcast')",
            name="ck_campaign_feedback_channel",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "execution_id"],
            ["campaign_executions.organization_id", "campaign_executions.id"],
            name="fk_campaign_feedback_tenant_exec",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
    )
    op.create_index(
        "ix_campaign_feedback_exec",
        "campaign_feedback",
        ["organization_id", "execution_id", "source", "sentiment_category"],
    )

    # 11. Enable PostgreSQL RLS + FORCE ROW LEVEL SECURITY on all new tables
    for table_name in NEW_TENANT_TABLES:
        _enable_rls(table_name)

    # 12. Append-only immutability triggers on delivery_events and engagement_events (using existing function from 0011)
    for append_table in ("delivery_events", "engagement_events"):
        op.execute(
            f"""
            CREATE TRIGGER {append_table}_immutable
            BEFORE UPDATE OR DELETE ON {append_table}
            FOR EACH ROW
            EXECUTE FUNCTION sandeshvani_reject_mutation()
            """
        )

    # 13. Seed new Milestone 3 permissions into existing catalog and org roles
    conn = op.get_bind()
    new_perms = [
        (
            "campaigns.distribution.manage",
            "Schedule, execute, pause, resume and track campaign distribution",
        ),
        (
            "campaigns.analytics.view",
            "View delivery, engagement, feedback and campaign analytics",
        ),
        (
            "campaigns.simulation.manage",
            "Configure and run hybrid simulation settings and profiles",
        ),
    ]
    perm_ids: dict[str, uuid.UUID] = {}
    for code, desc in new_perms:
        existing_id = conn.execute(
            sa.text("SELECT id FROM permissions WHERE code = :code"),
            {"code": code},
        ).scalar_one_or_none()
        if existing_id is None:
            new_id = uuid.uuid4()
            conn.execute(
                sa.text(
                    "INSERT INTO permissions (id, code, description, created_at) VALUES (:id, :code, :desc, NOW())"
                ),
                {"id": new_id, "code": code, "desc": desc},
            )
            perm_ids[code] = new_id
        else:
            perm_ids[code] = existing_id

    role_grants = {
        "organization administrator": [
            "campaigns.distribution.manage",
            "campaigns.analytics.view",
            "campaigns.simulation.manage",
        ],
        "campaign manager": [
            "campaigns.distribution.manage",
            "campaigns.analytics.view",
            "campaigns.simulation.manage",
        ],
        "communication team": ["campaigns.analytics.view"],
        "approver": ["campaigns.analytics.view"],
    }
    roles_rows = conn.execute(
        sa.text(
            "SELECT id, name, organization_id, scope FROM roles WHERE scope = 'organization'"
        )
    ).all()
    for r_id, r_name, org_id, r_scope in roles_rows:
        codes = role_grants.get((r_name or "").strip().lower(), [])
        for code in codes:
            p_id = perm_ids[code]
            exists = conn.execute(
                sa.text(
                    "SELECT 1 FROM role_permissions WHERE role_id = :rid AND permission_id = :pid"
                ),
                {"rid": r_id, "pid": p_id},
            ).scalar_one_or_none()
            if not exists:
                conn.execute(
                    sa.text(
                        "INSERT INTO role_permissions (role_id, permission_id, role_scope, organization_id) "
                        "VALUES (:rid, :pid, :scope, :org_id)"
                    ),
                    {"rid": r_id, "pid": p_id, "scope": r_scope, "org_id": org_id},
                )


def downgrade() -> None:
    for append_table in ("engagement_events", "delivery_events"):
        op.execute(f"DROP TRIGGER IF EXISTS {append_table}_immutable ON {append_table}")

    for table_name in reversed(NEW_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table_name}")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table_name)

    op.drop_index("ix_campaign_executions_org_status", table_name="campaign_executions")
    op.drop_constraint(
        "uq_campaign_executions_org_idem", "campaign_executions", type_="unique"
    )
    for ck in (
        "ck_campaign_executions_target_size",
        "ck_campaign_executions_audience_mode",
        "ck_campaign_executions_speed",
        "ck_campaign_executions_status",
        "ck_campaign_executions_mode",
    ):
        op.drop_constraint(ck, "campaign_executions", type_="check")

    for col in (
        "cancelled_at",
        "paused_at",
        "started_at",
        "scheduled_for",
        "config_snapshot",
        "idempotency_key",
        "deterministic_seed",
        "languages",
        "channels",
        "target_audience_size",
        "audience_mode",
        "execution_speed",
        "simulation_config_id",
        "schedule_id",
        "campaign_id",
    ):
        op.drop_column("campaign_executions", col)

    op.alter_column(
        "campaign_executions",
        "execution_mode",
        type_=sa.String(length=8),
        existing_type=sa.String(length=16),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_campaign_executions_mock_only",
        "campaign_executions",
        "execution_mode = 'mock'",
    )
    op.create_check_constraint(
        "ck_campaign_executions_status",
        "campaign_executions",
        "status IN ('queued', 'processing', 'completed', 'failed')",
    )
    op.create_unique_constraint(
        "uq_campaign_executions_version",
        "campaign_executions",
        ["organization_id", "campaign_version_id"],
    )

    for table, constraint_name in (
        ("channel_deliveries", "ck_channel_deliveries_channel"),
        ("suppression_events", "ck_suppression_channel"),
        ("channel_consent_events", "ck_channel_consent_channel"),
    ):
        op.drop_constraint(constraint_name, table, type_="check")
        op.create_check_constraint(
            constraint_name,
            table,
            "channel IN ('email', 'sms', 'whatsapp', 'push')",
        )
