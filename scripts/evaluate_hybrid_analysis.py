"""Run the optional live-provider evaluation on explicitly synthetic data."""

import argparse
import json
import sys
from pathlib import Path
from typing import cast


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "apps" / "api"))
    from app.ai_gateway import GatewayUnavailable, get_ai_provider
    from app.config import get_settings
    from app.domains.evaluation.evaluation import evaluate_fixture

    default_fixture = root / "datasets" / "eval" / "shopflow-v1.json"
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--send-synthetic-data",
        action="store_true",
        help="Confirm the selected synthetic fixture may be sent to the external provider.",
    )
    parser.add_argument(
        "--fixture",
        type=Path,
        default=default_fixture,
        help="Synthetic evaluation fixture JSON.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help=(
            "Prediction artifact path (defaults to "
            "artifacts/evaluation/<fixture>-predictions.json)."
        ),
    )
    parser.add_argument(
        "--retrieval-only",
        action="store_true",
        help="Generate real embeddings and rankings without completion calls.",
    )
    parser.add_argument(
        "--classification-method",
        choices=("lexical", "semantic", "hybrid", "all"),
        default="hybrid",
        help=(
            "Evidence ranking used for classification; 'all' runs the same cases through "
            "all three retrieval configurations."
        ),
    )
    args = parser.parse_args()
    if not args.send_synthetic_data:
        parser.error("pass --send-synthetic-data to authorize external processing of this fixture")

    fixture_path = args.fixture.resolve()
    try:
        fixture_data = json.loads(fixture_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"evaluation fixture could not be read: {exc}")
    if not isinstance(fixture_data, dict) or fixture_data.get("synthetic") is not True:
        parser.error("only fixtures explicitly marked synthetic may be sent to the provider")

    settings = get_settings()
    gateway = get_ai_provider()

    def embed_provider(inputs: list[str]) -> list[list[float]]:
        return gateway.embed_many(inputs, model=settings.ai_embedding_model, dimensions=1024)

    def extract_provider(prompt: str) -> str:
        return gateway.complete(prompt, model=settings.ai_completion_model, max_tokens=4000)

    try:
        report = evaluate_fixture(
            fixture_path,
            embed_provider,
            extract_provider,
            settings.ai_embedding_model,
            settings.ai_completion_model,
            settings.ai_provider,
            retrieval_only=args.retrieval_only,
            classification_method=args.classification_method,
        )
    except GatewayUnavailable as exc:
        print(str(exc), file=sys.stderr)
        failure_path = args.output or root / "artifacts/evaluation/provider-setup-failure.json"
        failure_path.parent.mkdir(parents=True, exist_ok=True)
        failure_path.write_text(
            json.dumps(
                {
                    "status": "setup_failed",
                    "error": str(exc),
                    "provider_observations": gateway.observations,
                    "attempted_cases": 0,
                    "scheduled_cases": len(fixture_data.get("cases", [])),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return 1

    output_path = args.output or (
        root / "artifacts" / "evaluation" / f"{fixture_path.stem}-predictions.json"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report["provider_observations"] = gateway.observations
    report["measured_cost"] = None
    report["cost_status"] = "unavailable; provider usage is not a monetary charge"
    output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    predictions = report["cases"]
    if not isinstance(predictions, list):
        raise TypeError("Evaluation report did not include a prediction list")
    print(f"Wrote {len(predictions)} predictions to {output_path}")
    print(f"Classification metric status: {report['label_agreement_status']}")
    coverage = cast(dict[str, object], report["prediction_coverage"])
    print(f"Prediction coverage: {coverage['predicted_cases']}/{coverage['total_cases']}")
    citation = cast(dict[str, object], report["citation_validation"])
    print(f"Citation validation: {citation['valid']}/{citation['cases_with_prediction']} valid")
    latency = cast(dict[str, object], report["latency"])
    total_latency = cast(dict[str, object], latency["total"])
    print(
        "Measured per-case latency: "
        f"mean={total_latency['mean_ms']} ms; p95={total_latency['p95_ms']} ms; "
        f"provider failures={latency['provider_failures']}"
    )
    retrieval = cast(
        dict[str, dict[str, object]] | None, report["retrieval_quality_by_method_at_5"]
    )
    if retrieval is None:
        print("Retrieval metrics withheld until human-reviewed held-out fixture labels exist.")
    else:
        for method in ("lexical", "semantic", "hybrid"):
            result = retrieval[method]
            print(
                f"{method} retrieval: Recall@5={result['recall_at_5']}; MRR@5={result['mrr_at_5']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
