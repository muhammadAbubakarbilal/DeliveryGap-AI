from app.domains.inspector.inspector_service import _safe_result, _trace_stages
from app.models import Member
from test_grounded_analysis import authorized_baseline


def test_inspector_trace_stages_accepts_only_object_keys():
    assert _trace_stages({"stage_timings_ms": {"retrieval": 12.0}}) == ["retrieval"]
    assert _trace_stages({"stage_timings_ms": ["retrieval"]}) == []
    assert _trace_stages(None) == []


def test_inspector_redacts_nested_prompts_and_credentials():
    result = _safe_result(
        {
            "config": {
                "executed_prompt_template": "private source",
                "model": "test",
                "nested": {"api_key": "private", "latency": 12},
            }
        }
    )
    assert result == {"config": {"model": "test", "nested": {"latency": 12}}}


def test_inspector_exposes_ranked_trace_without_raw_candidate_content():
    result = _safe_result(
        {
            "trace_id": "operation-123",
            "operation_id": "operation-123",
            "trace_stages": [{"name": "retrieval", "latency_ms": 12.0, "status": "completed"}],
            "provider": "gemini",
            "model_metadata": {"completion_model": "gemini-2.5-flash"},
            "request_segments": [
                {
                    "request_index": 0,
                    "start": 0,
                    "end": 10,
                    "text": "private request text",
                    "classification": "CONFLICT",
                    "summary": "The request conflicts with approved scope.",
                    "citation_valid": True,
                    "citation_validation": {"baseline_evidence_valid": True},
                    "candidates": [
                        {
                            "id": "requirement-id",
                            "title": "Checkout",
                            "content": "full confidential document content",
                            "source_span_id": "span-id",
                            "bm25_score": 0.8,
                            "fused_rank": 1,
                        }
                    ],
                    "retrieval_rankings": {
                        "lexical": [{"id": "requirement-id", "bm25_score": 0.8}],
                        "semantic": [{"id": "requirement-id", "cosine_similarity": 0.9}],
                        "hybrid": [{"id": "requirement-id", "rrf_score": 0.03}],
                    },
                }
            ],
            "provider_observations": [
                {"attempt": 1, "status": 200, "usage": {"totalTokenCount": 8}}
            ],
            "stage_timings_ms": {"classification": 12.0},
            "prompt_template": "private prompt",
        }
    )
    serialized = str(result)
    assert "private request text" not in serialized
    assert "full confidential document content" not in serialized
    assert "private prompt" not in serialized
    segment = result["request_segments"][0]
    assert segment["citation_valid"] is True
    assert segment["retrieval_rankings"]["semantic"][0]["cosine_similarity"] == 0.9
    assert segment["candidates"][0]["fused_rank"] == 1
    assert result["provider_attempts"][0]["usage"]["totalTokenCount"] == 8
    assert result["trace_id"] == "operation-123"
    assert result["trace_stages"][0]["name"] == "retrieval"


def test_inspector_exposes_project_assistant_hybrid_rankings_and_parameters():
    result = _safe_result(
        {
            "retrieval": "project_hybrid_bm25_embedding_rrf",
            "retrieval_parameters": {
                "candidate_limit": 40,
                "top_k": 5,
                "rrf_k": 60,
                "embedding_dimensions": 1024,
                "embedding_model": "gemini-embedding-001",
            },
            "retrieval_provenance": {
                "method": "BM25 + embedding cosine similarity + reciprocal rank fusion",
                "scores_are_confidence": False,
            },
            "retrieval_rankings": {
                "hybrid": [
                    {
                        "id": "record-1",
                        "title": "Payment methods",
                        "source_span_id": "span-1",
                        "fused_rank": 1,
                        "rrf_score": 0.03,
                        "content": "private source passage",
                    }
                ]
            },
        }
    )
    serialized = str(result)
    assert "private source passage" not in serialized
    assert result["retrieval_parameters"]["embedding_model"] == "gemini-embedding-001"
    assert result["retrieval_provenance"]["scores_are_confidence"] is False
    assert result["retrieval_rankings"]["hybrid"][0]["fused_rank"] == 1


def test_inspector_includes_safe_validation_stage_and_span_diagnostics():
    result = _safe_result(
        {
            "failure": {
                "category": "validation_failed",
                "stage": "request_decomposition",
                "condition": "source_quote_offset_mismatch",
                "errors": [{"type": "string_too_short", "location": ["requests", 0, "text"]}],
                "private_prompt": "do not expose this",
            },
            "decomposition": {
                "segments": [
                    {
                        "request_index": 0,
                        "start": 0,
                        "submitted_end": 24,
                        "validated_end": 25,
                        "quote_length": 25,
                        "unique_exact_quote": True,
                        "end_corrected": True,
                        "text": "private source quote",
                    }
                ]
            },
        }
    )
    serialized = str(result)
    assert "private prompt" not in serialized
    assert "private source quote" not in serialized
    assert result["failure"]["stage"] == "request_decomposition"
    assert result["failure"]["condition"] == "source_quote_offset_mismatch"
    assert result["decomposition"]["segments"][0]["end_corrected"] is True


def test_ai_inspector_is_project_scoped_and_sanitized(client, login, database):
    base, _ = authorized_baseline(client, login, database)
    response = client.get(base + "/ai-inspector")
    assert response.status_code == 200, response.text
    assert isinstance(response.json(), list)


def test_ai_diagnostics_are_limited_to_workspace_admins_and_project_leads(client, login, database):
    base, baseline = authorized_baseline(client, login, database)
    project_id = base.rsplit("/", 1)[1]
    with database() as db:
        db.add_all(
            [
                Member(project_id=project_id, user_id="lead", role="lead"),
                Member(project_id=project_id, user_id="member", role="member"),
                Member(project_id=project_id, user_id="reviewer", role="reviewer"),
            ]
        )
        db.commit()

    login("member")
    assert client.get(base + "/ai-inspector").status_code == 403
    assert client.get(base + "/evaluation-catalog").status_code == 403
    rag_search = client.post(
        base + "/ai-inspector/rag-search",
        json={"baseline_id": baseline["id"], "query": "checkout"},
    )
    assert rag_search.status_code == 403

    login("reviewer")
    assert client.get(base + "/ai-inspector").status_code == 403
    assert client.get(base + "/evaluation-catalog").status_code == 200

    login("lead")
    assert client.get(base + "/ai-inspector").status_code == 200


def test_live_rag_search_returns_rankings_provenance_and_persists_trace(
    client, login, database, monkeypatch
):
    base, baseline = authorized_baseline(client, login, database)

    class FakeGateway:
        def embed_many(self, inputs, model, dimensions):
            assert dimensions == 1024
            return [[1.0] + ([0.0] * 1023) for _ in inputs]

    monkeypatch.setattr(
        "app.ai_gateway.get_ai_provider",
        lambda _name: FakeGateway(),
    )
    response = client.post(
        base + "/ai-inspector/rag-search",
        json={
            "baseline_id": baseline["id"],
            "query": "checkout currencies",
            "top_k": 5,
            "candidate_limit": 40,
            "rrf_k": 60,
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["trace_id"]
    assert result["original_query"] == "checkout currencies"
    assert result["normalized_query"]
    assert set(result["rankings"]) == {"lexical", "semantic", "hybrid"}
    assert result["selected_context"]
    assert result["retrieval_latency_ms"] >= 0
    assert "candidate_limit" in result["retrieval_configuration"]

    detail = client.get(base + f"/ai-inspector/{result['trace_id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["provenance"]["trace_id"] == result["trace_id"]

    login("outsider")
    outsider = client.post(
        base + "/ai-inspector/rag-search",
        json={"baseline_id": baseline["id"], "query": "checkout"},
    )
    assert outsider.status_code == 404
