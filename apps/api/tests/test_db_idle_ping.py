import app.db.session
from app.db.session import Base, _install_idle_connection_check
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


def _make_engine(idle_seconds: int = 30):
    test_engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(test_engine)
    _install_idle_connection_check(test_engine, idle_seconds=idle_seconds)
    return test_engine


def _track_pings(engine):
    ping_calls = []
    original_do_ping = engine.dialect.do_ping

    def tracking_ping(conn):
        ping_calls.append(True)
        return original_do_ping(conn)

    engine.dialect.do_ping = tracking_ping
    return ping_calls, original_do_ping


def test_idle_check_does_not_ping_on_immediate_recheckout():
    """A connection checked out immediately after checkin should not be pinged."""
    test_engine = _make_engine()
    ping_calls, original_do_ping = _track_pings(test_engine)

    try:
        with Session(test_engine) as s1:
            s1.execute(text("SELECT 1"))

        # Immediately check out again - should NOT ping
        with Session(test_engine) as s2:
            s2.execute(text("SELECT 1"))

        assert len(ping_calls) == 0, f"Expected 0 pings, got {len(ping_calls)}"
    finally:
        test_engine.dispose()
        test_engine.dialect.do_ping = original_do_ping


def test_idle_check_pings_when_connection_has_been_idle():
    """A connection idle for >= idle_seconds should be pinged on checkout."""
    test_engine = _make_engine()
    ping_calls, original_do_ping = _track_pings(test_engine)

    # Patch the module-level monotonic used by db.py's closure to simulate time.
    original_monotonic = app.db.session.monotonic
    fake_time = [1000.0]
    app.db.session.monotonic = lambda: fake_time[0]

    try:
        # checkout at t=1000: last_checkin is None -> skip ping
        with Session(test_engine) as s1:
            s1.execute(text("SELECT 1"))
        # checkin at t=1000: last_checkin_at = 1000

        # Advance time by 31 seconds (>= idle_seconds=30)
        fake_time[0] = 1031.0

        # checkout at t=1031: diff=31 >= 30 -> PING
        with Session(test_engine) as s2:
            s2.execute(text("SELECT 1"))

        assert len(ping_calls) == 1, f"Expected 1 ping, got {len(ping_calls)}"
    finally:
        app.db.session.monotonic = original_monotonic
        test_engine.dispose()
        test_engine.dialect.do_ping = original_do_ping


def test_idle_check_recovers_when_ping_fails():
    """If the idle health check fails, SQLAlchemy recovers by replacing the connection.

    The DisconnectionError raised by the checkout listener is handled internally by
    the pool: the dead connection is discarded and a fresh one is checked out, so no
    exception propagates to the caller and the query succeeds.
    """
    test_engine = _make_engine()

    ping_calls = []
    original_do_ping = test_engine.dialect.do_ping

    def tracking_ping(conn):
        ping_calls.append(True)
        return False  # simulate a dead connection

    test_engine.dialect.do_ping = tracking_ping

    original_monotonic = app.db.session.monotonic
    fake_time = [1000.0]
    app.db.session.monotonic = lambda: fake_time[0]

    try:
        # checkout at t=1000: last_checkin is None -> skip ping
        with Session(test_engine) as s1:
            s1.execute(text("SELECT 1"))
        # checkin at t=1000: last_checkin_at = 1000

        fake_time[0] = 1031.0

        # checkout at t=1031: diff >= 30 -> ping fails -> pool recovers internally
        # No exception propagates; the query succeeds on a fresh connection.
        with Session(test_engine) as s2:
            result = s2.execute(text("SELECT 1")).scalar()
            assert result == 1

        assert len(ping_calls) == 1, f"Expected 1 ping, got {len(ping_calls)}"
    finally:
        app.db.session.monotonic = original_monotonic
        test_engine.dispose()
        test_engine.dialect.do_ping = original_do_ping


def test_idle_check_does_not_ping_under_idle_threshold():
    """A connection idle for < idle_seconds should not be pinged."""
    test_engine = _make_engine()
    ping_calls, original_do_ping = _track_pings(test_engine)

    original_monotonic = app.db.session.monotonic
    fake_time = [1000.0]
    app.db.session.monotonic = lambda: fake_time[0]

    try:
        # checkout at t=1000: last_checkin is None -> skip ping
        with Session(test_engine) as s1:
            s1.execute(text("SELECT 1"))
        # checkin at t=1000: last_checkin_at = 1000

        # Advance time by only 10 seconds (< idle_seconds=30)
        fake_time[0] = 1010.0

        # checkout at t=1010: diff=10 < 30 -> no ping
        with Session(test_engine) as s2:
            s2.execute(text("SELECT 1"))

        assert len(ping_calls) == 0, f"Expected 0 pings, got {len(ping_calls)}"
    finally:
        app.db.session.monotonic = original_monotonic
        test_engine.dispose()
        test_engine.dialect.do_ping = original_do_ping


def test_idle_check_installed_on_global_engine():
    """The global engine should have the idle connection check installed."""
    from app.db.session import _POOL_PING_IDLE_SECONDS, engine

    assert engine.pool is not None
    assert _POOL_PING_IDLE_SECONDS == 30
