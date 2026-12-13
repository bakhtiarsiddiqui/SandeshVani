"""Optional demographics for organization and personal audiences on the existing
RLS table."""

import sqlalchemy as sa

from alembic import op

revision = "0019_audience_demographics"
down_revision = "0017_milestone3_distribution"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("audience_members", sa.Column("age", sa.SmallInteger()))
    op.add_column("audience_members", sa.Column("gender", sa.String(60)))
    op.add_column("audience_members", sa.Column("occupation", sa.String(150)))
    op.create_check_constraint(
        "ck_audience_age", "audience_members", "age BETWEEN 0 AND 120"
    )


def downgrade():
    # Validate every row under the ALTER TABLE lock without changing RLS.
    # PostgreSQL aborts the transaction if any demographic data would be lost.
    guard = "ck_preserve_populated_demographics"
    op.create_check_constraint(
        guard,
        "audience_members",
        "age IS NULL AND gender IS NULL AND occupation IS NULL",
    )
    op.drop_constraint(guard, "audience_members", type_="check")
    op.drop_constraint("ck_audience_age", "audience_members", type_="check")
    for name in ("occupation", "gender", "age"):
        op.drop_column("audience_members", name)
