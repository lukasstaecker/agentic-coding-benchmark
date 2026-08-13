"""Generate the small, original benchmark drawings and ground-truth metadata."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).parent / "fixtures"
BLACK = "#17202a"
BLUE = "#21618c"
GRAY = "#566573"


def _save_pdf(image: Image.Image, path: Path) -> None:
    image.convert("RGB").save(path, "PDF", resolution=150.0)


def _line(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], label: str, *, vertical: bool = False) -> None:
    """Draw a compact engineering-style dimension line with extension lines."""

    draw.line((start, end), fill=BLUE, width=3)
    if vertical:
        for point in (start, end):
            draw.line((point[0] - 9, point[1] - 7, point[0] + 9, point[1] + 7), fill=BLUE, width=2)
        draw.text((start[0] - 62, (start[1] + end[1]) // 2 - 8), label, fill=BLUE)
    else:
        for point in (start, end):
            draw.line((point[0] - 7, point[1] + 9, point[0] + 7, point[1] - 9), fill=BLUE, width=2)
        draw.text(((start[0] + end[0]) // 2 - 20, start[1] - 28), label, fill=BLUE)


def _write_metadata(target: Path, metadata: dict[str, object]) -> None:
    (target / "ground_truth.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )


def plate() -> None:
    """A 120 x 60 x 8 mm plate with a centred 24 mm through-hole."""

    target = ROOT / "plate_with_hole"
    target.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1600, 1100), "white")
    draw = ImageDraw.Draw(image)
    draw.text((100, 65), "PLATE WITH THROUGH HOLE — ALL DIMENSIONS IN mm", fill=BLACK)
    left, top, right, bottom = 300, 280, 1260, 760
    draw.rectangle((left, top, right, bottom), outline=BLACK, width=8)
    draw.ellipse((684, 400, 876, 592), outline=BLACK, width=8)
    _line(draw, (left, 185), (right, 185), "120")
    draw.line((left, 205, left, top - 10), fill=GRAY, width=2)
    draw.line((right, 205, right, top - 10), fill=GRAY, width=2)
    _line(draw, (190, top), (190, bottom), "60", vertical=True)
    draw.line((210, top, left - 10, top), fill=GRAY, width=2)
    draw.line((210, bottom, left - 10, bottom), fill=GRAY, width=2)
    draw.line((780, 496, 1000, 496), fill=BLUE, width=2)
    draw.text((1010, 485), "Ø24 THRU", fill=BLUE)
    draw.text((575, 880), "THICKNESS 8", fill=BLACK)
    image.save(target / "input.png")
    _save_pdf(image, target / "input.pdf")
    _write_metadata(
        target,
        {
            "fixture_id": "plate_with_hole",
            "units": "mm",
            "dimensions_mm": [120.0, 60.0, 8.0],
            "dimension_tolerance_mm": 1.0,
            "profile": {"outer": "rectangle", "interior_holes": 1, "hole_diameters_mm": [24.0]},
            "expected_volume_mm3": 53980.885,
            "volume_tolerance_percent": 8.0,
            "expected_scene": {"minimum_components": 1, "requires_extruded_profile": True},
        },
    )


def bracket() -> None:
    """An additive two-box L bracket with a 100 x 70 x 40 mm envelope."""

    target = ROOT / "stepped_bracket"
    target.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1600, 1100), "white")
    draw = ImageDraw.Draw(image)
    draw.text((100, 65), "STEPPED L BRACKET — ALL DIMENSIONS IN mm", fill=BLACK)

    draw.text((155, 180), "FRONT", fill=GRAY)
    front = [(160, 650), (160, 290), (260, 290), (260, 560), (960, 560), (960, 650)]
    draw.line(front + [front[0]], fill=BLACK, width=8, joint="curve")
    _line(draw, (160, 740), (960, 740), "100")
    _line(draw, (80, 290), (80, 650), "40", vertical=True)
    draw.text((455, 520), "10 mm base", fill=BLUE)
    draw.text((270, 410), "10 mm upright", fill=BLUE)

    draw.text((1110, 180), "TOP", fill=GRAY)
    draw.rectangle((1080, 290, 1430, 535), outline=BLACK, width=8)
    _line(draw, (1080, 610), (1430, 610), "70")
    _line(draw, (1010, 290), (1010, 535), "100", vertical=True)
    image.save(target / "input.png")
    _save_pdf(image, target / "input.pdf")
    _write_metadata(
        target,
        {
            "fixture_id": "stepped_bracket",
            "units": "mm",
            "dimensions_mm": [100.0, 70.0, 40.0],
            "dimension_tolerance_mm": 2.0,
            "components": [
                {"id": "base", "kind": "box", "size_mm": [100.0, 70.0, 10.0]},
                {"id": "upright", "kind": "box", "size_mm": [100.0, 10.0, 30.0]},
            ],
            "expected_volume_mm3": 100000.0,
            "volume_tolerance_percent": 10.0,
            "expected_scene": {"minimum_components": 2, "requires_additive_primitives": True},
        },
    )


if __name__ == "__main__":
    plate()
    bracket()
    print(f"Generated fixtures under {ROOT}")
