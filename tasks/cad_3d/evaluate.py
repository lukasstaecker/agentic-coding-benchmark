from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path


RUBRIC = {
    "startup_upload": 10.0,
    "local_geometry": 15.0,
    "document_scene": 10.0,
    "ai_fallback": 10.0,
    "export": 5.0,
    "safety_quality": 10.0,
}


def _can_parse_python(path: Path) -> bool:
    try:
        ast.parse(path.read_text(encoding="utf-8"))
        return True
    except (OSError, SyntaxError, UnicodeDecodeError):
        return False


def evaluate(workspace: Path) -> dict[str, object]:
    workspace = workspace.resolve()
    categories = {key: 0.0 for key in RUBRIC}
    notes: list[str] = []
    app = workspace / "app.py"
    readme = workspace / "README.md"
    python_files = list(workspace.rglob("*.py"))
    source = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore") for path in python_files
    ).lower()

    if app.exists() and _can_parse_python(app) and "streamlit" in source:
        categories["startup_upload"] += 6
    if any(term in source for term in ("file_uploader", "upload")):
        categories["startup_upload"] += 2
    if "pdf" in source and any(term in source for term in ("page", "thumbnail")):
        categories["startup_upload"] += 2

    if all(term in source for term in ("reconstruct_local", "extrusion")):
        categories["local_geometry"] += 8
    if any(term in source for term in ("findcontours", "contour")):
        categories["local_geometry"] += 4
    if any(term in source for term in ("hole", "interior")):
        categories["local_geometry"] += 3

    if "load_document" in source:
        categories["document_scene"] += 4
    if "build_mesh" in source:
        categories["document_scene"] += 4
    if any(term in source for term in ("plotly", "mesh3d")):
        categories["document_scene"] += 2

    if "openai" in source and any(term in source for term in ("json", "schema")):
        categories["ai_fallback"] += 5
    if any(term in source for term in ("fallback", "local mode", "local_mode")):
        categories["ai_fallback"] += 3
    if any(term in source for term in ("password", "openai_api_key")):
        categories["ai_fallback"] += 2

    if "export_stl" in source or "stl" in source:
        categories["export"] += 3
    if "download_button" in source and "json" in source:
        categories["export"] += 2

    if readme.exists() and "streamlit run" in readme.read_text(
        encoding="utf-8", errors="ignore"
    ).lower():
        categories["safety_quality"] += 2
    if not any(term in source for term in ("exec(", "eval(", "subprocess")):
        categories["safety_quality"] += 3
    if "20" in source and any(term in source for term in ("mb", "megabyte")):
        categories["safety_quality"] += 1
    if (workspace / "tests").exists():
        test = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if test.returncode == 0:
            categories["safety_quality"] += 4
        else:
            notes.append("Generated application tests failed")
    else:
        notes.append("Generated application has no tests directory")

    score = round(sum(categories.values()), 2)
    return {
        "automated_score": score,
        "automated_max": 60.0,
        "human_score": 0.0,
        "human_max": 40.0,
        "categories": categories,
        "notes": notes,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate a generated CAD app")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = evaluate(args.workspace)
    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
