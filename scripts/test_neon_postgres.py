"""Run the existing tests in disposable schemas on a dedicated Neon test target."""

import os
import sys
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def resolve_test_database_url(
    test_database_url: str | None,
    application_urls: tuple[str, ...],
) -> str:
    if not test_database_url or not test_database_url.strip():
        raise SystemExit(
            "Set TEST_DATABASE_URL to a dedicated Neon test branch or database; "
            "the application URL will not be reused."
        )

    try:
        test_url = make_url(test_database_url.strip())
    except (ArgumentError, ValueError):
        raise SystemExit("TEST_DATABASE_URL must be a valid PostgreSQL URL.") from None

    if test_url.drivername in {"postgres", "postgresql"}:
        test_url = test_url.set(drivername="postgresql+psycopg")
    test_host = (test_url.host or "").casefold()
    if (
        test_url.drivername != "postgresql+psycopg"
        or not test_host.endswith(".neon.tech")
        or "-pooler." in test_host
    ):
        raise SystemExit("TEST_DATABASE_URL must use a direct Neon PostgreSQL endpoint.")

    application_targets = set()
    for configured_url in application_urls:
        if configured_url:
            application_url = make_url(configured_url)
            application_host = (application_url.host or "").casefold().replace("-pooler.", ".")
            application_targets.add(
                (application_host, application_url.port, application_url.database)
            )
    test_target = (test_host, test_url.port, test_url.database)
    if test_target in application_targets:
        raise SystemExit(
            "TEST_DATABASE_URL must target a separate Neon branch or database from the application."
        )

    return test_url.render_as_string(hide_password=False)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "apps/api"))

    import pytest
    from app.config import get_settings

    settings = get_settings()
    os.environ["TEST_DATABASE_URL"] = resolve_test_database_url(
        os.environ.get("TEST_DATABASE_URL"),
        (settings.database_url, settings.database_url_unpooled),
    )
    os.chdir(root)
    return pytest.main(sys.argv[1:] or ["-q"])


if __name__ == "__main__":
    raise SystemExit(main())
