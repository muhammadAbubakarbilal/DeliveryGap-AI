"""persist separate AI interpretations for change impact findings"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("findings", sa.Column("ai_impact_explanation", sa.Text(), nullable=True))
    op.add_column(
        "findings",
        sa.Column(
            "ai_impact_explanation_status",
            sa.String(length=24),
            nullable=False,
            server_default="not_requested",
        ),
    )
    op.add_column("findings", sa.Column("ai_impact_generation_warning", sa.Text(), nullable=True))
    op.add_column(
        "findings", sa.Column("ai_impact_operation_id", sa.String(length=36), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("findings", "ai_impact_operation_id")
    op.drop_column("findings", "ai_impact_generation_warning")
    op.drop_column("findings", "ai_impact_explanation_status")
    op.drop_column("findings", "ai_impact_explanation")
