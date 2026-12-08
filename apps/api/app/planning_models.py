"""Additive agency planning records; tasks reuse delivery artifacts and their history."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models import new_id, now


class ImpactReview(Base):
    __tablename__ = "impact_reviews"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36))
    finding_id: Mapped[str] = mapped_column(String(36), index=True)
    revision: Mapped[int] = mapped_column()
    notes: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "finding_id"], ["findings.project_id", "findings.id"]),
        UniqueConstraint("finding_id", "revision"),
    )


class Client(Base):
    __tablename__ = "agency_clients"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    contact_email: Mapped[str] = mapped_column(String(254), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    archived: Mapped[bool] = mapped_column(default=False, server_default="false")
    __table_args__ = (UniqueConstraint("created_by", "request_key"),)


class ClientLifecycleCommand(Base):
    __tablename__ = "client_lifecycle_commands"
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("agency_clients.id"), primary_key=True)
    request_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ProjectPlan(Base):
    __tablename__ = "project_plans"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    client_id: Mapped[str | None] = mapped_column(ForeignKey("agency_clients.id"), index=True)
    start_date: Mapped[date | None] = mapped_column(Date)
    target_date: Mapped[date | None] = mapped_column(Date)
    budget_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    internal_hourly_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    billing_hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    approved_change_fees: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    revision: Mapped[int] = mapped_column(default=1)
    __table_args__ = (
        CheckConstraint("target_date IS NULL OR start_date IS NULL OR target_date >= start_date"),
    )


class Milestone(Base):
    __tablename__ = "project_milestones"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="planned")
    revision: Mapped[int] = mapped_column(default=1)
    archived: Mapped[bool] = mapped_column(default=False, server_default="false")
    __table_args__ = (
        UniqueConstraint("project_id", "id"),
        CheckConstraint("status IN ('planned','in_progress','completed')"),
    )


class TaskPlan(Base):
    __tablename__ = "task_plans"
    artifact_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(36))
    milestone_id: Mapped[str | None] = mapped_column(String(36))
    depends_on_id: Mapped[str | None] = mapped_column(String(36))
    priority: Mapped[str] = mapped_column(String(12), default="medium")
    due_date: Mapped[date | None] = mapped_column(Date)
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="")
    estimated_days: Mapped[int] = mapped_column(default=1)
    archived: Mapped[bool] = mapped_column(default=False, server_default="false")
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "artifact_id"],
            ["delivery_artifacts.project_id", "delivery_artifacts.id"],
        ),
        ForeignKeyConstraint(
            ["project_id", "assigned_to"], ["project_members.project_id", "project_members.user_id"]
        ),
        ForeignKeyConstraint(
            ["project_id", "milestone_id"],
            ["project_milestones.project_id", "project_milestones.id"],
        ),
        ForeignKeyConstraint(
            ["project_id", "depends_on_id"],
            ["delivery_artifacts.project_id", "delivery_artifacts.id"],
        ),
        CheckConstraint("priority IN ('low','medium','high','urgent')"),
        CheckConstraint("depends_on_id IS NULL OR depends_on_id <> artifact_id"),
    )


class CommercialAssessment(Base):
    __tablename__ = "commercial_assessments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    finding_id: Mapped[str] = mapped_column(String(36), index=True)
    estimated_hours: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    approved_change_fee: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    assumptions: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(default=1)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    ai_explanation: Mapped[str | None] = mapped_column(Text)
    ai_explanation_status: Mapped[str] = mapped_column(String(24), default="not_requested")
    ai_generation_warning: Mapped[str | None] = mapped_column(Text)
    ai_operation_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "finding_id"], ["findings.project_id", "findings.id"]),
        UniqueConstraint("finding_id", "revision"),
    )
