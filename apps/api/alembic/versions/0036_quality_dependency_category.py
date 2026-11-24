"""add missing_dependency to requirement quality finding categories"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _sqlite_table_without_category_check(bind: sa.engine.Connection) -> sa.Table:
    table = sa.Table("requirement_quality_findings", sa.MetaData(), autoload_with=bind)
    for index, constraint in enumerate(list(table.constraints)):
        if not isinstance(constraint, sa.CheckConstraint):
            continue
        expression = str(constraint.sqltext)
        if expression.lstrip().startswith("category IN"):
            table.constraints.remove(constraint)
        elif constraint.name is None:
            table.constraints.remove(constraint)
            column = expression.split(maxsplit=1)[0].strip('"`[]')
            table.append_constraint(
                sa.CheckConstraint(
                    expression,
                    name=f"ck_requirement_quality_findings_{column or index}",
                )
            )
    return table


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    dialect = bind.dialect.name

    if dialect == "sqlite":
        table = _sqlite_table_without_category_check(bind)
        with op.batch_alter_table("requirement_quality_findings", copy_from=table) as batch_op:
            batch_op.create_check_constraint(
                "ck_requirement_quality_findings_category",
                "category IN ('ambiguous_wording','missing_acceptance_criteria','non_testable',"
                "'duplicate','contradiction','unclear_role','missing_business_rule','missing_dependency')",
            )
    else:
        # PostgreSQL: drop and recreate the constraint
        constraints = {
            constraint["name"]
            for constraint in inspector.get_check_constraints("requirement_quality_findings")
        }
        if "ck_requirement_quality_findings_category" in constraints:
            op.drop_constraint(
                "ck_requirement_quality_findings_category",
                "requirement_quality_findings",
                type_="check",
            )
        op.create_check_constraint(
            "ck_requirement_quality_findings_category",
            "requirement_quality_findings",
            "category IN ('ambiguous_wording','missing_acceptance_criteria','non_testable',"
            "'duplicate','contradiction','unclear_role','missing_business_rule','missing_dependency')",
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "sqlite":
        table = _sqlite_table_without_category_check(bind)
        with op.batch_alter_table("requirement_quality_findings", copy_from=table) as batch_op:
            batch_op.create_check_constraint(
                "ck_requirement_quality_findings_category",
                "category IN ('ambiguous_wording','missing_acceptance_criteria','non_testable',"
                "'duplicate','contradiction','unclear_role','missing_business_rule')",
            )
    else:
        op.drop_constraint(
            "ck_requirement_quality_findings_category",
            "requirement_quality_findings",
            type_="check",
        )
        op.create_check_constraint(
            "ck_requirement_quality_findings_category",
            "requirement_quality_findings",
            "category IN ('ambiguous_wording','missing_acceptance_criteria','non_testable',"
            "'duplicate','contradiction','unclear_role','missing_business_rule')",
        )
