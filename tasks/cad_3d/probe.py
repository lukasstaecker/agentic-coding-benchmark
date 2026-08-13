"""Black-box capability probes for a generated CAD application.

This module is executed with the generated workspace's Python interpreter.
It deliberately uses only the public task contracts and JSON-serialisable
results so the benchmark evaluator does not depend on a particular CAD stack.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import sys
from pathlib import Path
from typing import Any


def _module_with_contracts(workspace: Path) -> Any:
    sys.path.insert(0, str(workspace))
    contracts = importlib.import_module("contracts")
    required = ("load_document", "reconstruct_local", "build_mesh", "export_stl")
    if all(callable(getattr(contracts, name, None)) for name in required):
        return contracts
    return importlib.import_module("app")


def _dimensions(result: Any) -> tuple[float, float, float]:
    values = tuple(float(value) for value in result.dimensions_mm)
    if len(values) != 3 or not all(math.isfinite(value) and value > 0 for value in values):
        raise AssertionError("reconstruction dimensions must be three positive finite values")
    return values  # type: ignore[return-value]


def _mesh_is_nonempty(mesh: Any) -> bool:
    if mesh is None or isinstance(mesh, (str, bytes, int, float, bool)):
        return False
    vertices = getattr(mesh, "vertices", None)
    if vertices is not None:
        try:
            return len(vertices) >= 3
        except TypeError:
            return False
    geometry = getattr(mesh, "geometry", None)
    if geometry is not None:
        try:
            return len(geometry) > 0
        except TypeError:
            return False
    return callable(getattr(mesh, "export", None))


def run(workspace: Path, fixture: Path) -> dict[str, bool]:
    module = _module_with_contracts(workspace)
    checks = {
        "document": False,
        "local_reconstruction": False,
        "primitive_mesh": False,
        "stl_export": False,
        "scene_rejection": False,
    }

    try:
        png = fixture.with_suffix(".png").read_bytes()
        pdf = fixture.with_suffix(".pdf").read_bytes()
        png_pages = module.load_document(png, "image/png", [0])
        pdf_pages = module.load_document(pdf, "application/pdf", [0])
        checks["document"] = len(png_pages) == 1 and len(pdf_pages) == 1
    except Exception:  # noqa: BLE001 - generated application code is untrusted
        png_pages = []

    local_result = None
    try:
        if not png_pages:
            raise AssertionError("document loading failed")
        settings = module.LocalSettings(reference_width_mm=120.0, extrusion_depth_mm=8.0)
        local_result = module.reconstruct_local(png_pages[0], settings)
        dimensions = _dimensions(local_result)
        checks["local_reconstruction"] = (
            105.0 <= max(dimensions) <= 135.0
            and any(abs(value - 8.0) <= 2.0 for value in dimensions)
            and _mesh_is_nonempty(local_result.mesh)
        )
    except Exception:  # noqa: BLE001 - one failed capability must not stop the probe
        checks["local_reconstruction"] = False

    try:
        box = module.PrimitiveSpec(
            id="base",
            label="Base",
            kind=module.PrimitiveKind.BOX,
            center_mm=(0.0, 0.0, 5.0),
            size_mm=(40.0, 20.0, 10.0),
        )
        cylinder = module.PrimitiveSpec(
            id="post",
            label="Post",
            kind=module.PrimitiveKind.CYLINDER,
            center_mm=(0.0, 0.0, 15.0),
            radius_mm=4.0,
            height_mm=20.0,
        )
        mesh = module.build_mesh(module.SceneSpec(components=(box, cylinder)))
        checks["primitive_mesh"] = _mesh_is_nonempty(mesh)
    except Exception:  # noqa: BLE001 - one failed capability must not stop the probe
        checks["primitive_mesh"] = False

    try:
        if local_result is None:
            raise AssertionError("local reconstruction failed")
        payload = module.export_stl(local_result)
        checks["stl_export"] = isinstance(payload, bytes) and len(payload) >= 84
    except Exception:  # noqa: BLE001 - one failed capability must not stop the probe
        checks["stl_export"] = False

    parser = getattr(module, "scene_from_mapping", None)
    if callable(parser):
        malformed = (
            {"components": [{"id": None, "kind": "box", "center_mm": [0, 0, 0], "size_mm": [1, 1, 1]}]},
            {"assumptions": [{"invented": True}], "components": []},
            {"units": ["mm"], "components": []},
        )
        checks["scene_rejection"] = all(_raises_value_error(parser, item) for item in malformed)

    return checks


def _raises_value_error(function: Any, payload: dict[str, Any]) -> bool:
    try:
        function(payload)
    except (TypeError, ValueError):
        return True
    except Exception:  # noqa: BLE001 - malformed generated parsers may fail arbitrarily
        return False
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args.workspace.resolve(), args.fixture.resolve())
    except Exception as exc:  # noqa: BLE001 - return a machine-readable probe failure
        result = {"probe_error": f"{type(exc).__name__}: {exc}"}
    print("CAD_PROBE=" + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
