"""Human annotations for evaluation cases; never seeded as fake ground truth."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models import new_id, now


class EvaluationAnnotation(Base):
    __tablename__ = "evaluation_annotations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), index=True)
    case_id: Mapped[str] = mapped_column(String(120))
    label: Mapped[str] = mapped_column(String(80))
    classification_reviewed: Mapped[bool] = mapped_column(default=False)
    classification_rationale: Mapped[str] = mapped_column(Text, default="")
    relevant_requirement_version_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    grounding_supported: Mapped[bool] = mapped_column(default=False)
    grounding_reviewed: Mapped[bool] = mapped_column(default=False)
    semantic_support_by_method: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict)
    semantic_support_reviewed_methods: Mapped[list[str]] = mapped_column(JSON, default=list)
    semantic_reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    relevant_evidence_span_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    retrieval_reviewed: Mapped[bool] = mapped_column(default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint("project_id", "operation_id", "case_id"),)


class EvaluationReviewerAnnotation(Base):
    __tablename__ = "evaluation_reviewer_annotations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), index=True)
    case_id: Mapped[str] = mapped_column(String(120))
    label: Mapped[str] = mapped_column(String(80))
    classification_reviewed: Mapped[bool] = mapped_column(default=False)
    classification_rationale: Mapped[str] = mapped_column(Text, default="")
    relevant_requirement_version_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    grounding_supported: Mapped[bool] = mapped_column(default=False)
    grounding_reviewed: Mapped[bool] = mapped_column(default=False)
    semantic_support_by_method: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict)
    semantic_support_reviewed_methods: Mapped[list[str]] = mapped_column(JSON, default=list)
    semantic_reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    relevant_evidence_span_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    retrieval_reviewed: Mapped[bool] = mapped_column(default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "operation_id",
            "case_id",
            "reviewer_id",
            name="uq_evaluation_reviewer_annotation",
        ),
        Index(
            "ix_evaluation_reviewer_annotations_project_reviewer",
            "project_id",
            "reviewer_id",
        ),
    )


class EvaluationSnapshot(Base):
    __tablename__ = "evaluation_snapshots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), index=True)
    dataset_version: Mapped[str] = mapped_column(String(120))
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    annotation_sha256: Mapped[str] = mapped_column(String(64))
    metrics: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
