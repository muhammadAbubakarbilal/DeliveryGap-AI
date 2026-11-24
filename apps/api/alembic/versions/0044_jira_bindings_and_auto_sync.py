"""Fence Jira project bindings and configure opt-in automatic synchronization."""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "integration_connections",
        sa.Column("remote_project_key", sa.String(100), nullable=True),
    )
    op.add_column(
        "integration_connections",
        sa.Column(
            "binding_generation",
            sa.String(36),
            nullable=False,
            server_default="legacy",
        ),
    )
    op.add_column(
        "integration_connections",
        sa.Column("auto_sync_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "integration_connections",
        sa.Column("sync_interval_minutes", sa.Integer(), nullable=False, server_default="60"),
    )
    op.add_column(
        "integration_connections",
        sa.Column("next_auto_sync_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "integration_connections",
        sa.Column("jira_updated_cursor", sa.String(100), nullable=True),
    )
    op.add_column(
        "integration_connections",
        sa.Column("jira_full_sync_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "integration_records",
        sa.Column("binding_generation", sa.String(36), nullable=True),
    )

    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id FROM integration_connections WHERE binding_generation = 'legacy'")
    ).fetchall()
    for (connection_id,) in rows:
        generation = str(uuid.uuid4())
        connection.execute(
            sa.text(
                "UPDATE integration_connections SET binding_generation = :generation "
                "WHERE id = :connection_id"
            ),
            {"generation": generation, "connection_id": connection_id},
        )
    connection.execute(
        sa.text(
            "UPDATE integration_records SET binding_generation = ("
            "SELECT binding_generation FROM integration_connections "
            "WHERE integration_connections.id = integration_records.connection_id"
            ") WHERE connection_id IN ("
            "SELECT id FROM integration_connections WHERE provider = 'jira'"
            ")"
        )
    )
    if connection.dialect.name == "sqlite":
        op.execute(
            "CREATE TRIGGER ck_integration_connections_sync_interval_insert "
            "BEFORE INSERT ON integration_connections "
            "WHEN NEW.sync_interval_minutes < 5 OR NEW.sync_interval_minutes > 1440 "
            "BEGIN SELECT RAISE(ABORT, 'invalid Jira sync interval'); END"
        )
        op.execute(
            "CREATE TRIGGER ck_integration_connections_sync_interval_update "
            "BEFORE UPDATE OF sync_interval_minutes ON integration_connections "
            "WHEN NEW.sync_interval_minutes < 5 OR NEW.sync_interval_minutes > 1440 "
            "BEGIN SELECT RAISE(ABORT, 'invalid Jira sync interval'); END"
        )
    else:
        op.create_check_constraint(
            "ck_integration_connections_sync_interval_minutes",
            "integration_connections",
            "sync_interval_minutes >= 5 AND sync_interval_minutes <= 1440",
        )
    op.create_index(
        "ix_integration_connections_next_auto_sync_at",
        "integration_connections",
        ["next_auto_sync_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_integration_connections_next_auto_sync_at",
        table_name="integration_connections",
    )
    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        op.execute("DROP TRIGGER ck_integration_connections_sync_interval_update")
        op.execute("DROP TRIGGER ck_integration_connections_sync_interval_insert")
    else:
        op.drop_constraint(
            "ck_integration_connections_sync_interval_minutes",
            "integration_connections",
            type_="check",
        )
    op.drop_column("integration_records", "binding_generation")
    op.drop_column("integration_connections", "jira_full_sync_at")
    op.drop_column("integration_connections", "jira_updated_cursor")
    op.drop_column("integration_connections", "next_auto_sync_at")
    op.drop_column("integration_connections", "sync_interval_minutes")
    op.drop_column("integration_connections", "auto_sync_enabled")
    op.drop_column("integration_connections", "binding_generation")
    op.drop_column("integration_connections", "remote_project_key")
