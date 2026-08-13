"""Stable data contracts for the CAD drawing-to-3D benchmark.

The generated application owns the implementations of the four public
functions named in the task prompt.  This module deliberately contains only
portable, dependency-free scene types and validation so that both the
evaluator and generated applications can use the same normalised scene shape.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from typing import Any, Protocol


class PrimitiveKind(str, Enum):
    BOX = "box"
    CYLINDER = "cylinder"
    EXTRUDED_POLYGON = "extruded_polygon"


@dataclass(frozen=True)
class PrimitiveSpec:
    """One additive primitive in millimetres.

    ``box`` primitives require ``size_mm``; ``cylinder`` primitives require
    ``radius_mm`` and ``height_mm``; and ``extruded_polygon`` primitives
    require at least three ``points_mm`` and ``height_mm``.
    """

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


def _number(value: Any, name: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")  # noqa: TRY004
    number = float(value)
    if not isfinite(number) or (positive and number <= 0):
        qualifier = "positive finite" if positive else "finite"
        raise ValueError(f"{name} must be a {qualifier} number")
    return number


def _string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _triple(value: Any, name: str, *, positive: bool = False) -> tuple[float, float, float]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) != 3:
        raise ValueError(f"{name} must contain exactly three numbers")
    return tuple(_number(item, name, positive=positive) for item in value)  # type: ignore[return-value]


def _points(value: Any) -> tuple[tuple[float, float], ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) < 3:
        raise ValueError("points_mm must contain at least three points")
    parsed: list[tuple[float, float]] = []
    for point in value:
        if isinstance(point, (str, bytes)) or not isinstance(point, Sequence) or len(point) != 2:
            raise ValueError("Each points_mm entry must contain two numbers")
        parsed.append((_number(point[0], "point coordinate"), _number(point[1], "point coordinate")))
    return tuple(parsed)


def validate_scene(scene: SceneSpec) -> None:
    """Validate a scene before mesh construction or export.

    The validation intentionally rejects unknown units and non-finite numeric
    values so an AI response cannot create an unbounded or ambiguous model.
    """

    if not isinstance(scene, SceneSpec):
        raise ValueError("scene must be a SceneSpec")  # noqa: TRY004
    if scene.units != "mm":
        raise ValueError("Scene units must be millimetres")
    _number(scene.confidence, "confidence")
    if not 0.0 <= scene.confidence <= 1.0:
        raise ValueError("Confidence must be between 0 and 1")
    if not all(isinstance(assumption, str) and assumption.strip() for assumption in scene.assumptions):
        raise ValueError("Scene assumptions must be non-empty strings")

    ids: set[str] = set()
    for component in scene.components:
        if not isinstance(component, PrimitiveSpec):
            raise ValueError("Scene components must be PrimitiveSpec instances")  # noqa: TRY004
        if not component.id.strip() or not component.label.strip():
            raise ValueError("Component id and label must be non-empty")
        if component.id in ids:
            raise ValueError("Component ids must be unique")
        ids.add(component.id)
        _triple(component.center_mm, "center_mm")
        _triple(component.rotation_deg, "rotation_deg")

        if component.kind is PrimitiveKind.BOX:
            if component.size_mm is None:
                raise ValueError("Box primitives require size_mm")
            _triple(component.size_mm, "size_mm", positive=True)
        elif component.kind is PrimitiveKind.CYLINDER:
            if component.radius_mm is None or component.height_mm is None:
                raise ValueError("Cylinder primitives require radius_mm and height_mm")
            _number(component.radius_mm, "radius_mm", positive=True)
            _number(component.height_mm, "height_mm", positive=True)
        elif component.kind is PrimitiveKind.EXTRUDED_POLYGON:
            if component.height_mm is None:
                raise ValueError("Extruded polygons require height_mm")
            _number(component.height_mm, "height_mm", positive=True)
            _points(component.points_mm)
        else:  # Defensive even though PrimitiveKind is an enum.
            raise ValueError("Unsupported primitive kind")


def scene_from_mapping(payload: Mapping[str, Any]) -> SceneSpec:
    """Parse a JSON-compatible structured AI response into a validated scene."""

    if not isinstance(payload, Mapping):
        raise ValueError("AI response must be a JSON object")  # noqa: TRY004
    candidate = payload.get("scene", payload)
    if not isinstance(candidate, Mapping):
        raise ValueError("scene must be a JSON object")  # noqa: TRY004
    raw_components = candidate.get("components", [])
    if isinstance(raw_components, (str, bytes)) or not isinstance(raw_components, Sequence):
        raise ValueError("components must be a list")  # noqa: TRY004

    components: list[PrimitiveSpec] = []
    for raw in raw_components:
        if not isinstance(raw, Mapping):
            raise ValueError("Each component must be a JSON object")  # noqa: TRY004
        try:
            component_id = _string(raw["id"], "id")
            kind = PrimitiveKind(_string(raw["kind"], "kind"))
            component = PrimitiveSpec(
                id=component_id,
                label=_string(raw.get("label", component_id), "label"),
                kind=kind,
                center_mm=_triple(raw["center_mm"], "center_mm"),
                rotation_deg=_triple(raw.get("rotation_deg", (0, 0, 0)), "rotation_deg"),
                size_mm=(
                    _triple(raw["size_mm"], "size_mm", positive=True)
                    if raw.get("size_mm") is not None
                    else None
                ),
                radius_mm=(
                    _number(raw["radius_mm"], "radius_mm", positive=True)
                    if raw.get("radius_mm") is not None
                    else None
                ),
                height_mm=(
                    _number(raw["height_mm"], "height_mm", positive=True)
                    if raw.get("height_mm") is not None
                    else None
                ),
                points_mm=_points(raw["points_mm"]) if raw.get("points_mm") is not None else (),
            )
        except KeyError as exc:
            raise ValueError(f"Missing component field: {exc.args[0]}") from exc
        components.append(component)

    raw_assumptions = candidate.get("assumptions", [])
    if isinstance(raw_assumptions, (str, bytes)) or not isinstance(raw_assumptions, Sequence):
        raise ValueError("assumptions must be a list of strings")  # noqa: TRY004
    scene = SceneSpec(
        units=_string(candidate.get("units", "mm"), "units"),
        components=tuple(components),
        assumptions=tuple(_string(item, "assumption") for item in raw_assumptions),
        confidence=_number(candidate.get("confidence", 0.0), "confidence"),
    )
    validate_scene(scene)
    return scene


def scene_to_mapping(scene: SceneSpec) -> dict[str, Any]:
    """Return the canonical, JSON-serialisable scene representation."""

    validate_scene(scene)
    return {
        "units": scene.units,
        "components": [
            {
                "id": component.id,
                "label": component.label,
                "kind": component.kind.value,
                "center_mm": list(component.center_mm),
                "rotation_deg": list(component.rotation_deg),
                "size_mm": list(component.size_mm) if component.size_mm else None,
                "radius_mm": component.radius_mm,
                "height_mm": component.height_mm,
                "points_mm": [list(point) for point in component.points_mm],
            }
            for component in scene.components
        ],
        "assumptions": list(scene.assumptions),
        "confidence": scene.confidence,
    }
