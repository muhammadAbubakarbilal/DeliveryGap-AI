"""add project-owned versioned evaluation datasets"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "project_evaluation_datasets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(name) > 0"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "id"),
    )
    op.create_index(
        "ix_project_evaluation_datasets_project_id",
        "project_evaluation_datasets",
        ["project_id"],
    )
    op.create_table(
        "project_evaluation_dataset_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("dataset_id", sa.String(length=36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("baseline_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("revision > 0"),
        sa.CheckConstraint("status IN ('draft','frozen')"),
        sa.ForeignKeyConstraint(
            ["project_id", "baseline_id"], ["baselines.project_id", "baselines.id"]
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "dataset_id"],
            ["project_evaluation_datasets.project_id", "project_evaluation_datasets.id"],
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "revision"),
        sa.UniqueConstraint("project_id", "id"),
    )
    op.create_index(
        "ix_project_evaluation_dataset_versions_project_id",
        "project_evaluation_dataset_versions",
        ["project_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_project_evaluation_dataset_versions_project_id",
        table_name="project_evaluation_dataset_versions",
    )
    op.drop_table("project_evaluation_dataset_versions")
    op.drop_index(
        "ix_project_evaluation_datasets_project_id",
        table_name="project_evaluation_datasets",
    )
    op.drop_table("project_evaluation_datasets")
