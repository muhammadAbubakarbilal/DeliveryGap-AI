"""Persist actor-scoped management conversations."""

import sqlalchemy as sa
from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "management_conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("scope", sa.String(length=16), nullable=False),
        sa.Column("project_ids", sa.JSON(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_management_conversations_actor_id",
        "management_conversations",
        ["actor_id"],
    )
    if op.get_bind().dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
        with op.batch_alter_table("operations") as batch:
            batch.add_column(sa.Column("conversation_id", sa.String(length=36), nullable=True))
            batch.create_foreign_key(
                "fk_operations_conversation_id",
                "management_conversations",
                ["conversation_id"],
                ["id"],
            )
        op.execute(sa.text("PRAGMA defer_foreign_keys=OFF"))
    else:
        op.add_column(
            "operations",
            sa.Column("conversation_id", sa.String(length=36), nullable=True),
        )
        op.create_foreign_key(
            "fk_operations_conversation_id",
            "operations",
            "management_conversations",
            ["conversation_id"],
            ["id"],
        )
    op.create_index("ix_operations_conversation_id", "operations", ["conversation_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM management_conversations LIMIT 1")).first():
        raise RuntimeError("Cannot drop management conversations while saved conversations exist.")
    if bind.execute(
        sa.text("SELECT 1 FROM operations WHERE kind = 'management_assistant' LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot drop management conversation support while portfolio assistant "
            "operations exist."
        )
    op.drop_index("ix_operations_conversation_id", table_name="operations")
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
        with op.batch_alter_table("operations") as batch:
            batch.drop_constraint("fk_operations_conversation_id", type_="foreignkey")
            batch.drop_column("conversation_id")
        op.execute(sa.text("PRAGMA defer_foreign_keys=OFF"))
    else:
        op.drop_constraint("fk_operations_conversation_id", "operations", type_="foreignkey")
        op.drop_column("operations", "conversation_id")
    op.drop_index("ix_management_conversations_actor_id", table_name="management_conversations")
    op.drop_table("management_conversations")
