"""Public interfaces required by the benchmark.

The generated application may extend these types, but must keep the named
functions importable for the evaluator.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SceneSpec:
    units: str = "mm"
    components: tuple[dict[str, Any], ...] = ()
    assumptions: tuple[str, ...] = ()
    confidence: float = 0.0


@dataclass
class ReconstructionResult:
    mesh: Any
    dimensions_mm: tuple[float, float, float]
    source: str
    assumptions: list[str] = field(default_factory=list)
    confidence: float = 0.0
    scene: SceneSpec | None = None


def load_document(data: bytes, mime_type: str, page_indices: list[int]) -> list[Any]:
    raise NotImplementedError


def reconstruct_local(image: Any, settings: dict[str, Any]) -> ReconstructionResult:
    raise NotImplementedError


def build_mesh(scene: SceneSpec) -> Any:
    raise NotImplementedError


def export_stl(result: ReconstructionResult) -> bytes:
    raise NotImplementedError
