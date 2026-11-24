"""Add agency clients and project planning without changing existing records."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agency_clients",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("contact_email", sa.String(254), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("created_by", "request_key"),
    )
    op.create_table(
        "project_plans",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), primary_key=True),
        sa.Column("client_id", sa.String(36), sa.ForeignKey("agency_clients.id")),
        sa.Column("start_date", sa.Date()),
        sa.Column("target_date", sa.Date()),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "target_date IS NULL OR start_date IS NULL OR target_date >= start_date"
        ),
    )
    op.create_index("ix_project_plans_client_id", "project_plans", ["client_id"])
    op.create_table(
        "project_milestones",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("due_date", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.UniqueConstraint("project_id", "id"),
        sa.CheckConstraint("status IN ('planned','in_progress','completed')"),
    )
    op.create_index("ix_project_milestones_project_id", "project_milestones", ["project_id"])
    op.create_table(
        "task_plans",
        sa.Column("artifact_id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("assigned_to", sa.String(36)),
        sa.Column("milestone_id", sa.String(36)),
        sa.Column("depends_on_id", sa.String(36)),
        sa.Column("priority", sa.String(12), nullable=False),
        sa.Column("due_date", sa.Date()),
        sa.Column("acceptance_criteria", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "artifact_id"],
            ["delivery_artifacts.project_id", "delivery_artifacts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "assigned_to"], ["project_members.project_id", "project_members.user_id"]
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "milestone_id"],
            ["project_milestones.project_id", "project_milestones.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "depends_on_id"],
            ["delivery_artifacts.project_id", "delivery_artifacts.id"],
        ),
        sa.CheckConstraint("priority IN ('low','medium','high','urgent')"),
        sa.CheckConstraint("depends_on_id IS NULL OR depends_on_id <> artifact_id"),
    )
    op.create_index("ix_task_plans_project_id", "task_plans", ["project_id"])


def downgrade() -> None:
    for table in ("task_plans", "project_milestones", "project_plans", "agency_clients"):
        op.drop_table(table)
