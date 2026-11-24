import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("delivery_artifacts", recreate="always") as batch:
            batch.create_check_constraint(
                "ck_delivery_artifact_kind",
                "kind IN ('task','test','pull_request','deployment','manual')",
            )
    else:
        op.drop_constraint("delivery_artifacts_kind_check", "delivery_artifacts", type_="check")
        op.create_check_constraint(
            "ck_delivery_artifact_kind",
            "delivery_artifacts",
            "kind IN ('task','test','pull_request','deployment','manual')",
        )
    op.create_table(
        "delivery_intelligence_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("baseline_id", sa.String(36), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "baseline_id"], ["baselines.project_id", "baselines.id"]
        ),
    )
    op.create_index(
        "ix_delivery_intelligence_runs_project_id", "delivery_intelligence_runs", ["project_id"]
    )
    op.create_table(
        "delivery_findings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column(
            "run_id", sa.String(36), sa.ForeignKey("delivery_intelligence_runs.id"), nullable=False
        ),
        sa.Column("baseline_id", sa.String(36), nullable=False),
        sa.Column("requirement_version_id", sa.String(36), nullable=False),
        sa.Column("assessment", sa.String(40), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("supporting_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("contradictory_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("missing_evidence", sa.Text(), nullable=False),
        sa.Column("next_action", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(32), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("project_id", "id"),
        sa.ForeignKeyConstraint(
            ["project_id", "baseline_id"], ["baselines.project_id", "baselines.id"]
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "requirement_version_id"],
            ["requirement_versions.project_id", "requirement_versions.id"],
        ),
    )
    op.create_index("ix_delivery_findings_project_id", "delivery_findings", ["project_id"])
    op.create_table(
        "delivery_finding_decisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("finding_id", sa.String(36), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("expected_revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "finding_id"], ["delivery_findings.project_id", "delivery_findings.id"]
        ),
    )
    op.create_index(
        "ix_delivery_finding_decisions_project_id", "delivery_finding_decisions", ["project_id"]
    )


def downgrade() -> None:
    op.drop_table("delivery_finding_decisions")
    op.drop_table("delivery_findings")
    op.drop_table("delivery_intelligence_runs")
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("delivery_artifacts", recreate="always") as batch:
            batch.drop_constraint("ck_delivery_artifact_kind", type_="check")
            batch.create_check_constraint(
                "ck_delivery_artifact_kind", "kind IN ('task','test','pull_request')"
            )
    else:
        op.drop_constraint("ck_delivery_artifact_kind", "delivery_artifacts", type_="check")
        op.create_check_constraint(
            "delivery_artifacts_kind_check",
            "delivery_artifacts",
            "kind IN ('task','test','pull_request')",
        )
