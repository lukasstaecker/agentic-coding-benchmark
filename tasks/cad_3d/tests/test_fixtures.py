from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.mark.parametrize("name", ["plate_with_hole", "stepped_bracket"])
def test_fixture_has_original_png_pdf_and_metadata(name: str) -> None:
    fixture = FIXTURES / name
    metadata = json.loads((fixture / "ground_truth.json").read_text(encoding="utf-8"))

    assert (fixture / "input.png").is_file()
    assert (fixture / "input.pdf").is_file()
    assert metadata["units"] == "mm"
    assert metadata["dimension_tolerance_mm"] > 0
    assert metadata["expected_volume_mm3"] > 0


def test_plate_metadata_matches_analytic_volume() -> None:
    plate = json.loads((FIXTURES / "plate_with_hole" / "ground_truth.json").read_text())

    assert plate["dimensions_mm"] == [120.0, 60.0, 8.0]
    assert plate["profile"]["hole_diameters_mm"] == [24.0]
    assert plate["expected_volume_mm3"] == pytest.approx(53980.885, abs=0.001)


def test_bracket_metadata_describes_two_additive_components() -> None:
    bracket = json.loads((FIXTURES / "stepped_bracket" / "ground_truth.json").read_text())

    assert bracket["dimensions_mm"] == [100.0, 70.0, 40.0]
    assert [component["id"] for component in bracket["components"]] == ["base", "upright"]
