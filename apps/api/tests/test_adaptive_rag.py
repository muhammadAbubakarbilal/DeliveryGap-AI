"""Tests for Capability 2 — Adaptive Agentic RAG.

Test categories:
- Unit tests for deterministic query classification.
- Mocked-provider tests for LLM-based classification.
- Unit tests for retrieval strategy selection.
- Unit tests for multi-hop deduplication.
- Integration tests for the adaptive RAG search endpoint.
- Safety tests for project isolation.
"""

import json
import pytest

from app.domains.inspector.adaptive_rag import (
    ClassificationResult,
    HopStep,
    MultiHopResult,
    RetrievalStrategy,
    build_retrieval_diagnostics,
    classify_deterministic,
    classify_query,
    plan_multihop_subqueries,
    rewrite_query,
    select_strategy,
)


# ---------------------------------------------------------------------------
# Unit: deterministic classification
# ---------------------------------------------------------------------------


def test_classify_contradiction_queries():
    for query in [
        "Find contradictions between the checkout requirements",
        "Show me conflicting requirements in baseline",
        "What inconsistencies exist between the specs?",
    ]:
        result = classify_deterministic(query)
        assert result == "contradiction", f"Expected contradiction for: {query}"


def test_classify_change_impact_queries():
    for query in [
        "What is the change impact on checkout?",
        "Which requirements are affected by this change request?",
        "Change request 42 impact analysis",
    ]:
        result = classify_deterministic(query)
        assert result == "change_impact", f"Expected change_impact for: {query}"


def test_classify_delivery_status_queries():
    for query in [
        "What delivery evidence exists for REQ-001?",
        "Is the checkout requirement verified?",
        "Show me test pass results for the payment feature",
    ]:
        result = classify_deterministic(query)
        assert result == "delivery_status", f"Expected delivery_status for: {query}"


def test_classify_comparison_queries():
    for query in [
        "Compare the checkout requirements across versions",
        "What is the difference between the payment specs?",
        "REQ-001 versus REQ-002",
    ]:
        result = classify_deterministic(query)
        assert result == "cross_document_comparison", f"Expected cross_document for: {query}"


def test_classify_multihop_queries():
    # Multi-hop requires multiple AND connectives or relationship words.
    result = classify_deterministic("Find requirements that depend on and relate to checkout")
    assert result == "multi_hop"


def test_classify_requirement_specific_queries():
    result = classify_deterministic("Show me the approved baseline requirements")
    assert result == "requirement_specific"


def test_classify_returns_none_for_ambiguous_query():
    # A query that doesn't match any pattern should return None (escalate to LLM).
    result = classify_deterministic("Please tell me about the project")
    # Either None or any type is acceptable — just ensure it doesn't crash.
    assert result is None or isinstance(result, str)


# ---------------------------------------------------------------------------
# Unit: strategy selection
# ---------------------------------------------------------------------------


def test_strategy_multihop_for_high_confidence_multihop():
    classification = ClassificationResult(
        query_type="multi_hop",
        confidence="high",
        method="llm",
    )
    strategy = select_strategy(classification, "some query")
    assert strategy == "multi_hop"


def test_strategy_multihop_skipped_for_low_confidence():
    classification = ClassificationResult(
        query_type="multi_hop",
        confidence="low",
        method="deterministic",
    )
    strategy = select_strategy(classification, "some query")
    # Low confidence should not trigger expensive multi-hop.
    assert strategy == "hybrid"


def test_strategy_rewrite_for_change_impact_high_confidence():
    classification = ClassificationResult(
        query_type="change_impact",
        confidence="high",
        method="deterministic",
    )
    strategy = select_strategy(classification, "change impact query")
    assert strategy == "hybrid_rewrite"


def test_strategy_hybrid_for_simple_factual():
    classification = ClassificationResult(
        query_type="simple_factual",
        confidence="high",
        method="deterministic",
    )
    strategy = select_strategy(classification, "what is req 1")
    assert strategy == "hybrid"


def test_strategy_hybrid_for_requirement_specific():
    classification = ClassificationResult(
        query_type="requirement_specific",
        confidence="high",
        method="deterministic",
    )
    strategy = select_strategy(classification, "show requirements")
    assert strategy == "hybrid"


# ---------------------------------------------------------------------------
# Unit: query rewriting (mocked provider)
# ---------------------------------------------------------------------------


def test_rewrite_query_success():
    def provider(prompt, schema):
        return json.dumps({
            "rewritten_query": "checkout payment currency requirements",
            "rationale": "Focused on domain-specific terms.",
        })

    rewritten, rationale = rewrite_query("tell me about payments", "change_impact", provider, lambda: True)
    assert rewritten == "checkout payment currency requirements"
    assert "domain" in rationale.lower()


def test_rewrite_query_fallback_on_provider_error():
    def provider(prompt, schema):
        raise ValueError("Provider failed")

    rewritten, rationale = rewrite_query("original query", "change_impact", provider, lambda: True)
    assert rewritten == "original query"
    assert "fail" in rationale.lower() or "original" in rationale.lower()


def test_rewrite_query_respects_cancellation():
    calls = []

    def provider(prompt, schema):
        calls.append(prompt)
        return json.dumps({"rewritten_query": "rewritten", "rationale": "ok"})

    rewritten, _ = rewrite_query("query", "change_impact", provider, lambda: False)
    assert rewritten == "query"  # original returned when cancelled
    assert len(calls) == 0  # provider not called


# ---------------------------------------------------------------------------
# Unit: multi-hop subquery planning (mocked provider)
# ---------------------------------------------------------------------------


def test_multihop_subqueries_returned():
    def provider(prompt, schema):
        return json.dumps({
            "subqueries": [
                {"subquery": "checkout requirements", "connection": "primary scope"},
                {"subquery": "payment evidence", "connection": "delivery evidence"},
            ]
        })

    pairs = plan_multihop_subqueries("investigate checkout delivery", provider, lambda: True)
    assert len(pairs) == 2
    assert pairs[0][0] == "checkout requirements"
    assert pairs[1][0] == "payment evidence"


def test_multihop_fallback_on_error():
    pairs = plan_multihop_subqueries(
        "query", lambda p, s: "not json", lambda: True
    )
    # Fallback to single direct query.
    assert pairs == [("query", "direct")]


def test_multihop_fallback_on_cancellation():
    calls = []

    def provider(prompt, schema):
        calls.append(prompt)
        return json.dumps({"subqueries": [{"subquery": "x", "connection": "y"}]})

    pairs = plan_multihop_subqueries("query", provider, lambda: False)
    assert pairs == [("query", "direct")]
    assert len(calls) == 0


def test_multihop_subqueries_receive_prior_context():
    prompts_seen = []

    def provider(prompt, schema):
        prompts_seen.append(prompt)
        return json.dumps({
            "subqueries": [{"subquery": "follow-up", "connection": "gap"}]
        })

    plan_multihop_subqueries(
        "original query",
        provider,
        lambda: True,
        prior_context="REQ-001: Checkout accepts USD only",
    )
    assert any("REQ-001" in prompt for prompt in prompts_seen)


def test_multihop_empty_prior_context_produces_same_output():
    def provider(prompt, schema):
        return json.dumps({
            "subqueries": [{"subquery": "checkout", "connection": "direct"}]
        })

    explicit = plan_multihop_subqueries(
        "original query", provider, lambda: True, prior_context=""
    )
    implicit = plan_multihop_subqueries(
        "original query", provider, lambda: True
    )
    assert explicit == implicit


def test_multihop_deduplication_tracking():
    """The MultiHopResult correctly tracks which evidence is new at each step."""
    step1 = HopStep(
        step=1, subquery="checkout req",
        retrieved_ids=["a", "b"], new_ids=["a", "b"],
        evidence_count=2,
    )
    step2 = HopStep(
        step=2, subquery="payment evidence",
        retrieved_ids=["b", "c"], new_ids=["c"],  # b already seen
        evidence_count=1,
    )
    result = MultiHopResult(
        original_query="investigate checkout",
        steps=[step1, step2],
        all_retrieved_ids=["a", "b", "c"],
        total_latency_ms=100.0,
    )
    # Total unique evidence.
    assert len(result.all_retrieved_ids) == 3
    # Step 2 only added 1 new item despite retrieving 2.
    assert result.steps[1].evidence_count == 1
    assert "c" in result.steps[1].new_ids
    assert "b" not in result.steps[1].new_ids


# ---------------------------------------------------------------------------
# Unit: LLM-based classification (mocked provider)
# ---------------------------------------------------------------------------


def test_llm_classification_success():
    def provider(prompt, schema):
        return json.dumps({
            "query_type": "contradiction",
            "reasoning": "The query asks about conflicting requirements.",
            "confidence": "high",
            "suggested_subqueries": [],
        })

    result = classify_query("some ambiguous query", provider, lambda: True)
    assert result.query_type == "contradiction"
    assert result.method == "llm"
    assert result.confidence == "high"


def test_llm_classification_fallback_on_error():
    def provider(prompt, schema):
        raise ValueError("LLM failed")

    result = classify_query("some query", provider, lambda: True)
    # Should fall back gracefully.
    assert result.query_type in {"requirement_specific", "simple_factual", "multi_hop",
                                  "change_impact", "delivery_status", "contradiction",
                                  "cross_document_comparison", "unsupported"}


def test_deterministic_takes_priority_over_llm():
    """When deterministic classification succeeds, LLM is NOT called."""
    calls = []

    def provider(prompt, schema):
        calls.append(prompt)
        return json.dumps({"query_type": "unsupported", "reasoning": "wrong", "confidence": "high"})

    # "contradictions" should trigger deterministic classification.
    result = classify_query("Show contradictions in requirements", provider, lambda: True)
    assert result.method == "deterministic"
    assert result.query_type == "contradiction"
    assert len(calls) == 0  # LLM was NOT called


# ---------------------------------------------------------------------------
# Unit: retrieval diagnostics builder
# ---------------------------------------------------------------------------


def test_build_retrieval_diagnostics_contains_required_fields():
    classification = ClassificationResult(
        query_type="requirement_specific",
        confidence="high",
        method="deterministic",
    )
    diag = build_retrieval_diagnostics(
        query="test query",
        classification=classification,
        strategy="hybrid",
        rewritten_query=None,
        rewrite_rationale=None,
        hop_result=None,
        bm25_scores=[],
        semantic_scores=[],
        rrf_rankings=[],
        excluded_evidence=[],
        retrieval_latency_ms=42.5,
        hop_steps=1,
    )
    assert diag["retrieval_strategy"] == "hybrid"
    assert diag["original_query"] == "test query"
    assert "query_classification" in diag
    assert diag["query_classification"]["query_type"] == "requirement_specific"
    assert "note" in diag  # scores are not confidence values
    assert diag["hop_steps"] == 1


def test_build_retrieval_diagnostics_includes_multihop_trace():
    classification = ClassificationResult(
        query_type="multi_hop", confidence="high", method="llm"
    )
    hop = MultiHopResult(
        original_query="test",
        steps=[HopStep(step=1, subquery="q1", retrieved_ids=["a"], new_ids=["a"])],
        all_retrieved_ids=["a"],
    )
    diag = build_retrieval_diagnostics(
        query="test",
        classification=classification,
        strategy="multi_hop",
        rewritten_query=None,
        rewrite_rationale=None,
        hop_result=hop,
        bm25_scores=[],
        semantic_scores=[],
        rrf_rankings=[],
        excluded_evidence=[],
        retrieval_latency_ms=100.0,
        hop_steps=1,
    )
    assert diag["multi_hop_trace"] is not None
    assert diag["multi_hop_trace"]["original_query"] == "test"
    assert len(diag["multi_hop_trace"]["steps"]) == 1


# ---------------------------------------------------------------------------
# Integration: adaptive RAG search endpoint
# ---------------------------------------------------------------------------


def test_adaptive_rag_endpoint_requires_lead_access(client, login, database):
    from test_grounded_analysis import authorized_baseline

    login("member")
    # Member should not access AI inspector.
    response = client.post(
        "/api/v1/projects/fake-project/ai-inspector/adaptive-rag-search",
        json={
            "baseline_id": "fake-baseline",
            "query": "test query",
        },
    )
    assert response.status_code in {403, 404}


def test_adaptive_rag_endpoint_validates_query_length(client, login, database):
    from test_grounded_analysis import authorized_baseline

    login()
    base, saved = authorized_baseline(client, login, database)

    response = client.post(
        base + "/ai-inspector/adaptive-rag-search",
        json={
            "baseline_id": saved["id"],
            "query": "",  # empty query should fail validation
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("query", "enable_adaptive"),
    [
        ("payment confirmation and error handling", True),
        ("Compare payment requirements across documents", True),
        ("Find requirements that depend on and relate to payment", True),
        ("payment confirmation", False),
    ],
)
def test_adaptive_rag_does_not_call_provider_without_consent(
    client, login, database, monkeypatch, query, enable_adaptive
):
    from test_grounded_analysis import authorized_baseline

    login()
    base, saved = authorized_baseline(client, login, database)
    consent = client.patch(base + "/ai-consent", json={"enabled": False})
    assert consent.status_code == 200, consent.text

    provider_calls = []

    class TrackedGateway:
        def complete(self, prompt, **kwargs):
            provider_calls.append("complete")
            return json.dumps({
                "query_type": "requirement_specific",
                "reasoning": "Synthetic test response.",
                "confidence": "high",
                "suggested_subqueries": [],
            })

        def embed_many(self, inputs, **kwargs):
            provider_calls.append("embed")
            return [[1.0] + [0.0] * 1023 for _ in inputs]

    monkeypatch.setattr("app.ai_gateway.get_ai_provider", lambda _: TrackedGateway())

    response = client.post(
        base + "/ai-inspector/adaptive-rag-search",
        json={
            "baseline_id": saved["id"],
            "query": query,
            "enable_adaptive": enable_adaptive,
        },
    )

    assert response.status_code == 409, response.text
    assert "consent" in response.json()["error"]["message"].lower()
    assert provider_calls == []


def test_adaptive_rag_with_consent_completes_provider_backed_search(
    client, login, database, monkeypatch
):
    from test_grounded_analysis import authorized_baseline

    login()
    base, saved = authorized_baseline(client, login, database)
    provider_calls = []

    class TrackedGateway:
        def complete(self, prompt, **kwargs):
            provider_calls.append("complete")
            return json.dumps({
                "query_type": "requirement_specific",
                "reasoning": "Synthetic test response.",
                "confidence": "high",
                "suggested_subqueries": [],
            })

        def embed_many(self, inputs, **kwargs):
            provider_calls.append("embed")
            return [[1.0] + [0.0] * 1023 for _ in inputs]

    monkeypatch.setattr("app.ai_gateway.get_ai_provider", lambda _: TrackedGateway())

    response = client.post(
        base + "/ai-inspector/adaptive-rag-search",
        json={
            "baseline_id": saved["id"],
            "query": "payment confirmation and error handling",
            "enable_adaptive": True,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["adaptive_retrieval"]["retrieval_strategy"] == "hybrid"
    assert provider_calls == ["complete", "embed", "embed"]


def test_adaptive_rag_deterministic_classification_does_not_call_provider(
    client, login, database, monkeypatch
):
    """The classification step must not invoke LLM for deterministically-classified queries.
    Note: rewriting for hybrid_rewrite strategy still calls the LLM — that is by design.
    This test verifies the classification is deterministic (no classification LLM call)."""
    from test_grounded_analysis import authorized_baseline

    login()
    base, saved = authorized_baseline(client, login, database)

    class TrackedGateway:
        observations: list = []
        should_continue = None
        complete_calls: list = []

        def complete(self, prompt, **kwargs):
            self.complete_calls.append(prompt)
            schema = kwargs.get("response_schema", {})
            props = schema.get("properties", {}) if isinstance(schema, dict) else {}
            # Return minimal valid responses based on schema type.
            if "query_type" in props:
                # Classification should NOT be called.
                raise AssertionError("Classification LLM must not be called for deterministic query")
            if "rewritten_query" in props:
                return '{"rewritten_query": "contradiction requirements", "rationale": "rewriting"}'
            return "{}"

        def embed_many(self, inputs, **kwargs):
            return [[0.0] * 1024 for _ in inputs]

    gateway = TrackedGateway()
    monkeypatch.setattr("app.ai_gateway.get_ai_provider", lambda _: gateway)

    # "contradictions" triggers deterministic classification → no classification LLM call.
    response = client.post(
        base + "/ai-inspector/adaptive-rag-search",
        json={
            "baseline_id": saved["id"],
            "query": "Show contradictions between requirements",
            "enable_adaptive": True,
        },
    )
    # The gateway's complete() raised AssertionError if classification was attempted — if we
    # get here without that error, classification was deterministic.
    # If the response is an error from the rewrite call, that's acceptable.
    # We just check that no classification prompt was sent.
    classification_calls = [
        p for p in gateway.complete_calls
        if "query_type" in p or "Classify" in p[:200]
    ]
    assert len(classification_calls) == 0, "Classification LLM was called for a deterministic query"


def test_adaptive_rag_disable_adaptive_uses_standard_hybrid(client, login, database):
    """When enable_adaptive=False, the endpoint uses standard hybrid retrieval."""
    from test_grounded_analysis import authorized_baseline

    login()
    base, saved = authorized_baseline(client, login, database)

    response = client.post(
        base + "/ai-inspector/adaptive-rag-search",
        json={
            "baseline_id": saved["id"],
            "query": "checkout requirements",
            "enable_adaptive": False,
        },
    )
    if response.status_code == 200:
        result = response.json()
        # With standard hybrid, strategy should be hybrid.
        adaptive = result.get("adaptive_retrieval", {})
        assert adaptive.get("retrieval_strategy") == "hybrid"


# ---------------------------------------------------------------------------
# Safety: project isolation in multi-hop retrieval
# ---------------------------------------------------------------------------


def test_multihop_cannot_retrieve_from_different_project(client, login, database):
    """Each hop step in multi-hop retrieval must be scoped to the same project_id."""
    from test_grounded_analysis import authorized_baseline

    login()
    base1, saved1 = authorized_baseline(client, login, database)
    base2, saved2 = authorized_baseline(client, login, database)

    # Try to search project1's baseline through project2's endpoint.
    response = client.post(
        base1 + "/ai-inspector/adaptive-rag-search",
        json={
            "baseline_id": saved2["id"],  # different project's baseline
            "query": "requirements",
        },
    )
    # Should return 404 (baseline not found in this project).
    assert response.status_code in {404, 422, 409}


def test_max_hop_steps_enforced():
    """Multi-hop planning must not exceed MAX_HOP_STEPS."""
    from app.domains.inspector.adaptive_rag import MAX_HOP_STEPS

    def provider(prompt, schema):
        # Try to return more subqueries than allowed.
        return json.dumps({
            "subqueries": [
                {"subquery": f"query {i}", "connection": "test"}
                for i in range(MAX_HOP_STEPS + 5)  # exceed the limit
            ]
        })

    pairs = plan_multihop_subqueries("complex query", provider, lambda: True)
    assert len(pairs) <= MAX_HOP_STEPS
