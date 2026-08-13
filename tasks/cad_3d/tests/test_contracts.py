import pytest

from tasks.cad_3d.contracts import SceneSpec, validate_scene


def test_scene_validation_accepts_mm_confidence() -> None:
    validate_scene(SceneSpec(confidence=0.5))


def test_scene_validation_rejects_invalid_confidence() -> None:
    with pytest.raises(ValueError):
        validate_scene(SceneSpec(confidence=1.5))
