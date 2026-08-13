"""Public interfaces required by the benchmark.

Keep these function names importable.  The data structures are deliberately
dependency-free so they can be used for validation of structured AI output.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PrimitiveKind(str, Enum):
    BOX = "box"
    CYLINDER = "cylinder"
    EXTRUDED_POLYGON = "extruded_polygon"


@dataclass(frozen=True)
class PrimitiveSpec:
    id: str
    label: str
    kind: PrimitiveKind
    center_mm: tuple[float, float, float]
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    size_mm: tuple[float, float, float] | None = None
    radius_mm: float | None = None
    height_mm: float | None = None
    points_mm: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class SceneSpec:
    units: str = "mm"
    components: tuple[PrimitiveSpec, ...] = ()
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


@dataclass(frozen=True)
class LocalSettings:
    reference_width_mm: float
    extrusion_depth_mm: float
    threshold: int | None = None
    invert: bool = False
    simplify_tolerance: float = 1.5


def load_document(data: bytes, mime_type: str, page_indices: list[int]) -> list[Any]:
    """Render the requested PNG/JPEG/PDF pages as images."""
    raise NotImplementedError


def reconstruct_local(image: Any, settings: LocalSettings) -> ReconstructionResult:
    """Reconstruct a dominant closed 2D profile without credentials."""
    raise NotImplementedError


def build_mesh(scene: SceneSpec) -> Any:
    """Build a mesh from validated additive primitives."""
    raise NotImplementedError


def export_stl(result: ReconstructionResult) -> bytes:
    """Export the reconstruction mesh as a binary or ASCII STL payload."""
    raise NotImplementedError
