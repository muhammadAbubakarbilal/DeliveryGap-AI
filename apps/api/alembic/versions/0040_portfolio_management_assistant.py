"""queue read-only organization portfolio investigations"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
    with op.batch_alter_table("operations") as batch:
        batch.alter_column(
            "project_id",
            existing_type=sa.String(length=36),
            nullable=True,
        )
    op.create_table(
        "management_assistant_commands",
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("request_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("operation_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["operation_id"], ["operations.id"]),
        sa.PrimaryKeyConstraint("actor_id", "request_key"),
        sa.UniqueConstraint("operation_id"),
    )
    if op.get_bind().dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=OFF"))


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM operations WHERE project_id IS NULL LIMIT 1")).first():
        raise RuntimeError(
            "Cannot restore non-null operation project IDs while portfolio assistant "
            "operations exist; preserve or remove those records first."
        )
    op.drop_table("management_assistant_commands")
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
    with op.batch_alter_table("operations") as batch:
        batch.alter_column(
            "project_id",
            existing_type=sa.String(length=36),
            nullable=False,
        )
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=OFF"))
