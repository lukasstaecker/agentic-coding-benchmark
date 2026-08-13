from __future__ import annotations

import shutil
from pathlib import Path

from .models import RunSpec


def prepare_workspace(spec: RunSpec, destination: Path, *, force: bool = False) -> Path:
    destination = destination.resolve()
    if destination.exists():
        if not force:
            raise FileExistsError(f"Workspace already exists: {destination}")
        shutil.rmtree(destination)
    shutil.copytree(spec.starter_snapshot, destination)
    if spec.overlay.exists():
        shutil.copytree(spec.overlay, destination, dirs_exist_ok=True)
    return destination
