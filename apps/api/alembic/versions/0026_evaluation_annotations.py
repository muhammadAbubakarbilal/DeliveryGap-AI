"""add human-reviewed evaluation annotations"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_annotations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("operation_id", sa.String(length=36), nullable=False),
        sa.Column("case_id", sa.String(length=120), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("grounding_supported", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["operation_id"], ["operations.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "operation_id", "case_id"),
    )
    op.create_index(
        "ix_evaluation_annotations_project_id", "evaluation_annotations", ["project_id"]
    )
    op.create_index(
        "ix_evaluation_annotations_operation_id", "evaluation_annotations", ["operation_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_evaluation_annotations_operation_id", table_name="evaluation_annotations")
    op.drop_index("ix_evaluation_annotations_project_id", table_name="evaluation_annotations")
    op.drop_table("evaluation_annotations")
