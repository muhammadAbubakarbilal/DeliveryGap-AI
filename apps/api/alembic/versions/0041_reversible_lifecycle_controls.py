"""Add reversible client, project, task, and milestone lifecycle states."""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040r"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    lifecycle_check = "status IN ('active', 'completed', 'archived')"
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
        with op.batch_alter_table(
            "projects",
            recreate="always",
            table_args=(sa.CheckConstraint(lifecycle_check, name="ck_projects_lifecycle_status"),),
        ):
            pass
        op.execute(sa.text("PRAGMA defer_foreign_keys=OFF"))
    else:
        constraint_names = bind.execute(
            sa.text(
                """
                SELECT conname
                FROM pg_constraint
                WHERE conrelid = 'projects'::regclass
                  AND contype = 'c'
                  AND pg_get_constraintdef(oid) LIKE '%active%'
                  AND pg_get_constraintdef(oid) LIKE '%archived%'
                """
            )
        ).scalars()
        for constraint_name in constraint_names:
            op.drop_constraint(constraint_name, "projects", type_="check")
        op.create_check_constraint("ck_projects_lifecycle_status", "projects", lifecycle_check)
    op.add_column(
        "agency_clients",
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "project_milestones",
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "task_plans",
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "client_lifecycle_commands",
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("request_key", sa.String(length=128), nullable=False),
        sa.Column("client_id", sa.String(length=36), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["client_id"], ["agency_clients.id"]),
        sa.PrimaryKeyConstraint("actor_id", "client_id", "request_key"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM projects WHERE status = 'completed' LIMIT 1")).first():
        raise RuntimeError(
            "Cannot remove completed project lifecycle state while completed projects exist."
        )
    op.drop_table("client_lifecycle_commands")
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
    op.drop_column("task_plans", "archived")
    op.drop_column("project_milestones", "archived")
    op.drop_column("agency_clients", "archived")
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=OFF"))
    old_check = "status IN ('active', 'archived')"
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
        with op.batch_alter_table(
            "projects",
            recreate="always",
            table_args=(sa.CheckConstraint(old_check),),
        ):
            pass
        op.execute(sa.text("PRAGMA defer_foreign_keys=OFF"))
    else:
        op.drop_constraint("ck_projects_lifecycle_status", "projects", type_="check")
        op.create_check_constraint("projects_status_check", "projects", old_check)
