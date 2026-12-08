from alembic import context
from app import (
    analysis_models,  # noqa: F401
    claim_models,  # noqa: F401
    evidence_models,  # noqa: F401
    models,  # noqa: F401
    operation_models,  # noqa: F401
    planning_models,  # noqa: F401
    scenario_models,  # noqa: F401
)
from app.config import get_settings
from app.db.session import Base
from app.domains.delivery import delivery_intelligence_models  # noqa: F401
from app.domains.evaluation import evaluation_dataset_models, evaluation_models  # noqa: F401
from app.domains.integrations import (  # noqa: F401
    github_models,
    integration_models,
)
from app.domains.recovery import recovery_models  # noqa: F401
from app import requirement_models  # noqa: F401
from app.domains.requirements import requirement_quality_models  # noqa: F401
from app.domains.risk import risk_models  # noqa: F401
from app.domains.sources import source_models  # noqa: F401
from sqlalchemy import create_engine

migration_url = get_settings().database_url_unpooled or get_settings().database_url
_ignored_reflected_tables = {
    "playing_with_neon",
    "_deliverygap_schema_reconciliation_state",
}


def _include_object(object, name, type_, reflected, compare_to):
    return not (type_ == "table" and reflected and name in _ignored_reflected_tables)


if context.is_offline_mode():
    context.configure(
        url=migration_url,
        target_metadata=Base.metadata,
        literal_binds=True,
        include_object=_include_object,
    )
    with context.begin_transaction():
        context.run_migrations()
elif context.config.attributes.get("connection") is not None:
    context.configure(
        connection=context.config.attributes["connection"],
        target_metadata=Base.metadata,
        include_object=_include_object,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(migration_url, pool_pre_ping=True).connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_object=_include_object,
        )
        with context.begin_transaction():
            context.run_migrations()
