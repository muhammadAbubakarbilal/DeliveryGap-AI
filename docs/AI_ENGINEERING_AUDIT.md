# AI Engineering Audit

## Overview

The repository contains a credible, project-scoped AI workflow for requirement extraction, baseline-aware change analysis, and evidence-grounded findings. It is built around a strong principle: findings are proposals, not decisions. This is a good foundation for an evidence-based AI review tool, but it is not yet a productionized SaaS AI platform.

## Core AI components

### Retrieval and grounded analysis

Primary implementation: [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py)

This file includes the project’s most important AI logic:

- request decomposition into atomic spans
- BM25 lexical retrieval over requirement content
- vector retrieval using configured embedding dimensions
- reciprocal rank fusion (RRF) for hybrid rank aggregation
- citation validation against approved requirement evidence
- strict JSON output validation for proposal findings
- bounded execution rules and stop conditions for analysis jobs

This is a real implementation, not a placeholder, and it reflects a disciplined approach to grounded and traceable AI.

### Extraction

Primary implementation: [apps/api/app/domains/sources/extraction.py](../apps/api/app/domains/sources/extraction.py)

The extraction path handles requirement generation from source documents and persists versioned requirement drafts and review states. It is designed to preserve evidence linkage and does not allow approval without grounding.

### AI provider configuration

Relevant files:

- [apps/api/app/ai_gateway.py](../apps/api/app/ai_gateway.py)
- [apps/api/app/config.py](../apps/api/app/config.py)

This layer abstracts provider access and keeps the AI stack configurable. The project explicitly distinguishes between provider-backed inference and synthetic fixture evaluation.

### Evaluation

Relevant files:

- [apps/api/app/domains/evaluation/evaluation_service.py](../apps/api/app/domains/evaluation/evaluation_service.py)
- [apps/api/app/domains/evaluation/evaluation.py](../apps/api/app/domains/evaluation/evaluation.py)
- [docs/evaluation.md](./evaluation.md)
- [datasets/eval/shopflow-v1.json](../datasets/eval/shopflow-v1.json)

The repo includes synthetic evaluation fixtures and a benchmark runner. This is a useful engineering harness, but it is guarded by a clear limitation: it does not prove live model quality or production correctness.

## What is implemented well

- Evidence-first AI design: the system validates proposals against source spans and approved baseline material.
- Output constraints: prompt schema is strict and includes max length, exact source matching, and classification rules.
- Retrieval design: hybrid retrieval combined with rank fusion is a solid approach for a software delivery search problem.
- Human review gate: AI findings remain proposals until a human makes a decision.
- Separation of concerns: the AI modules are kept in the backend domain layer and not mixed into UI code.

## What is missing or weak

- No clear tenant-aware AI usage accounting or quotas.
- No robust LLM observability for logs, latency, costs, and failure traces beyond local fixtures.
- The evaluation path is not yet proven through a fully passing validation pipeline in this environment.
- The system’s AI quality is constrained by project- and scope-level assumptions; it is not yet built around agency/client-level reporting or multi-tenant evaluation.
- No evidence-backed automatic benchmark gate for production release quality.

## AI quality stance in this repo

The code and docs explicitly avoid making unsupported claims:

- synthetic fixtures are not the same as live-quality evaluation
- retrieval scores are not confidence probabilities
- missing evidence is not proof of missing implementation
- AI proposals require human review despite citation grounding

That is a good engineering posture and a solid foundation for a trustworthy review workflow.

## Risks to watch

- Grounded output can still be wrong if retrieval misses critical context or if the baseline is stale.
- Citation validation may accidentally produce false confidence if the evidence remains incomplete or poorly authored.
- Operational AI jobs can fail silently if a queue lease or payload mismatch occurs.
- Without tenant-level metrics, it is hard to tell which agency or client is driving the cost and quality profile.

## AI architecture recommendation

Keep the current backend domain and AI orchestration architecture. The next step is to add:

1. tenant-aware AI usage metadata
2. explicit evaluation run provenance and labeling state
3. per-project benchmark and quality review gates
4. stricter observability around provider errors and stale job results
5. a client-facing evidence summary layer that explains AI findings without exposing raw model internals

## Bottom line

The repository contains a thoughtful, evidence-grounded AI implementation for a single project review workflow. It is a strong base for the next phase but not yet a multi-tenant, commercial-grade AI operations layer for agencies.
