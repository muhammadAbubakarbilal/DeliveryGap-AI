"""Persisted, revision-scoped requirement quality analyses and reviewer decisions."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models import new_id, now


class RequirementQualityRun(Base):
    __tablename__ = "requirement_quality_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), unique=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str] = mapped_column(String(24))
    model: Mapped[str] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(80))
    prompt_sha256: Mapped[str] = mapped_column(String(64))
    input_sha256: Mapped[str] = mapped_column(String(64))
    input_snapshot: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    provider_observations: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("project_id", "id"),
        CheckConstraint("status IN ('queued','running','succeeded','failed')"),
        Index("ix_requirement_quality_runs_project_created", "project_id", "created_at"),
    )


class RequirementQualityFinding(Base):
    __tablename__ = "requirement_quality_findings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    run_id: Mapped[str] = mapped_column(String(36))
    category: Mapped[str] = mapped_column(String(48))
    severity: Mapped[str] = mapped_column(String(16))
    requirement_ids: Mapped[list[str]] = mapped_column(JSON)
    citations: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    summary: Mapped[str] = mapped_column(String(1000))
    recommendation: Mapped[str] = mapped_column(String(2000))
    review_status: Mapped[str] = mapped_column(String(24), default="pending")
    revision: Mapped[int] = mapped_column(default=1)
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "run_id"],
            ["requirement_quality_runs.project_id", "requirement_quality_runs.id"],
        ),
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "run_id", "id"),
        CheckConstraint(
            "category IN ('ambiguous_wording','missing_acceptance_criteria','non_testable',"
            "'duplicate','contradiction','unclear_role','missing_business_rule','missing_dependency')"
        ),
        CheckConstraint("severity IN ('low','medium','high')"),
        CheckConstraint("review_status IN ('pending','accepted','dismissed','needs_revision')"),
        CheckConstraint("revision > 0"),
        Index("ix_requirement_quality_findings_project_run", "project_id", "run_id"),
    )


class RequirementQualityReviewEvent(Base):
    __tablename__ = "requirement_quality_review_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    finding_id: Mapped[str] = mapped_column(String(36))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(24))
    expected_revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "finding_id"],
            ["requirement_quality_findings.project_id", "requirement_quality_findings.id"],
        ),
        CheckConstraint("decision IN ('accepted','dismissed','needs_revision')"),
        CheckConstraint("expected_revision > 0"),
        Index("ix_requirement_quality_reviews_project_finding", "project_id", "finding_id"),
    )
