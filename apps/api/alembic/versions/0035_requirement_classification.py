"""persist requirement type and acceptance criteria per immutable version"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("requirement_versions")}
    if "kind" not in columns:
        op.add_column(
            "requirement_versions",
            sa.Column("kind", sa.String(length=24), nullable=False, server_default="functional"),
        )
    if "acceptance_criteria" not in columns:
        op.add_column(
            "requirement_versions",
            sa.Column("acceptance_criteria", sa.Text(), nullable=False, server_default=""),
        )
    checks = inspector.get_check_constraints("requirement_versions")
    if op.get_bind().dialect.name != "sqlite" and not any(
        check.get("name") == "ck_requirement_versions_kind"
        or "kind IN ('functional','non_functional')" in check.get("sqltext", "")
        for check in checks
    ):
        op.create_check_constraint(
            "ck_requirement_versions_kind",
            "requirement_versions",
            "kind IN ('functional','non_functional')",
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    checks = inspector.get_check_constraints("requirement_versions")
    if op.get_bind().dialect.name != "sqlite" and any(
        check.get("name") == "ck_requirement_versions_kind" for check in checks
    ):
        op.drop_constraint("ck_requirement_versions_kind", "requirement_versions", type_="check")
    columns = {column["name"] for column in inspector.get_columns("requirement_versions")}
    if "acceptance_criteria" in columns:
        op.drop_column("requirement_versions", "acceptance_criteria")
    if "kind" in columns:
        op.drop_column("requirement_versions", "kind")
