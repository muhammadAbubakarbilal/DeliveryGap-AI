"""add blind classification and requirement-level evaluation judgments"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evaluation_annotations",
        sa.Column(
            "classification_reviewed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "evaluation_annotations",
        sa.Column(
            "classification_rationale",
            sa.Text(),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "evaluation_annotations",
        sa.Column(
            "relevant_requirement_version_ids",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "evaluation_annotations",
        sa.Column(
            "semantic_support_by_method",
            sa.JSON(),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "evaluation_annotations",
        sa.Column(
            "semantic_support_reviewed_methods",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "evaluation_annotations",
        sa.Column(
            "semantic_reviewer_id",
            sa.String(length=36),
            nullable=True,
        ),
    )
    with op.batch_alter_table("evaluation_annotations") as batch_op:
        batch_op.create_foreign_key(
            "fk_evaluation_annotations_semantic_reviewer_id_users",
            "users",
            ["semantic_reviewer_id"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("evaluation_annotations") as batch_op:
        batch_op.drop_constraint(
            "fk_evaluation_annotations_semantic_reviewer_id_users",
            type_="foreignkey",
        )
    op.drop_column("evaluation_annotations", "semantic_reviewer_id")
    op.drop_column("evaluation_annotations", "semantic_support_reviewed_methods")
    op.drop_column("evaluation_annotations", "semantic_support_by_method")
    op.drop_column("evaluation_annotations", "relevant_requirement_version_ids")
    op.drop_column("evaluation_annotations", "classification_rationale")
    op.drop_column("evaluation_annotations", "classification_reviewed")
