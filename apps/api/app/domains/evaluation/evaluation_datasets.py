"""Versioned synthetic datasets used by the project-scoped evaluation lab."""

import re
from pathlib import Path

_DATASET_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,99}$")
_DATASET_ROOT = Path(__file__).resolve().parents[5] / "datasets" / "eval"


def evaluation_datasets() -> list[Path]:
    return sorted(path for path in _DATASET_ROOT.glob("*.json") if path.is_file())


def evaluation_dataset_path(dataset_id: str) -> Path | None:
    if not _DATASET_ID.fullmatch(dataset_id):
        return None
    path = _DATASET_ROOT / f"{dataset_id}.json"
    return path if path.is_file() else None
