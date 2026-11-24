"""persist optional AI narratives beside deterministic workflow outputs"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add(table: str) -> None:
    op.add_column(table, sa.Column("ai_explanation", sa.Text(), nullable=True))
    op.add_column(
        table,
        sa.Column(
            "ai_explanation_status",
            sa.String(length=24),
            nullable=False,
            server_default="not_requested",
        ),
    )
    op.add_column(table, sa.Column("ai_generation_warning", sa.Text(), nullable=True))
    op.add_column(table, sa.Column("ai_operation_id", sa.String(length=36), nullable=True))


def upgrade() -> None:
    _add("scenario_runs")
    _add("commercial_assessments")


def downgrade() -> None:
    for table in ("commercial_assessments", "scenario_runs"):
        for column in (
            "ai_operation_id",
            "ai_generation_warning",
            "ai_explanation_status",
            "ai_explanation",
        ):
            op.drop_column(table, column)
