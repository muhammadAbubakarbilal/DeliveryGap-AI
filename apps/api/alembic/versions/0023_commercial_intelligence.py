"""add project commercial assumptions and reviewable assessments"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022_project_risks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("project_plans") as batch:
        batch.add_column(sa.Column("budget_amount", sa.Numeric(12, 2), nullable=True))
        batch.add_column(sa.Column("internal_hourly_cost", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("billing_hourly_rate", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("approved_change_fees", sa.Numeric(12, 2), nullable=True))
    op.create_table(
        "commercial_assessments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("finding_id", sa.String(length=36), nullable=False),
        sa.Column("estimated_hours", sa.Numeric(10, 2), nullable=True),
        sa.Column("approved_change_fee", sa.Numeric(12, 2), nullable=True),
        sa.Column("assumptions", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["project_id", "finding_id"], ["findings.project_id", "findings.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("finding_id", "revision"),
    )
    op.create_index(
        "ix_commercial_assessments_project_id", "commercial_assessments", ["project_id"]
    )
    op.create_index(
        "ix_commercial_assessments_finding_id", "commercial_assessments", ["finding_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_commercial_assessments_finding_id", table_name="commercial_assessments")
    op.drop_index("ix_commercial_assessments_project_id", table_name="commercial_assessments")
    op.drop_table("commercial_assessments")
    with op.batch_alter_table("project_plans") as batch:
        batch.drop_column("approved_change_fees")
        batch.drop_column("billing_hourly_rate")
        batch.drop_column("internal_hourly_cost")
        batch.drop_column("budget_amount")
