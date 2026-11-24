from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            Path(__file__).resolve().parents[3] / ".env",
            Path(__file__).resolve().parents[3] / ".env.local",
        ),
        extra="ignore",
    )
    app_environment: Literal["production", "test"] = Field(
        default="production", validation_alias="APP_ENV"
    )
    database_url: str = ""
    database_url_unpooled: str = ""
    ai_provider: Literal["neon", "gemini", "demo_fixture"] = "neon"
    neon_ai_gateway_base_url: str = ""
    neon_ai_gateway_token: str = ""
    neon_completion_model: str = "gpt-5-mini"
    neon_embedding_model: str = "qwen3-embedding-0-6b"
    gemini_api_key: str = ""
    gemini_completion_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    portfolio_admin_emails: str = ""
    integration_encryption_key: str = ""
    jira_oauth_client_id: str = ""
    jira_oauth_client_secret: str = ""
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    email_smtp_host: str = ""
    email_smtp_port: int = Field(default=587, ge=1, le=65535)
    email_smtp_username: str = ""
    email_smtp_password: str = ""
    email_from_address: str = ""
    email_smtp_use_ssl: bool = False
    email_smtp_starttls: bool = True

    @property
    def password_reset_email_configured(self) -> bool:
        return bool(self.email_smtp_host.strip() and self.email_from_address.strip())

    @property
    def ai_completion_model(self) -> str:
        if self.ai_provider == "demo_fixture":
            return "demo-fixture"
        if self.ai_provider == "gemini":
            return self.gemini_completion_model
        return self.neon_completion_model

    @property
    def ai_embedding_model(self) -> str:
        if self.ai_provider == "demo_fixture":
            return "demo-fixture"
        if self.ai_provider == "gemini":
            return self.gemini_embedding_model
        return self.neon_embedding_model

    @field_validator("database_url", "database_url_unpooled")
    @classmethod
    def psycopg_url(cls, value: str) -> str:
        if value.startswith(("postgres://", "postgresql://")):
            return "postgresql+psycopg://" + value.split("://", 1)[1]
        return value

    app_origin: str = "http://localhost:3000"
    cookie_secure: bool = False
    session_hours: int = Field(default=8, ge=1, le=24)
    redis_url: str = "redis://localhost:6379/0"
    source_storage_backend: Literal["s3", "filesystem"] = "s3"
    local_storage_path: str = ".cache/source-objects"
    s3_endpoint: str = Field(
        default="http://localhost:9000",
        validation_alias=AliasChoices("AWS_ENDPOINT_URL_S3", "s3_endpoint"),
    )
    s3_access_key: str = Field(
        default="", validation_alias=AliasChoices("AWS_ACCESS_KEY_ID", "s3_access_key")
    )
    s3_secret_key: str = Field(
        default="", validation_alias=AliasChoices("AWS_SECRET_ACCESS_KEY", "s3_secret_key")
    )
    s3_bucket: str = "deliverygap-private"
    s3_region: str = Field(
        default="us-east-1", validation_alias=AliasChoices("AWS_REGION", "s3_region")
    )
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1, le=10 * 1024 * 1024)
    max_source_chars: int = Field(default=1_000_000, ge=1, le=2_000_000)
    max_source_spans: int = Field(default=2000, ge=1, le=5000)
    max_pdf_pages: int = Field(default=200, ge=1, le=500)

    @model_validator(mode="after")
    def secure_origin(self) -> "Settings":
        if self.email_smtp_use_ssl and self.email_smtp_starttls:
            raise ValueError("SMTP SSL and STARTTLS cannot both be enabled.")
        if bool(self.email_smtp_username) != bool(self.email_smtp_password):
            raise ValueError("SMTP username and password must be configured together.")
        smtp_host = self.email_smtp_host.strip().strip("[]").casefold()
        if (
            smtp_host
            and not self.email_smtp_use_ssl
            and not self.email_smtp_starttls
            and smtp_host not in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("Non-local SMTP servers require SSL or STARTTLS.")
        origin = urlsplit(self.app_origin)
        if origin.scheme not in {"http", "https"} or not origin.netloc or origin.path:
            raise ValueError("APP_ORIGIN must be a scheme and host without a trailing slash")
        if origin.hostname not in {"localhost", "127.0.0.1"}:
            if origin.scheme != "https" or not self.cookie_secure:
                raise ValueError("Non-local origins require HTTPS and secure cookies")
        return self

    @model_validator(mode="after")
    def neon_database_required(self) -> "Settings":
        if self.app_environment == "test":
            return self

        pooled = urlsplit(self.database_url)
        if pooled.scheme != "postgresql+psycopg" or not (
            pooled.hostname and pooled.hostname.endswith(".neon.tech")
        ):
            raise ValueError("Production DATABASE_URL must use Neon PostgreSQL.")

        direct = urlsplit(self.database_url_unpooled)
        if (
            direct.scheme != "postgresql+psycopg"
            or not direct.hostname
            or not direct.hostname.endswith(".neon.tech")
            or "-pooler." in direct.hostname
        ):
            raise ValueError(
                "Production DATABASE_URL_UNPOOLED must use a direct Neon PostgreSQL endpoint."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
