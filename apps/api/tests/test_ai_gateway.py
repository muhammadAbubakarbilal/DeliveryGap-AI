import json

import app.ai_gateway as ai_gateway
import httpx
import pytest
from app.ai_gateway import GatewayUnavailable, GeminiGateway, NeonGateway, get_ai_provider
from app.config import Settings


@pytest.mark.parametrize("candidate", [None, "private response", {"finishReason": []}])
def test_malformed_candidate_fails_closed_with_sanitized_diagnostics(candidate):
    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(lambda _: httpx.Response(200, json={"candidates": [candidate]})),
    )
    with pytest.raises(GatewayUnavailable) as caught:
        gateway.complete("private input")
    assert caught.value.category == "validation_failed"
    assert not caught.value.retryable
    assert len(gateway.observations) == 1
    assert gateway.observations[-1]["completion_failure"] in {
        "response_validation",
        "completion_blocked",
    }
    assert "private" not in json.dumps(gateway.observations)


def test_gateway_uses_neon_env_and_bounds_output():
    def respond(request):
        assert str(request.url) == "https://gateway.example/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-only"
        assert b'"max_completion_tokens":256' in request.content
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    settings = Settings(
        neon_ai_gateway_base_url="https://gateway.example", neon_ai_gateway_token="test-only"
    )
    assert NeonGateway(settings, httpx.MockTransport(respond)).complete("Reply OK") == "OK"
    unavailable = NeonGateway(settings, httpx.MockTransport(lambda _: httpx.Response(402)))
    with pytest.raises(GatewayUnavailable, match="check plan"):
        unavailable.complete("Reply OK")


def test_neon_gateway_forwards_strict_json_schema():
    schema = {
        "type": "object",
        "properties": {"requests": {"type": "array"}},
        "required": ["requests"],
        "additionalProperties": False,
    }

    def respond(request):
        body = json.loads(request.content)
        assert body["response_format"] == {
            "type": "json_schema",
            "json_schema": {
                "name": "deliverygap_response",
                "strict": True,
                "schema": schema,
            },
        }
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"requests":[]}'}}]})

    gateway = NeonGateway(
        Settings(
            neon_ai_gateway_base_url="https://gateway.example",
            neon_ai_gateway_token="test-only",
        ),
        httpx.MockTransport(respond),
    )
    assert gateway.complete("Return JSON", response_schema=schema) == '{"requests":[]}'


def test_gateway_fails_closed_without_credentials():
    with pytest.raises(GatewayUnavailable, match="not configured"):
        NeonGateway(Settings(neon_ai_gateway_token="")).complete("Reply OK")


def test_embedding_gateway_restores_input_order_and_validates_values():
    def respond(request):
        assert str(request.url) == "https://gateway.example/v1/embeddings"
        assert b'"dimensions":3' in request.content
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [4, 5, 6]},
                    {"index": 0, "embedding": [1, 2, 3]},
                ]
            },
        )

    gateway = NeonGateway(
        Settings(
            neon_ai_gateway_base_url="https://gateway.example",
            neon_ai_gateway_token="test-only",
        ),
        httpx.MockTransport(respond),
    )
    assert gateway.embed_many(["first", "second"], dimensions=3) == [
        [1.0, 2.0, 3.0],
        [4.0, 5.0, 6.0],
    ]


def test_neon_gateway_reuses_pooled_client_for_embedding_and_completion(monkeypatch):
    requests = []

    def respond(request):
        requests.append(str(request.url))
        if request.url.path.endswith("/embeddings"):
            return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1, 2, 3]}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    pooled_client = httpx.Client(transport=httpx.MockTransport(respond))
    pooled_clients = []
    monkeypatch.setattr(
        ai_gateway,
        "_pooled_http_client",
        lambda provider: (pooled_clients.append(provider), pooled_client)[1],
    )
    gateway = NeonGateway(
        Settings(
            neon_ai_gateway_base_url="https://gateway.example",
            neon_ai_gateway_token="test-only",
        )
    )

    assert gateway.embed_many(["input"], dimensions=3) == [[1.0, 2.0, 3.0]]
    assert gateway.complete("Reply OK") == "OK"

    assert requests == [
        "https://gateway.example/v1/embeddings",
        "https://gateway.example/v1/chat/completions",
    ]
    assert pooled_clients == ["neon", "neon"]
    assert not pooled_client.is_closed
    pooled_client.close()


@pytest.mark.parametrize(
    "items",
    [
        [{"index": 0, "embedding": [1, 2, 3]}],
        [
            {"index": 0, "embedding": [1, 2, 3]},
            {"index": 0, "embedding": [4, 5, 6]},
        ],
        [
            {"index": 0, "embedding": [1, float("nan"), 3]},
            {"index": 1, "embedding": [4, 5, 6]},
        ],
    ],
)
def test_embedding_gateway_rejects_malformed_responses(items):
    gateway = NeonGateway(
        Settings(
            neon_ai_gateway_base_url="https://gateway.example",
            neon_ai_gateway_token="test-only",
        ),
        httpx.MockTransport(lambda _: httpx.Response(200, json={"data": items})),
    )
    with pytest.raises(GatewayUnavailable, match="embedding request failed"):
        gateway.embed_many(["first", "second"], dimensions=3)


def test_embedding_gateway_bounds_batch_size_and_input_size():
    settings = Settings(
        neon_ai_gateway_base_url="https://gateway.example",
        neon_ai_gateway_token="test-only",
    )
    gateway = NeonGateway(
        settings, httpx.MockTransport(lambda _: pytest.fail("No request expected"))
    )
    with pytest.raises(ValueError, match="between 1 and 64"):
        gateway.embed_many(["input"] * 65)
    with pytest.raises(ValueError, match="bounds"):
        gateway.embed_many(["x" * 8001])


def test_gemini_completion_uses_api_key_header_and_json_output():
    def respond(request):
        assert str(request.url) == (
            "https://generativelanguage.googleapis.com/v1beta/"
            "models/gemini-2.5-flash:generateContent"
        )
        assert request.headers["x-goog-api-key"] == "test-only"
        assert "key=" not in str(request.url)
        assert b'"responseMimeType":"application/json"' in request.content
        assert b'"maxOutputTokens":4000' in request.content
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"findings":[]}'}]}}]},
        )

    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(respond),
    )
    assert gateway.complete("Return JSON", max_tokens=4000) == '{"findings":[]}'


def test_gemini_gateway_forwards_json_schema():
    schema = {
        "type": "object",
        "properties": {"requests": {"type": "array"}},
        "required": ["requests"],
        "additionalProperties": False,
    }

    def respond(request):
        body = json.loads(request.content)
        assert body["generationConfig"]["responseJsonSchema"] == {
            "type": "object",
            "properties": {"requests": {"type": "array"}},
            "required": ["requests"],
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"requests":[]}'}]}}]},
        )

    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(respond),
    )
    assert gateway.complete("Return JSON", response_schema=schema) == '{"requests":[]}'


def test_gemini_schema_inlines_pydantic_references_and_keeps_supported_constraints():
    schema = {
        "$defs": {
            "Citation": {
                "type": "object",
                "properties": {"quote": {"type": "string", "minLength": 1, "maxLength": 800}},
                "required": ["quote"],
                "additionalProperties": False,
            }
        },
        "type": "object",
        "properties": {
            "citations": {
                "type": "array",
                "items": {"$ref": "#/$defs/Citation"},
                "minItems": 1,
                "maxItems": 5,
            }
        },
        "required": ["citations"],
        "title": "Answer",
    }

    def respond(request):
        body = json.loads(request.content)
        assert body["generationConfig"]["responseJsonSchema"] == {
            "type": "object",
            "properties": {
                "citations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "quote": {"type": "string", "minLength": 1, "maxLength": 800}
                        },
                        "required": ["quote"],
                    },
                    "minItems": 1,
                    "maxItems": 5,
                }
            },
            "required": ["citations"],
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"citations":[]}'}]}}]},
        )

    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(respond),
    )
    assert gateway.complete("Return JSON", response_schema=schema) == '{"citations":[]}'


def test_gemini_embedding_uses_query_and_document_task_types():
    def respond(request):
        assert str(request.url).endswith("/models/gemini-embedding-001:batchEmbedContents")
        assert request.headers["x-goog-api-key"] == "test-only"
        body = json.loads(request.content)
        assert body["requests"][0]["taskType"] == "RETRIEVAL_QUERY"
        assert body["requests"][1]["taskType"] == "RETRIEVAL_DOCUMENT"
        assert body["requests"][0]["outputDimensionality"] == 3
        return httpx.Response(
            200,
            json={"embeddings": [{"values": [1, 2, 3]}, {"values": [4, 5, 6]}]},
        )

    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(respond),
    )
    result = gateway.embed_many(
        [
            "Instruct: Given a software change request, retrieve approved requirements.",
            "Requirement title and source text",
        ],
        dimensions=3,
    )
    assert result == [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]


def test_gemini_gateway_fails_closed_without_key_and_hides_provider_body():
    with pytest.raises(GatewayUnavailable, match="not configured"):
        GeminiGateway(Settings(gemini_api_key="")).complete("Return JSON")

    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(lambda _: httpx.Response(403, text="private provider response body")),
    )
    with pytest.raises(GatewayUnavailable, match="HTTP 403") as error:
        gateway.complete("Return JSON")
    assert "private provider response body" not in str(error.value)


def test_gemini_embedding_rejects_invalid_vector_and_model_path():
    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(
            lambda _: httpx.Response(200, json={"embeddings": [{"values": [1, float("nan")]}]})
        ),
    )
    with pytest.raises(GatewayUnavailable, match="embedding request failed"):
        gateway.embed_many(["input"], dimensions=2)
    with pytest.raises(ValueError, match="Model name is invalid"):
        gateway.complete("Return JSON", model="../invalid")


def test_gemini_retries_transient_responses_with_bounded_retry_after(monkeypatch):
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "0.25"}),
            httpx.Response(503),
            httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": '{"ok":true}'}]}}]},
            ),
        ]
    )
    delays = []
    monkeypatch.setattr(ai_gateway.time, "sleep", delays.append)
    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(lambda _: next(responses)),
    )

    assert gateway.complete("Return JSON") == '{"ok":true}'
    assert delays[0] == 0.25
    assert 2.0 <= delays[1] <= 2.5


def test_gemini_stops_after_bounded_transient_attempts(monkeypatch):
    attempts = 0

    def respond(_):
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, headers={"Retry-After": "120"})

    delays = []
    monkeypatch.setattr(ai_gateway.time, "sleep", delays.append)
    gateway = GeminiGateway(
        Settings(gemini_api_key="test-only"),
        httpx.MockTransport(respond),
    )
    with pytest.raises(GatewayUnavailable, match="HTTP 429"):
        gateway.complete("Return JSON")

    assert attempts == 1
    assert delays == []  # Do not retry before the provider's requested 120 seconds.


@pytest.mark.parametrize("exception", [httpx.ConnectError, httpx.ReadTimeout])
def test_transport_failures_retry_bounded_and_sanitized(monkeypatch, exception):
    calls = []

    def respond(request):
        calls.append(1)
        raise exception("secret URL and body", request=request)

    monkeypatch.setattr(ai_gateway.time, "sleep", lambda _: None)
    gateway = GeminiGateway(Settings(gemini_api_key="secret"), httpx.MockTransport(respond))
    with pytest.raises(GatewayUnavailable) as caught:
        gateway.complete("private input")
    assert len(calls) == 3
    assert caught.value.retryable
    assert "secret" not in str(caught.value)
    assert "private input" not in json.dumps(gateway.observations)


def test_explicit_quota_exhaustion_does_not_retry(monkeypatch):
    monkeypatch.setattr(ai_gateway.time, "sleep", lambda _: pytest.fail("No retry"))
    gateway = GeminiGateway(
        Settings(gemini_api_key="secret"),
        httpx.MockTransport(
            lambda _: httpx.Response(
                429, json={"error": {"code": "insufficient_quota", "message": "private"}}
            )
        ),
    )
    with pytest.raises(GatewayUnavailable) as caught:
        gateway.complete("synthetic")
    assert caught.value.category == "quota_exhausted"
    assert not caught.value.retryable
    assert len(gateway.observations) == 1


def test_partial_completion_is_not_accepted():
    gateway = GeminiGateway(
        Settings(gemini_api_key="secret"),
        httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={
                    "candidates": [
                        {"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "{}"}]}}
                    ]
                },
            )
        ),
    )
    with pytest.raises(GatewayUnavailable) as caught:
        gateway.complete("synthetic")
    assert caught.value.category == "validation_failed"
    assert gateway.observations[-1]["finish_reason"] == "MAX_TOKENS"
    assert gateway.observations[-1]["completion_failure"] == "output_truncated"
    assert gateway.observations[-1]["max_output_tokens"] == 256
    assert not caught.value.retryable
    assert len(gateway.observations) == 1


def test_cancellation_before_attempt_prevents_provider_call():
    gateway = GeminiGateway(
        Settings(gemini_api_key="secret"),
        httpx.MockTransport(lambda _: pytest.fail("Cancelled call must not run")),
    )
    gateway.should_continue = lambda: False
    with pytest.raises(GatewayUnavailable) as caught:
        gateway.complete("synthetic")
    assert caught.value.category == "cancelled"


def test_demo_fixture_provider_never_creates_a_live_gateway(monkeypatch):
    monkeypatch.setattr(ai_gateway, "get_settings", lambda: Settings(ai_provider="demo_fixture"))
    with pytest.raises(GatewayUnavailable, match="only through the local smoke adapter") as caught:
        get_ai_provider()
    assert caught.value.category == "demo_fixture_unavailable"
