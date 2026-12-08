"""Add missing indexes for high-frequency query columns."""

from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # findings.run_id — queried by run_output() and inspector_service per analysis run
    op.create_index("ix_findings_run_id", "findings", ["run_id"])

    # delivery_findings.run_id — queried by get_run() and inspector_service per delivery run
    op.create_index("ix_delivery_findings_run_id", "delivery_findings", ["run_id"])

    # artifact_links.requirement_version_id — queried with IN() in traceability and _inventory
    op.create_index(
        "ix_artifact_links_requirement_version_id",
        "artifact_links",
        ["requirement_version_id"],
    )

    # artifact_links.artifact_id — queried in review_link joins and _inventory
    op.create_index("ix_artifact_links_artifact_id", "artifact_links", ["artifact_id"])

    # baseline_items.baseline_id — queried in baseline_output, traceability, publish, _assert_baseline
    op.create_index("ix_baseline_items_baseline_id", "baseline_items", ["baseline_id"])


def downgrade() -> None:
    op.drop_index("ix_baseline_items_baseline_id", table_name="baseline_items")
    op.drop_index("ix_artifact_links_artifact_id", table_name="artifact_links")
    op.drop_index(
        "ix_artifact_links_requirement_version_id", table_name="artifact_links"
    )
    op.drop_index("ix_delivery_findings_run_id", table_name="delivery_findings")
    op.drop_index("ix_findings_run_id", table_name="findings")
