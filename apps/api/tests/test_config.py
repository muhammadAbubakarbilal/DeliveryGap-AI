import pytest
from app.config import Settings
from pydantic import ValidationError


def test_production_requires_neon_postgres(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@db.example.com/app")
    monkeypatch.setenv(
        "DATABASE_URL_UNPOOLED",
        "postgresql+psycopg://user:pass@db.example.com/app",
    )
    with pytest.raises(ValidationError, match="Production DATABASE_URL must use Neon"):
        Settings(_env_file=None)


def test_production_requires_direct_neon_url_for_migrations(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:pass@ep-app-pooler.us-east-2.aws.neon.tech/app",
    )
    monkeypatch.setenv(
        "DATABASE_URL_UNPOOLED",
        "postgresql+psycopg://user:pass@ep-app-pooler.us-east-2.aws.neon.tech/app",
    )
    with pytest.raises(ValidationError, match="direct Neon PostgreSQL endpoint"):
        Settings(_env_file=None)


def test_production_accepts_pooled_and_direct_neon_urls(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:pass@ep-app-pooler.us-east-2.aws.neon.tech/app",
    )
    monkeypatch.setenv(
        "DATABASE_URL_UNPOOLED",
        "postgresql+psycopg://user:pass@ep-app.us-east-2.aws.neon.tech/app",
    )
    settings = Settings(_env_file=None)
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert settings.database_url_unpooled.startswith("postgresql+psycopg://")


def test_remote_smtp_requires_tls():
    with pytest.raises(ValidationError, match="Non-local SMTP servers require"):
        Settings(
            _env_file=None,
            APP_ENV="test",
            email_smtp_host="smtp.example.test",
            email_from_address="noreply@example.test",
            email_smtp_starttls=False,
        )


def test_local_smtp_can_disable_tls():
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        email_smtp_host="localhost",
        email_from_address="noreply@example.test",
        email_smtp_starttls=False,
    )
    assert settings.password_reset_email_configured
