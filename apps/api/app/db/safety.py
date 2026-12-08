"""Fail closed when automated tests are configured with the primary database."""

import os
import re
from pathlib import Path
from urllib.parse import urlsplit


class DatabaseSafetyError(RuntimeError):
    pass


_DATABASE_URL_KEYS = (
    "DATABASE_URL",
    "DATABASE_URL_UNPOOLED",
    "PRODUCTION_DATABASE_URL",
    "PRODUCTION_DATABASE_URL_UNPOOLED",
)
_ENVIRONMENT_LABEL_KEYS = ("APP_ENV", "DEPLOYMENT_ENV", "ENVIRONMENT", "NEON_BRANCH")
_PRODUCTION_LABELS = {"prod", "production"}


def _read_environment_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
        if not match:
            continue
        value = match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[match.group(1)] = value
    return values


def _host(url: str | None) -> str | None:
    if not url:
        return None
    try:
        hostname = urlsplit(url).hostname
    except ValueError:
        return None
    if not hostname:
        return None
    normalized = hostname.casefold().rstrip(".")
    return re.sub(r"-pooler(?=\.|$)", "", normalized)


def _production_urls(project_root: Path) -> list[str]:
    urls = [
        os.environ[key]
        for key in ("PRODUCTION_DATABASE_URL", "PRODUCTION_DATABASE_URL_UNPOOLED")
        if os.environ.get(key)
    ]
    process_is_production = any(
        os.environ.get(key, "").strip().casefold() in _PRODUCTION_LABELS
        for key in _ENVIRONMENT_LABEL_KEYS
    )
    if process_is_production:
        urls.extend(os.environ[key] for key in _DATABASE_URL_KEYS[:2] if os.environ.get(key))

    for path in project_root.glob(".env*"):
        try:
            values = _read_environment_file(path)
        except OSError:
            continue
        urls.extend(
            values[key]
            for key in ("PRODUCTION_DATABASE_URL", "PRODUCTION_DATABASE_URL_UNPOOLED")
            if values.get(key)
        )
        is_production = any(
            values.get(key, "").strip().casefold() in _PRODUCTION_LABELS
            for key in _ENVIRONMENT_LABEL_KEYS
        )
        if is_production:
            urls.extend(
                values[key]
                for key in ("DATABASE_URL", "DATABASE_URL_UNPOOLED")
                if values.get(key)
            )
    return urls


def assert_not_primary_production_database(
    test_database_url: str | None,
    application_database_urls: tuple[str | None, ...],
    project_root: Path,
) -> None:
    production_hosts = {
        host for url in _production_urls(project_root) if (host := _host(url)) is not None
    }
    configured_urls = (test_database_url, *application_database_urls)
    for url in configured_urls:
        host = _host(url)
        if host and host in production_hosts:
            raise DatabaseSafetyError(
                "Automated tests refused to use the configured primary production database."
            )

    test_host = _host(test_database_url)
    if test_host and test_host.endswith(".neon.tech") and not production_hosts:
        raise DatabaseSafetyError(
            "Configure the primary production endpoint before using a remote Neon test database."
        )
