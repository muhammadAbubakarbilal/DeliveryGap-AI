from app.db.session import _install_idle_connection_check
from sqlalchemy import create_engine, text


def test_pool_checks_connection_only_after_idle(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("app.db.session.monotonic", lambda: now[0])
    engine = create_engine("sqlite://")
    pings = []
    monkeypatch.setattr(engine.dialect, "do_ping", lambda connection: pings.append(1) or True)
    _install_idle_connection_check(engine, idle_seconds=30)

    try:
        with engine.connect() as connection:
            assert connection.execute(text("select 1")).scalar_one() == 1
        now[0] = 29
        with engine.connect() as connection:
            assert connection.execute(text("select 1")).scalar_one() == 1
        assert pings == []

        now[0] = 60
        with engine.connect() as connection:
            assert connection.execute(text("select 1")).scalar_one() == 1
        assert len(pings) == 1
    finally:
        engine.dispose()


def test_failed_idle_check_replaces_stale_connection(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("app.db.session.monotonic", lambda: now[0])
    engine = create_engine("sqlite://")
    pings = []

    def failed_ping(connection):
        pings.append(1)
        return False

    monkeypatch.setattr(engine.dialect, "do_ping", failed_ping)
    _install_idle_connection_check(engine, idle_seconds=30)

    try:
        with engine.connect() as connection:
            assert connection.execute(text("select 1")).scalar_one() == 1
        now[0] = 31
        with engine.connect() as connection:
            assert connection.execute(text("select 1")).scalar_one() == 1
        assert len(pings) == 1
    finally:
        engine.dispose()
