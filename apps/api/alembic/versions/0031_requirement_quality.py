"""persist structured requirement quality analysis and reviewer decisions"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "requirement_quality_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("operation_id", sa.String(length=36), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=24), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("prompt_version", sa.String(length=80), nullable=False),
        sa.Column("prompt_sha256", sa.String(length=64), nullable=False),
        sa.Column("input_sha256", sa.String(length=64), nullable=False),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("provider_observations", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('queued','running','succeeded','failed')"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["operation_id"], ["operations.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "id"),
        sa.UniqueConstraint("operation_id"),
    )
    op.create_index(
        "ix_requirement_quality_runs_project_id", "requirement_quality_runs", ["project_id"]
    )
    op.create_index(
        "ix_requirement_quality_runs_project_created",
        "requirement_quality_runs",
        ["project_id", "created_at"],
    )
    op.create_table(
        "requirement_quality_findings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("requirement_ids", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("summary", sa.String(length=1000), nullable=False),
        sa.Column("recommendation", sa.String(length=2000), nullable=False),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "category IN ('ambiguous_wording','missing_acceptance_criteria','non_testable',"
            "'duplicate','contradiction','unclear_role','missing_business_rule')"
        ),
        sa.CheckConstraint("severity IN ('low','medium','high')"),
        sa.CheckConstraint("review_status IN ('pending','accepted','dismissed','needs_revision')"),
        sa.CheckConstraint("revision > 0"),
        sa.ForeignKeyConstraint(
            ["project_id", "run_id"],
            ["requirement_quality_runs.project_id", "requirement_quality_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "id"),
        sa.UniqueConstraint("project_id", "run_id", "id"),
    )
    op.create_index(
        "ix_requirement_quality_findings_project_id",
        "requirement_quality_findings",
        ["project_id"],
    )
    op.create_index(
        "ix_requirement_quality_findings_project_run",
        "requirement_quality_findings",
        ["project_id", "run_id"],
    )
    op.create_table(
        "requirement_quality_review_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("finding_id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("expected_revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('accepted','dismissed','needs_revision')"),
        sa.CheckConstraint("expected_revision > 0"),
        sa.ForeignKeyConstraint(
            ["project_id", "finding_id"],
            ["requirement_quality_findings.project_id", "requirement_quality_findings.id"],
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_requirement_quality_review_events_project_id",
        "requirement_quality_review_events",
        ["project_id"],
    )
    op.create_index(
        "ix_requirement_quality_reviews_project_finding",
        "requirement_quality_review_events",
        ["project_id", "finding_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_requirement_quality_reviews_project_finding",
        table_name="requirement_quality_review_events",
    )
    op.drop_index(
        "ix_requirement_quality_review_events_project_id",
        table_name="requirement_quality_review_events",
    )
    op.drop_table("requirement_quality_review_events")
    op.drop_index(
        "ix_requirement_quality_findings_project_run", table_name="requirement_quality_findings"
    )
    op.drop_index(
        "ix_requirement_quality_findings_project_id", table_name="requirement_quality_findings"
    )
    op.drop_table("requirement_quality_findings")
    op.drop_index(
        "ix_requirement_quality_runs_project_created", table_name="requirement_quality_runs"
    )
    op.drop_index("ix_requirement_quality_runs_project_id", table_name="requirement_quality_runs")
    op.drop_table("requirement_quality_runs")
