"""Enhance AI campaign requests/content and harden 0014 RLS policies.

Revision ID: 0016_ai_campaign_enhancements
Revises: 0015_ai_generation_jobs
"""

# ruff: noqa: E501
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_ai_campaign_enhancements"
down_revision: str | None = "0015_ai_generation_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_generation_requests",
        sa.Column(
            "content_type",
            sa.String(length=64),
            nullable=False,
            server_default="public_announcement",
        ),
    )
    op.add_column(
        "ai_generation_requests",
        sa.Column("regeneration_instructions", sa.Text(), nullable=True),
    )
    op.add_column(
        "ai_generation_requests",
        sa.Column("parent_request_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "ai_generated_content",
        sa.Column("variations", sa.JSON(), nullable=False, server_default="[]"),
    )

    for table_name, col_name in (
        ("ai_generation_requests", "created_at"),
        ("ai_generation_requests", "updated_at"),
        ("ai_generated_content", "created_at"),
        ("ai_approval_records", "decided_at"),
        ("ai_usage_logs", "logged_at"),
    ):
        op.alter_column(
            table_name,
            col_name,
            server_default=sa.text("CURRENT_TIMESTAMP"),
            existing_type=sa.DateTime(timezone=True),
            existing_nullable=False,
        )

    for table in (
        "ai_generation_requests",
        "ai_generated_content",
        "ai_approval_records",
        "ai_usage_logs",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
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


def downgrade() -> None:
    for table in (
        "ai_usage_logs",
        "ai_approval_records",
        "ai_generated_content",
        "ai_generation_requests",
    ):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {table}
            USING (
                organization_id IS NULL
                OR organization_id = (
                    current_setting('app.current_org', true)::uuid
                )
            )
            """
        )

    for table_name, col_name in (
        ("ai_usage_logs", "logged_at"),
        ("ai_approval_records", "decided_at"),
        ("ai_generated_content", "created_at"),
        ("ai_generation_requests", "updated_at"),
        ("ai_generation_requests", "created_at"),
    ):
        op.alter_column(
            table_name,
            col_name,
            server_default=None,
            existing_type=sa.DateTime(timezone=True),
            existing_nullable=False,
        )

    op.drop_column("ai_generated_content", "variations")
    op.drop_column("ai_generation_requests", "parent_request_id")
    op.drop_column("ai_generation_requests", "regeneration_instructions")
    op.drop_column("ai_generation_requests", "content_type")
