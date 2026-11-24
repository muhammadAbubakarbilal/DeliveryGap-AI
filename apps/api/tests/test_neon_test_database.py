import pytest
from sqlalchemy.engine import make_url

from scripts.test_neon_postgres import resolve_test_database_url


def test_neon_test_target_requires_explicit_url():
    with pytest.raises(SystemExit, match="TEST_DATABASE_URL"):
        resolve_test_database_url(None, ())


def test_neon_test_target_must_be_separate_from_application():
    application_url = (
        "postgresql+psycopg://user:pass@ep-app-pooler.us-east-2.aws.neon.tech/deliverygap_dev"
    )
    test_url = "postgresql+psycopg://user:pass@ep-app.us-east-2.aws.neon.tech/deliverygap_dev"

    with pytest.raises(SystemExit, match="separate Neon branch or database"):
        resolve_test_database_url(test_url, (application_url,))


def test_neon_test_target_accepts_a_separate_direct_branch():
    application_url = (
        "postgresql+psycopg://user:pass@ep-app.us-east-2.aws.neon.tech/deliverygap_dev"
    )
    test_url = "postgresql://user:pass@ep-test.us-east-2.aws.neon.tech/deliverygap_test"

    resolved = make_url(resolve_test_database_url(test_url, (application_url,)))

    assert resolved.drivername == "postgresql+psycopg"
    assert resolved.host == "ep-test.us-east-2.aws.neon.tech"
    assert resolved.database == "deliverygap_test"
    assert "-pooler." not in resolved.host


def test_neon_test_target_rejects_pooled_connection():
    test_url = (
        "postgresql+psycopg://user:pass@ep-test-pooler.us-east-2.aws.neon.tech/deliverygap_test"
    )

    with pytest.raises(SystemExit, match="direct Neon PostgreSQL"):
        resolve_test_database_url(test_url, ())
