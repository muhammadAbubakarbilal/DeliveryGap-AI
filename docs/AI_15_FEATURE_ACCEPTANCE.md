# AI 15-feature acceptance matrix

This is an evidence log for feature-specific local acceptance, not a claim of live-provider or production-infrastructure acceptance. A code reference or generic regression pass does not prove a feature's acceptance chain. The results below distinguish provider-mocked workflows from live inference.

Repository verification rerun on 2026-10-28:
- `& '.venv/Scripts/python.exe' -m pytest -q -rs` — `190 passed, 12 skipped`
- Skipped: five disposable PostgreSQL/Redis/MinIO stack cases, three live-provider opt-in cases, one Windows directory-symlink case, one PostgreSQL retrieval case, and two PostgreSQL concurrency cases
- `pnpm.cmd --filter @deliverygap/web lint` — passed
- `pnpm.cmd --filter @deliverygap/web typecheck` — passed
- `pnpm build` (Web: build task) — passed, including production compilation and route generation
- `pnpm.cmd --filter @deliverygap/web exec playwright test --config playwright.config.ts --grep-invert "a project manager completes the ShopFlow review from source to report"` — 28 passed; excludes the screenshot-producing UX journey
- The 28 browser tests include isolated provider-mocked acceptance for each AI feature family, plus application regression workflows
- No live provider inference was performed
- The smoke API dispatches DB-backed operations to explicit fixture adapters; this is not Redis/RQ, PostgreSQL, S3, or production worker acceptance

## 1) AI Document Understanding

1. Backend service and function performing the AI work
   - [apps/api/app/domains/sources/extraction.py](../apps/api/app/domains/sources/extraction.py): `enqueue()`, `run_extraction()`, `extract_provider()`
   - [apps/api/app/jobs/source_jobs.py](../apps/api/app/jobs/source_jobs.py): `run_parse()` handles source parsing and source-span persistence for later AI extraction
2. Frontend route and component
   - Route: `/projects/[id]/documents` and `/projects/[id]/documents/[documentId]`
   - Component: [apps/web/src/components/source-workspace.tsx](../apps/web/src/components/source-workspace.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/documents`
   - `POST /api/v1/projects/{project_id}/documents/manual`
   - `POST /api/v1/projects/{project_id}/requirements/extract`
4. Database model storing the result
   - [apps/api/app/domains/sources/source_models.py](../apps/api/app/domains/sources/source_models.py): `Document`, `DocumentVersion`, `SourceSpan`, `DocumentChunk`
   - Draft requirements are then stored via [apps/api/app/requirement_models.py](../apps/api/app/requirement_models.py): `Requirement`, `RequirementVersion`
5. Exact LLM invocation point
   - In [apps/api/app/domains/sources/extraction.py](../apps/api/app/domains/sources/extraction.py): `extract_provider()` calls `get_ai_provider().complete(...)`
   - The gateway is defined in [apps/api/app/ai_gateway.py](../apps/api/app/ai_gateway.py)
6. Structured output schema
   - `ExtractCreate`, `Proposal`, `Extracted` in [apps/api/app/domains/sources/extraction.py](../apps/api/app/domains/sources/extraction.py)
   - Each draft requirement has: `title`, `content`, `span_id`, `quote`
7. Specific automated test
   - [apps/api/tests/test_extraction.py](../apps/api/tests/test_extraction.py): `test_extraction_exact_citations_drafts_and_duplicate_delivery`
   - [apps/web/tests/scope.spec.ts](../apps/web/tests/scope.spec.ts): `background extraction creates cited drafts for human review` (provider-mocked extraction, citation, persistence, and reload)
8. End-to-end acceptance result
   - Passed with the smoke extraction adapter: source upload/manual entry, queued provider extraction, exact source citation, persisted draft, and reload were exercised
9. Missing behavior requiring implementation
   - Live provider verification was not run

## 2) AI Requirement Quality Analyzer — locally verified with mocked provider

1. Backend service and function performing the AI work
   - [apps/api/app/domains/requirements/requirement_quality_service.py](../apps/api/app/domains/requirements/requirement_quality_service.py): enqueue, bounded frozen requirement context, provider execution, reference validation, persistence, history, and review
   - [apps/api/app/jobs/operation_jobs.py](../apps/api/app/jobs/operation_jobs.py): durable worker dispatch
2. Frontend route and component
   - Route: `/projects/[id]/requirements`
   - Component: [apps/web/src/components/requirements-workspace.tsx](../apps/web/src/components/requirements-workspace.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/requirement-quality/analyze`
   - `GET /api/v1/projects/{project_id}/requirement-quality`
   - `GET /api/v1/projects/{project_id}/requirement-quality/{run_id}`
   - `POST /api/v1/projects/{project_id}/requirement-quality/{run_id}/findings/{finding_id}/review`
4. Database model storing the result
   - [apps/api/app/domains/requirements/requirement_quality_models.py](../apps/api/app/domains/requirements/requirement_quality_models.py): persisted runs, findings, and append-only review events
5. Exact LLM invocation point
   - [apps/api/app/domains/requirements/requirement_quality_service.py](../apps/api/app/domains/requirements/requirement_quality_service.py): configured provider `complete(...)`; deterministic ID, source quote, and bounds validation remains authoritative
6. Structured output schema
   - [apps/api/app/domains/requirements/requirement_quality_schemas.py](../apps/api/app/domains/requirements/requirement_quality_schemas.py)
7. Specific automated test
   - [apps/api/tests/test_requirement_quality.py](../apps/api/tests/test_requirement_quality.py): `test_requirement_quality_api_provider_validation_persistence_and_review` (valid output, invalid IDs/quotes, provider failure, persisted review)
   - [apps/web/tests/requirement-quality.spec.ts](../apps/web/tests/requirement-quality.spec.ts): `requirement quality review and AI executive report persist, reload, and retain provenance`
8. End-to-end acceptance result
   - Passed with the configured smoke fake provider: authorized requirement analysis, displayed and reloaded findings, persisted lead decision, and unchanged requirement revision
9. Missing behavior requiring implementation
   - Live-provider acceptance was not run; the analyzer acceptance above is mocked, not live inference

## 3) AI Client Change Decomposition

1. Backend service and function performing the AI work
   - [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py): `decompose_request()`, `validate_request_spans()`, `enqueue()`
2. Frontend route and component
   - Route: `/projects/[id]/analysis`
   - Component: [apps/web/src/components/grounded-analysis.tsx](../apps/web/src/components/grounded-analysis.tsx) and [apps/web/src/components/analysis-workspace.tsx](../apps/web/src/components/analysis-workspace.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/analysis-jobs`
   - `POST /api/v1/projects/{project_id}/analysis`
4. Database model storing the result
   - [apps/api/app/analysis_models.py](../apps/api/app/analysis_models.py): `AnalysisRun`, `Finding`
5. Exact LLM invocation point
   - In [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py): provider call occurs through `get_ai_provider().complete(...)` for the decomposition/analysis workflow
6. Structured output schema
   - `GroundedCreate`, `Proposal`, `Output`, `RequestSpan`, `RequestDecomposition` in [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py)
7. Specific automated test
   - [apps/api/tests/test_grounded_analysis.py](../apps/api/tests/test_grounded_analysis.py): `test_decomposition_never_repairs_invented_ambiguous_or_wrong_start`
   - [apps/api/tests/test_grounded_analysis.py](../apps/api/tests/test_grounded_analysis.py): `test_grounded_analysis_citations_replay_and_isolation`
   - [apps/web/tests/scope.spec.ts](../apps/web/tests/scope.spec.ts): `queued change analysis saves grounded findings for review` and `multi-action analysis displays successful and failed request segments`
8. End-to-end acceptance result
   - Passed with the smoke analysis adapter: atomic request spans, queued classification, grounded proposals, retrieval diagnostics, partial failures, persistence, and reload were exercised
9. Missing behavior requiring implementation
   - Live-provider quality and human-reviewed held-out accuracy remain unverified

## 4) AI Scope Classification

1. Backend service and function performing the AI work
   - [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py): `classify_request()`, `analyze_pieces()`, `run_grounded_analysis()`
2. Frontend route and component
   - Route: `/projects/[id]/analysis`
   - Component: [apps/web/src/components/grounded-analysis.tsx](../apps/web/src/components/grounded-analysis.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/analysis-jobs`
   - `GET /api/v1/projects/{project_id}/analysis/{run_id}`
4. Database model storing the result
   - [apps/api/app/analysis_models.py](../apps/api/app/analysis_models.py): `AnalysisRun`, `Finding`
5. Exact LLM invocation point
   - In [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py): the final classification prompt is sent via the configured provider gateway
6. Structured output schema
   - `ANALYSIS_SCHEMA`, `Proposal`, `Output` in [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py)
   - Allowed classes: `IN_SCOPE`, `CONFLICT`, `POTENTIAL_SCOPE_ADDITION`, `AMBIGUOUS`, `INSUFFICIENT_EVIDENCE`
7. Specific automated test
   - [apps/api/tests/test_analysis.py](../apps/api/tests/test_analysis.py): `test_analysis_classifies_against_published_baseline_and_records_decision`
   - [apps/web/tests/scope.spec.ts](../apps/web/tests/scope.spec.ts): `queued change analysis saves grounded findings for review` (including reload of the `CONFLICT` proposal)
8. End-to-end acceptance result
   - Passed with provider-mocked inference: classification against the selected published baseline, result persistence, and frontend history reload were exercised
9. Missing behavior requiring implementation
   - Live-provider quality and human-reviewed held-out classification metrics remain unverified

## 5) AI Impact and Dependency Analysis — provider explanation verified with mock

1. Backend service and function performing the AI work
   - [apps/api/app/domains/planning/impact_service.py](../apps/api/app/domains/planning/impact_service.py): deterministic `inspect()` and `record_review()`
   - [apps/api/app/workflow_explanations.py](../apps/api/app/workflow_explanations.py): queued provider interpretation of recorded finding and accepted task dependency context
   - [apps/api/app/domains/planning/planning_service.py](../apps/api/app/domains/planning/planning_service.py): dependency-driven planning functions
2. Frontend route and component
   - Route: `/projects/[id]/tasks` and `/projects/[id]/analysis`
   - Component: [apps/web/src/components/change-impact.tsx](../apps/web/src/components/change-impact.tsx) and [apps/web/src/components/delivery-planning.tsx](../apps/web/src/components/delivery-planning.tsx)
3. API endpoint used
   - `GET /api/v1/projects/{project_id}/findings/{finding_id}/impact`
   - `POST /api/v1/projects/{project_id}/findings/{finding_id}/impact`
   - `POST /api/v1/projects/{project_id}/findings/{finding_id}/impact/explanation`
   - `GET /api/v1/projects/{project_id}/findings/{finding_id}/commercial-impact`
   - `POST /api/v1/projects/{project_id}/findings/{finding_id}/commercial-impact`
4. Database model storing the result
   - [apps/api/app/analysis_models.py](../apps/api/app/analysis_models.py): separate persisted impact explanation state on `Finding`
   - [apps/api/app/planning_models.py](../apps/api/app/planning_models.py): `ProjectPlan`, `Milestone`, `TaskPlan`, `CommercialAssessment`, `ImpactReview`
5. Exact LLM invocation point
   - [apps/api/app/workflow_explanations.py](../apps/api/app/workflow_explanations.py): `run_explanation()` calls the configured provider; deterministic dependency and commercial calculations remain unchanged
6. Structured output schema
   - [apps/api/app/domains/planning/planning_schemas.py](../apps/api/app/domains/planning/planning_schemas.py) and [apps/api/app/domains/planning/impact_service.py](../apps/api/app/domains/planning/impact_service.py)
7. Specific automated test
   - [apps/api/tests/test_workflow_explanations.py](../apps/api/tests/test_workflow_explanations.py): `test_impact_interpretation_uses_recorded_dependency_context_and_persists`
   - [apps/web/tests/scope.spec.ts](../apps/web/tests/scope.spec.ts): `scope, impact, and commercial assessments persist through provider explanations and reload`
8. End-to-end acceptance result
   - Passed with the provider fixture: authorized impact interpretation, persisted/reloaded UI result, unchanged deterministic task links, and unchanged human-review state
9. Missing behavior requiring implementation
   - Live-provider acceptance was not run

## 6) Automatic Semantic Delivery Evidence Discovery

1. Backend service and function performing the AI work
   - [apps/api/app/domains/evidence/evidence_discovery.py](../apps/api/app/domains/evidence/evidence_discovery.py): `enqueue()`, `discover()`, `run_discovery()`
   - [apps/api/app/domains/evidence/evidence_service.py](../apps/api/app/domains/evidence/evidence_service.py): `create_link()` / `review_link()` for approved evidence relationships
2. Frontend route and component
   - Route: `/projects/[id]/evidence`
   - Component: [apps/web/src/components/evidence-discovery.tsx](../apps/web/src/components/evidence-discovery.tsx) and [apps/web/src/components/evidence-workspace.tsx](../apps/web/src/components/evidence-workspace.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/evidence-discovery`
   - `POST /api/v1/projects/{project_id}/traceability/links`
   - `POST /api/v1/projects/{project_id}/traceability/links/{link_id}/review`
4. Database model storing the result
   - [apps/api/app/evidence_models.py](../apps/api/app/evidence_models.py): `DeliveryArtifact`, `ArtifactLink`, `ArtifactRevision`, `LinkDecision`
5. Exact LLM invocation point
   - The discovery pipeline passes records to the provider gateway via `get_ai_provider().complete(...)` within the evidence discovery service
6. Structured output schema
   - [apps/api/app/domains/evidence/evidence_schemas.py](../apps/api/app/domains/evidence/evidence_schemas.py): `LinkCreate`, `LinkReview`, `BulkLinkReview`, `TraceabilityOut`
7. Specific automated test
   - [apps/api/tests/test_evidence_discovery.py](../apps/api/tests/test_evidence_discovery.py): `test_discovery_unlinked_evidence_review_and_isolation`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `semantic evidence discovery persists a cited proposal for human review`
8. End-to-end acceptance result
   - Passed with an embedding/completion fixture: user action invokes retrieval and structured completion, exact-quote proposals persist, history reloads, and a suggested traceability link is accepted through the UI
9. Missing behavior requiring implementation
   - Live-provider relevance quality and PostgreSQL/Redis acceptance were not run

## 7) AI Promise-to-Delivery Intelligence

1. Backend service and function performing the AI work
   - [apps/api/app/domains/delivery/delivery_intelligence_service.py](../apps/api/app/domains/delivery/delivery_intelligence_service.py): `create_run()`, `_inventory()`, `_assert_baseline()`
2. Frontend route and component
   - Route: `/projects/[id]/delivery-intelligence`
   - Component: [apps/web/src/components/delivery-intelligence.tsx](../apps/web/src/components/delivery-intelligence.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/delivery-intelligence/analyze`
   - `GET /api/v1/projects/{project_id}/delivery-intelligence`
   - `POST /api/v1/projects/{project_id}/delivery-intelligence/findings/{finding_id}/decision`
4. Database model storing the result
   - [apps/api/app/domains/delivery/delivery_intelligence_models.py](../apps/api/app/domains/delivery/delivery_intelligence_models.py): `DeliveryIntelligenceRun`, `DeliveryFinding`, `DeliveryFindingDecision`
5. Exact LLM invocation point
   - In [apps/api/app/domains/delivery/delivery_intelligence_service.py](../apps/api/app/domains/delivery/delivery_intelligence_service.py): provider call is routed through `get_ai_provider().complete(...)` when project consent is enabled
6. Structured output schema
   - [apps/api/app/domains/delivery/delivery_intelligence_schemas.py](../apps/api/app/domains/delivery/delivery_intelligence_schemas.py): `Assessment`, `DeliveryAnalyzeCreate`, `DeliveryRunOut`, `DeliveryFindingOut`
7. Specific automated test
   - [apps/api/tests/test_delivery_intelligence.py](../apps/api/tests/test_delivery_intelligence.py): `test_delivery_provider_validation_and_task_claims`
   - [apps/api/tests/test_delivery_intelligence.py](../apps/api/tests/test_delivery_intelligence.py): `test_delivery_intelligence_flags_failed_test_and_persists_review`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `promise-to-delivery analysis uses the provider, persists review, and reloads`
8. End-to-end acceptance result
   - Passed with a provider fixture: approved-baseline assessment, provenance, persisted human confirmation, and UI reload were exercised; deterministic failed-test rules remain authoritative
9. Missing behavior requiring implementation
   - Live-provider narrative quality was not run

## 8) AI Silent Risk Intelligence — deterministic signals plus mocked AI interpretation

1. Backend service and function performing the AI work
   - [apps/api/app/domains/risk/risk_service.py](../apps/api/app/domains/risk/risk_service.py): `refresh()`, `list_risks()`, `decide()`
   - [apps/api/app/workflow_explanations.py](../apps/api/app/workflow_explanations.py): queued, separate provider interpretation; cannot alter risk detection, severity, or review state
2. Frontend route and component
   - Route: `/projects/[id]/risks`
   - Component: [apps/web/src/components/project-risks.tsx](../apps/web/src/components/project-risks.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/risks/refresh`
   - `GET /api/v1/projects/{project_id}/risks`
   - `POST /api/v1/projects/{project_id}/risks/{risk_id}/decision`
   - `POST /api/v1/projects/{project_id}/risks/{risk_id}/explanation`
4. Database model storing the result
   - [apps/api/app/domains/risk/risk_models.py](../apps/api/app/domains/risk/risk_models.py): deterministic `ProjectRisk` plus persisted AI interpretation state
5. Exact LLM invocation point
   - [apps/api/app/workflow_explanations.py](../apps/api/app/workflow_explanations.py): `run_explanation()` invokes the configured provider with bounded risk context
6. Structured output schema
   - [apps/api/app/domains/risk/risk_schemas.py](../apps/api/app/domains/risk/risk_schemas.py): `RiskRefreshIn`, `RiskDecisionIn`, `RiskOut`
7. Specific automated test
   - [apps/api/tests/test_workflow_explanations.py](../apps/api/tests/test_workflow_explanations.py): `test_risk_interpretation_is_provider_backed_persisted_and_does_not_change_signal`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `silent risk interpretation reloads without changing its reviewed signal`
8. End-to-end acceptance result
   - Passed with a provider fixture: persisted risk receives a separate interpretation, the UI reloads it, and severity/review status remain unchanged; API tests cover invalid provider output and project isolation
9. Missing behavior requiring implementation
   - Live-provider acceptance was not run

## 9) AI Scope Creep and Profit Leak Intelligence

1. Backend service and function performing the AI work
   - [apps/api/app/domains/planning/planning_routes.py](../apps/api/app/domains/planning/planning_routes.py): `commercial_impact()` and `request_commercial_explanation()`
   - [apps/api/app/domains/planning/impact_service.py](../apps/api/app/domains/planning/impact_service.py): `commercial()`, `record_commercial()`
2. Frontend route and component
   - Route: `/projects/[id]/analysis` and `/projects/[id]/tasks`
   - Component: [apps/web/src/components/change-impact.tsx](../apps/web/src/components/change-impact.tsx)
3. API endpoint used
   - `GET /api/v1/projects/{project_id}/findings/{finding_id}/commercial-impact`
   - `POST /api/v1/projects/{project_id}/findings/{finding_id}/commercial-impact`
   - `POST /api/v1/projects/{project_id}/findings/{finding_id}/commercial-impact/explanation`
4. Database model storing the result
   - [apps/api/app/planning_models.py](../apps/api/app/planning_models.py): `CommercialAssessment`, `ProjectPlan`, `TaskPlan`, `Client`, etc.
5. Exact LLM invocation point
   - [apps/api/app/domains/planning/impact_service.py](../apps/api/app/domains/planning/impact_service.py) and [apps/api/app/workflow_explanations.py](../apps/api/app/workflow_explanations.py) queue the optional AI explanation; the actual model call is routed through the provider gateway
6. Structured output schema
   - [apps/api/app/domains/planning/planning_schemas.py](../apps/api/app/domains/planning/planning_schemas.py): `CommercialInput`, `CommercialImpactOut`
7. Specific automated test
   - [apps/api/tests/test_impact.py](../apps/api/tests/test_impact.py): `test_impact_is_advisory_versioned_and_reports_freeze_tasks`
   - [apps/api/tests/test_workflow_explanations.py](../apps/api/tests/test_workflow_explanations.py): provider-backed commercial explanation tests
   - [apps/web/tests/scope.spec.ts](../apps/web/tests/scope.spec.ts): `scope, impact, and commercial assessments persist through provider explanations and reload`
8. End-to-end acceptance result
   - Passed with a provider fixture: reviewer-entered hours/fees remain separate from deterministic calculations; the AI explanation persists and reloads separately from financial values
9. Missing behavior requiring implementation
   - Live-provider explanation quality was not run; financial assessments remain reviewer-entered and are not model-generated

## 10) AI Delivery Scenario Intelligence

1. Backend service and function performing the AI work
   - [apps/api/app/domains/scenarios/scenario_service.py](../apps/api/app/domains/scenarios/scenario_service.py): `simulate()`, `history()`
   - [apps/api/app/workflow_explanations.py](../apps/api/app/workflow_explanations.py) manages optional queued explanations
2. Frontend route and component
   - Route: `/projects/[id]/scenarios`
   - Component: [apps/web/src/components/scenario-analysis.tsx](../apps/web/src/components/scenario-analysis.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/scenarios`
   - `GET /api/v1/projects/{project_id}/scenarios`
   - `POST /api/v1/projects/{project_id}/scenarios/{scenario_id}/explanation`
4. Database model storing the result
   - [apps/api/app/scenario_models.py](../apps/api/app/scenario_models.py): `ScenarioRun`
5. Exact LLM invocation point
   - For explanation mode, the workflow uses the provider gateway through `workflow_explanations.enqueue()`; the scenario calculation itself is deterministic and does not depend on the model
6. Structured output schema
   - [apps/api/app/domains/scenarios/scenario_schemas.py](../apps/api/app/domains/scenarios/scenario_schemas.py): `ScenarioCreate`, `ScenarioOut`
7. Specific automated test
   - [apps/api/tests/test_scenarios.py](../apps/api/tests/test_scenarios.py): `test_scenario_simulation_uses_task_durations_and_dependencies`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `scenario explanation is provider-backed without changing the saved simulation`
8. End-to-end acceptance result
   - Passed with the workflow explanation fixture: the UI creates a persisted dependency-aware deterministic scenario, requests a separate provider explanation, and reloads both without changing the scenario result
9. Missing behavior requiring implementation
   - Live-provider narration quality and real queue infrastructure were not verified; scenario duration is deterministic, not an AI prediction

## 11) AI Recovery Copilot

1. Backend service and function performing the AI work
   - [apps/api/app/domains/recovery/recovery_service.py](../apps/api/app/domains/recovery/recovery_service.py): `create()`, `decide()`, `execute()`, `plans()`
2. Frontend route and component
   - Route: `/projects/[id]/recovery`
   - Component: [apps/web/src/components/recovery-copilot.tsx](../apps/web/src/components/recovery-copilot.tsx)
3. API endpoint used
   - `GET /api/v1/projects/{project_id}/recovery`
   - `POST /api/v1/projects/{project_id}/recovery`
   - `POST /api/v1/projects/{project_id}/recovery/{plan_id}/decision`
   - `POST /api/v1/projects/{project_id}/recovery/{plan_id}/execute`
4. Database model storing the result
   - [apps/api/app/domains/recovery/recovery_models.py](../apps/api/app/domains/recovery/recovery_models.py): `RecoveryPlan`, `RecoveryExecution`
5. Exact LLM invocation point
   - [apps/api/app/domains/recovery/recovery_service.py](../apps/api/app/domains/recovery/recovery_service.py): `_recommend()` calls `get_ai_provider().complete(...)` when project AI consent is enabled
6. Structured output schema
   - [apps/api/app/domains/recovery/recovery_schemas.py](../apps/api/app/domains/recovery/recovery_schemas.py): `RecoveryCreate`, `RecoveryDecision`, `RecoveryRecommendation`, `RecoveryPlanOut`, `RecoveryExecutionOut`
7. Specific automated test
   - [apps/api/tests/test_recovery.py](../apps/api/tests/test_recovery.py): `test_recovery_requires_approval_and_executes_internal_task`
   - [apps/api/tests/test_recovery.py](../apps/api/tests/test_recovery.py): `test_recovery_rejects_untrusted_model_record_references_and_shows_fallback`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `recovery copilot waits for provider output, human approval, and reload before execution`
8. End-to-end acceptance result
   - Passed with a provider fixture: recommendation completes and persists, lead approval is required, execution creates only an internal task, and the decision survives reload
9. Missing behavior requiring implementation
   - Live-provider recommendation quality was not run; external/client-facing and billing actions remain excluded

## 12) Project-Aware RAG Assistant

1. Backend service and function performing the AI work
   - [apps/api/app/assistant_service.py](../apps/api/app/assistant_service.py): `enqueue()`, `records()`, `answer()`, plus the retrieval and provider call path
2. Frontend route and component
   - Route: `/projects/[id]/assistant`
   - Component: [apps/web/src/components/project-assistant.tsx](../apps/web/src/components/project-assistant.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/assistant`
   - `GET /api/v1/projects/{project_id}/operations?kind=assistant`
4. Database model storing the result
   - [apps/api/app/operation_models.py](../apps/api/app/operation_models.py): `Operation` stores the assistant payload/result metadata; the assistant also reads project records from requirement, finding, risk, scenario, and commercial tables
5. Exact LLM invocation point
   - [apps/api/app/assistant_service.py](../apps/api/app/assistant_service.py): `gateway.complete(...)` after retrieval; returned citations are validated before persistence
6. Structured output schema
   - `AssistantQuestion`, `Statement`, `Answer` in [apps/api/app/assistant_service.py](../apps/api/app/assistant_service.py)
7. Specific automated test
   - [apps/api/tests/test_assistant.py](../apps/api/tests/test_assistant.py): `test_assistant_grounding_failure_cancellation_and_replay`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `project assistant answers from retrieved records and inspector reloads provenance`
8. End-to-end acceptance result
   - Passed with a provider fixture: retrieved records are sent to the model adapter, exact citations persist and display after reload, and the assistant remains read-only
9. Missing behavior requiring implementation
   - Live-provider answer quality was not run; semantic support still requires human review

## 13) AI Evaluation and Experimentation Lab

1. Backend service and function performing the AI work
   - [apps/api/app/domains/evaluation/evaluation_service.py](../apps/api/app/domains/evaluation/evaluation_service.py): `enqueue_evaluation()` and evaluation workers
   - [apps/api/app/domains/evaluation/evaluation_annotation_service.py](../apps/api/app/domains/evaluation/evaluation_annotation_service.py): human review and annotation persistence
2. Frontend route and component
   - Experiment action: `/projects/[id]/analysis`, under Advanced: AI Evaluation Lab, in [apps/web/src/components/experiment-comparison.tsx](../apps/web/src/components/experiment-comparison.tsx)
   - Human annotation review: `/projects/[id]/evaluation-lab`, in [apps/web/src/components/evaluation-review.tsx](../apps/web/src/components/evaluation-review.tsx)
3. API endpoint used
   - `GET /api/v1/projects/{project_id}/evaluation-catalog`
   - `POST /api/v1/projects/{project_id}/evaluation-jobs`
4. Database model storing the result
   - [apps/api/app/domains/evaluation/evaluation_models.py](../apps/api/app/domains/evaluation/evaluation_models.py): evaluation annotations and reviewed dataset snapshots; [apps/api/app/operation_models.py](../apps/api/app/operation_models.py): persisted evaluation operation results
5. Exact LLM invocation point
   - In [apps/api/app/domains/evaluation/evaluation_service.py](../apps/api/app/domains/evaluation/evaluation_service.py): the model call is wrapped by the provider gateway in the evaluation runner
6. Structured output schema
   - [apps/api/app/domains/evaluation/evaluation_schemas.py](../apps/api/app/domains/evaluation/evaluation_schemas.py) and [apps/api/app/domains/evaluation/evaluation_annotation_schemas.py](../apps/api/app/domains/evaluation/evaluation_annotation_schemas.py)
7. Specific automated test
   - [apps/api/tests/test_evaluation.py](../apps/api/tests/test_evaluation.py): `test_evaluation_writes_per_case_predictions_without_claiming_quality`
   - [apps/api/tests/test_evaluation_annotations.py](../apps/api/tests/test_evaluation_annotations.py): `test_human_evaluation_annotation_is_project_scoped_and_revisioned`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `evaluation lab persists a provider-backed synthetic comparison without claiming quality`
8. End-to-end acceptance result
   - Passed with a provider fixture: the UI starts a synthetic evaluation, model/embedding adapters execute, predictions and provenance persist across reload, and quality remains withheld for unreviewed labels
9. Missing behavior requiring implementation
   - Human-annotation API tests pass, but a full browser annotation/snapshot journey, human-reviewed held-out metric acceptance, and live-provider evaluation remain unverified

## 14) AI Execution Inspector

1. Backend service and function performing the AI work
   - [apps/api/app/domains/inspector/inspector_service.py](../apps/api/app/domains/inspector/inspector_service.py): `_safe_result()`, `runs()`
2. Frontend route and component
   - Route: `/projects/[id]/ai-inspector`
   - Component: [apps/web/src/components/ai-inspector.tsx](../apps/web/src/components/ai-inspector.tsx)
3. API endpoint used
   - `GET /api/v1/projects/{project_id}/ai-inspector`
4. Database model storing the result
   - [apps/api/app/operation_models.py](../apps/api/app/operation_models.py): `Operation` stores the execution metadata and sanitized result payload
5. Exact LLM invocation point
   - The inspector reads the persisted operation provenance and provider observations; it does not perform a new model call in the normal read path
6. Structured output schema
   - [apps/api/app/domains/inspector/inspector_schemas.py](../apps/api/app/domains/inspector/inspector_schemas.py): `InspectorRunOut`
7. Specific automated test
   - [apps/api/tests/test_inspector.py](../apps/api/tests/test_inspector.py): `test_ai_inspector_is_project_scoped_and_sanitized`
   - [apps/api/tests/test_inspector.py](../apps/api/tests/test_inspector.py): `test_inspector_exposes_ranked_trace_without_raw_candidate_content`
   - [apps/web/tests/ai-workflows.spec.ts](../apps/web/tests/ai-workflows.spec.ts): `project assistant answers from retrieved records and inspector reloads provenance`
8. End-to-end acceptance result
   - Passed with a provider fixture: the generated assistant operation appears in the Inspector UI with sanitized persisted provenance after navigation; API tests verify redaction and project isolation
9. Missing behavior requiring implementation
   - Full observability against production workers/providers was not run

## 15) AI-Powered Executive Reporting — provider-generated narrative verified with mock

1. Backend service and function performing the AI work
   - [apps/api/app/domains/reporting/report_service.py](../apps/api/app/domains/reporting/report_service.py): `freeze()`, `overview()`, `create_snapshot()`
   - [apps/api/app/domains/reporting/executive_report.py](../apps/api/app/domains/reporting/executive_report.py): bounded provider call, citation validation, explicit fallback, and immutable snapshot persistence
2. Frontend route and component
   - Route: `/reports` and the report/export entry points under the project workspace pages
   - Component: [apps/web/src/components/imports-reports.tsx](../apps/web/src/components/imports-reports.tsx)
3. API endpoint used
   - `POST /api/v1/projects/{project_id}/reports`
   - `GET /api/v1/projects/{project_id}/reports`
   - `GET /api/v1/projects/{project_id}/reports/{report_id}`
   - `GET /api/v1/projects/{project_id}/reports/{report_id}/download`
4. Database model storing the result
   - [apps/api/app/operation_models.py](../apps/api/app/operation_models.py): `ReportSnapshot`
5. Exact LLM invocation point
   - [apps/api/app/domains/reporting/executive_report.py](../apps/api/app/domains/reporting/executive_report.py): `run_report()` invokes the configured provider on frozen authorized project records
6. Structured output schema
   - [apps/api/app/domains/reporting/executive_report.py](../apps/api/app/domains/reporting/executive_report.py): `ExecutiveNarrative`; exact record IDs and contiguous quote validation
7. Specific automated test
   - [apps/api/tests/test_executive_reports.py](../apps/api/tests/test_executive_reports.py): `test_executive_report_ai_citations_fallback_history_and_download` (valid citations, hallucinated reference, provider error, revisions, downloads, authorization)
   - [apps/web/tests/requirement-quality.spec.ts](../apps/web/tests/requirement-quality.spec.ts): `requirement quality review and AI executive report persist, reload, and retain provenance`
8. End-to-end acceptance result
   - Passed with mock provider: generation, immutable persisted revision, preview/history reload, exact citations, Markdown/CSV download, and explicitly labeled deterministic fallback on provider/citation failure
9. Missing behavior requiring implementation
   - Live-provider acceptance was not run

## Conclusion

All 15 feature families have local fixture-backed workflow evidence recorded above, with shared journeys covering related features. This does not certify production readiness or model quality. Live-provider inference, production PostgreSQL/Redis/S3 workers, and human-reviewed held-out evaluation remain unverified; the full browser annotation/snapshot journey also remains unverified.
