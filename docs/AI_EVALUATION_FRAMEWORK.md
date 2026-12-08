# AI Evaluation Framework

## Existing implementation

The framework is implemented in `apps/api/app/domains/evaluation/evaluation.py` and executed through the project evaluation API and worker.

It supports:

- Versioned synthetic and project datasets.
- Dataset SHA-256, source manifest and configuration SHA-256.
- Lexical, semantic and hybrid retrieval.
- Recall@1, Recall@3, Recall@5.
- Precision@1, Precision@3, Precision@5.
- MRR@5 and nDCG@5.
- Candidate/document coverage.
- Classification accuracy, per-class precision/recall/F1 and confusion matrix.
- Macro precision, recall and F1 behind the human-reviewed held-out gate.
- Citation validity rate, citation precision, citation coverage and unsupported-claim count.
- Failed-case records and provider-failure categories.
- Per-case timing and provider observations.

## Quality gates

Classification and independent retrieval metrics are withheld unless the fixture is explicitly human-reviewed, held out by family and complete for the selected cases. Agent-proposed evidence is not accepted as ground truth.

## Run

```powershell
& '.venv/Scripts/python.exe' -m pytest -q apps/api/tests/test_evaluation.py apps/api/tests/test_evaluation_jobs.py apps/api/tests/test_project_evaluation.py
```

The evaluation API is available from the project Evaluation Lab. Synthetic provider transmission requires explicit UI/API consent and the project lead must enable external AI processing.

## Current measured boundary

The repository has passing fixture/mock results and retrieval implementation tests, but no independent human-reviewed held-out benchmark. Therefore no model-quality or hybrid-superiority claim is made.
