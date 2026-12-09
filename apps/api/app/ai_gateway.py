"""Bounded AI provider adapters for worker and operator use."""

import atexit
import math
import random
import re
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.config import Settings, get_settings

_PROVIDER_CLIENTS: dict[str, httpx.Client] = {}
_PROVIDER_CLIENTS_LOCK = threading.Lock()


def _pooled_http_client(provider: str) -> httpx.Client:
    with _PROVIDER_CLIENTS_LOCK:
        client = _PROVIDER_CLIENTS.get(provider)
        if client is None or client.is_closed:
            client = httpx.Client(
                timeout=45,
                follow_redirects=False,
                limits=httpx.Limits(keepalive_expiry=60),
            )
            _PROVIDER_CLIENTS[provider] = client
        return client


@contextmanager
def _provider_http_client(
    provider: str, transport: httpx.BaseTransport | None
) -> Iterator[httpx.Client]:
    if transport is not None:
        with httpx.Client(timeout=45, transport=transport, follow_redirects=False) as client:
            yield client
        return
    yield _pooled_http_client(provider)


def _close_provider_clients() -> None:
    with _PROVIDER_CLIENTS_LOCK:
        clients = tuple(_PROVIDER_CLIENTS.values())
        _PROVIDER_CLIENTS.clear()
    for client in clients:
        client.close()


atexit.register(_close_provider_clients)

_GEMINI_SCHEMA_KEYS = {
    "anyOf",
    "description",
    "enum",
    "format",
    "items",
    "maximum",
    "maxItems",
    "maxLength",
    "minimum",
    "minItems",
    "minLength",
    "nullable",
    "pattern",
    "properties",
    "propertyOrdering",
    "required",
    "type",
}


def _gemini_response_schema(schema: dict[str, Any]) -> dict[str, Any]:
    definitions = schema.get("$defs", {})

    def inline(value: Any, stack: tuple[str, ...] = ()) -> Any:
        if isinstance(value, dict):
            reference = value.get("$ref")
            if reference is not None:
                prefix = "#/$defs/"
                if (
                    not isinstance(reference, str)
                    or not reference.startswith(prefix)
                    or reference[len(prefix) :] not in definitions
                ):
                    raise ValueError("Gemini response schema contains an unsupported reference")
                name = reference[len(prefix) :]
                if name in stack:
                    raise ValueError("Gemini response schema contains a recursive reference")
                merged = {
                    **definitions[name],
                    **{key: child for key, child in value.items() if key != "$ref"},
                }
                return inline(merged, (*stack, name))
            return {
                key: (
                    {name: inline(item, stack) for name, item in child.items()}
                    if key == "properties" and isinstance(child, dict)
                    else inline(child, stack)
                )
                for key, child in value.items()
                if key in _GEMINI_SCHEMA_KEYS
            }
        if isinstance(value, list):
            return [inline(child, stack) for child in value]
        return value

    result = inline(schema)
    if not isinstance(result, dict):
        raise ValueError("Gemini response schema must be an object")
    return result


class GatewayUnavailable(Exception):
    def __init__(
        self,
        message: str,
        *,
        category: str = "temporarily_unavailable",
        retryable: bool = True,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.retryable = retryable
        self.retry_after = retry_after

    def diagnostic(self) -> dict[str, object]:
        return {
            "category": self.category,
            "retryable": self.retryable,
            "retry_after_seconds": self.retry_after,
            "message": str(self),
        }


def _status_failure(response: httpx.Response) -> GatewayUnavailable:
    status = response.status_code
    quota = status == 402
    try:
        error = response.json().get("error", {})
        quota = quota or (
            isinstance(error, dict)
            and error.get("code")
            in ("insufficient_quota", "quota_exhausted", "billing_hard_limit_reached")
        )
        if isinstance(error, dict) and isinstance(error.get("details"), list):
            for detail in error["details"]:
                if not isinstance(detail, dict) or not isinstance(detail.get("violations"), list):
                    continue
                for violation in detail["violations"]:
                    if isinstance(violation, dict):
                        quota_id = str(violation.get("quotaId", "")).casefold()
                        quota = (
                            quota or "perday" in quota_id or violation.get("quotaValue") in (0, "0")
                        )
    except (ValueError, AttributeError):
        pass
    category = (
        "quota_exhausted"
        if quota
        else (
            "temporarily_unavailable"
            if status in RETRYABLE_STATUS_CODES
            else "configuration_failed"
        )
    )
    retry_after = (
        _retry_delay(response.headers.get("Retry-After"), 0)
        if response.headers.get("Retry-After")
        else None
    )
    return GatewayUnavailable(
        f"AI provider returned HTTP {status}; check plan, quota and configuration",
        category=category,
        retryable=not quota and status in RETRYABLE_STATUS_CODES,
        retry_after=retry_after,
    )


RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_PROVIDER_ATTEMPTS = 3
MAX_RETRY_DELAY_SECONDS = 15.0


def _retry_delay(value: str | None, attempt: int) -> float:
    if value:
        try:
            delay = float(value)
            if math.isfinite(delay):
                return max(delay, 0.0)
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                return max((retry_at - datetime.now(UTC)).total_seconds(), 0.0)
            except (TypeError, ValueError, OverflowError):
                pass
    base = min(2.0**attempt, MAX_RETRY_DELAY_SECONDS)
    return min(base + random.uniform(0, base * 0.25), MAX_RETRY_DELAY_SECONDS)


def _post_with_retry(
    client: httpx.Client,
    url: str,
    *,
    headers: dict[str, str],
    json: dict[str, Any],
    observations: list[dict[str, object]] | None = None,
    should_continue: Callable[[], bool] | None = None,
) -> httpx.Response:
    response: httpx.Response | None = None
    for attempt in range(MAX_PROVIDER_ATTEMPTS):
        if should_continue is not None and not should_continue():
            raise GatewayUnavailable(
                "AI operation cancelled or access revoked", category="cancelled", retryable=False
            )
        started = time.perf_counter()
        event: dict[str, object] = {
            "attempt": attempt + 1,
            "model": json.get("model")
            or (url.split("/models/")[-1].split(":")[0] if "/models/" in url else None),
            "status": None,
            "usage": None,
            "measured_cost": None,
        }
        failure: GatewayUnavailable | None = None
        try:
            response = client.post(url, headers=headers, json=json)
            event["status"] = response.status_code
            if response.is_success:
                try:
                    body = response.json()
                    usage = body.get("usage", body.get("usageMetadata"))
                    if isinstance(usage, dict):
                        event["usage"] = {
                            key: value
                            for key, value in usage.items()
                            if key
                            in {
                                "prompt_tokens",
                                "completion_tokens",
                                "total_tokens",
                                "promptTokenCount",
                                "candidatesTokenCount",
                                "totalTokenCount",
                                "thoughtsTokenCount",
                                "cachedContentTokenCount",
                            }
                            and isinstance(value, int)
                            and not isinstance(value, bool)
                            and value >= 0
                        }
                except (ValueError, AttributeError):
                    pass
            else:
                failure = _status_failure(response)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            failure = GatewayUnavailable(
                "AI provider timed out"
                if isinstance(exc, httpx.TimeoutException)
                else "AI provider connection failed"
            )
        finally:
            if failure is not None:
                event["failure"] = failure.diagnostic()
            event["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 3)
            if observations is not None:
                observations.append(event)
        if failure is None:
            assert response is not None
            return response
        delay = (
            failure.retry_after if failure.retry_after is not None else _retry_delay(None, attempt)
        )
        if (
            not failure.retryable
            or attempt + 1 == MAX_PROVIDER_ATTEMPTS
            or delay > MAX_RETRY_DELAY_SECONDS
        ):
            raise failure
        event["retry_delay_seconds"] = delay
        if should_continue is None:
            time.sleep(delay)
        else:
            remaining = delay
            while remaining > 0:
                if not should_continue():
                    raise GatewayUnavailable(
                        "AI operation cancelled or access revoked",
                        category="cancelled",
                        retryable=False,
                    )
                interval = min(remaining, 0.25)
                time.sleep(interval)
                remaining -= interval
    raise RuntimeError("Provider retry loop exited without a response")


class NeonGateway:
    def __init__(
        self, settings: Settings | None = None, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport
        self.observations: list[dict[str, object]] = []
        self.should_continue: Callable[[], bool] | None = None

    def complete(
        self,
        prompt: str,
        model: str = "gpt-5-mini",
        max_tokens: int = 256,
        response_schema: dict[str, object] | None = None,
    ) -> str:
        if not 1 <= max_tokens <= 4000:
            raise ValueError("Output budget must be between 1 and 4000 tokens")
        if not self.settings.neon_ai_gateway_token or not self.settings.neon_ai_gateway_base_url:
            raise GatewayUnavailable(
                "Neon AI Gateway credentials are not configured",
                category="configuration_failed",
                retryable=False,
            )
        if not prompt.strip() or len(prompt) > 20_000:
            raise ValueError("Prompt must contain 1–20000 characters")
        try:
            with _provider_http_client("neon", self.transport) as client:
                response = _post_with_retry(
                    client,
                    self.settings.neon_ai_gateway_base_url.rstrip("/") + "/v1/chat/completions",
                    observations=self.observations,
                    should_continue=self.should_continue,
                    headers={"Authorization": "Bearer " + self.settings.neon_ai_gateway_token},
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_completion_tokens": max_tokens,
                        "response_format": (
                            {
                                "type": "json_schema",
                                "json_schema": {
                                    "name": "deliverygap_response",
                                    "strict": True,
                                    "schema": response_schema,
                                },
                            }
                            if response_schema is not None
                            else {"type": "json_object"}
                        ),
                    },
                )
                response.raise_for_status()
                choice = response.json()["choices"][0]
                if choice.get("finish_reason") not in (None, "stop"):
                    raise GatewayUnavailable(
                        "AI completion is partial or blocked",
                        category="validation_failed",
                        retryable=False,
                    )
                content = choice["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    raise GatewayUnavailable("AI Gateway returned no text")
                return content
        except httpx.HTTPStatusError as exc:
            raise GatewayUnavailable(
                f"AI Gateway returned HTTP {exc.response.status_code}; "
                "check plan, credits and configuration"
            ) from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            # Never include provider response bodies or request credentials in failures.
            raise GatewayUnavailable(
                "AI Gateway request failed; check plan, credits and configuration",
                category="temporarily_unavailable"
                if isinstance(exc, httpx.HTTPError)
                else "validation_failed",
                retryable=isinstance(exc, httpx.HTTPError),
            ) from exc

    def embed_many(
        self,
        inputs: list[str],
        model: str = "qwen3-embedding-0-6b",
        dimensions: int = 1024,
    ) -> list[list[float]]:
        if not inputs or len(inputs) > 64:
            raise ValueError("Embedding requests must contain between 1 and 64 inputs")
        if not 1 <= dimensions <= 4096 or any(
            not value.strip() or len(value) > 8000 for value in inputs
        ):
            raise ValueError("Embedding inputs exceed the configured bounds")
        if not self.settings.neon_ai_gateway_token or not self.settings.neon_ai_gateway_base_url:
            raise GatewayUnavailable(
                "Neon AI Gateway credentials are not configured",
                category="configuration_failed",
                retryable=False,
            )
        try:
            with _provider_http_client("neon", self.transport) as client:
                response = _post_with_retry(
                    client,
                    self.settings.neon_ai_gateway_base_url.rstrip("/") + "/v1/embeddings",
                    observations=self.observations,
                    should_continue=self.should_continue,
                    headers={"Authorization": "Bearer " + self.settings.neon_ai_gateway_token},
                    json={
                        "model": model,
                        "input": inputs,
                        "dimensions": dimensions,
                        "encoding_format": "float",
                    },
                )
                response.raise_for_status()
                items = response.json()["data"]
                if not isinstance(items, list) or len(items) != len(inputs):
                    raise ValueError("Embedding response count mismatch")
                embeddings: list[list[float] | None] = [None] * len(inputs)
                for item in items:
                    index = item["index"]
                    raw = item["embedding"]
                    if (
                        not isinstance(index, int)
                        or isinstance(index, bool)
                        or not 0 <= index < len(inputs)
                        or embeddings[index] is not None
                        or not isinstance(raw, list)
                        or len(raw) != dimensions
                        or any(
                            isinstance(value, bool)
                            or not isinstance(value, (int, float))
                            or not math.isfinite(value)
                            for value in raw
                        )
                    ):
                        raise ValueError("Embedding response is invalid")
                    embeddings[index] = [float(value) for value in raw]
                if any(embedding is None for embedding in embeddings):
                    raise ValueError("Embedding response is incomplete")
                return [embedding for embedding in embeddings if embedding is not None]
        except httpx.HTTPStatusError as exc:
            raise GatewayUnavailable(
                f"AI Gateway returned HTTP {exc.response.status_code}; "
                "check plan, credits and configuration"
            ) from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            raise GatewayUnavailable(
                "AI Gateway embedding request failed; check model, plan and configuration",
                category="temporarily_unavailable"
                if isinstance(exc, httpx.HTTPError)
                else "validation_failed",
                retryable=isinstance(exc, httpx.HTTPError),
            ) from exc


class GeminiGateway:
    base_url = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(
        self, settings: Settings | None = None, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport
        self.observations: list[dict[str, object]] = []
        self.should_continue: Callable[[], bool] | None = None

    def _headers(self) -> dict[str, str]:
        if not self.settings.gemini_api_key:
            raise GatewayUnavailable(
                "Gemini API key is not configured", category="configuration_failed", retryable=False
            )
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.settings.gemini_api_key,
        }

    @staticmethod
    def _model_path(model: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", model):
            raise ValueError("Model name is invalid")
        return model

    def complete(
        self,
        prompt: str,
        model: str = "gemini-2.5-flash",
        max_tokens: int = 256,
        response_schema: dict[str, object] | None = None,
    ) -> str:
        if not 1 <= max_tokens <= 4000:
            raise ValueError("Output budget must be between 1 and 4000 tokens")
        if not prompt.strip() or len(prompt) > 20_000:
            raise ValueError("Prompt must contain 1–20000 characters")
        model_path = self._model_path(model)
        try:
            with _provider_http_client("gemini", self.transport) as client:
                response = _post_with_retry(
                    client,
                    f"{self.base_url}/models/{model_path}:generateContent",
                    observations=self.observations,
                    should_continue=self.should_continue,
                    headers=self._headers(),
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "maxOutputTokens": max_tokens,
                            "responseMimeType": "application/json",
                            "temperature": 0,
                            **(
                                {"responseJsonSchema": _gemini_response_schema(response_schema)}
                                if response_schema is not None
                                else {}
                            ),
                        },
                    },
                )
                response.raise_for_status()
                candidate = response.json()["candidates"][0]
                if self.observations:
                    self.observations[-1]["max_output_tokens"] = max_tokens
                if not isinstance(candidate, dict):
                    raise ValueError("Gemini candidate must be an object")
                # Record only a bounded enum, never response text or reasoning.
                finish_reason = candidate.get("finishReason")
                if (
                    self.observations
                    and isinstance(finish_reason, str)
                    and finish_reason
                    in {
                        "STOP",
                        "MAX_TOKENS",
                        "SAFETY",
                        "RECITATION",
                        "OTHER",
                    }
                ):
                    self.observations[-1]["finish_reason"] = finish_reason
                if candidate.get("finishReason") not in (None, "STOP"):
                    if self.observations:
                        self.observations[-1]["completion_failure"] = (
                            "output_truncated"
                            if finish_reason == "MAX_TOKENS"
                            else "completion_blocked"
                        )
                    raise GatewayUnavailable(
                        "AI completion is partial or blocked",
                        category="validation_failed",
                        retryable=False,
                    )
                parts = candidate["content"]["parts"]
                content = "".join(part["text"] for part in parts if isinstance(part, dict))
                if not content.strip():
                    raise ValueError("Gemini returned no text")
                return content
        except httpx.HTTPStatusError as exc:
            raise GatewayUnavailable(
                f"Gemini API returned HTTP {exc.response.status_code}; "
                "check API access, quota and configuration"
            ) from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            if self.observations and not isinstance(exc, httpx.HTTPError):
                self.observations[-1]["completion_failure"] = "response_validation"
            raise GatewayUnavailable(
                "Gemini completion failed; check model, API access and configuration",
                category="temporarily_unavailable"
                if isinstance(exc, httpx.HTTPError)
                else "validation_failed",
                retryable=isinstance(exc, httpx.HTTPError),
            ) from exc

    def embed_many(
        self,
        inputs: list[str],
        model: str = "gemini-embedding-001",
        dimensions: int = 1024,
    ) -> list[list[float]]:
        if not inputs or len(inputs) > 64:
            raise ValueError("Embedding requests must contain between 1 and 64 inputs")
        if not 1 <= dimensions <= 4096 or any(
            not value.strip() or len(value) > 8000 for value in inputs
        ):
            raise ValueError("Embedding inputs exceed the configured bounds")
        model_path = self._model_path(model)
        requests = [
            {
                "model": f"models/{model_path}",
                "content": {"parts": [{"text": value}]},
                "taskType": (
                    "RETRIEVAL_QUERY"
                    if value.startswith("Instruct: Given a software change request")
                    else "RETRIEVAL_DOCUMENT"
                ),
                "outputDimensionality": dimensions,
            }
            for value in inputs
        ]
        try:
            with _provider_http_client("gemini", self.transport) as client:
                response = _post_with_retry(
                    client,
                    f"{self.base_url}/models/{model_path}:batchEmbedContents",
                    observations=self.observations,
                    should_continue=self.should_continue,
                    headers=self._headers(),
                    json={"requests": requests},
                )
                response.raise_for_status()
                items = response.json()["embeddings"]
                if not isinstance(items, list) or len(items) != len(inputs):
                    raise ValueError("Embedding response count mismatch")
                embeddings: list[list[float]] = []
                for item in items:
                    values = item["values"]
                    if (
                        not isinstance(values, list)
                        or len(values) != dimensions
                        or any(
                            isinstance(value, bool)
                            or not isinstance(value, (int, float))
                            or not math.isfinite(value)
                            for value in values
                        )
                    ):
                        raise ValueError("Embedding response is invalid")
                    embeddings.append([float(value) for value in values])
                return embeddings
        except httpx.HTTPStatusError as exc:
            raise GatewayUnavailable(
                f"Gemini API returned HTTP {exc.response.status_code}; "
                "check API access, quota and configuration"
            ) from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            raise GatewayUnavailable(
                "Gemini embedding request failed; check model, API access and configuration",
                category="temporarily_unavailable"
                if isinstance(exc, httpx.HTTPError)
                else "validation_failed",
                retryable=isinstance(exc, httpx.HTTPError),
            ) from exc


def get_ai_provider(provider: str | None = None) -> NeonGateway | GeminiGateway:
    settings = get_settings()
    selected = provider or settings.ai_provider
    if selected == "demo_fixture":
        raise GatewayUnavailable(
            "Synthetic demo inference is available only through the local smoke adapter",
            category="demo_fixture_unavailable",
            retryable=False,
        )
    if selected == "gemini":
        return GeminiGateway(settings)
    if selected == "neon":
        return NeonGateway(settings)
    raise ValueError("Unsupported AI provider")
