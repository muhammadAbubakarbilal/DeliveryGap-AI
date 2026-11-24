"""persist structured recovery recommendations and inference warnings"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "recovery_plans",
        sa.Column("recommendations", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.add_column("recovery_plans", sa.Column("generation_warning", sa.Text(), nullable=True))
    op.add_column(
        "recovery_plans",
        sa.Column(
            "generation_status",
            sa.String(length=24),
            nullable=False,
            server_default="deterministic",
        ),
    )
    op.add_column(
        "recovery_plans", sa.Column("generation_operation_id", sa.String(length=36), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("recovery_plans", "generation_operation_id")
    op.drop_column("recovery_plans", "generation_status")
    op.drop_column("recovery_plans", "generation_warning")
    op.drop_column("recovery_plans", "recommendations")
