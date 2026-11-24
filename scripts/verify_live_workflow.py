"""Low-volume real API rehearsal; never approves requirements or findings for a human."""

import argparse
import getpass
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

SYNTHETIC_SOURCE = "Checkout supports USD and EUR.\nEvery refund requires manager approval.\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("extract", "analyze", "verify"), required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--baseline-id")
    parser.add_argument("--operation-id")
    parser.add_argument("--email", required=True)
    parser.add_argument("--api-url", default="http://localhost:3000")
    parser.add_argument("--send-synthetic-data", action="store_true")
    args = parser.parse_args()
    if args.stage != "verify" and not args.send_synthetic_data:
        parser.error("Pass --send-synthetic-data to authorize the real provider workflow")
    if args.stage == "analyze" and not args.baseline_id:
        parser.error("Supply the baseline ID published by a human reviewer")
    if args.stage == "verify" and not args.operation_id:
        parser.error("Supply the previously recorded operation ID")
    run_id = uuid4().hex
    report: dict[str, object] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "stage": args.stage,
        "project_id": args.project_id,
        "provider_mode": "real_configured_api_worker",
        "human_review": "not_performed_by_this_command",
        "source_sha256": hashlib.sha256(SYNTHETIC_SOURCE.encode()).hexdigest(),
    }
    started = time.perf_counter()
    password = getpass.getpass("Your DeliveryGap password (not recorded): ")
    try:
        with httpx.Client(
            base_url=args.api_url,
            timeout=30,
            follow_redirects=False,
            headers={"origin": args.api_url.rstrip("/")},
        ) as client:
            login = client.post(
                "/api/v1/auth/login", json={"email": args.email, "password": password}
            )
            password = ""
            login.raise_for_status()
            client.headers["x-csrf-token"] = login.json()["csrf_token"]
            base = f"/api/v1/projects/{args.project_id}"
            headers = {"Idempotency-Key": run_id}
            operation_id = args.operation_id
            if args.stage == "extract":
                uploaded = client.post(
                    base + "/documents?filename=live-scope.md&title=Synthetic%20live%20scope",
                    content=SYNTHETIC_SOURCE.encode(),
                    headers={**headers, "content-type": "text/markdown"},
                )
                uploaded.raise_for_status()
                source = uploaded.json()
                report["upload"] = source
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    spans = client.get(base + f"/versions/{source['version_id']}/spans")
                    if spans.status_code == 200 and spans.json().get("items"):
                        report["parsed_span_count"] = len(spans.json()["items"])
                        break
                    time.sleep(2)
                else:
                    report["status"] = "blocked_waiting_for_parser"
                    return 1
                queued = client.post(
                    base + "/requirements/extract",
                    json={"source_version_id": source["version_id"]},
                    headers=headers,
                )
                queued.raise_for_status()
                operation_id = queued.json()["id"]
            elif args.stage == "analyze":
                queued = client.post(
                    base + "/analysis-jobs",
                    json={
                        "baseline_id": args.baseline_id,
                        "input_text": "Allow refunds without manager approval.",
                    },
                    headers=headers,
                )
                queued.raise_for_status()
                operation_id = queued.json()["id"]
            report["operation_id"] = operation_id
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                response = client.get(base + f"/operations/{operation_id}")
                response.raise_for_status()
                operation = response.json()
                if operation["status"] not in {"queued", "running"}:
                    report["operation"] = operation
                    report["status"] = operation["status"]
                    result = operation.get("result") or {}
                    if result.get("run_id"):
                        history = client.get(base + f"/analysis/{result['run_id']}")
                        history.raise_for_status()
                        report["persisted_analysis_and_decisions"] = history.json()
                    print("Operation:", operation_id, operation["status"])
                    if args.stage == "extract" and operation["status"] == "succeeded":
                        print("Stop for human source review and baseline publication.")
                    elif args.stage == "analyze" and operation["status"] == "succeeded":
                        print(
                            "Stop for a human decision; rerun stage verify to inspect persistence."
                        )
                    return 0 if operation["status"] == "succeeded" else 1
                time.sleep(2)
            report["status"] = "blocked_worker_still_processing"
            return 1
    except httpx.HTTPStatusError as exc:
        report["status"] = "blocked"
        report["error"] = f"Application returned HTTP {exc.response.status_code}"
        return 1
    except httpx.HTTPError:
        report["status"] = "blocked"
        report["error"] = "Application connection or timeout failure"
        return 1
    finally:
        report["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 3)
        output = Path("artifacts/evaluation") / f"workflow-{run_id}.json"
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
        print("Evidence:", output)


if __name__ == "__main__":
    raise SystemExit(main())
