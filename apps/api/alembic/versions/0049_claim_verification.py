"""Add claim_verifications and claim_feedback tables for claim-level verification."""

import sqlalchemy as sa
from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "claim_verifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column(
            "finding_id",
            sa.String(36),
            sa.ForeignKey("findings.id", name="fk_claim_verifications_finding"),
            nullable=False,
        ),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("claim_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("supported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("contradicted_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unsupported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("has_contradiction", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("policy_warning", sa.Text(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "project_id", "finding_id", name="uq_claim_verification_finding"
        ),
        sa.CheckConstraint(
            "status IN ('pending','completed','skipped','no_claims_found','error')",
            name="ck_claim_verification_status",
        ),
    )
    op.create_index(
        "ix_claim_verifications_project_id", "claim_verifications", ["project_id"]
    )
    op.create_index("ix_claim_verifications_run_id", "claim_verifications", ["run_id"])

    op.create_table(
        "claim_feedback",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column(
            "verification_id",
            sa.String(36),
            sa.ForeignKey("claim_verifications.id", name="fk_claim_feedback_verification"),
            nullable=False,
        ),
        sa.Column("claim_index", sa.Integer(), nullable=False),
        sa.Column("reviewer_verdict", sa.String(32), nullable=False),
        sa.Column("rationale", sa.String(500), nullable=True),
        sa.Column(
            "actor_id",
            sa.String(36),
            sa.ForeignKey("users.id", name="fk_claim_feedback_actor"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "reviewer_verdict IN "
            "('correct','incorrect','partially_correct','unable_to_assess')",
            name="ck_claim_feedback_verdict",
        ),
        sa.CheckConstraint("claim_index >= 0", name="ck_claim_feedback_index"),
    )
    op.create_index(
        "ix_claim_feedback_project_id", "claim_feedback", ["project_id"]
    )
    op.create_index(
        "ix_claim_feedback_verification_id", "claim_feedback", ["verification_id"]
    )

    # Add claim verification columns to findings table.
    op.add_column(
        "findings",
        sa.Column("claim_verification_status", sa.String(32), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("claim_policy_warning", sa.Text(), nullable=True),
    )
    inspector = sa.inspect(op.get_bind())
    findings_indexes = {row["name"] for row in inspector.get_indexes("findings")}
    if "ix_findings_run_id" not in findings_indexes:
        op.create_index("ix_findings_run_id", "findings", ["run_id"])


def downgrade() -> None:
    op.drop_column("findings", "claim_policy_warning")
    op.drop_column("findings", "claim_verification_status")
    op.drop_index("ix_claim_feedback_verification_id", table_name="claim_feedback")
    op.drop_index("ix_claim_feedback_project_id", table_name="claim_feedback")
    op.drop_table("claim_feedback")
    op.drop_index("ix_claim_verifications_run_id", table_name="claim_verifications")
    op.drop_index("ix_claim_verifications_project_id", table_name="claim_verifications")
    op.drop_table("claim_verifications")
