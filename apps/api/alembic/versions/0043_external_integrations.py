"""Project-scoped external OAuth connections and provenance."""

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_connections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("encrypted_tokens", sa.Text),
        sa.Column("generation", sa.String(36), nullable=False),
        sa.Column("remote_site_id", sa.String(100)),
        sa.Column("remote_site_url", sa.String(500)),
        sa.Column("remote_project_id", sa.String(100)),
        sa.Column("remote_project_name", sa.String(200)),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "provider"),
    )
    op.create_index(
        "ix_integration_connections_project_id", "integration_connections", ["project_id"]
    )
    op.create_table(
        "integration_oauth_states",
        sa.Column("state_hash", sa.String(64), primary_key=True),
        sa.Column(
            "connection_id",
            sa.String(36),
            sa.ForeignKey("integration_connections.id"),
            nullable=False,
        ),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("sessions.id"), nullable=False),
        sa.Column("generation", sa.String(36), nullable=False),
        sa.Column("encrypted_verifier", sa.Text, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "integration_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "connection_id",
            sa.String(36),
            sa.ForeignKey("integration_connections.id"),
            nullable=False,
        ),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("external_id", sa.String(150), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("selected", sa.Boolean, nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("source_version", sa.String(200)),
        sa.Column("source_updated_at", sa.String(100)),
        sa.Column("content_sha256", sa.String(64)),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id")),
        sa.Column("artifact_id", sa.String(36), sa.ForeignKey("delivery_artifacts.id")),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("connection_id", "external_id"),
    )
    op.create_index(
        "ix_integration_records_connection_id", "integration_records", ["connection_id"]
    )
    op.create_index("ix_integration_records_project_id", "integration_records", ["project_id"])
    op.create_table(
        "integration_source_snapshots",
        sa.Column(
            "version_id", sa.String(36), sa.ForeignKey("document_versions.id"), primary_key=True
        ),
        sa.Column(
            "record_id", sa.String(36), sa.ForeignKey("integration_records.id"), nullable=False
        ),
        sa.Column("source_version", sa.String(200), nullable=False),
        sa.Column("source_updated_at", sa.String(100), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("synchronized_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_integration_source_snapshots_record_id", "integration_source_snapshots", ["record_id"]
    )


def downgrade() -> None:
    op.drop_table("integration_source_snapshots")
    op.drop_table("integration_records")
    op.drop_table("integration_oauth_states")
    op.drop_table("integration_connections")
