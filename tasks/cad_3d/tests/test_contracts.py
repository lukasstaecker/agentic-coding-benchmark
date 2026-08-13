from __future__ import annotations

import pytest

from tasks.cad_3d.contracts import (
    PrimitiveKind,
    PrimitiveSpec,
    SceneSpec,
    scene_from_mapping,
    scene_to_mapping,
    validate_scene,
)


def test_scene_validation_accepts_a_valid_box() -> None:
    scene = SceneSpec(
        components=(
            PrimitiveSpec(
                id="base",
                label="Base plate",
                kind=PrimitiveKind.BOX,
                center_mm=(0, 0, 4),
                size_mm=(120, 60, 8),
            ),
        ),
        assumptions=("Dimensions inferred from the drawing",),
        confidence=0.5,
    )

    validate_scene(scene)
    assert scene_to_mapping(scene)["components"][0]["kind"] == "box"


def test_scene_from_mapping_accepts_wrapped_ai_response() -> None:
    scene = scene_from_mapping(
        {
            "scene": {
                "units": "mm",
                "confidence": 0.8,
                "assumptions": ["Hole location is centred"],
                "components": [
                    {
                        "id": "hole-profile",
                        "label": "Plate profile",
                        "kind": "extruded_polygon",
                        "center_mm": [0, 0, 0],
                        "height_mm": 8,
                        "points_mm": [[0, 0], [120, 0], [120, 60], [0, 60]],
                    }
                ],
            }
        }
    )

    assert scene.components[0].kind is PrimitiveKind.EXTRUDED_POLYGON
    assert scene.confidence == 0.8


@pytest.mark.parametrize(
    "payload",
    [
        {"units": "in", "components": []},
        {
            "units": "mm",
            "components": [
                {"id": "bad", "kind": "box", "center_mm": [0, 0, 0], "size_mm": [1, 2, 0]}
            ],
        },
        {
            "units": "mm",
            "components": [
                {
                    "id": "triangle",
                    "kind": "extruded_polygon",
                    "center_mm": [0, 0, 0],
                    "height_mm": 2,
                    "points_mm": [[0, 0], [1, 0]],
                }
            ],
        },
    ],
)
def test_scene_from_mapping_rejects_malformed_ai_responses(payload: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        scene_from_mapping(payload)


def test_scene_validation_rejects_invalid_confidence() -> None:
    with pytest.raises(ValueError):
        validate_scene(SceneSpec(confidence=1.5))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", None),
        ("id", {"value": "base"}),
        ("label", ["Base"]),
        ("kind", ["box"]),
    ],
)
def test_scene_from_mapping_rejects_non_string_component_fields(
    field: str, value: object
) -> None:
    component: dict[str, object] = {
        "id": "base",
        "label": "Base",
        "kind": "box",
        "center_mm": [0, 0, 0],
        "size_mm": [1, 2, 3],
    }
    component[field] = value

    with pytest.raises(ValueError):
        scene_from_mapping({"components": [component]})


@pytest.mark.parametrize("assumption", [None, {"text": "guess"}, ["guess"]])
def test_scene_from_mapping_rejects_non_string_assumptions(assumption: object) -> None:
    with pytest.raises(ValueError):
        scene_from_mapping({"components": [], "assumptions": [assumption]})


def test_scene_from_mapping_rejects_non_string_units() -> None:
    with pytest.raises(ValueError):
        scene_from_mapping({"units": ["mm"], "components": []})
