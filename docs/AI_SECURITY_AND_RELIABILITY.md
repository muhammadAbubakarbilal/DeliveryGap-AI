# AI Security and Reliability

## Authorization

Every retrieval and mutation rechecks project membership and the relevant lead/member/reviewer role. Worker jobs recheck consent and active project access. Cross-project baseline, requirement and inspector access is denied or hidden.

## Prompt and citation defenses

External text is treated as untrusted. Grounded analysis:

- Limits decomposition and evidence candidates.
- Validates Pydantic/JSON structure.
- Requires exact input and evidence quote alignment.
- Rejects fabricated requirement/evidence IDs.
- Downgrades invalid citations to insufficient evidence.
- Keeps model findings as proposals until human review.

## Adversarial coverage

Tests cover fabricated IDs and citations, invalid evidence text, cross-project access, outsider access and inspector redaction.

## Reliability

The worker limits attempts and validates queued configuration/dataset drift. Retryable provider/network/storage failures are bounded; permanent validation/authorization failures do not receive indefinite retries. Cancellation is checked between stages.

## Known blockers

- Redis/RQ restart and worker lease behavior is not fully verified in a compatible Linux queue environment.
- Live Jira and Drive credentials are unavailable.
- Real malicious-document and live cross-project penetration exercises are incomplete.
- Provider fallback is explicit and not silently substituted.
