"""freeze reviewer-backed evaluation metrics"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evaluation_annotations",
        sa.Column("relevant_evidence_span_ids", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "evaluation_annotations",
        sa.Column("retrieval_reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "evaluation_annotations",
        sa.Column("grounding_reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "evaluation_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("operation_id", sa.String(length=36), nullable=False),
        sa.Column("dataset_version", sa.String(length=120), nullable=False),
        sa.Column("dataset_sha256", sa.String(length=64), nullable=False),
        sa.Column("annotation_sha256", sa.String(length=64), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["operation_id"], ["operations.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evaluation_snapshots_project_id", "evaluation_snapshots", ["project_id"])
    op.create_index(
        "ix_evaluation_snapshots_operation_id", "evaluation_snapshots", ["operation_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_evaluation_snapshots_operation_id", table_name="evaluation_snapshots")
    op.drop_index("ix_evaluation_snapshots_project_id", table_name="evaluation_snapshots")
    op.drop_table("evaluation_snapshots")
    op.drop_column("evaluation_annotations", "grounding_reviewed")
    op.drop_column("evaluation_annotations", "retrieval_reviewed")
    op.drop_column("evaluation_annotations", "relevant_evidence_span_ids")
