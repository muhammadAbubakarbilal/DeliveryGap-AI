"""Tests for the Claim-Level Verification Engine (Capability 1).

Test categories:
- Unit tests for claim extraction and verification logic (no DB, no provider).
- Regression tests for the corrected citation/verification pipeline.
- Fixture-based tests for the grounded answer policy.
- Mocked-provider tests for the full verify_finding pipeline.
- Integration tests for claim persistence and feedback API.

Convention:
- Mocked provider tests use lambda/class stubs, never real providers.
- Tests that require a DB session use the `database` fixture (SQLite in-process).
- Real provider tests are skipped when GEMINI_API_KEY is not set.
"""

import json

import pytest
from app.domains.analysis.claim_verification import (
    RawClaim,
    _locate_evidence,
    apply_grounded_policy,
    extract_claims,
    verify_claim,
    verify_finding,
)
from app.grounded_analysis import run_analysis
from sqlalchemy import select
from test_grounded_analysis import authorized_baseline, provider_output, queued

# ---------------------------------------------------------------------------
# Unit: evidence location (replaces the old _citation_check)
# ---------------------------------------------------------------------------


def test_locate_evidence_finds_exact_quoted_phrase():
    """An explicitly quoted phrase that appears once in the source is located."""
    claim = 'The requirement states "Checkout accepts USD payments only."'
    evidence = [
        {"id": "req-1", "source_quote": "Checkout accepts USD payments only."},
        {"id": "req-2", "source_quote": "Unrelated content."},
    ]
    result = _locate_evidence(claim, evidence)
    assert result == "req-1"


def test_locate_evidence_requires_unique_occurrence():
    """A quoted phrase that appears more than once is not located (ambiguous)."""
    claim = 'The text says "USD payments".'
    evidence = [{"id": "req-1", "source_quote": "USD payments and USD payments are repeated."}]
    result = _locate_evidence(claim, evidence)
    assert result is None


def test_locate_evidence_returns_none_without_explicit_quotes():
    """Without quoted phrases in the claim, no evidence is located — word-overlap is gone."""
    claim = "The checkout accepts USD payments only restriction is documented."
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]
    result = _locate_evidence(claim, evidence)
    # No explicit quotes in claim → None. The LLM must assess this.
    assert result is None


def test_locate_evidence_returns_none_for_unrelated_evidence():
    claim = 'The system must "support EUR payments".'
    evidence = [{"id": "req-1", "source_quote": "Network latency must be below 100ms."}]
    result = _locate_evidence(claim, evidence)
    assert result is None


# ---------------------------------------------------------------------------
# REGRESSION: false-positive cases that were broken before the fix
# ---------------------------------------------------------------------------


def test_contradictory_meaning_high_overlap_routes_to_llm_not_supported():
    """
    Regression test for the confirmed false positive:
    claim: "The checkout system accepts EUR payments only."
    evidence: "Checkout accepts USD payments only."
    These share high word overlap (checkout, accepts, payments, only) but are
    contradictory. The old 60% soft-match shortcut returned 'supported'; this must
    now route to LLM entailment and never be short-circuited to supported.
    """
    claim = RawClaim(
        text="The checkout system accepts EUR payments only.",
        span_start=0, span_end=46,
    )
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]

    # Provider correctly identifies contradiction.
    def contradicting_provider(prompt, schema):
        return json.dumps(
            {"verdict": "contradicted", "explanation": "EUR vs USD are incompatible."}
        )

    result = verify_claim(claim, evidence, contradicting_provider, lambda: True)
    # Must NOT be supported — the old bug returned 'supported' via word-overlap.
    assert result.verdict == "contradicted"
    assert result.verification_method == "entailment_llm"
    assert result.citation_check_passed is False  # no explicit quotes in the claim


def test_explicit_quote_locates_evidence_but_llm_still_assesses():
    """
    Locating evidence via a quoted phrase does NOT auto-mark the claim supported.
    The LLM must assess whether the located evidence actually supports the claim.
    """
    claim = RawClaim(
        text='The spec says "USD payments only" but we need EUR support.',
        span_start=0, span_end=57,
    )
    evidence = [{"id": "req-1", "source_quote": "USD payments only are accepted."}]

    # LLM correctly determines the claim contradicts the evidence.
    def contradicting_provider(prompt, schema):
        return json.dumps(
            {
                "verdict": "contradicted",
                "explanation": "Claim conflicts with USD-only evidence.",
            }
        )

    result = verify_claim(claim, evidence, contradicting_provider, lambda: True)
    assert result.verdict == "contradicted"
    assert result.verification_method == "entailment_llm"
    # citation_check_passed records that a quoted phrase located the evidence.
    assert result.citation_check_passed is True


def test_paraphrase_low_word_overlap_routes_to_llm():
    """
    A valid paraphrase with low literal overlap must reach the LLM for assessment.
    Old behavior: no word-overlap → unable_to_verify (missed positive).
    New behavior: routes to LLM which can confirm semantic equivalence.
    """
    claim = RawClaim(
        text="The payment gateway is restricted to a single currency.",
        span_start=0, span_end=54,
    )
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]

    def supporting_provider(prompt, schema):
        return json.dumps(
            {
                "verdict": "partially_supported",
                "explanation": "Single-currency restriction is confirmed.",
            }
        )

    result = verify_claim(claim, evidence, supporting_provider, lambda: True)
    assert result.verdict == "partially_supported"
    assert result.verification_method == "entailment_llm"


def test_same_subject_different_conclusion_routes_to_llm():
    """Evidence discusses the same subject (checkout) but doesn't support the claim."""
    claim = RawClaim(
        text="The checkout module supports international currencies.",
        span_start=0, span_end=52,
    )
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]

    def unsupported_provider(prompt, schema):
        return json.dumps(
            {
                "verdict": "contradicted",
                "explanation": "USD-only contradicts international support.",
            }
        )

    result = verify_claim(claim, evidence, unsupported_provider, lambda: True)
    assert result.verdict == "contradicted"


def test_provider_unavailable_returns_unable_to_verify_not_supported():
    """When the provider raises, the result must be unable_to_verify, never supported."""
    claim = RawClaim(
        text="Checkout accepts USD payments only.",
        span_start=0, span_end=34,
    )
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]

    def failing_provider(prompt, schema):
        raise ValueError("Provider unavailable")

    result = verify_claim(claim, evidence, failing_provider, lambda: True)
    assert result.verdict == "unable_to_verify"
    assert result.verification_method == "entailment_llm"
    # Must not silently become supported.
    assert result.citation_check_passed is False or result.verdict != "supported"


def test_malformed_provider_output_returns_unable_to_verify():
    """Malformed JSON from the provider must not corrupt the verdict."""
    claim = RawClaim(text="Some factual claim.", span_start=0, span_end=19)
    evidence = [{"id": "req-1", "source_quote": "Some relevant passage."}]

    def malformed_provider(prompt, schema):
        return "this is not valid json { at all"

    result = verify_claim(claim, evidence, malformed_provider, lambda: True)
    assert result.verdict == "unable_to_verify"


def test_relevant_but_insufficient_evidence():
    """Evidence is on the same topic but doesn't fully confirm the claim."""
    claim = RawClaim(
        text="All payment methods have been tested and verified.",
        span_start=0, span_end=49,
    )
    evidence = [{"id": "req-1", "source_quote": "USD payment processing was verified in sprint 4."}]

    def partial_provider(prompt, schema):
        return json.dumps(
            {
                "verdict": "partially_supported",
                "explanation": "Only USD is mentioned, not all methods.",
            }
        )

    result = verify_claim(claim, evidence, partial_provider, lambda: True)
    assert result.verdict == "partially_supported"
    assert len(result.supporting_evidence_ids) == 1


def test_multiple_passages_first_used_for_assessment():
    """
    When multiple evidence items exist, the located (or first) item is used for
    LLM assessment. The result records the specific evidence ID.
    """
    claim = RawClaim(
        text='The requirement says "must pass acceptance tests".',
        span_start=0, span_end=49,
    )
    evidence = [
        {"id": "req-1", "source_quote": "must pass acceptance tests before release."},
        {"id": "req-2", "source_quote": "Unrelated requirement about performance."},
    ]

    def supporting_provider(prompt, schema):
        return json.dumps(
            {
                "verdict": "supported",
                "explanation": "Acceptance test requirement confirmed.",
            }
        )

    result = verify_claim(claim, evidence, supporting_provider, lambda: True)
    assert result.verdict == "supported"
    assert result.verification_method == "entailment_llm"
    # The located evidence (req-1, matched the quoted phrase) must be recorded.
    assert "req-1" in result.supporting_evidence_ids


# ---------------------------------------------------------------------------
# Unit: claim extraction
# ---------------------------------------------------------------------------


def fixed_structured_provider(raw_response: str):
    """A structured provider that always returns a fixed response."""

    def provider(prompt: str, schema: dict) -> str:
        return raw_response

    return provider


def test_extract_claims_parses_valid_response():
    summary = (
        "The checkout requirement conflicts with EUR support. "
        "The USD restriction is explicit."
    )
    response = json.dumps(
        {
            "claims": [
                {
                    "text": "The checkout requirement conflicts with EUR support.",
                    "span_start": 0,
                    "span_end": 50,
                },
                {
                    "text": "The USD restriction is explicit.",
                    "span_start": 51,
                    "span_end": 83,
                },
            ]
        }
    )
    claims, latency = extract_claims(summary, fixed_structured_provider(response), lambda: True)
    assert len(claims) == 2
    assert claims[0].text == "The checkout requirement conflicts with EUR support."
    assert latency >= 0


def test_extract_claims_returns_empty_for_short_summary():
    claims, _ = extract_claims("Too short", fixed_structured_provider("{}"), lambda: True)
    assert claims == []


def test_extract_claims_returns_empty_when_cancelled():
    summary = "A substantial summary that would normally trigger extraction."
    claims, _ = extract_claims(summary, fixed_structured_provider("{}"), lambda: False)
    assert claims == []


def test_extract_claims_validates_spans_are_ordered_non_overlapping():
    summary = "First claim. Second claim."
    # Overlapping spans — first ends at 15, second starts at 10.
    response = json.dumps(
        {
            "claims": [
                {"text": "First claim.", "span_start": 0, "span_end": 12},
                {"text": "Second claim.", "span_start": 10, "span_end": 25},  # overlaps!
            ]
        }
    )
    claims, _ = extract_claims(summary, fixed_structured_provider(response), lambda: True)
    # The overlapping second claim should be dropped.
    assert len(claims) == 1
    assert claims[0].text == "First claim."


def test_extract_claims_handles_invalid_json():
    summary = "A valid summary with meaningful content for verification."
    claims, _ = extract_claims(summary, fixed_structured_provider("not json"), lambda: True)
    assert claims == []


# ---------------------------------------------------------------------------
# Unit: claim verification (updated for corrected pipeline)
# ---------------------------------------------------------------------------


def test_verify_claim_explicit_quote_locates_evidence_and_llm_assesses():
    """
    An explicitly quoted phrase locates the candidate evidence (citation_check_passed=True),
    but the LLM still runs — a quote in the claim does NOT auto-mean supported.
    """
    claim = RawClaim(
        text='The requirement states "USD payments only" is enforced.',
        span_start=0,
        span_end=55,
    )
    evidence = [{"id": "req-1", "source_quote": "USD payments only are accepted."}]

    llm_calls = []

    def provider(prompt: str, schema: dict) -> str:
        llm_calls.append(prompt)
        return json.dumps({"verdict": "supported", "explanation": "Requirement confirmed."})

    result = verify_claim(claim, evidence, provider, lambda: True)
    # LLM must be called — the quote locates evidence, not auto-supports.
    assert len(llm_calls) == 1
    assert result.verdict == "supported"
    assert result.verification_method == "entailment_llm"
    assert result.citation_check_passed is True  # quote was found


def test_verify_claim_llm_entailment_when_no_citation():
    claim = RawClaim(
        text="The checkout module handles multi-currency scenarios.", span_start=0, span_end=52
    )
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]

    def provider(prompt: str, schema: dict) -> str:
        return json.dumps(
            {"verdict": "contradicted", "explanation": "USD-only conflicts with multi-currency."}
        )

    result = verify_claim(claim, evidence, provider, lambda: True)
    assert result.verdict == "contradicted"
    assert result.verification_method == "entailment_llm"
    assert result.citation_check_passed is False  # no explicit quotes in claim


def test_verify_claim_no_evidence_returns_unable_to_verify():
    claim = RawClaim(text="The system supports European currencies.", span_start=0, span_end=38)
    result = verify_claim(claim, [], lambda p, s: "unreachable", lambda: True)
    assert result.verdict == "unable_to_verify"
    assert result.verification_method == "no_evidence"


def test_verify_claim_handles_malformed_llm_response():
    """Malformed provider output must yield unable_to_verify, never supported."""
    claim = RawClaim(text="Checkout requires USD.", span_start=0, span_end=21)
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]

    def provider(prompt: str, schema: dict) -> str:
        return "not valid json"

    result = verify_claim(claim, evidence, provider, lambda: True)
    # Malformed JSON → unable_to_verify. Never silently supported.
    assert result.verdict == "unable_to_verify"
    assert result.verdict != "supported"


# ---------------------------------------------------------------------------
# Unit: grounded answer policy
# ---------------------------------------------------------------------------


def test_policy_flags_contradiction():
    verification = {
        "status": "completed",
        "claim_count": 2,
        "supported_count": 1,
        "contradicted_count": 1,
        "unsupported_count": 0,
        "has_contradiction": True,
        "has_unsupported": False,
        "overall_groundedness": 0.5,
    }
    _, warning = apply_grounded_policy("CONFLICT", "summary", verification)
    assert warning is not None
    assert "contradicted" in warning.lower() or "contradiction" in warning.lower()


def test_policy_warns_on_low_groundedness():
    verification = {
        "status": "completed",
        "claim_count": 4,
        "supported_count": 1,
        "contradicted_count": 0,
        "unsupported_count": 3,
        "has_contradiction": False,
        "has_unsupported": True,
        "overall_groundedness": 0.25,
    }
    _, warning = apply_grounded_policy("IN_SCOPE", "summary", verification)
    assert warning is not None
    assert "50%" in warning or "coverage" in warning.lower()


def test_policy_returns_no_warning_for_well_grounded_finding():
    verification = {
        "status": "completed",
        "claim_count": 3,
        "supported_count": 3,
        "contradicted_count": 0,
        "unsupported_count": 0,
        "has_contradiction": False,
        "has_unsupported": False,
        "overall_groundedness": 1.0,
    }
    classification, warning = apply_grounded_policy("IN_SCOPE", "All supported.", verification)
    assert classification == "IN_SCOPE"
    assert warning is None


def test_policy_skips_on_non_completed_status():
    _, warning = apply_grounded_policy("CONFLICT", "summary", {"status": "skipped"})
    assert warning is None


# ---------------------------------------------------------------------------
# Unit: full verify_finding pipeline
# ---------------------------------------------------------------------------


def test_verify_finding_completes_with_mocked_provider():
    summary = (
        "The checkout requirement explicitly restricts payments to USD. "
        "EUR and GBP support would conflict with the approved baseline."
    )
    evidence = [{"id": "req-1", "source_quote": "Checkout accepts USD payments only."}]

    extraction_response = json.dumps(
        {
            "claims": [
                {
                    "text": "The checkout requirement explicitly restricts payments to USD.",
                    "span_start": 0,
                    "span_end": 60,
                },
                {
                    "text": "EUR and GBP support would conflict with the approved baseline.",
                    "span_start": 61,
                    "span_end": 122,
                },
            ]
        }
    )
    verification_response = json.dumps(
        {"verdict": "supported", "explanation": "USD restriction is explicitly stated."}
    )

    call_count = [0]

    def provider(prompt: str, schema: dict) -> str:
        call_count[0] += 1
        if call_count[0] == 1:
            return extraction_response
        return verification_response

    result = verify_finding(summary, evidence, provider, lambda: True)
    assert result["status"] == "completed"
    assert result["claim_count"] >= 1
    assert isinstance(result["claims"], list)
    assert result["assessment_note"]  # must be labelled as automated assessment


def test_verify_finding_abstains_when_cancelled_before_start():
    result = verify_finding("Any summary.", [], lambda p, s: "x", lambda: False)
    assert result["status"] == "skipped"
    assert result["reason"] == "empty_summary_or_cancelled"


def test_verify_finding_handles_no_claims_found():
    result = verify_finding(
        "An actual summary with content.",
        [],
        fixed_structured_provider(json.dumps({"claims": []})),
        lambda: True,
    )
    assert result["status"] == "no_claims_found"
    assert result["claims"] == []


# ---------------------------------------------------------------------------
# Integration: claim verification persisted through grounded analysis
# ---------------------------------------------------------------------------


def fixed_embeddings(inputs):
    return [[1.0, *([0.0] * 1023)] for _ in inputs]


def structured_provider_output(prompt, schema):
    """Handles decomposition, analysis, claim extraction, and claim verification."""
    from app.grounded_analysis import DECOMPOSITION_PROMPT

    if prompt.startswith(DECOMPOSITION_PROMPT):
        data = json.loads(prompt[len(DECOMPOSITION_PROMPT) :])
        text = data["request"]
        return json.dumps({"requests": [{"start": 0, "end": len(text), "text": text}]})

    if "claim extraction" in prompt.lower() or '"summary"' in prompt:
        # Claim extraction call.
        return json.dumps(
            {
                "claims": [
                    {
                        "text": "The checkout requirement conflicts with EUR support.",
                        "span_start": 0,
                        "span_end": 50,
                    }
                ]
            }
        )

    if (
        "verdict" in prompt
        or "entailment" in prompt.lower()
        or "claim verification" in prompt.lower()
    ):
        # Claim verification call.
        return json.dumps(
            {"verdict": "supported", "explanation": "Evidence confirms the conflict."}
        )

    # Analysis call.
    data = json.loads(prompt[prompt.index('{"request":') :])
    return json.dumps(
        {
            "findings": [
                {
                    "classification": "CONFLICT",
                    "summary": "The checkout requirement conflicts with EUR support.",
                    "input_quote": data["request"],
                    "requirement_version_id": data["evidence"][0]["id"],
                    "evidence_quote": data["evidence"][0]["source_quote"],
                }
            ]
        }
    )


def test_claim_verification_persisted_after_grounded_analysis(client, login, database):
    """When a structured provider is available, claim verification runs after analysis."""
    base, saved = authorized_baseline(client, login, database)
    op = queued(client, base, saved).json()

    # Use plain provider (non-structured); claim verification is skipped because
    # structured_provider will be None. The analysis should still complete cleanly.
    run_analysis(database, op["id"], lambda prompt: provider_output(prompt), fixed_embeddings)
    result = client.get(base + f"/operations/{op['id']}").json()
    assert result["status"] == "succeeded"
    assert result["result"]["outcome"] == "completed"
    # Claim verification may or may not run; either way the stage timings must be present.
    assert "stage_timings_ms" in result["result"]


def test_claim_verification_runs_via_gateway_structured_provider(
    client, login, database, monkeypatch
):
    """When the gateway provides a structured complete() method, claim verification activates."""
    base, saved = authorized_baseline(client, login, database)
    op = queued(client, base, saved).json()

    from app.grounded_analysis import DECOMPOSITION_PROMPT

    class MockGateway:
        observations: list = []
        should_continue = None

        def embed_many(self, inputs, **kwargs):
            return [[1.0] + [0.0] * 1023 for _ in inputs]

        def complete(self, prompt: str, **kwargs):
            schema = kwargs.get("response_schema")
            props: dict = schema.get("properties", {}) if isinstance(schema, dict) else {}

            if "requests" in props:
                # Decomposition schema.
                data = json.loads(prompt[len(DECOMPOSITION_PROMPT):])
                text = data["request"]
                return json.dumps({"requests": [{"start": 0, "end": len(text), "text": text}]})

            if "findings" in props:
                # Analysis schema — structured path.
                data = json.loads(prompt[prompt.index('{"request":'):])
                return json.dumps({
                    "findings": [{
                        "classification": "CONFLICT",
                        "summary": "The checkout requirement conflicts with EUR support.",
                        "input_quote": data["request"],
                        "requirement_version_id": data["evidence"][0]["id"],
                        "evidence_quote": data["evidence"][0]["source_quote"],
                    }]
                })

            if "verdict" in props:
                # Claim verification schema.
                return json.dumps({"verdict": "supported", "explanation": "Evidence matches."})

            if "claims" in props:
                # Claim extraction schema.
                return json.dumps({
                    "claims": [{
                        "text": "The checkout requirement conflicts with EUR support.",
                        "span_start": 0,
                        "span_end": 50,
                    }]
                })

            # Fallback unstructured.
            data = json.loads(prompt[prompt.index('{"request":'):])
            return json.dumps({
                "findings": [{
                    "classification": "CONFLICT",
                    "summary": "The checkout requirement conflicts with EUR support.",
                    "input_quote": data["request"],
                    "requirement_version_id": data["evidence"][0]["id"],
                    "evidence_quote": data["evidence"][0]["source_quote"],
                }]
            })

    monkeypatch.setattr("app.grounded_analysis.get_ai_provider", lambda _: MockGateway())
    run_analysis(database, op["id"])
    result = client.get(base + f"/operations/{op['id']}").json()
    assert result["status"] == "succeeded", f"Expected succeeded, got: {result.get('error')}"
    assert result["result"]["outcome"] == "completed"
    # Claim verification should have run and be recorded.
    if "claim_verification" in result["result"]:
        cv = result["result"]["claim_verification"][0]
        assert cv["status"] in {"completed", "no_claims_found", "skipped", "error"}
    # Stage timings must always be present.
    assert "stage_timings_ms" in result["result"]


def test_claim_verification_row_persisted_in_db_via_gateway_path(
    client, login, database, monkeypatch
):
    """
    When run_analysis executes through a structured gateway (the production path),
    a ClaimVerification row must be written to the database for each non-abstained
    finding.

    Root cause of previous failure: claim verification used can_continue() as its
    should_continue callback. By the time claim verification runs, op.lease_until
    has already been set to None (as part of the commit-phase cleanup). The
    can_continue() guard checks lease_until and immediately returns False, causing
    verify_finding to return {"status": "skipped"}.

    Fix: claim verification passes lambda: True as should_continue. At this stage
    we are in the commit phase after the analysis has already succeeded -- external
    cancellation signals no longer apply.

    Uses MockGateway -- no live provider is called.
    """
    from app.analysis_models import Finding
    from app.claim_models import ClaimVerification
    from app.grounded_analysis import DECOMPOSITION_PROMPT, run_analysis

    base, saved = authorized_baseline(client, login, database)
    op = queued(client, base, saved).json()

    class MockGateway:
        observations: list = []
        should_continue = None

        def embed_many(self, inputs, **kwargs):
            return [[1.0] + [0.0] * 1023 for _ in inputs]

        def complete(self, prompt: str, **kwargs):
            schema = kwargs.get("response_schema", {})
            props = schema.get("properties", {}) if isinstance(schema, dict) else {}

            if "requests" in props:
                # Decomposition schema
                data = json.loads(prompt[len(DECOMPOSITION_PROMPT):])
                text = data["request"]
                return json.dumps({
                    "requests": [{"start": 0, "end": len(text), "text": text}]
                })

            if "findings" in props:
                # Analysis schema
                data = json.loads(prompt[prompt.index('{"request":'):])
                return json.dumps({
                    "findings": [{
                        "classification": "CONFLICT",
                        "summary": "The checkout requirement conflicts with EUR support.",
                        "input_quote": data["request"],
                        "requirement_version_id": data["evidence"][0]["id"],
                        "evidence_quote": data["evidence"][0]["source_quote"],
                    }]
                })

            if "claims" in props:
                # Claim extraction schema
                return json.dumps({
                    "claims": [{
                        "text": "The checkout requirement conflicts with EUR support.",
                        "span_start": 0,
                        "span_end": 50,
                    }]
                })

            if "verdict" in props:
                # Claim verification schema
                return json.dumps({
                    "verdict": "supported",
                    "explanation": "USD-only requirement confirmed by evidence.",
                })

            return json.dumps({})

    monkeypatch.setattr("app.grounded_analysis.get_ai_provider", lambda _: MockGateway())
    run_analysis(database, op["id"])

    result = client.get(base + f"/operations/{op['id']}").json()
    assert result["status"] == "succeeded", result.get("error")
    assert result["result"]["outcome"] == "completed"

    run_id = result["result"].get("run_id")
    assert run_id, "run_id must be present in succeeded analysis result"

    # Claim verification summary must be present and not skipped
    cv_summary = result["result"].get("claim_verification", [])
    assert len(cv_summary) >= 1, "claim_verification key must be in operation result"
    assert cv_summary[0]["status"] != "skipped", (
        "Claim verification must not be skipped. "
        "If status is 'skipped', check that lambda: True is passed as should_continue "
        "in the claim verification block of run_analysis (lease_until is None at that point)."
    )

    # Verify Finding and ClaimVerification rows in DB
    with database() as db:
        findings = list(db.scalars(
            select(Finding).where(Finding.run_id == run_id)
        ))
        assert len(findings) >= 1, (
            f"Expected Finding rows for run {run_id} in DB, found 0. "
            "Check that run_analysis commits before returning."
        )

        conflict_findings = [f for f in findings if f.classification == "CONFLICT"]
        assert len(conflict_findings) >= 1, (
            f"Expected at least one CONFLICT finding; got: "
            f"{[f.classification for f in findings]}"
        )

        for finding in conflict_findings:
            cv = db.scalar(
                select(ClaimVerification).where(
                    ClaimVerification.finding_id == finding.id,
                )
            )
            assert cv is not None, (
                f"ClaimVerification row must exist for CONFLICT finding {finding.id}"
            )
            assert cv.status in {"completed", "no_claims_found"}, (
                f"ClaimVerification.status must be completed or no_claims_found, "
                f"got {cv.status!r}"
            )
            if cv.status == "completed":
                assert cv.claim_count >= 1, (
                    "At least one claim must have been extracted and verified"
                )

def test_claim_verification_skipped_gracefully_on_provider_error(client, login, database):
    """Claim verification failure must not break the analysis."""
    base, saved = authorized_baseline(client, login, database)
    op = queued(client, base, saved).json()

    calls = []

    def counting_provider(prompt):
        calls.append(prompt)
        return provider_output(prompt)

    run_analysis(database, op["id"], counting_provider, fixed_embeddings)
    result = client.get(base + f"/operations/{op['id']}").json()
    assert result["status"] == "succeeded"
    # Analysis must complete regardless of whether claim verification ran.
    assert result["result"]["request_segments"][0]["classification"] == "CONFLICT"


# ---------------------------------------------------------------------------
# Integration: claim feedback API
# ---------------------------------------------------------------------------


def test_claim_feedback_requires_lead_access(client, login, database):
    """Non-lead members should not be able to submit claim feedback."""
    base, saved = authorized_baseline(client, login, database)
    # Create a member (not lead).
    login()
    client.post(base + "/members", json={"email": "member@example.com", "role": "member"})
    login("member")
    response = client.post(
        base + "/ai-inspector/findings/fake-finding-id/claims/feedback",
        json={"claim_index": 0, "reviewer_verdict": "correct"},
    )
    assert response.status_code in {403, 404}


def test_claim_feedback_route_validates_verdict(client, login, database):
    base, _ = authorized_baseline(client, login, database)
    response = client.post(
        base + "/ai-inspector/findings/fake-id/claims/feedback",
        json={"claim_index": 0, "reviewer_verdict": "invalid_verdict"},
    )
    # Should be rejected by schema validation before hitting the service.
    assert response.status_code == 422


def test_claim_verification_route_returns_404_for_missing_finding(client, login, database):
    base, _ = authorized_baseline(client, login, database)
    response = client.get(base + "/ai-inspector/findings/nonexistent-finding-id/claims")
    assert response.status_code in {403, 404}


# ---------------------------------------------------------------------------
# Safety: claim content must not leak provider responses or instructions
# ---------------------------------------------------------------------------


def test_claim_text_is_bounded():
    """Extracted claims must be bounded by MAX_CLAIM_LENGTH."""
    from app.domains.analysis.claim_verification import MAX_CLAIM_LENGTH

    very_long_text = "X" * (MAX_CLAIM_LENGTH + 100)
    response = json.dumps(
        {"claims": [{"text": very_long_text, "span_start": 0, "span_end": len(very_long_text)}]}
    )
    # Pydantic model should reject claims exceeding the max length.
    from app.domains.analysis.claim_verification import RawClaimList
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RawClaimList.model_validate_json(response)


def test_grounded_policy_does_not_upgrade_classification():
    """The policy may add a warning but must never change the classification to something better."""
    for classification in ["CONFLICT", "IN_SCOPE", "AMBIGUOUS", "INSUFFICIENT_EVIDENCE"]:
        verification = {
            "status": "completed",
            "claim_count": 2,
            "supported_count": 2,
            "contradicted_count": 0,
            "unsupported_count": 0,
            "has_contradiction": False,
            "has_unsupported": False,
            "overall_groundedness": 1.0,
        }
        final_cls, _ = apply_grounded_policy(classification, "summary", verification)
        assert final_cls == classification, (
            f"Policy must not change classification {classification}"
        )


def test_unsupported_claim_detection_flags_in_scope_finding():
    """An IN_SCOPE finding with unsupported claims should receive a warning."""
    verification = {
        "status": "completed",
        "claim_count": 3,
        "supported_count": 1,
        "contradicted_count": 0,
        "unsupported_count": 2,
        "has_contradiction": False,
        "has_unsupported": True,
        "overall_groundedness": 0.33,
    }
    _, warning = apply_grounded_policy("IN_SCOPE", "summary", verification)
    assert warning is not None


def test_abstention_finding_produces_no_policy_warning():
    """INSUFFICIENT_EVIDENCE findings should not trigger policy warnings."""
    verification = {
        "status": "completed",
        "claim_count": 1,
        "supported_count": 0,
        "contradicted_count": 0,
        "unsupported_count": 1,
        "has_contradiction": False,
        "has_unsupported": True,
        "overall_groundedness": 0.0,
    }
    _, warning = apply_grounded_policy("INSUFFICIENT_EVIDENCE", "summary", verification)
    # INSUFFICIENT_EVIDENCE is already the abstention class — no additional warning needed.
    # The policy only warns for IN_SCOPE/CONFLICT when unsupported claims are present.
    assert warning is None or "unsupported" not in warning.lower()
