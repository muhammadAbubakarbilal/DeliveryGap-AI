from pathlib import Path

import pytest
from app.db.safety import (
    DatabaseSafetyError,
    assert_not_primary_production_database,
)


def test_blocks_primary_production_endpoint_for_pooled_and_direct_urls(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(
        "NEON_BRANCH=production\n"
        "DATABASE_URL=postgresql://prod-secret:password@ep-primary-pooler.c-7.aws.neon.tech/db\n",
        encoding="utf-8",
    )
    (tmp_path / ".env.production.local").write_text(
        "NEON_BRANCH=deliverygap-dev\n"
        "DATABASE_URL_UNPOOLED=postgresql://other:secret@ep-primary.c-7.aws.neon.tech/db\n",
        encoding="utf-8",
    )

    for test_url in (
        "postgresql://test:test@ep-primary-pooler.c-7.aws.neon.tech/db",
        "postgresql://test:test@ep-primary.c-7.aws.neon.tech/db",
    ):
        with pytest.raises(DatabaseSafetyError) as error:
            assert_not_primary_production_database(test_url, (), tmp_path)
        assert "prod-secret" not in str(error.value)
        assert "password" not in str(error.value)


def test_blocks_primary_application_url_even_with_an_isolated_test_url(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(
        "NEON_BRANCH=production\n"
        "DATABASE_URL=postgresql://prod:secret@ep-primary.c-7.aws.neon.tech/db\n",
        encoding="utf-8",
    )

    with pytest.raises(DatabaseSafetyError) as error:
        assert_not_primary_production_database(
            "postgresql://test:test@ep-isolated.c-7.aws.neon.tech/db",
            ("postgresql://prod:secret@ep-primary-pooler.c-7.aws.neon.tech/db",),
            tmp_path,
        )
    assert "secret" not in str(error.value)


def test_requires_primary_endpoint_identity_for_remote_neon_test_database(
    tmp_path: Path,
) -> None:
    with pytest.raises(DatabaseSafetyError, match="Configure the primary production endpoint"):
        assert_not_primary_production_database(
            "postgresql://test:test@ep-isolated.c-7.aws.neon.tech/db",
            (),
            tmp_path,
        )


@pytest.mark.parametrize(
    "url",
    (
        "sqlite://",
        "sqlite:///tmp/deliverygap-test.db",
        "postgresql://test:test@localhost:5432/deliverygap_test",
        "postgresql://test:test@ep-isolated.c-7.aws.neon.tech/db",
    ),
)
def test_allows_isolated_test_database_urls(tmp_path: Path, url: str) -> None:
    (tmp_path / ".env").write_text(
        "NEON_BRANCH=production\n"
        "DATABASE_URL=postgresql://prod:secret@ep-primary-pooler.c-7.aws.neon.tech/db\n",
        encoding="utf-8",
    )

    assert_not_primary_production_database(url, (), tmp_path)
