from __future__ import annotations

import shutil
from pathlib import Path

from .models import RunSpec

WORKSPACE_IGNORE = shutil.ignore_patterns(
    ".DS_Store",
    ".env",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "*.py[co]",
    "secrets.toml",
    "venv",
)


def prepare_workspace(spec: RunSpec, destination: Path, *, force: bool = False) -> Path:
    destination = destination.resolve()
    if destination.exists():
        if not force:
            raise FileExistsError(f"Workspace already exists: {destination}")
        shutil.rmtree(destination)
    shutil.copytree(spec.starter_snapshot, destination, ignore=WORKSPACE_IGNORE)
    if spec.overlay.exists():
        shutil.copytree(
            spec.overlay,
            destination,
            dirs_exist_ok=True,
            ignore=WORKSPACE_IGNORE,
        )
    return destination
