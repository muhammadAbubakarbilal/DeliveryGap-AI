from app.config import Settings


def test_neon_postgres_urls_preserve_tls_options():
    settings = Settings(
        database_url="postgresql://u:p@db.example/db?sslmode=require",
        database_url_unpooled="postgres://u:p@direct.example/db?sslmode=require",
    )
    assert settings.database_url == "postgresql+psycopg://u:p@db.example/db?sslmode=require"
    assert settings.database_url_unpooled.startswith("postgresql+psycopg://")
