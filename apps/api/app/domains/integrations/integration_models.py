"""Project-scoped OAuth grants and immutable external-source provenance."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models import new_id, now


class IntegrationConnection(Base):
    __tablename__ = "integration_connections"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(24), default="disconnected")
    encrypted_tokens: Mapped[str | None] = mapped_column(Text)
    generation: Mapped[str] = mapped_column(String(36), default=new_id)
    remote_site_id: Mapped[str | None] = mapped_column(String(100))
    remote_site_url: Mapped[str | None] = mapped_column(String(500))
    remote_project_id: Mapped[str | None] = mapped_column(String(100))
    remote_project_key: Mapped[str | None] = mapped_column(String(100))
    remote_project_name: Mapped[str | None] = mapped_column(String(200))
    binding_generation: Mapped[str] = mapped_column(
        String(36), default=new_id, server_default="legacy"
    )
    auto_sync_enabled: Mapped[bool] = mapped_column(default=False, server_default="false")
    sync_interval_minutes: Mapped[int] = mapped_column(default=60, server_default="60")
    next_auto_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    jira_updated_cursor: Mapped[str | None] = mapped_column(String(100))
    jira_full_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("project_id", "provider"),
        CheckConstraint(
            "sync_interval_minutes >= 5 AND sync_interval_minutes <= 1440",
            name="ck_integration_connections_sync_interval_minutes",
        ),
        Index("ix_integration_connections_next_auto_sync_at", "next_auto_sync_at"),
    )


class IntegrationOAuthState(Base):
    __tablename__ = "integration_oauth_states"
    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    connection_id: Mapped[str] = mapped_column(ForeignKey("integration_connections.id"))
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"))
    generation: Mapped[str] = mapped_column(String(36))
    encrypted_verifier: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IntegrationRecord(Base):
    __tablename__ = "integration_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    connection_id: Mapped[str] = mapped_column(ForeignKey("integration_connections.id"), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    external_id: Mapped[str] = mapped_column(String(150))
    binding_generation: Mapped[str | None] = mapped_column(String(36))
    source_url: Mapped[str] = mapped_column(String(1000))
    title: Mapped[str] = mapped_column(String(300))
    selected: Mapped[bool] = mapped_column(default=True)
    status: Mapped[str] = mapped_column(String(24), default="selected")
    source_version: Mapped[str | None] = mapped_column(String(200))
    source_updated_at: Mapped[str | None] = mapped_column(String(100))
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"))
    artifact_id: Mapped[str | None] = mapped_column(ForeignKey("delivery_artifacts.id"))
    details: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("connection_id", "external_id"),)


class IntegrationSourceSnapshot(Base):
    __tablename__ = "integration_source_snapshots"
    version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"), primary_key=True)
    record_id: Mapped[str] = mapped_column(ForeignKey("integration_records.id"), index=True)
    source_version: Mapped[str] = mapped_column(String(200))
    source_updated_at: Mapped[str] = mapped_column(String(100))
    source_url: Mapped[str] = mapped_column(String(1000))
    sha256: Mapped[str] = mapped_column(String(64))
    synchronized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
