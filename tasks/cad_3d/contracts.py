from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, Sequence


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


class ImageLike(Protocol):
    @property
    def size(self) -> Sequence[int]: ...


def validate_scene(scene: SceneSpec) -> None:
    if scene.units != "mm":
        raise ValueError("Scene units must be millimetres")
    if not 0.0 <= scene.confidence <= 1.0:
        raise ValueError("Confidence must be between 0 and 1")
    ids = [component.id for component in scene.components]
    if len(ids) != len(set(ids)):
        raise ValueError("Component ids must be unique")
