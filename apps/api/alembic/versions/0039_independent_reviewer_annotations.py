"""preserve independent evaluation reviewer judgments"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_reviewer_annotations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("operation_id", sa.String(length=36), nullable=False),
        sa.Column("case_id", sa.String(length=120), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("classification_reviewed", sa.Boolean(), nullable=False),
        sa.Column("classification_rationale", sa.Text(), nullable=False),
        sa.Column("relevant_requirement_version_ids", sa.JSON(), nullable=False),
        sa.Column("grounding_supported", sa.Boolean(), nullable=False),
        sa.Column("grounding_reviewed", sa.Boolean(), nullable=False),
        sa.Column("semantic_support_by_method", sa.JSON(), nullable=False),
        sa.Column("semantic_support_reviewed_methods", sa.JSON(), nullable=False),
        sa.Column("semantic_reviewer_id", sa.String(length=36), nullable=True),
        sa.Column("relevant_evidence_span_ids", sa.JSON(), nullable=False),
        sa.Column("retrieval_reviewed", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["operation_id"], ["operations.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["semantic_reviewer_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "operation_id",
            "case_id",
            "reviewer_id",
            name="uq_evaluation_reviewer_annotation",
        ),
    )
    op.create_index(
        "ix_evaluation_reviewer_annotations_project_id",
        "evaluation_reviewer_annotations",
        ["project_id"],
    )
    op.create_index(
        "ix_evaluation_reviewer_annotations_operation_id",
        "evaluation_reviewer_annotations",
        ["operation_id"],
    )
    op.create_index(
        "ix_evaluation_reviewer_annotations_project_reviewer",
        "evaluation_reviewer_annotations",
        ["project_id", "reviewer_id"],
    )
    op.execute(
        sa.text(
            "INSERT INTO evaluation_reviewer_annotations ("
            "id, project_id, operation_id, case_id, label, classification_reviewed, "
            "classification_rationale, relevant_requirement_version_ids, grounding_supported, "
            "grounding_reviewed, semantic_support_by_method, semantic_support_reviewed_methods, "
            "semantic_reviewer_id, relevant_evidence_span_ids, retrieval_reviewed, notes, "
            "revision, reviewer_id, created_at"
            ") SELECT id, project_id, operation_id, case_id, label, classification_reviewed, "
            "classification_rationale, relevant_requirement_version_ids, grounding_supported, "
            "grounding_reviewed, semantic_support_by_method, semantic_support_reviewed_methods, "
            "semantic_reviewer_id, relevant_evidence_span_ids, retrieval_reviewed, notes, "
            "revision, reviewer_id, created_at FROM evaluation_annotations"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    duplicate_case = bind.execute(
        sa.text(
            "SELECT 1 FROM evaluation_reviewer_annotations "
            "GROUP BY project_id, operation_id, case_id HAVING COUNT(*) > 1 LIMIT 1"
        )
    ).first()
    if duplicate_case is not None:
        raise RuntimeError(
            "Cannot downgrade independent reviewer annotations while multiple reviewer "
            "records exist for a case; export or adjudicate them before downgrading."
        )
    op.execute(sa.text("DELETE FROM evaluation_annotations"))
    op.execute(
        sa.text(
            "INSERT INTO evaluation_annotations ("
            "id, project_id, operation_id, case_id, label, classification_reviewed, "
            "classification_rationale, relevant_requirement_version_ids, grounding_supported, "
            "grounding_reviewed, semantic_support_by_method, semantic_support_reviewed_methods, "
            "semantic_reviewer_id, relevant_evidence_span_ids, retrieval_reviewed, notes, "
            "revision, reviewer_id, created_at"
            ") SELECT id, project_id, operation_id, case_id, label, classification_reviewed, "
            "classification_rationale, relevant_requirement_version_ids, grounding_supported, "
            "grounding_reviewed, semantic_support_by_method, semantic_support_reviewed_methods, "
            "semantic_reviewer_id, relevant_evidence_span_ids, retrieval_reviewed, notes, "
            "revision, reviewer_id, created_at FROM evaluation_reviewer_annotations"
        )
    )
    op.drop_index(
        "ix_evaluation_reviewer_annotations_project_reviewer",
        table_name="evaluation_reviewer_annotations",
    )
    op.drop_index(
        "ix_evaluation_reviewer_annotations_operation_id",
        table_name="evaluation_reviewer_annotations",
    )
    op.drop_index(
        "ix_evaluation_reviewer_annotations_project_id",
        table_name="evaluation_reviewer_annotations",
    )
    op.drop_table("evaluation_reviewer_annotations")
