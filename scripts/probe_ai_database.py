"""Read-only connectivity probe; never prints connection strings or credentials."""

import json

from app.config import get_settings
from sqlalchemy import create_engine, text


def main() -> None:
    engine = create_engine(get_settings().database_url, connect_args={"connect_timeout": 8})
    result: dict[str, object]
    try:
        with engine.connect() as connection:
            extensions = connection.scalars(
                text(
                    "SELECT extname FROM pg_extension "
                    "WHERE extname IN ('vector', 'lakebase_vector')"
                )
            ).all()
            result = {"connected": True, "vector_extensions": list(extensions)}
    except Exception as exc:
        result = {"connected": False, "error_type": type(exc).__name__}
    finally:
        engine.dispose()
    print(json.dumps(result))


if __name__ == "__main__":
    main()
