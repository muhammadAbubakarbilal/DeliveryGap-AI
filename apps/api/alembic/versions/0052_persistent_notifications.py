"""Add persistent, user-scoped notifications."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("event_key", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("href", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "category IN ('account_request','project_review','assigned_task','source_failure')",
            name="ck_notifications_category",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "event_key", name="uq_notifications_user_event_key"),
    )
    op.create_index(
        "ix_notifications_user_created_at",
        "notifications",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_notifications_user_dismissed_at",
        "notifications",
        ["user_id", "dismissed_at"],
    )
    connection = op.get_bind()
    pending_requests = connection.execute(
        sa.text(
            "SELECT DISTINCT administrators.id AS admin_id, requested.id AS user_id "
            "FROM users AS requested "
            "JOIN audit_events AS signup "
            "ON signup.target_id = requested.id "
            "AND signup.event_type = 'user.signup_requested' "
            "CROSS JOIN users AS administrators "
            "WHERE requested.is_active = false "
            "AND administrators.is_admin = true "
            "AND administrators.is_active = true "
            "AND NOT EXISTS ("
            "SELECT 1 FROM audit_events AS status_change "
            "WHERE status_change.target_id = requested.id "
            "AND status_change.event_type = 'user.status_changed'"
            ")"
        )
    )
    notifications = sa.table(
        "notifications",
        sa.column("id"),
        sa.column("user_id"),
        sa.column("project_id"),
        sa.column("event_key"),
        sa.column("category"),
        sa.column("title"),
        sa.column("message"),
        sa.column("href"),
        sa.column("created_at"),
    )
    for row in pending_requests:
        connection.execute(
            sa.insert(notifications).values(
                id=str(uuid4()),
                user_id=row.admin_id,
                project_id=None,
                event_key=f"user.signup_requested:{row.user_id}",
                category="account_request",
                title="Account approval requested",
                message="A new workspace account is waiting for review.",
                href="/admin/users",
                created_at=sa.func.current_timestamp(),
            )
        )


def downgrade() -> None:
    op.drop_index("ix_notifications_user_dismissed_at", table_name="notifications")
    op.drop_index("ix_notifications_user_created_at", table_name="notifications")
    op.drop_table("notifications")
