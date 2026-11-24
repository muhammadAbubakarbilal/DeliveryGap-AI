"""SQL compilation checks and opt-in temporary-table PostgreSQL ranking oracle."""

import os

import pytest
from app.grounded_analysis import cosine_similarity, postgres_semantic_query
from sqlalchemy import create_engine, text
from sqlalchemy.dialects import postgresql


def test_vector_query_is_scoped_and_bounded():
    statement = postgres_semantic_query("project-a", "baseline-a", "model-a", [1.0] * 1024)
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "<=>" in sql
    assert "baseline_items.project_id =" in sql
    assert "baseline_items.baseline_id =" in sql
    assert "requirement_versions.status =" in sql
    assert "requirement_embeddings.model =" in sql
    assert "LIMIT" in sql
    assert "project-a" in compiled.params.values()


@pytest.mark.skipif(os.environ.get("RUN_PGVECTOR") != "1", reason="Opt-in PostgreSQL connectivity")
def test_real_pgvector_matches_exact_rankings_and_scope():
    test_database_url = os.environ.get("TEST_DATABASE_URL")
    if not test_database_url:
        pytest.fail("RUN_PGVECTOR=1 requires an explicit isolated TEST_DATABASE_URL.")
    engine = create_engine(
        test_database_url,
        connect_args={
            "connect_timeout": 8,
            "options": "-csearch_path=deliverygap_test_extensions,public",
        },
    )
    query = [1.0, 0.0] + [0.0] * 1022
    vectors = {
        "a": query,
        "b": [0.8, 0.6] + [0.0] * 1022,
        "c": [-1.0, 0.0] + [0.0] * 1022,
        "zero": [0.0] * 1024,
    }
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                # Session-local shadow tables: no application rows or schema are modified.
                connection.execute(
                    text(
                        "CREATE TEMP TABLE requirement_embeddings (project_id text, "
                        "requirement_version_id text, model text, embedding vector(1024)) "
                        "ON COMMIT DROP"
                    )
                )
                connection.execute(
                    text(
                        "CREATE TEMP TABLE requirement_versions "
                        "(id text, project_id text, status text) ON COMMIT DROP"
                    )
                )
                connection.execute(
                    text(
                        "CREATE TEMP TABLE baseline_items (project_id text, "
                        "baseline_id text, requirement_version_id text) ON COMMIT DROP"
                    )
                )
                rows = [(key, "p", "b", "m", "approved", value) for key, value in vectors.items()]
                rows += [
                    ("other-project", "outsider", "b", "m", "approved", query),
                    ("other-baseline", "p", "elsewhere", "m", "approved", query),
                    ("draft", "p", "b", "m", "draft", query),
                    ("other-model", "p", "b", "different", "approved", query),
                ]
                for identifier, project, baseline, model, status, vector in rows:
                    params = {
                        "id": identifier,
                        "p": project,
                        "b": baseline,
                        "m": model,
                        "status": status,
                        "vector": str(vector),
                    }
                    connection.execute(
                        text("INSERT INTO pg_temp.requirement_versions VALUES (:id, :p, :status)"),
                        params,
                    )
                    connection.execute(
                        text("INSERT INTO pg_temp.baseline_items VALUES (:p, :b, :id)"), params
                    )
                    connection.execute(
                        text(
                            "INSERT INTO pg_temp.requirement_embeddings "
                            "VALUES (:p, :id, :m, CAST(:vector AS vector))"
                        ),
                        params,
                    )
                actual = list(connection.execute(postgres_semantic_query("p", "b", "m", query)))
                expected = sorted(
                    ((key, cosine_similarity(query, value)) for key, value in vectors.items()),
                    key=lambda row: (-row[1], row[0]),
                )
                assert [row[0] for row in actual] == [row[0] for row in expected]
                assert [row[1] for row in actual] == pytest.approx(
                    [row[1] for row in expected], abs=1e-6
                )
                assert (
                    list(
                        connection.execute(
                            postgres_semantic_query("outsider", "elsewhere", "m", query)
                        )
                    )
                    == []
                )
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
