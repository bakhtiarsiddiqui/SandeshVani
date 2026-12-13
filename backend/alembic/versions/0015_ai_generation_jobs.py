"""Create durable tenant-scoped AI generation jobs.

Revision ID: 0015_ai_generation_jobs
Revises: 0014_ai_campaign_assistant
"""

# ruff: noqa: E501
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_ai_generation_jobs"
down_revision: str | None = "0014_ai_campaign_assistant"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_generation_jobs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("requested_by_user_id", sa.UUID()),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("instructions", sa.JSON(), nullable=False),
        sa.Column("sensitive", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("redaction_override_reason", sa.Text()),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recovery_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("worker_token", sa.String(64)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error_code", sa.String(64)),
        sa.Column("result", sa.JSON(), nullable=True),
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
            "status IN ('queued','preparing','generating','validating','saving','completed','failed','cancelled')",
            name="ck_ai_job_status",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id", name="uq_ai_job_org_id"),
        sa.UniqueConstraint(
            "organization_id",
            "requested_by_user_id",
            "idempotency_key",
            name="uq_ai_job_org_user_key",
        ),
    )
    op.create_index(
        "ix_ai_job_claim",
        "ai_generation_jobs",
        ["status", "lease_expires_at", "created_at"],
    )
    op.create_index(
        "ix_ai_job_org_creator",
        "ai_generation_jobs",
        ["organization_id", "requested_by_user_id", "created_at"],
    )
    op.execute("ALTER TABLE ai_generation_jobs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_generation_jobs FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON ai_generation_jobs
        USING (
            organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON ai_generation_jobs")
    op.execute("ALTER TABLE ai_generation_jobs DISABLE ROW LEVEL SECURITY")
    op.drop_table("ai_generation_jobs")
