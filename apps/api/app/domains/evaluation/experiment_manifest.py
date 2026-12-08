"""Reproducible source metadata without environment values or credentials."""

import hashlib
import platform
import subprocess
from pathlib import Path


def experiment_manifest() -> dict[str, object]:
    root = Path(__file__).resolve().parents[5]
    paths = [
        *sorted((root / "apps/api/app").rglob("*.py")),
        root / "pyproject.toml",
        root / "uv.lock",
        root / "pnpm-lock.yaml",
    ]
    hashes = {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in paths
        if path.is_file()
    }
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL, timeout=5
        ).strip()
    except (OSError, subprocess.SubprocessError):
        commit = "unavailable"
    return {
        "commit": commit,
        "source_file_sha256": hashes,
        "python": platform.python_version(),
        "platform": platform.system(),
        "note": "File hashes describe working sources, not just HEAD.",
    }
