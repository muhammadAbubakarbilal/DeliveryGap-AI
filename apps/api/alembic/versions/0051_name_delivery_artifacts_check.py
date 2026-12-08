"""Name the delivery artifact kind CHECK constraint."""

import sqlalchemy as sa
from alembic import op


revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None


KIND_CHECK = "kind IN ('task','test','pull_request','deployment','manual')"
MISSING_INDEXES = (
    ("ix_findings_run_id", "findings", ["run_id"]),
    ("ix_delivery_findings_run_id", "delivery_findings", ["run_id"]),
    (
        "ix_artifact_links_requirement_version_id",
        "artifact_links",
        ["requirement_version_id"],
    ),
    ("ix_artifact_links_artifact_id", "artifact_links", ["artifact_id"]),
    ("ix_baseline_items_baseline_id", "baseline_items", ["baseline_id"]),
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        inspector = sa.inspect(bind)
        checks = inspector.get_check_constraints("delivery_artifacts")
        named = any(
            row.get("name") == "ck_delivery_artifact_kind"
            for row in checks
        )
        if not named:
            with op.batch_alter_table("delivery_artifacts", recreate="always") as batch_op:
                batch_op.create_check_constraint(
                    "ck_delivery_artifact_kind",
                    KIND_CHECK,
                )
    else:
        checks = dict(
            bind.execute(
                sa.text(
                    "SELECT conname, pg_get_constraintdef(oid) "
                    "FROM pg_constraint "
                    "WHERE conrelid = 'delivery_artifacts'::regclass "
                    "AND contype = 'c'"
                )
            ).all()
        )
        if "delivery_artifacts_kind_check" in checks:
            op.drop_constraint(
                "delivery_artifacts_kind_check",
                "delivery_artifacts",
                type_="check",
            )
        if "ck_delivery_artifact_kind" not in checks:
            op.create_check_constraint(
                "ck_delivery_artifact_kind",
                "delivery_artifacts",
                KIND_CHECK,
            )
    inspector = sa.inspect(bind)
    for index_name, table_name, columns in MISSING_INDEXES:
        existing = {row["name"] for row in inspector.get_indexes(table_name)}
        if index_name not in existing:
            op.create_index(index_name, table_name, columns)


def downgrade() -> None:
    # Renaming/reconciling this constraint is safe to leave in place.
    pass
