"""Repair schema objects missing from databases recorded at revision 0040."""

import sqlalchemy as sa
from alembic import op

revision = "0040r"
down_revision = "0040"
branch_labels = None
depends_on = None

_STATE_TABLE = "_deliverygap_schema_reconciliation_state"
_TABLES = (
    "agency_clients",
    "github_connections",
    "project_evaluation_datasets",
    "project_milestones",
    "project_plans",
    "recovery_plans",
    "scenario_runs",
    "delivery_intelligence_runs",
    "evaluation_annotations",
    "evaluation_reviewer_annotations",
    "evaluation_snapshots",
    "management_assistant_commands",
    "project_evaluation_dataset_versions",
    "project_risks",
    "recovery_executions",
    "requirement_quality_runs",
    "task_plans",
    "requirement_quality_findings",
    "requirement_quality_review_events",
    "delivery_findings",
    "commercial_assessments",
    "delivery_finding_decisions",
    "impact_reviews",
)
_KIND_CHECK_VALUES = ("task", "test", "pull_request", "deployment", "manual")


def _schema(bind):
    return "public" if bind.dialect.name == "postgresql" else None


def upgrade() -> None:
    bind = op.get_bind()
    schema = _schema(bind)
    inspector = sa.inspect(bind)
    if inspector.has_table(_STATE_TABLE, schema=schema):
        raise RuntimeError(
            "Schema reconciliation state already exists; investigate before retrying."
        )

    existing = set(inspector.get_table_names(schema=schema))
    present = set(_TABLES) & existing
    if present and present != set(_TABLES):
        raise RuntimeError(
            "Partial 0040 schema drift; refusing to create tables without investigation: "
            + ", ".join(sorted(set(_TABLES) - present))
        )

    created_tables: list[str] = []
    if not present:
        op.create_table(
            "agency_clients",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("contact_email", sa.String(length=254), nullable=False),
            sa.Column("notes", sa.Text(), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("created_by", sa.String(length=36), nullable=False),
            sa.Column("request_key", sa.String(length=128), nullable=False),
            sa.Column("request_hash", sa.String(length=64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("created_by", "request_key"),
        )
        op.create_table(
            "github_connections",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("owner", sa.String(length=120), nullable=False),
            sa.Column("repository", sa.String(length=120), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("token_last4", sa.String(length=4), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id"),
            sa.UniqueConstraint("project_id", "owner", "repository"),
        )
        op.create_table(
            "project_evaluation_datasets",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("created_by", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("length(name) > 0"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "id"),
        )
        op.create_index(
            op.f("ix_project_evaluation_datasets_project_id"),
            "project_evaluation_datasets",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "project_milestones",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.CheckConstraint("status IN ('planned','in_progress','completed')"),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "id"),
        )
        op.create_index(
            op.f("ix_project_milestones_project_id"),
            "project_milestones",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "project_plans",
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("client_id", sa.String(length=36), nullable=True),
            sa.Column("start_date", sa.Date(), nullable=True),
            sa.Column("target_date", sa.Date(), nullable=True),
            sa.Column("budget_amount", sa.Numeric(precision=12, scale=2), nullable=True),
            sa.Column("internal_hourly_cost", sa.Numeric(precision=10, scale=2), nullable=True),
            sa.Column("billing_hourly_rate", sa.Numeric(precision=10, scale=2), nullable=True),
            sa.Column("approved_change_fees", sa.Numeric(precision=12, scale=2), nullable=True),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.CheckConstraint(
                "target_date IS NULL OR start_date IS NULL OR target_date >= start_date"
            ),
            sa.ForeignKeyConstraint(["client_id"], ["agency_clients.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("project_id"),
        )
        op.create_index(
            op.f("ix_project_plans_client_id"), "project_plans", ["client_id"], unique=False
        )
        op.create_table(
            "recovery_plans",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("risk_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=240), nullable=False),
            sa.Column("rationale", sa.Text(), nullable=False),
            sa.Column("actions", sa.JSON(), nullable=False),
            sa.Column("recommendations", sa.JSON(), nullable=False),
            sa.Column("generation_warning", sa.Text(), nullable=True),
            sa.Column("generation_status", sa.String(length=24), nullable=False),
            sa.Column("generation_operation_id", sa.String(length=36), nullable=True),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("provenance", sa.String(length=32), nullable=False),
            sa.Column("created_by", sa.String(length=36), nullable=False),
            sa.Column("approved_by", sa.String(length=36), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["approved_by"], ["users.id"]),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_recovery_plans_project_id"), "recovery_plans", ["project_id"], unique=False
        )
        op.create_index(
            op.f("ix_recovery_plans_risk_id"), "recovery_plans", ["risk_id"], unique=False
        )
        op.create_table(
            "scenario_runs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("scenario_type", sa.String(length=32), nullable=False),
            sa.Column("inputs", sa.JSON(), nullable=False),
            sa.Column("result", sa.JSON(), nullable=False),
            sa.Column("provenance", sa.String(length=32), nullable=False),
            sa.Column("explanation", sa.Text(), nullable=False),
            sa.Column("ai_explanation", sa.Text(), nullable=True),
            sa.Column("ai_explanation_status", sa.String(length=24), nullable=False),
            sa.Column("ai_generation_warning", sa.Text(), nullable=True),
            sa.Column("ai_operation_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_scenario_runs_project_id"), "scenario_runs", ["project_id"], unique=False
        )
        op.create_table(
            "delivery_intelligence_runs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("baseline_id", sa.String(length=36), nullable=False),
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("provider", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("metadata", sa.JSON(), nullable=False),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(
                ["project_id", "baseline_id"], ["baselines.project_id", "baselines.id"]
            ),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_delivery_intelligence_runs_project_id"),
            "delivery_intelligence_runs",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "evaluation_annotations",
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
            sa.UniqueConstraint("project_id", "operation_id", "case_id"),
        )
        op.create_index(
            op.f("ix_evaluation_annotations_operation_id"),
            "evaluation_annotations",
            ["operation_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_evaluation_annotations_project_id"),
            "evaluation_annotations",
            ["project_id"],
            unique=False,
        )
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
            op.f("ix_evaluation_reviewer_annotations_operation_id"),
            "evaluation_reviewer_annotations",
            ["operation_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_evaluation_reviewer_annotations_project_id"),
            "evaluation_reviewer_annotations",
            ["project_id"],
            unique=False,
        )
        op.create_index(
            "ix_evaluation_reviewer_annotations_project_reviewer",
            "evaluation_reviewer_annotations",
            ["project_id", "reviewer_id"],
            unique=False,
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
        op.create_index(
            op.f("ix_evaluation_snapshots_operation_id"),
            "evaluation_snapshots",
            ["operation_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_evaluation_snapshots_project_id"),
            "evaluation_snapshots",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "management_assistant_commands",
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("request_key", sa.String(length=128), nullable=False),
            sa.Column("request_hash", sa.String(length=64), nullable=False),
            sa.Column("operation_id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["operation_id"], ["operations.id"]),
            sa.PrimaryKeyConstraint("actor_id", "request_key"),
            sa.UniqueConstraint("operation_id"),
        )
        op.create_table(
            "project_evaluation_dataset_versions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("dataset_id", sa.String(length=36), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("baseline_id", sa.String(length=36), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("sha256", sa.String(length=64), nullable=False),
            sa.Column("created_by", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("status IN ('draft','frozen')"),
            sa.CheckConstraint("revision > 0"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.ForeignKeyConstraint(
                ["project_id", "baseline_id"], ["baselines.project_id", "baselines.id"]
            ),
            sa.ForeignKeyConstraint(
                ["project_id", "dataset_id"],
                ["project_evaluation_datasets.project_id", "project_evaluation_datasets.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("dataset_id", "revision"),
            sa.UniqueConstraint("project_id", "id"),
        )
        op.create_index(
            op.f("ix_project_evaluation_dataset_versions_project_id"),
            "project_evaluation_dataset_versions",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "project_risks",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("baseline_id", sa.String(length=36), nullable=True),
            sa.Column("fingerprint", sa.String(length=64), nullable=False),
            sa.Column("kind", sa.String(length=48), nullable=False),
            sa.Column("severity", sa.String(length=16), nullable=False),
            sa.Column("title", sa.String(length=240), nullable=False),
            sa.Column("explanation", sa.Text(), nullable=False),
            sa.Column("record_ids", sa.JSON(), nullable=False),
            sa.Column("suggested_action", sa.Text(), nullable=False),
            sa.Column("provenance", sa.String(length=32), nullable=False),
            sa.Column("ai_explanation", sa.Text(), nullable=True),
            sa.Column("ai_explanation_status", sa.String(length=24), nullable=False),
            sa.Column("ai_generation_warning", sa.Text(), nullable=True),
            sa.Column("ai_operation_id", sa.String(length=36), nullable=True),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("reviewed_by", sa.String(length=36), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["baseline_id"], ["baselines.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "fingerprint"),
        )
        op.create_index(
            op.f("ix_project_risks_baseline_id"), "project_risks", ["baseline_id"], unique=False
        )
        op.create_index(
            op.f("ix_project_risks_project_id"), "project_risks", ["project_id"], unique=False
        )
        op.create_index(
            "ix_project_risks_project_status",
            "project_risks",
            ["project_id", "status"],
            unique=False,
        )
        op.create_table(
            "recovery_executions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("plan_id", sa.String(length=36), nullable=False),
            sa.Column("action_index", sa.Integer(), nullable=False),
            sa.Column("action_type", sa.String(length=40), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("result", sa.JSON(), nullable=False),
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["plan_id"], ["recovery_plans.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_recovery_executions_plan_id"), "recovery_executions", ["plan_id"], unique=False
        )
        op.create_index(
            op.f("ix_recovery_executions_project_id"),
            "recovery_executions",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "requirement_quality_runs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("operation_id", sa.String(length=36), nullable=False),
            sa.Column("created_by", sa.String(length=36), nullable=False),
            sa.Column("provider", sa.String(length=24), nullable=False),
            sa.Column("model", sa.String(length=120), nullable=False),
            sa.Column("prompt_version", sa.String(length=80), nullable=False),
            sa.Column("prompt_sha256", sa.String(length=64), nullable=False),
            sa.Column("input_sha256", sa.String(length=64), nullable=False),
            sa.Column("input_snapshot", sa.JSON(), nullable=False),
            sa.Column("provider_observations", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("status IN ('queued','running','succeeded','failed')"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.ForeignKeyConstraint(["operation_id"], ["operations.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("operation_id"),
            sa.UniqueConstraint("project_id", "id"),
        )
        op.create_index(
            "ix_requirement_quality_runs_project_created",
            "requirement_quality_runs",
            ["project_id", "created_at"],
            unique=False,
        )
        op.create_index(
            op.f("ix_requirement_quality_runs_project_id"),
            "requirement_quality_runs",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "task_plans",
            sa.Column("artifact_id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("assigned_to", sa.String(length=36), nullable=True),
            sa.Column("milestone_id", sa.String(length=36), nullable=True),
            sa.Column("depends_on_id", sa.String(length=36), nullable=True),
            sa.Column("priority", sa.String(length=12), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("acceptance_criteria", sa.Text(), nullable=False),
            sa.Column("estimated_days", sa.Integer(), nullable=False),
            sa.CheckConstraint("priority IN ('low','medium','high','urgent')"),
            sa.CheckConstraint("depends_on_id IS NULL OR depends_on_id <> artifact_id"),
            sa.ForeignKeyConstraint(
                ["project_id", "artifact_id"],
                ["delivery_artifacts.project_id", "delivery_artifacts.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id", "assigned_to"],
                ["project_members.project_id", "project_members.user_id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id", "depends_on_id"],
                ["delivery_artifacts.project_id", "delivery_artifacts.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id", "milestone_id"],
                ["project_milestones.project_id", "project_milestones.id"],
            ),
            sa.PrimaryKeyConstraint("artifact_id"),
        )
        op.create_index(
            op.f("ix_task_plans_project_id"), "task_plans", ["project_id"], unique=False
        )
        op.create_table(
            "requirement_quality_findings",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("run_id", sa.String(length=36), nullable=False),
            sa.Column("category", sa.String(length=48), nullable=False),
            sa.Column("severity", sa.String(length=16), nullable=False),
            sa.Column("requirement_ids", sa.JSON(), nullable=False),
            sa.Column("citations", sa.JSON(), nullable=False),
            sa.Column("summary", sa.String(length=1000), nullable=False),
            sa.Column("recommendation", sa.String(length=2000), nullable=False),
            sa.Column("review_status", sa.String(length=24), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.CheckConstraint(
                "category IN ('ambiguous_wording','missing_acceptance_criteria',"
                "'non_testable','duplicate','contradiction','unclear_role',"
                "'missing_business_rule','missing_dependency')"
            ),
            sa.CheckConstraint(
                "review_status IN ('pending','accepted','dismissed','needs_revision')"
            ),
            sa.CheckConstraint("severity IN ('low','medium','high')"),
            sa.CheckConstraint("revision > 0"),
            sa.ForeignKeyConstraint(
                ["project_id", "run_id"],
                ["requirement_quality_runs.project_id", "requirement_quality_runs.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "id"),
            sa.UniqueConstraint("project_id", "run_id", "id"),
        )
        op.create_index(
            op.f("ix_requirement_quality_findings_project_id"),
            "requirement_quality_findings",
            ["project_id"],
            unique=False,
        )
        op.create_index(
            "ix_requirement_quality_findings_project_run",
            "requirement_quality_findings",
            ["project_id", "run_id"],
            unique=False,
        )
        op.create_table(
            "requirement_quality_review_events",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("finding_id", sa.String(length=36), nullable=False),
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("decision", sa.String(length=24), nullable=False),
            sa.Column("expected_revision", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("decision IN ('accepted','dismissed','needs_revision')"),
            sa.CheckConstraint("expected_revision > 0"),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(
                ["project_id", "finding_id"],
                ["requirement_quality_findings.project_id", "requirement_quality_findings.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_requirement_quality_review_events_project_id"),
            "requirement_quality_review_events",
            ["project_id"],
            unique=False,
        )
        op.create_index(
            "ix_requirement_quality_reviews_project_finding",
            "requirement_quality_review_events",
            ["project_id", "finding_id"],
            unique=False,
        )
        op.create_table(
            "delivery_findings",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("run_id", sa.String(length=36), nullable=False),
            sa.Column("baseline_id", sa.String(length=36), nullable=False),
            sa.Column("requirement_version_id", sa.String(length=36), nullable=False),
            sa.Column("assessment", sa.String(length=40), nullable=False),
            sa.Column("explanation", sa.Text(), nullable=False),
            sa.Column("supporting_evidence_ids", sa.JSON(), nullable=False),
            sa.Column("contradictory_evidence_ids", sa.JSON(), nullable=False),
            sa.Column("missing_evidence", sa.Text(), nullable=False),
            sa.Column("next_action", sa.Text(), nullable=False),
            sa.Column("review_status", sa.String(length=32), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("reviewed_by", sa.String(length=36), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(
                ["project_id", "baseline_id"], ["baselines.project_id", "baselines.id"]
            ),
            sa.ForeignKeyConstraint(
                ["project_id", "requirement_version_id"],
                ["requirement_versions.project_id", "requirement_versions.id"],
            ),
            sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
            sa.ForeignKeyConstraint(["run_id"], ["delivery_intelligence_runs.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "id"),
        )
        op.create_index(
            op.f("ix_delivery_findings_project_id"),
            "delivery_findings",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "commercial_assessments",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("finding_id", sa.String(length=36), nullable=False),
            sa.Column("estimated_hours", sa.Numeric(precision=10, scale=2), nullable=True),
            sa.Column("approved_change_fee", sa.Numeric(precision=12, scale=2), nullable=True),
            sa.Column("assumptions", sa.Text(), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("ai_explanation", sa.Text(), nullable=True),
            sa.Column("ai_explanation_status", sa.String(length=24), nullable=False),
            sa.Column("ai_generation_warning", sa.Text(), nullable=True),
            sa.Column("ai_operation_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(
                ["project_id", "finding_id"], ["findings.project_id", "findings.id"]
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("finding_id", "revision"),
        )
        op.create_index(
            op.f("ix_commercial_assessments_finding_id"),
            "commercial_assessments",
            ["finding_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_commercial_assessments_project_id"),
            "commercial_assessments",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "delivery_finding_decisions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("finding_id", sa.String(length=36), nullable=False),
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("decision", sa.String(length=32), nullable=False),
            sa.Column("notes", sa.Text(), nullable=False),
            sa.Column("expected_revision", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(
                ["project_id", "finding_id"],
                ["delivery_findings.project_id", "delivery_findings.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_delivery_finding_decisions_project_id"),
            "delivery_finding_decisions",
            ["project_id"],
            unique=False,
        )
        op.create_table(
            "impact_reviews",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("finding_id", sa.String(length=36), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("notes", sa.Text(), nullable=False),
            sa.Column("actor_id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
            sa.ForeignKeyConstraint(
                ["project_id", "finding_id"], ["findings.project_id", "findings.id"]
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("finding_id", "revision"),
        )
        op.create_index(
            op.f("ix_impact_reviews_finding_id"), "impact_reviews", ["finding_id"], unique=False
        )
        created_tables = list(_TABLES)

    removed_legacy_kind_check = False
    if bind.dialect.name == "postgresql":
        checks = dict(
            bind.execute(
                sa.text(
                    "SELECT conname, pg_get_constraintdef(oid) "
                    "FROM pg_constraint "
                    "WHERE conrelid = 'public.delivery_artifacts'::regclass "
                    "AND contype = 'c' "
                    "AND conname IN ('delivery_artifacts_kind_check', 'ck_delivery_artifact_kind')"
                )
            ).all()
        )
        legacy_definition = checks.get("delivery_artifacts_kind_check")
        if legacy_definition is not None:
            current_definition = checks.get("ck_delivery_artifact_kind", "")
            if not all(f"'{value}'" in current_definition for value in _KIND_CHECK_VALUES):
                raise RuntimeError(
                    "The expected delivery artifact kind constraint is missing or incompatible."
                )
            op.drop_constraint("delivery_artifacts_kind_check", "delivery_artifacts", type_="check")
            removed_legacy_kind_check = True

    if created_tables or removed_legacy_kind_check:
        op.create_table(
            _STATE_TABLE,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("created_tables", sa.JSON(), nullable=False),
            sa.Column("removed_legacy_kind_check", sa.Boolean(), nullable=False),
            schema=schema,
        )
        state = sa.table(
            _STATE_TABLE,
            sa.column("id", sa.Integer()),
            sa.column("created_tables", sa.JSON()),
            sa.column("removed_legacy_kind_check", sa.Boolean()),
            schema=schema,
        )
        op.bulk_insert(
            state,
            [
                {
                    "id": 1,
                    "created_tables": created_tables,
                    "removed_legacy_kind_check": removed_legacy_kind_check,
                }
            ],
        )


def downgrade() -> None:
    bind = op.get_bind()
    schema = _schema(bind)
    inspector = sa.inspect(bind)
    if not inspector.has_table(_STATE_TABLE, schema=schema):
        return

    state = sa.Table(_STATE_TABLE, sa.MetaData(), schema=schema, autoload_with=bind)
    row = bind.execute(sa.select(state).where(state.c.id == 1)).mappings().one()
    if row["removed_legacy_kind_check"]:
        raise RuntimeError(
            "Refusing to restore the stale restrictive artifact constraint during downgrade."
        )

    created_tables = list(row["created_tables"])
    if any(table not in _TABLES for table in created_tables):
        raise RuntimeError("Unexpected tables in reconciliation state; refusing downgrade.")
    for table_name in created_tables:
        table = sa.table(table_name, schema=schema)
        if bind.execute(sa.select(sa.literal(1)).select_from(table).limit(1)).first():
            raise RuntimeError(
                f"Cannot remove repaired table {table_name!r} while it contains data."
            )
    for table_name in reversed(created_tables):
        op.drop_table(table_name, schema=schema)
    op.drop_table(_STATE_TABLE, schema=schema)
