import hashlib
import json

from app.domains.evaluation.evaluation_datasets import evaluation_dataset_path
from app.domains.evaluation.evaluation_snapshot_service import (
    _completion_metrics,
    _retrieval_metrics,
)
from app.models import Member
from app.operation_models import Operation
from test_grounded_analysis import authorized_baseline
from test_operations import post


def completed_run(client, login, database, *, failed_methods=()):
    base, _ = authorized_baseline(client, login, database)
    queued = post(
        client,
        base + "/evaluation-jobs",
        {
            "fixture_id": "shopflow-v1",
            "confirm_synthetic_provider_send": True,
            "retrieval_only": True,
        },
        "evaluation-run",
    )
    assert queued.status_code == 202, queued.text
    operation_id = queued.json()["id"]
    dataset_path = evaluation_dataset_path("shopflow-v1")
    assert dataset_path is not None
    fixture = json.loads(dataset_path.read_text(encoding="utf-8"))
    dataset_hash = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    request_case = next(row for row in fixture["cases"] if row["id"] == "SF-010")
    requirement = next(row for row in fixture["requirements"] if row["code"] == "REQ-002")
    method_results = {}
    for method in ("lexical", "semantic", "hybrid"):
        if method in failed_methods:
            method_results[method] = {
                "status": "provider_failed",
                "predicted_classification": None,
                "latency_ms": 12.5,
            }
        elif method == "hybrid" and "not_attempted" in failed_methods:
            method_results[method] = {"status": "not_attempted"}
        else:
            method_results[method] = {
                "status": "succeeded",
                "predicted_classification": "IN_SCOPE",
                "citation_valid": True,
                "requirement_version_id": requirement["code"],
                "evidence_quote": requirement["quote"],
                "latency_ms": 12.5,
            }
    with database() as db:
        operation = db.get_one(Operation, operation_id)
        operation.status = "succeeded"
        operation.result = {
            "dataset": {
                "version": fixture["dataset_version"],
                "sha256": dataset_hash,
                "synthetic": True,
                "split": fixture["split"],
                "review_status": fixture["review_status"],
                "family_id": fixture["family_id"],
                "held_out_of": [],
            },
            "config": {
                "fixture_id": "shopflow-v1",
                "completion_model": "synthetic-model",
                "classification_retrieval_method": "hybrid",
            },
            "config_sha256": "b" * 64,
            "source_manifest": {"git_commit": "test-commit"},
            "cases": [
                {
                    "case_id": request_case["id"],
                    "request_text": request_case["input_text"],
                    "classification_results": method_results,
                    "retrieval_rankings": {
                        method: [
                            {
                                "requirement_code": requirement["code"],
                                "source_span_id": requirement["span_id"],
                            }
                        ]
                        for method in ("lexical", "semantic", "hybrid")
                    },
                    "retrieval_candidates": [
                        {
                            "requirement_code": requirement["code"],
                            "source_span_id": requirement["span_id"],
                        }
                    ],
                }
            ],
        }
        db.commit()
    return base, operation_id, fixture, request_case, requirement


def test_blind_review_context_semantic_stage_and_frozen_metric_denominators(
    client, login, database
):
    base, operation_id, fixture, request_case, requirement = completed_run(client, login, database)
    context_response = client.get(
        base
        + (
            f"/evaluation-annotations/review-context?operation_id={operation_id}"
            f"&case_id={request_case['id']}"
        )
    )
    assert context_response.status_code == 200, context_response.text
    context = context_response.json()
    assert context["request_text"] == request_case["input_text"]
    assert context["synthetic"] is True
    assert [row["version_id"] for row in context["requirements"]] == [
        item["code"] for item in fixture["requirements"]
    ]
    assert "classification_results" not in context

    empty_snapshot = client.post(
        base + "/evaluation-snapshots",
        json={"operation_id": operation_id},
    )
    assert empty_snapshot.status_code == 201, empty_snapshot.text
    assert empty_snapshot.json()["metrics"]["classification"]["status"] == "unavailable"
    assert (
        empty_snapshot.json()["metrics"]["completion_by_method"]["hybrid"]["completion_coverage"]
        == 1.0
    )
    assert (
        empty_snapshot.json()["metrics"]["human_semantic_support_by_method"]["hybrid"]["status"]
        == "unavailable"
    )

    semantic_before_blind = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "stage": "semantic",
            "label": "IN_SCOPE",
            "classification_rationale": "The request repeats the approved requirement.",
            "semantic_support_by_method": {"hybrid": True},
            "semantic_support_reviewed_methods": ["hybrid"],
        },
    )
    assert semantic_before_blind.status_code == 409

    invalid_requirement = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The request repeats the approved requirement.",
            "relevant_requirement_version_ids": ["REQ-FAKE"],
            "retrieval_reviewed": True,
            "expected_revision": 0,
        },
    )
    assert invalid_requirement.status_code == 422

    blind = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The request repeats the approved requirement.",
            "relevant_requirement_version_ids": ["REQ-002", "REQ-003"],
            "retrieval_reviewed": True,
            "expected_revision": 0,
        },
    )
    assert blind.status_code == 201, blind.text
    assert blind.json()["revision"] == 1
    assert blind.json()["semantic_support_by_method"] == {}

    with database() as db:
        operation = db.get_one(Operation, operation_id)
        result = dict(operation.result)
        cases = list(result["cases"])
        cases[0] = {
            **cases[0],
            "classification_results": {
                **cases[0]["classification_results"],
                "lexical": {
                    **cases[0]["classification_results"]["lexical"],
                    "citation_valid": False,
                },
            },
        }
        operation.result = {**result, "cases": cases}
        db.commit()
    invalid_semantic = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "stage": "semantic",
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The request repeats the approved requirement.",
            "relevant_requirement_version_ids": ["REQ-002", "REQ-003"],
            "retrieval_reviewed": True,
            "semantic_support_by_method": {"lexical": True},
            "semantic_support_reviewed_methods": ["lexical"],
            "expected_revision": 1,
        },
    )
    assert invalid_semantic.status_code == 422

    semantic = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "stage": "semantic",
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The request repeats the approved requirement.",
            "relevant_requirement_version_ids": ["REQ-002", "REQ-003"],
            "retrieval_reviewed": True,
            "semantic_support_by_method": {"hybrid": True},
            "semantic_support_reviewed_methods": ["hybrid"],
            "expected_revision": 1,
        },
    )
    assert semantic.status_code == 201, semantic.text
    assert semantic.json()["revision"] == 2
    assert semantic.json()["reviewer_id"] == blind.json()["reviewer_id"]
    assert semantic.json()["semantic_reviewer_id"] == blind.json()["reviewer_id"]

    with database() as db:
        db.add(
            Member(
                project_id=base.rsplit("/", 1)[-1],
                user_id="reviewer",
                role="reviewer",
            )
        )
        db.commit()
    login("reviewer")
    assert client.get(base + "/evaluation-annotations").json() == []
    independent_blind = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The request repeats the approved requirement.",
            "relevant_requirement_version_ids": ["REQ-002", "REQ-003"],
            "retrieval_reviewed": True,
            "expected_revision": 0,
        },
    )
    assert independent_blind.status_code == 201, independent_blind.text
    assert independent_blind.json()["reviewer_id"] != blind.json()["reviewer_id"]
    reviewer_annotations = client.get(base + "/evaluation-annotations").json()
    assert len(reviewer_annotations) == 1
    assert reviewer_annotations[0]["reviewer_id"] == independent_blind.json()["reviewer_id"]
    login()

    snapshot_response = client.post(
        base + "/evaluation-snapshots",
        json={"operation_id": operation_id},
    )
    assert snapshot_response.status_code == 201, snapshot_response.text
    snapshot = snapshot_response.json()
    metrics = snapshot["metrics"]
    assert snapshot["dataset_version"] == fixture["dataset_version"]
    assert metrics["classification"]["status"] == "measured"
    assert metrics["classification"]["cases_scored"] == 1
    assert metrics["classification"]["macro_f1"] == 0.2
    assert metrics["classification"]["claim_scope"] == "synthetic_development"
    assert metrics["reviewer_agreement"]["blind_review_complete"] is True
    assert metrics["reviewer_agreement"]["classification"]["exact_agreement"] == 1.0
    assert metrics["reviewer_agreement"]["classification"]["paired_cases"] == 1
    assert metrics["retrieval"]["methods"]["hybrid"]["recall_at_1"] == 0.5
    assert metrics["retrieval"]["methods"]["hybrid"]["recall_at_5"] == 0.5
    assert metrics["retrieval"]["methods"]["hybrid"]["mrr_at_5"] == 1.0
    assert metrics["retrieval"]["positive_relevance_cases"] == 1
    assert metrics["citation_validity_by_method"]["hybrid"]["rate"] == 1.0
    assert metrics["human_semantic_support_by_method"]["hybrid"]["rate"] == 1.0
    assert metrics["human_semantic_support_by_method"]["hybrid"]["reviewed_valid_citations"] == 1
    assert metrics["completion_by_method"]["hybrid"]["completion_coverage"] == 1.0
    assert metrics["experiment"]["config_sha256"] == "b" * 64
    assert metrics["reviewed_dataset"]["cases_with_two_classification_reviews"] == 1

    snapshots = client.get(base + "/evaluation-snapshots").json()
    assert snapshots[0]["metrics"] == metrics

    login("admin")
    changed_basis = {
        "operation_id": operation_id,
        "case_id": request_case["id"],
        "label": "IN_SCOPE",
        "classification_reviewed": True,
        "classification_rationale": "Rechecked the approved requirement.",
        "relevant_requirement_version_ids": ["REQ-002", "REQ-003"],
        "retrieval_reviewed": True,
        "expected_revision": semantic.json()["revision"],
    }
    updated = client.post(base + "/evaluation-annotations", json=changed_basis)
    assert updated.status_code == 201, updated.text
    assert updated.json()["semantic_support_by_method"] == {}
    assert updated.json()["semantic_support_reviewed_methods"] == []
    assert updated.json()["semantic_reviewer_id"] is None
    assert client.post(base + "/evaluation-annotations", json=changed_basis).status_code == 409
    refreshed = client.post(base + "/evaluation-snapshots", json={"operation_id": operation_id})
    assert refreshed.status_code == 201, refreshed.text
    assert (
        refreshed.json()["metrics"]["human_semantic_support_by_method"]["hybrid"]["status"]
        == "unavailable"
    )
    assert any(
        row["id"] == snapshot["id"] and row["metrics"] == metrics
        for row in client.get(base + "/evaluation-snapshots").json()
    )


def test_classification_quality_requires_complete_method_coverage(client, login, database):
    base, operation_id, _fixture, request_case, requirement = completed_run(
        client, login, database, failed_methods=("semantic", "not_attempted")
    )
    blind = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The request repeats the approved requirement.",
            "relevant_requirement_version_ids": [requirement["code"]],
            "retrieval_reviewed": True,
            "expected_revision": 0,
        },
    )
    assert blind.status_code == 201, blind.text
    with database() as db:
        db.add(
            Member(
                project_id=base.rsplit("/", 1)[-1],
                user_id="reviewer",
                role="reviewer",
            )
        )
        db.commit()
    login("reviewer")
    second_blind = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The request repeats the approved requirement.",
            "relevant_requirement_version_ids": [requirement["code"]],
            "retrieval_reviewed": True,
            "expected_revision": 0,
        },
    )
    assert second_blind.status_code == 201, second_blind.text
    login()
    response = client.post(
        base + "/evaluation-snapshots",
        json={"operation_id": operation_id},
    )
    assert response.status_code == 201, response.text
    metrics = response.json()["metrics"]
    assert metrics["classification_by_method"]["lexical"]["status"] == "measured"
    assert metrics["classification_by_method"]["semantic"]["status"] == "unavailable"
    assert metrics["classification_by_method"]["hybrid"]["status"] == "unavailable"
    assert metrics["completion_by_method"]["semantic"]["failed_attempts"] == 1
    assert metrics["completion_by_method"]["semantic"]["attempted_calls"] == 1
    assert metrics["completion_by_method"]["hybrid"]["not_attempted"] == 1
    assert metrics["completion_by_method"]["hybrid"]["completion_coverage"] == 0.0
    assert metrics["human_semantic_support_by_method"]["semantic"]["status"] == "unavailable"


def test_reviewer_disagreement_is_preserved_and_quality_metrics_are_withheld(
    client, login, database
):
    base, operation_id, _fixture, request_case, requirement = completed_run(client, login, database)
    with database() as db:
        db.add(
            Member(
                project_id=base.rsplit("/", 1)[-1],
                user_id="reviewer",
                role="reviewer",
            )
        )
        db.add(
            Member(
                project_id=base.rsplit("/", 1)[-1],
                user_id="member",
                role="member",
            )
        )
        db.commit()

    def save_blind(label, relevant_ids):
        response = client.post(
            base + "/evaluation-annotations",
            json={
                "operation_id": operation_id,
                "case_id": request_case["id"],
                "label": label,
                "classification_reviewed": True,
                "classification_rationale": "The frozen request supports this judgment.",
                "relevant_requirement_version_ids": relevant_ids,
                "retrieval_reviewed": True,
                "expected_revision": 0,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()

    first = save_blind("IN_SCOPE", [requirement["code"]])
    login("member")
    denied_member = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "label": "IN_SCOPE",
            "classification_reviewed": True,
            "classification_rationale": "The frozen request supports this judgment.",
            "relevant_requirement_version_ids": [requirement["code"]],
            "retrieval_reviewed": True,
            "expected_revision": 0,
        },
    )
    assert denied_member.status_code == 403
    login("reviewer")
    assert client.get(base + "/evaluation-annotations").json() == []
    second = save_blind("CONFLICT", [])
    assert first["reviewer_id"] != second["reviewer_id"]
    login()

    snapshot = client.post(
        base + "/evaluation-snapshots",
        json={"operation_id": operation_id},
    )
    assert snapshot.status_code == 201, snapshot.text
    metrics = snapshot.json()["metrics"]
    assert metrics["classification"]["status"] == "unavailable"
    assert metrics["retrieval"]["status"] == "unavailable"
    agreement = metrics["reviewer_agreement"]
    assert agreement["blind_review_complete"] is True
    assert agreement["classification"]["exact_agreement"] == 0.0
    assert agreement["classification_disagreements"] == [
        {
            "case_id": request_case["id"],
            "reviewers": [
                {"reviewer_id": first["reviewer_id"], "label": "IN_SCOPE"},
                {"reviewer_id": second["reviewer_id"], "label": "CONFLICT"},
            ],
            "status": "requires_adjudication",
        }
    ]
    assert agreement["relevance_disagreements"][0]["case_id"] == request_case["id"]
    assert agreement["adjudication_required_case_ids"] == [request_case["id"]]
    with database() as db:
        from app.domains.evaluation.evaluation_models import EvaluationReviewerAnnotation
        from sqlalchemy import select

        rows = list(
            db.scalars(
                select(EvaluationReviewerAnnotation).where(
                    EvaluationReviewerAnnotation.operation_id == operation_id
                )
            )
        )
        assert {row.reviewer_id for row in rows} == {
            first["reviewer_id"],
            second["reviewer_id"],
        }


def test_retrieval_metrics_keep_explicit_no_relevant_judgments_out_of_recall_denominator():
    metrics = _retrieval_metrics([(set(), {"retrieval_rankings": {}})])

    assert metrics["status"] == "unavailable"
    assert metrics["positive_relevance_cases"] == 0
    assert metrics["reviewed_no_relevant_cases"] == 1
    assert "undefined" in metrics["reason"]


def test_completion_metrics_distinguish_abstentions_and_preclassification_failures():
    cases = [
        {
            "classification_results": {
                "hybrid": {
                    "status": "succeeded",
                    "predicted_classification": "INSUFFICIENT_EVIDENCE",
                    "citation_valid": False,
                }
            }
        },
        {
            "classification_results": {
                "hybrid": {
                    "status": "provider_failed_before_classification",
                    "predicted_classification": None,
                }
            }
        },
    ]

    metrics = _completion_metrics(cases, "hybrid")["hybrid"]

    assert metrics["completion_coverage"] == 0.5
    assert metrics["attempted_calls"] == 2
    assert metrics["failed_attempts"] == 1
    assert metrics["preclassification_failures"] == 1
    assert metrics["abstained_predictions"] == 1
    assert metrics["citation_downgrade_abstentions"] == 1
    assert metrics["model_abstentions"] == 0


def test_semantic_review_coverage_counts_valid_citations_for_unannotated_cases(
    client, login, database
):
    base, operation_id, fixture, request_case, requirement = completed_run(client, login, database)
    second_case = next(row for row in fixture["cases"] if row["id"] == "SF-001")
    with database() as db:
        operation = db.get_one(Operation, operation_id)
        first_result = operation.result["cases"][0]
        second_result = {
            **first_result,
            "case_id": second_case["id"],
            "request_text": second_case["input_text"],
        }
        operation.result = {
            **operation.result,
            "cases": [first_result, second_result],
        }
        db.commit()
    blind = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "label": "POTENTIAL_SCOPE_ADDITION",
            "classification_reviewed": True,
            "classification_rationale": "The request proposes an extra currency display.",
            "relevant_requirement_version_ids": ["REQ-002", "REQ-003"],
            "retrieval_reviewed": True,
            "expected_revision": 0,
        },
    )
    assert blind.status_code == 201, blind.text
    semantic = client.post(
        base + "/evaluation-annotations",
        json={
            "operation_id": operation_id,
            "case_id": request_case["id"],
            "stage": "semantic",
            "label": "POTENTIAL_SCOPE_ADDITION",
            "classification_reviewed": True,
            "classification_rationale": "The request proposes an extra currency display.",
            "relevant_requirement_version_ids": ["REQ-002", "REQ-003"],
            "retrieval_reviewed": True,
            "semantic_support_by_method": {"hybrid": True},
            "semantic_support_reviewed_methods": ["hybrid"],
            "expected_revision": 1,
        },
    )
    assert semantic.status_code == 201, semantic.text

    snapshot = client.post(
        base + "/evaluation-snapshots",
        json={"operation_id": operation_id},
    )
    assert snapshot.status_code == 201, snapshot.text
    support = snapshot.json()["metrics"]["human_semantic_support_by_method"]["hybrid"]
    assert support["valid_citations_in_run"] == 2
    assert support["reviewed_valid_citations"] == 1
    assert support["unreviewed_valid_citations"] == 1
    assert support["review_coverage"] == 0.5
