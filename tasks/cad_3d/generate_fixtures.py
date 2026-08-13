"""Generate the small, original benchmark drawings and ground-truth metadata."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).parent / "fixtures"


def _save_pdf(image: Image.Image, path: Path) -> None:
    image.convert("RGB").save(path, "PDF", resolution=150.0)


def plate() -> None:
    target = ROOT / "plate_with_hole"
    target.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1200, 800), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((150, 150, 1050, 650), outline="black", width=8)
    draw.ellipse((480, 280, 720, 520), outline="black", width=8)
    draw.text((520, 90), "120 mm", fill="black")
    draw.text((35, 380), "60 mm", fill="black")
    draw.text((535, 530), "Ø 24 mm", fill="black")
    draw.text((500, 700), "THICKNESS 8 mm", fill="black")
    image.save(target / "input.png")
    _save_pdf(image, target / "input.pdf")
    (target / "ground_truth.json").write_text(
        json.dumps(
            {
                "dimensions_mm": [120, 60, 8],
                "hole_diameter_mm": 24,
                "expected_volume_mm3": 564761.1,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def bracket() -> None:
    target = ROOT / "stepped_bracket"
    target.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1400, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.text((120, 60), "FRONT", fill="black")
    draw.polygon(
        [(100, 650), (100, 180), (300, 180), (300, 480), (650, 480), (650, 650)],
        outline="black",
    )
    draw.text((800, 60), "TOP", fill="black")
    draw.rectangle((780, 180, 1280, 480), outline="black", width=8)
    draw.text((800, 550), "RIGHT", fill="black")
    draw.rectangle((780, 600, 1080, 800), outline="black", width=8)
    draw.text((115, 700), "100 × 70 × 40 mm", fill="black")
    image.save(target / "input.png")
    _save_pdf(image, target / "input.pdf")
    (target / "ground_truth.json").write_text(
        json.dumps(
            {
                "dimensions_mm": [100, 70, 40],
                "components": 2,
                "description": "Additive L-shaped stepped bracket",
            },
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    plate()
    bracket()
    print(f"Generated fixtures under {ROOT}")
