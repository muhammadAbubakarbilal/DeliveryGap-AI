import ast
import importlib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.db.session import Base
from app.domains.evaluation.evaluation_models import (
    EvaluationAnnotation,
    EvaluationReviewerAnnotation,
)
from app.models import AuditEvent, Project, User
from app.operation_models import Operation
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session


def test_alembic_environment_registers_every_mapped_model_module():
    app_directory = Path(__file__).resolve().parents[1] / "app"
    env_path = Path(__file__).resolve().parents[1] / "alembic" / "env.py"
    model_modules = set()

    for module_path in app_directory.rglob("*.py"):
        tree = ast.parse(module_path.read_text(encoding="utf-8"))
        imports_base = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "app.db.session"
            and any(name.name == "Base" for name in node.names)
            for node in ast.walk(tree)
        )
        declares_table = any(
            isinstance(node, (ast.Assign, ast.AnnAssign))
            and any(
                isinstance(target, ast.Name) and target.id == "__tablename__"
                for target in (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                )
            )
            for node in ast.walk(tree)
        )
        if imports_base and declares_table:
            module_parts = module_path.relative_to(app_directory).with_suffix("").parts
            model_modules.add(".".join(("app", *module_parts)))

    env_tree = ast.parse(env_path.read_text(encoding="utf-8"))
    registered_modules = set()
    for node in ast.walk(env_tree):
        if not isinstance(node, ast.ImportFrom) or node.module is None:
            continue
        if node.module == "app":
            registered_modules.update(f"app.{name.name}" for name in node.names)
        elif node.module.startswith("app."):
            registered_modules.update(f"{node.module}.{name.name}" for name in node.names)
    imports_shared_base = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "app.db.session"
        and any(name.name == "Base" for name in node.names)
        for node in ast.walk(env_tree)
    )
    targets_shared_metadata = any(
        isinstance(node, ast.Attribute)
        and node.attr == "metadata"
        and isinstance(node.value, ast.Name)
        and node.value.id == "Base"
        for node in ast.walk(env_tree)
    )

    assert model_modules
    assert model_modules <= registered_modules
    assert imports_shared_base
    assert targets_shared_metadata

    for module_name in model_modules:
        importlib.import_module(module_name)
    assert {"claim_verifications", "claim_feedback"} <= Base.metadata.tables.keys()


def test_schema_reconciliation_restores_missing_0040_tables():
    target_tables = {
        "agency_clients",
        "project_plans",
        "project_milestones",
        "task_plans",
        "impact_reviews",
        "delivery_intelligence_runs",
        "delivery_findings",
        "delivery_finding_decisions",
        "project_risks",
        "commercial_assessments",
        "scenario_runs",
        "recovery_plans",
        "recovery_executions",
        "evaluation_annotations",
        "github_connections",
        "evaluation_snapshots",
        "requirement_quality_runs",
        "requirement_quality_findings",
        "requirement_quality_review_events",
        "project_evaluation_datasets",
        "project_evaluation_dataset_versions",
        "evaluation_reviewer_annotations",
        "management_assistant_commands",
    }
    engine = create_engine("sqlite://")
    root = Path(__file__).resolve().parents[3]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "apps/api/alembic"))

    try:
        with engine.begin() as connection:
            Base.metadata.create_all(
                connection,
                tables=[
                    table
                    for table in Base.metadata.sorted_tables
                    if table.name not in target_tables
                ],
            )
            connection.execute(
                text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
            )
            connection.execute(text("INSERT INTO alembic_version VALUES ('0040')"))
            connection.execute(
                User.__table__.insert().values(
                    id="repair-user",
                    email="repair@example.com",
                    display_name="Repair",
                    password_hash="unused",
                )
            )
            connection.execute(
                text(
                    "INSERT INTO projects "
                    "(id, name, description, owner_id, status, revision, created_at) "
                    "VALUES ('repair-project', 'Repair project', '', "
                    "'repair-user', 'active', 1, :created_at)"
                ),
                {"created_at": datetime.now(UTC)},
            )
            config.attributes["connection"] = connection
            command.upgrade(config, "0040r")

            assert target_tables <= set(inspect(connection).get_table_names())
            assert connection.scalar(text("SELECT count(*) FROM users")) == 1
            assert connection.scalar(text("SELECT count(*) FROM projects")) == 1
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0040r"

            command.downgrade(config, "0040")
            assert not (target_tables & set(inspect(connection).get_table_names()))
            assert connection.scalar(text("SELECT count(*) FROM users")) == 1
            assert connection.scalar(text("SELECT count(*) FROM projects")) == 1
    finally:
        engine.dispose()


def test_notification_migration_backfills_only_pending_signup_requests():
    engine = create_engine("sqlite://")
    root = Path(__file__).resolve().parents[3]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "apps/api/alembic"))
    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0051")
            with Session(connection) as db:
                db.add_all(
                    [
                        User(
                            id="notify-admin",
                            email="notify-admin@example.com",
                            display_name="Admin",
                            password_hash="unused",
                            is_admin=True,
                        ),
                        User(
                            id="notify-pending",
                            email="notify-pending@example.com",
                            display_name="Pending",
                            password_hash="unused",
                            is_active=False,
                        ),
                        User(
                            id="notify-disabled",
                            email="notify-disabled@example.com",
                            display_name="Disabled",
                            password_hash="unused",
                            is_active=False,
                        ),
                        User(
                            id="notify-active",
                            email="notify-active@example.com",
                            display_name="Active",
                            password_hash="unused",
                        ),
                    ]
                )
                db.flush()
                db.add_all(
                    [
                        AuditEvent(
                            actor_id="notify-pending",
                            event_type="user.signup_requested",
                            target_id="notify-pending",
                            details={},
                        ),
                        AuditEvent(
                            actor_id="notify-disabled",
                            event_type="user.signup_requested",
                            target_id="notify-disabled",
                            details={},
                        ),
                        AuditEvent(
                            actor_id="notify-admin",
                            event_type="user.status_changed",
                            target_id="notify-disabled",
                            details={"is_active": False},
                        ),
                        AuditEvent(
                            actor_id="notify-active",
                            event_type="user.signup_requested",
                            target_id="notify-active",
                            details={},
                        ),
                    ]
                )
                db.commit()
            command.upgrade(config, "0052")
            rows = connection.execute(
                text("SELECT user_id, event_key FROM notifications")
            ).all()
            assert rows == [
                ("notify-admin", "user.signup_requested:notify-pending")
            ]
            command.downgrade(config, "0051")
            assert "notifications" not in inspect(connection).get_table_names()
    finally:
        engine.dispose()


def test_project_retry_migration_roundtrip(database):
    # The database fixture owns a disposable SQLite DB or unique PostgreSQL schema.
    # Never run this against the configured application database.
    engine = database.kw["bind"]
    Base.metadata.drop_all(engine)
    root = Path(__file__).resolve().parents[3]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "apps/api/alembic"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0001")
        with Session(connection) as db:
            db.execute(
                User.__table__.insert().values(
                    id="migration-user",
                    email="migration@example.com",
                    display_name="Migration",
                    password_hash="unused",
                )
            )
            db.execute(
                User.__table__.insert().values(
                    id="migration-reviewer",
                    email="reviewer@example.com",
                    display_name="Reviewer",
                    password_hash="unused",
                )
            )
            connection.execute(
                text(
                    "INSERT INTO projects "
                    "(id, name, description, owner_id, status, revision, created_at) "
                    "VALUES ('existing-project', 'Existing project', '', "
                    "'migration-user', 'active', 1, :created_at)"
                ),
                {"created_at": datetime.now(UTC)},
            )
            db.commit()
        command.upgrade(config, "0038")
        with Session(connection) as db:
            connection.execute(
                text(
                    "INSERT INTO operations "
                    "(id, project_id, actor_id, kind, status, payload, result, attempts, "
                    "created_at) "
                    "VALUES ('migration-evaluation', 'existing-project', 'migration-user', "
                    "'evaluation', 'succeeded', '{}', '{}', 0, :created_at)"
                ),
                {"created_at": datetime.now(UTC)},
            )
            db.add(
                EvaluationAnnotation(
                    id="migration-annotation",
                    project_id="existing-project",
                    operation_id="migration-evaluation",
                    case_id="case-1",
                    label="IN_SCOPE",
                    reviewer_id="migration-user",
                )
            )
            db.commit()
        command.upgrade(config, "0043")
        connection.execute(
            text(
                "INSERT INTO integration_connections "
                "(id, project_id, provider, actor_id, status, generation, "
                "remote_project_id, created_at) "
                "VALUES ('migration-jira', 'existing-project', 'jira', 'migration-user', "
                "'connected', 'oauth-generation', '100', :created_at)"
            ),
            {"created_at": datetime.now(UTC)},
        )
        connection.execute(
            text(
                "INSERT INTO integration_records "
                "(id, connection_id, project_id, external_id, source_url, title, selected, "
                "status, details) "
                "VALUES ('migration-jira-record', 'migration-jira', 'existing-project', "
                "'site:issue', 'https://example.atlassian.net/browse/TEST-1', 'Issue', "
                "1, 'synced', '{}')"
            )
        )
        command.upgrade(config, "head")
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        mapped_connection = connection.execute(
            text(
                "SELECT binding_generation, auto_sync_enabled, sync_interval_minutes, "
                "next_auto_sync_at FROM integration_connections WHERE id = 'migration-jira'"
            )
        ).one()
        assert len(mapped_connection.binding_generation) == 36
        assert mapped_connection.auto_sync_enabled == 0
        assert mapped_connection.sync_interval_minutes == 60
        assert mapped_connection.next_auto_sync_at is None
        assert (
            connection.scalar(
                text(
                    "SELECT binding_generation FROM integration_records "
                    "WHERE id = 'migration-jira-record'"
                )
            )
            == mapped_connection.binding_generation
        )
        with pytest.raises(DBAPIError), connection.begin_nested():
            connection.execute(
                text(
                    "UPDATE integration_connections SET sync_interval_minutes = 4 "
                    "WHERE id = 'migration-jira'"
                )
            )
        command.downgrade(config, "0043")
        assert "binding_generation" not in {
            column["name"] for column in inspect(connection).get_columns("integration_connections")
        }
        command.upgrade(config, "head")
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert "password_reset_tokens" in inspect(connection).get_table_names()
        assert "prompt_templates" in inspect(connection).get_table_names()
        prompt_columns = {
            column["name"] for column in inspect(connection).get_columns("prompt_templates")
        }
        assert "project_id" in prompt_columns
        assert "ix_prompt_templates_project_id" in {
            index["name"] for index in inspect(connection).get_indexes("prompt_templates")
        }
        assert "uq_prompt_templates_project_name_version" in {
            constraint["name"]
            for constraint in inspect(connection).get_unique_constraints("prompt_templates")
        }
        command.check(config)
        assert "project_creation_requests" in inspect(connection).get_table_names()
        assert "evaluation_reviewer_annotations" in inspect(connection).get_table_names()
        assert "management_assistant_commands" in inspect(connection).get_table_names()
        assert "client_lifecycle_commands" in inspect(connection).get_table_names()
        for table in ("agency_clients", "project_milestones", "task_plans"):
            assert "archived" in {
                column["name"] for column in inspect(connection).get_columns(table)
            }
        assert next(
            column["nullable"]
            for column in inspect(connection).get_columns("operations")
            if column["name"] == "project_id"
        )
        assert "ix_evaluation_reviewer_annotations_project_reviewer" in {
            index["name"]
            for index in inspect(connection).get_indexes("evaluation_reviewer_annotations")
        }
        assert "requirement_embeddings" in inspect(connection).get_table_names()
        assert {
            "outcome",
        } <= {column["name"] for column in inspect(connection).get_columns("analysis_runs")}
        assert {
            "request_index",
            "input_span_start",
            "input_span_end",
        } <= {column["name"] for column in inspect(connection).get_columns("findings")}
        assert (
            connection.scalar(
                select(Project.external_ai_consent).where(Project.id == "existing-project")
            )
            is False
        )
        connection.execute(
            text("UPDATE projects SET status = 'completed' WHERE id = 'existing-project'")
        )
        connection.execute(
            text("UPDATE projects SET status = 'active' WHERE id = 'existing-project'")
        )
        with pytest.raises(DBAPIError), connection.begin_nested():
            connection.execute(
                text("UPDATE projects SET status = 'invalid' WHERE id = 'existing-project'")
            )
        with Session(connection) as db:
            migrated = db.get_one(EvaluationReviewerAnnotation, "migration-annotation")
            assert migrated.label == "IN_SCOPE"
            db.add(
                EvaluationReviewerAnnotation(
                    id="migration-annotation-reviewer-2",
                    project_id="existing-project",
                    operation_id="migration-evaluation",
                    case_id="case-1",
                    label="CONFLICT",
                    reviewer_id="migration-reviewer",
                )
            )
            db.commit()
        with Session(connection) as db:
            db.add(
                Operation(
                    id="migration-management",
                    project_id=None,
                    actor_id="migration-user",
                    kind="management_assistant",
                    status="queued",
                    payload={"project_ids": ["existing-project"]},
                    result=None,
                )
            )
            db.commit()
        with pytest.raises(RuntimeError, match="portfolio assistant operations exist"):
            command.downgrade(config, "0039")
        with Session(connection) as db:
            db.delete(db.get_one(Operation, "migration-management"))
            db.commit()
        with pytest.raises(RuntimeError, match="multiple reviewer records"):
            command.downgrade(config, "0038")
        with Session(connection) as db:
            db.delete(db.get_one(EvaluationReviewerAnnotation, "migration-annotation-reviewer-2"))
            migrated = db.get_one(EvaluationReviewerAnnotation, "migration-annotation")
            migrated.label = "CONFLICT"
            db.commit()
        command.downgrade(config, "0038")
        with Session(connection) as db:
            restored = db.get_one(EvaluationAnnotation, "migration-annotation")
            assert restored.label == "CONFLICT"
        command.upgrade(config, "head")
        command.check(config)
        connection.execute(
            text(
                "INSERT INTO requirements "
                "(id, project_id, code, current_version, status, created_at) "
                "VALUES (:id, :project_id, :code, :version, :status, :created_at)"
            ),
            {
                "id": "migration-requirement",
                "project_id": "existing-project",
                "code": "REQ-001",
                "version": 1,
                "status": "active",
                "created_at": datetime.now(UTC),
            },
        )
        with pytest.raises(DBAPIError), connection.begin_nested():
            connection.execute(
                text(
                    "UPDATE requirements SET status = 'invalid' WHERE id = 'migration-requirement'"
                )
            )
        command.downgrade(config, "0001")
        assert "project_creation_requests" not in inspect(connection).get_table_names()
        assert "evaluation_reviewer_annotations" not in inspect(connection).get_table_names()
        assert connection.scalar(select(Project.name)) == "Existing project"
        command.upgrade(config, "head")
        command.check(config)
        command.downgrade(config, "base")
        assert set(inspect(connection).get_table_names()) <= {"alembic_version"}
