"""persist separate AI interpretations for deterministic project risks"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("project_risks", sa.Column("ai_explanation", sa.Text(), nullable=True))
    op.add_column(
        "project_risks",
        sa.Column(
            "ai_explanation_status",
            sa.String(length=24),
            nullable=False,
            server_default="not_requested",
        ),
    )
    op.add_column("project_risks", sa.Column("ai_generation_warning", sa.Text(), nullable=True))
    op.add_column(
        "project_risks", sa.Column("ai_operation_id", sa.String(length=36), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("project_risks", "ai_operation_id")
    op.drop_column("project_risks", "ai_generation_warning")
    op.drop_column("project_risks", "ai_explanation_status")
    op.drop_column("project_risks", "ai_explanation")
