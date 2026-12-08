import traceback
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
from app.domains.integrations.integration_providers import IntegrationFailure, RemoteClient


@pytest.fixture
def transport(monkeypatch):
    real_client = httpx.Client
    sleeps = []
    monkeypatch.setattr(
        "app.domains.integrations.integration_providers.time.sleep", sleeps.append
    )

    def install(handler):
        def client(**kwargs):
            return real_client(transport=httpx.MockTransport(handler), **kwargs)

        @contextmanager
        def stream(method, url, **kwargs):
            with client(timeout=kwargs.pop("timeout"), follow_redirects=False) as session:
                kwargs.pop("follow_redirects")
                with session.stream(method, url, **kwargs) as response:
                    yield response

        monkeypatch.setattr(httpx, "Client", client)
        monkeypatch.setattr(httpx, "stream", stream)
        return sleeps

    return install


def read(mode, client=None):
    client = client or RemoteClient("synthetic-secret")
    url = "https://www.googleapis.com/drive/v3/files/test"
    return client.request(url) if mode == "metadata" else client.download(url, {}, 100)


@pytest.mark.parametrize("mode", ["metadata", "download"])
@pytest.mark.parametrize("failure", ["timeout", "rate_limit", "unavailable"])
def test_transient_reads_retry_without_losing_bounds(transport, mode, failure):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            if failure == "timeout":
                raise httpx.ReadTimeout("synthetic-secret must not escape")
            return httpx.Response(
                429 if failure == "rate_limit" else 503, headers={"Retry-After": "0"}
            )
        return httpx.Response(200, json={"ok": True})

    sleeps = transport(handler)
    result = read(mode)
    assert result == ({"ok": True} if mode == "metadata" else b'{"ok":true}')
    assert len(calls) == 2 and len(sleeps) == 1
    assert 0 <= sleeps[0] <= 10


@pytest.mark.parametrize("mode", ["metadata", "download"])
def test_transient_read_exhaustion_is_bounded_and_redacted(transport, mode):
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ConnectError("synthetic-secret must not escape")

    sleeps = transport(handler)
    with pytest.raises(IntegrationFailure) as caught:
        read(mode)
    assert "synthetic-secret" not in str(caught.value)
    assert "synthetic-secret" not in "".join(traceback.format_exception(caught.value))
    assert len(calls) == 3 and len(sleeps) == 2


@pytest.mark.parametrize("mode", ["metadata", "download"])
def test_long_http_date_retry_after_defers_without_early_retry(transport, mode):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            429,
            headers={
                "Retry-After": format_datetime(
                    datetime.now(UTC) + timedelta(minutes=5), usegmt=True
                )
            },
        )

    sleeps = transport(handler)
    with pytest.raises(IntegrationFailure, match="later"):
        read(mode)
    assert len(calls) == 1 and not sleeps


@pytest.mark.parametrize("mode", ["metadata", "download"])
def test_retry_rechecks_permission_before_next_network_call(transport, mode):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503, headers={"Retry-After": "0"})

    transport(handler)
    with pytest.raises(IntegrationFailure):
        read(mode, RemoteClient("synthetic-secret", lambda: not calls))
    assert len(calls) == 1
