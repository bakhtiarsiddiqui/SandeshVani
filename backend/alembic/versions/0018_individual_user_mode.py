"""Support full individual user mode with dual ownership constraints and PostgreSQL RLS.

Revision ID: 0018_individual_user_mode
Revises: 0017_milestone3_distribution
"""
# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_individual_user_mode"
down_revision: str | None = "0017_milestone3_distribution"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DUAL_OWNER_TABLES: tuple[str, ...] = (
    "audience_members",
    "audience_import_uploads",
    "audience_import_jobs",
    "audience_import_job_errors",
    "outbox_events",
    "processing_basis_events",
    "channel_consent_events",
    "suppression_events",
    "audience_segments",
    "audience_segment_versions",
    "message_templates",
    "message_template_versions",
    "campaigns",
    "campaign_versions",
    "campaign_approvals",
    "audit_events",
    "campaign_executions",
    "execution_recipients",
    "channel_deliveries",
    "delivery_attempts",
    "ai_generation_jobs",
    "simulation_profiles",
    "simulation_configs",
    "campaign_schedules",
    "distribution_jobs",
    "distribution_messages",
    "delivery_events",
    "engagement_events",
    "campaign_feedback",
)

AI_LEGACY_TABLES: tuple[str, ...] = (
    "ai_generation_requests",
    "ai_generated_content",
    "ai_approval_records",
    "ai_usage_logs",
)

USER_ID_COMPOSITE_UNIQUES: tuple[tuple[str, str], ...] = (
    ("audience_members", "uq_audience_members_user_id"),
    ("audience_import_uploads", "uq_audience_import_uploads_user_id"),
    ("audience_import_jobs", "uq_audience_import_jobs_user_id"),
    ("outbox_events", "uq_outbox_events_user_id"),
    ("audience_segments", "uq_audience_segments_user_id"),
    ("audience_segment_versions", "uq_audience_segment_versions_user_id"),
    ("message_templates", "uq_message_templates_user_id"),
    ("message_template_versions", "uq_message_template_versions_user_id"),
    ("campaigns", "uq_campaigns_user_id"),
    ("campaign_versions", "uq_campaign_versions_user_id"),
    ("audit_events", "uq_audit_events_user_id"),
    ("campaign_executions", "uq_campaign_executions_user_id"),
    ("execution_recipients", "uq_execution_recipients_user_id"),
    ("channel_deliveries", "uq_channel_deliveries_user_id"),
    ("ai_generation_jobs", "uq_ai_job_user_id"),
    ("simulation_profiles", "uq_simulation_profiles_user_id"),
    ("simulation_configs", "uq_simulation_configs_user_id"),
    ("campaign_schedules", "uq_campaign_schedules_user_id"),
    ("distribution_jobs", "uq_distribution_jobs_user_id"),
    ("distribution_messages", "uq_distribution_messages_user_id"),
)

USER_COMPOSITE_FOREIGN_KEYS: tuple[
    tuple[str, str, str, list[str], list[str], str | None], ...
] = (
    (
        "fk_audience_import_jobs_user_upload",
        "audience_import_jobs",
        "audience_import_uploads",
        ["user_id", "upload_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_audience_import_job_errors_user_job",
        "audience_import_job_errors",
        "audience_import_jobs",
        ["user_id", "job_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_processing_basis_user_audience",
        "processing_basis_events",
        "audience_members",
        ["user_id", "audience_member_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_channel_consent_user_audience",
        "channel_consent_events",
        "audience_members",
        ["user_id", "audience_member_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_suppression_user_audience",
        "suppression_events",
        "audience_members",
        ["user_id", "audience_member_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_audience_segment_versions_user_segment",
        "audience_segment_versions",
        "audience_segments",
        ["user_id", "segment_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_message_template_versions_user_template",
        "message_template_versions",
        "message_templates",
        ["user_id", "template_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_campaign_versions_user_campaign",
        "campaign_versions",
        "campaigns",
        ["user_id", "campaign_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_campaign_versions_user_template_version",
        "campaign_versions",
        "message_template_versions",
        ["user_id", "template_version_id"],
        ["user_id", "id"],
        None,
    ),
    (
        "fk_campaign_versions_user_segment_version",
        "campaign_versions",
        "audience_segment_versions",
        ["user_id", "segment_version_id"],
        ["user_id", "id"],
        None,
    ),
    (
        "fk_campaign_approvals_user_version",
        "campaign_approvals",
        "campaign_versions",
        ["user_id", "campaign_version_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_campaign_executions_user_version",
        "campaign_executions",
        "campaign_versions",
        ["user_id", "campaign_version_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_execution_recipients_user_execution",
        "execution_recipients",
        "campaign_executions",
        ["user_id", "execution_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_execution_recipients_user_audience",
        "execution_recipients",
        "audience_members",
        ["user_id", "audience_member_id"],
        ["user_id", "id"],
        "RESTRICT",
    ),
    (
        "fk_channel_deliveries_user_recipient",
        "channel_deliveries",
        "execution_recipients",
        ["user_id", "recipient_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_delivery_attempts_user_delivery",
        "delivery_attempts",
        "channel_deliveries",
        ["user_id", "delivery_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_campaign_schedules_user_campaign",
        "campaign_schedules",
        "campaigns",
        ["user_id", "campaign_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_campaign_schedules_user_version",
        "campaign_schedules",
        "campaign_versions",
        ["user_id", "campaign_version_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_distribution_jobs_user_exec",
        "distribution_jobs",
        "campaign_executions",
        ["user_id", "execution_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_distribution_messages_user_exec",
        "distribution_messages",
        "campaign_executions",
        ["user_id", "execution_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_delivery_events_user_exec",
        "delivery_events",
        "campaign_executions",
        ["user_id", "execution_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_delivery_events_user_msg",
        "delivery_events",
        "distribution_messages",
        ["user_id", "message_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_engagement_events_user_exec",
        "engagement_events",
        "campaign_executions",
        ["user_id", "execution_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_engagement_events_user_msg",
        "engagement_events",
        "distribution_messages",
        ["user_id", "message_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
    (
        "fk_campaign_feedback_user_exec",
        "campaign_feedback",
        "campaign_executions",
        ["user_id", "execution_id"],
        ["user_id", "id"],
        "CASCADE",
    ),
)

USER_UNIQUE_CONSTRAINTS: tuple[tuple[str, str, list[str]], ...] = (
    (
        "uq_audience_import_jobs_user_upload",
        "audience_import_jobs",
        ["user_id", "upload_id"],
    ),
    (
        "uq_outbox_events_user_aggregate_event",
        "outbox_events",
        ["user_id", "aggregate_type", "aggregate_id", "event_type"],
    ),
    ("uq_audience_segments_user_name", "audience_segments", ["user_id", "name"]),
    (
        "uq_audience_segment_versions_user_number",
        "audience_segment_versions",
        ["user_id", "segment_id", "version_number"],
    ),
    ("uq_message_templates_user_name", "message_templates", ["user_id", "name"]),
    (
        "uq_message_template_versions_user_number",
        "message_template_versions",
        ["user_id", "template_id", "version_number"],
    ),
    (
        "uq_campaign_versions_user_number",
        "campaign_versions",
        ["user_id", "campaign_id", "version_number"],
    ),
    (
        "uq_campaign_approvals_user_single_decision",
        "campaign_approvals",
        ["user_id", "campaign_version_id"],
    ),
    (
        "uq_campaign_executions_user_idem",
        "campaign_executions",
        ["user_id", "idempotency_key"],
    ),
    (
        "uq_execution_recipients_user_member",
        "execution_recipients",
        ["user_id", "execution_id", "audience_member_id"],
    ),
    (
        "uq_channel_deliveries_user_recipient_channel",
        "channel_deliveries",
        ["user_id", "recipient_id", "channel"],
    ),
    (
        "uq_delivery_attempts_user_number",
        "delivery_attempts",
        ["user_id", "delivery_id", "attempt_number"],
    ),
    ("uq_ai_job_personal_key", "ai_generation_jobs", ["user_id", "idempotency_key"]),
    ("uq_simulation_profiles_user_name", "simulation_profiles", ["user_id", "name"]),
    (
        "uq_simulation_configs_user_version",
        "simulation_configs",
        ["user_id", "version_number"],
    ),
    (
        "uq_campaign_schedules_user_idem",
        "campaign_schedules",
        ["user_id", "idempotency_key"],
    ),
    (
        "uq_distribution_jobs_user_idem",
        "distribution_jobs",
        ["user_id", "idempotency_key"],
    ),
    (
        "uq_distribution_messages_user_exec_recip_channel",
        "distribution_messages",
        ["user_id", "execution_id", "recipient_key", "channel"],
    ),
)

USER_INDEXES: tuple[tuple[str, str, list[str]], ...] = (
    ("ix_audience_members_user_id", "audience_members", ["user_id"]),
    (
        "ix_audience_members_user_created",
        "audience_members",
        ["user_id", "created_at", "id"],
    ),
    (
        "ix_audience_import_uploads_user_retention",
        "audience_import_uploads",
        ["user_id", "retention_expires_at", "file_deleted_at"],
    ),
    (
        "ix_audience_import_jobs_user_status_created",
        "audience_import_jobs",
        ["user_id", "status", "created_at"],
    ),
    (
        "ix_audience_import_job_errors_user_job_row",
        "audience_import_job_errors",
        ["user_id", "job_id", "row_number", "id"],
    ),
    (
        "ix_outbox_events_user_dispatch",
        "outbox_events",
        ["user_id", "status", "available_at", "locked_until"],
    ),
    (
        "ix_processing_basis_user_current",
        "processing_basis_events",
        ["user_id", "audience_member_id", "purpose_code", "created_at"],
    ),
    (
        "ix_channel_consent_user_current",
        "channel_consent_events",
        ["user_id", "audience_member_id", "channel", "purpose_code", "created_at"],
    ),
    (
        "ix_suppression_user_current",
        "suppression_events",
        ["user_id", "audience_member_id", "channel", "created_at"],
    ),
    ("ix_audit_events_user_created", "audit_events", ["user_id", "created_at"]),
    (
        "ix_campaign_executions_user_status",
        "campaign_executions",
        ["user_id", "status", "created_at"],
    ),
    ("ix_ai_job_user_creator", "ai_generation_jobs", ["user_id", "created_at"]),
    ("ix_simulation_profiles_user", "simulation_profiles", ["user_id", "created_at"]),
    (
        "ix_simulation_configs_user_active",
        "simulation_configs",
        ["user_id", "is_active"],
    ),
    (
        "ix_campaign_schedules_user_due",
        "campaign_schedules",
        ["user_id", "status", "next_run_at_utc"],
    ),
    (
        "ix_distribution_jobs_user_claim",
        "distribution_jobs",
        ["user_id", "status", "scheduled_for", "lease_expires_at"],
    ),
    (
        "ix_dist_messages_user_exec_status",
        "distribution_messages",
        ["user_id", "execution_id", "status"],
    ),
    (
        "ix_delivery_events_user_msg",
        "delivery_events",
        ["user_id", "message_id", "occurred_at"],
    ),
    (
        "ix_engagement_events_user_exec_type",
        "engagement_events",
        ["user_id", "execution_id", "event_type"],
    ),
    (
        "ix_campaign_feedback_user_exec",
        "campaign_feedback",
        ["user_id", "execution_id", "source", "sentiment_category"],
    ),
)


def _apply_dual_owner_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table_name}")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON {table_name}
        USING (
            (
                organization_id IS NOT NULL
                AND user_id IS NULL
                AND organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
            )
            OR (
                organization_id IS NULL
                AND user_id IS NOT NULL
                AND user_id = NULLIF(current_setting('app.current_user', true), '')::uuid
            )
        )
        WITH CHECK (
            (
                organization_id IS NOT NULL
                AND user_id IS NULL
                AND organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
            )
            OR (
                organization_id IS NULL
                AND user_id IS NOT NULL
                AND user_id = NULLIF(current_setting('app.current_user', true), '')::uuid
            )
        )
        """
    )


def _restore_org_only_rls(table_name: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table_name}")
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


def _install_campaign_version_guard(*, include_user_id: bool) -> None:
    user_check = (
        "OR NEW.user_id IS DISTINCT FROM OLD.user_id\n               "
        if include_user_id
        else ""
    )
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION sandeshvani_guard_campaign_version()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $guard$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'campaign versions cannot be deleted';
            END IF;
            IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
               {user_check}OR NEW.campaign_id IS DISTINCT FROM OLD.campaign_id
               OR NEW.version_number IS DISTINCT FROM OLD.version_number
               OR NEW.purpose_code IS DISTINCT FROM OLD.purpose_code
               OR NEW.channels::jsonb IS DISTINCT FROM OLD.channels::jsonb
               OR NEW.languages::jsonb IS DISTINCT FROM OLD.languages::jsonb
               OR NEW.content_snapshot::jsonb IS DISTINCT FROM
                  OLD.content_snapshot::jsonb
               OR NEW.content_hash IS DISTINCT FROM OLD.content_hash
               OR NEW.template_version_id IS DISTINCT FROM OLD.template_version_id
               OR NEW.segment_version_id IS DISTINCT FROM OLD.segment_version_id
               OR NEW.created_by IS DISTINCT FROM OLD.created_by THEN
                RAISE EXCEPTION 'campaign version content is immutable';
            END IF;
            RETURN NEW;
        END;
        $guard$
        """
    )


def _assert_no_unowned_legacy_ai_rows(bind) -> None:
    """Do not strand legacy AI data outside both ownership scopes.

    Legacy AI records with a NULL organization have no authoritative owner to
    backfill.  Allowing the migration to continue would make them invisible
    under the dual-owner RLS policy, so an operator must assign an owner or
    archive the rows before enabling personal workspaces.
    """
    for table in AI_LEGACY_TABLES:
        has_unowned_rows = bind.execute(
            sa.text(
                f"SELECT EXISTS (SELECT 1 FROM {table} WHERE organization_id IS NULL)"
            )
        ).scalar()
        if has_unowned_rows:
            raise RuntimeError(
                f"Cannot upgrade 0018: {table} contains legacy rows without an "
                "organization owner. Assign ownership or archive those rows first."
            )


def _assert_no_personal_rows_on_downgrade(bind) -> None:
    """Prevent lossy downgrade while personal-workspace data exists."""
    for table in (*DUAL_OWNER_TABLES, *AI_LEGACY_TABLES):
        has_personal_rows = bind.execute(
            sa.text(f"SELECT EXISTS (SELECT 1 FROM {table} WHERE user_id IS NOT NULL)")
        ).scalar()
        if has_personal_rows:
            raise RuntimeError(
                f"Cannot downgrade 0018: {table} contains personal-workspace data. "
                "Migrate or delete it explicitly before downgrading."
            )


def upgrade() -> None:
    bind = op.get_bind()

    _assert_no_unowned_legacy_ai_rows(bind)

    # 1. Explicit context tracking on auth_sessions
    op.add_column(
        "auth_sessions",
        sa.Column(
            "context_mode", sa.String(length=20), server_default="auto", nullable=False
        ),
    )
    op.create_check_constraint(
        "ck_auth_sessions_context_mode",
        "auth_sessions",
        "context_mode IN ('auto', 'individual', 'organization')",
    )

    # 2. Dual ownership columns & constraints on all tenant/user resource tables
    for table in DUAL_OWNER_TABLES:
        op.alter_column(
            table, "organization_id", existing_type=sa.UUID(), nullable=True
        )
        op.add_column(table, sa.Column("user_id", sa.UUID(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_user",
            table,
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_check_constraint(
            f"ck_{table}_owner_xor",
            table,
            "(organization_id IS NOT NULL AND user_id IS NULL) OR "
            "(organization_id IS NULL AND user_id IS NOT NULL)",
        )

    for table in AI_LEGACY_TABLES:
        op.add_column(table, sa.Column("user_id", sa.UUID(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_user",
            table,
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_check_constraint(
            f"ck_{table}_owner_exclusive",
            table,
            "NOT (organization_id IS NOT NULL AND user_id IS NOT NULL)",
        )

    # 3. Parent composite unique constraints (user_id, id) before child composite FKs
    for table, constraint_name in USER_ID_COMPOSITE_UNIQUES:
        op.create_unique_constraint(constraint_name, table, ["user_id", "id"])

    # 4. Personal composite FKs so personal child rows cannot reference another user or org
    for (
        fk_name,
        src_table,
        dst_table,
        src_cols,
        dst_cols,
        ondelete,
    ) in USER_COMPOSITE_FOREIGN_KEYS:
        op.create_foreign_key(
            fk_name,
            src_table,
            dst_table,
            src_cols,
            dst_cols,
            ondelete=ondelete,
        )

    # 5. Personal-scoped uniqueness & identity indexes
    for uq_name, table, cols in USER_UNIQUE_CONSTRAINTS:
        op.create_unique_constraint(uq_name, table, cols)

    op.create_index(
        "uq_audience_members_user_email_identity",
        "audience_members",
        ["user_id", sa.text("lower(trim(email))")],
        unique=True,
        postgresql_where=sa.text(
            "user_id IS NOT NULL AND email IS NOT NULL AND trim(email) <> ''"
        ),
        sqlite_where=sa.text(
            "user_id IS NOT NULL AND email IS NOT NULL AND trim(email) <> ''"
        ),
    )
    op.create_index(
        "uq_audience_members_user_phone_identity",
        "audience_members",
        ["user_id", sa.text("trim(phone)")],
        unique=True,
        postgresql_where=sa.text(
            "user_id IS NOT NULL AND phone IS NOT NULL AND trim(phone) <> ''"
        ),
        sqlite_where=sa.text(
            "user_id IS NOT NULL AND phone IS NOT NULL AND trim(phone) <> ''"
        ),
    )

    for ix_name, table, cols in USER_INDEXES:
        op.create_index(ix_name, table, cols)

    # 6. PostgreSQL immutability trigger & RLS updates
    if bind.dialect.name == "postgresql":
        _install_campaign_version_guard(include_user_id=True)
        for table in (*DUAL_OWNER_TABLES, *AI_LEGACY_TABLES):
            _apply_dual_owner_rls(table)


def downgrade() -> None:
    bind = op.get_bind()

    _assert_no_personal_rows_on_downgrade(bind)

    if bind.dialect.name == "postgresql":
        for table in DUAL_OWNER_TABLES:
            _restore_org_only_rls(table)
        for table in AI_LEGACY_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation ON {table}
                USING (
                    organization_id IS NULL
                    OR organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
                )
                WITH CHECK (
                    organization_id IS NULL
                    OR organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
                )
                """
            )
        _install_campaign_version_guard(include_user_id=False)

    for ix_name, table, _ in reversed(USER_INDEXES):
        op.drop_index(ix_name, table_name=table)

    op.drop_index(
        "uq_audience_members_user_phone_identity", table_name="audience_members"
    )
    op.drop_index(
        "uq_audience_members_user_email_identity", table_name="audience_members"
    )

    for uq_name, table, _ in reversed(USER_UNIQUE_CONSTRAINTS):
        op.drop_constraint(uq_name, table, type_="unique")

    for fk_name, src_table, _, _, _, _ in reversed(USER_COMPOSITE_FOREIGN_KEYS):
        op.drop_constraint(fk_name, src_table, type_="foreignkey")

    for table, constraint_name in reversed(USER_ID_COMPOSITE_UNIQUES):
        op.drop_constraint(constraint_name, table, type_="unique")

    for table in reversed(AI_LEGACY_TABLES):
        op.drop_constraint(f"ck_{table}_owner_exclusive", table, type_="check")
        op.drop_constraint(f"fk_{table}_user", table, type_="foreignkey")
        op.drop_column(table, "user_id")

    for table in reversed(DUAL_OWNER_TABLES):
        op.drop_constraint(f"ck_{table}_owner_xor", table, type_="check")
        op.drop_constraint(f"fk_{table}_user", table, type_="foreignkey")
        op.drop_column(table, "user_id")
        op.alter_column(
            table, "organization_id", existing_type=sa.UUID(), nullable=False
        )

    op.drop_constraint("ck_auth_sessions_context_mode", "auth_sessions", type_="check")
    op.drop_column("auth_sessions", "context_mode")
