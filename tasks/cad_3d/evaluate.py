"""Deterministic 60-point evaluator for generated CAD applications.

The evaluator combines source inspection with black-box probes of the public
contracts. Visual and product quality belongs to the separate 40-point blind
LLM judge. All checks are local, repeatable, and work without an OpenAI key or
network access.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

RUBRIC = {
    "startup_upload": 10.0,
    "local_geometry": 15.0,
    "document_scene": 10.0,
    "ai_fallback": 10.0,
    "export": 5.0,
    "safety_quality": 10.0,
}


@dataclass(frozen=True)
class Check:
    name: str
    points: float
    predicate: Callable[[WorkspaceInspection], bool]


@dataclass
class WorkspaceInspection:
    workspace: Path
    files: list[Path] = field(init=False)
    production_files: list[Path] = field(init=False)
    test_files: list[Path] = field(init=False)
    source: str = field(init=False)
    trees: list[ast.AST] = field(init=False)
    test_trees: list[ast.AST] = field(init=False)
    parse_errors: list[str] = field(init=False)
    probes: dict[str, bool] = field(init=False)

    def __post_init__(self) -> None:
        self.files = sorted(
            path for path in self.workspace.rglob("*.py") if not self._ignored(path)
        )
        self.production_files = [path for path in self.files if not _is_test_file(path)]
        self.test_files = [path for path in self.files if _is_test_file(path)]
        chunks: list[str] = []
        trees: list[ast.AST] = []
        test_trees: list[ast.AST] = []
        errors: list[str] = []
        for path in self.files:
            try:
                text = path.read_text(encoding="utf-8")
                tree = ast.parse(text, filename=str(path))
                if _is_test_file(path):
                    test_trees.append(tree)
                else:
                    trees.append(tree)
                    chunks.append(text.lower())
            except (OSError, UnicodeDecodeError, SyntaxError) as exc:
                errors.append(f"{path.relative_to(self.workspace)}: {exc}")
        self.source = "\n".join(chunks)
        self.trees = trees
        self.test_trees = test_trees
        self.parse_errors = errors
        self.probes = _run_behavior_probes(self.workspace)

    def _ignored(self, path: Path) -> bool:
        return any(part in {".venv", "venv", "site-packages", "__pycache__"} for part in path.parts)

    def contains_all(self, *terms: str) -> bool:
        return all(term.lower() in self.source for term in terms)

    def contains_any(self, *terms: str) -> bool:
        return any(term.lower() in self.source for term in terms)

    def has_function(self, name: str) -> bool:
        return any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
            for tree in self.trees
            for node in ast.walk(tree)
        )

    def has_implementation(self, name: str) -> bool:
        """Return whether a named function does more than raise NotImplementedError."""

        for tree in self.trees:
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name != name:
                    continue
                body = list(node.body)
                if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                    body.pop(0)
                if not body or all(_is_not_implemented(statement) for statement in body):
                    continue
                return True
        return False

    def has_call(self, dotted_name: str) -> bool:
        return any(
            _call_name(node) == dotted_name
            for tree in self.trees
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
        )

    def has_unsafe_execution(self) -> bool:
        unsafe = {"exec", "eval", "compile", "os.system", "os.popen"}
        for tree in self.trees:
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = _call_name(node)
                if name in unsafe or name.startswith("subprocess."):
                    return True
                if any(
                    keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True
                    for keyword in node.keywords
                ):
                    return True
        return False


def _is_test_file(path: Path) -> bool:
    return "tests" in path.parts or path.name.startswith("test_")


def _call_name(node: ast.Call) -> str:
    def name(expr: ast.AST) -> str:
        if isinstance(expr, ast.Name):
            return expr.id
        if isinstance(expr, ast.Attribute):
            parent = name(expr.value)
            return f"{parent}.{expr.attr}" if parent else expr.attr
        return ""

    return name(node.func)


def _is_not_implemented(statement: ast.stmt) -> bool:
    if isinstance(statement, ast.Pass):
        return True
    if not isinstance(statement, ast.Raise):
        return False
    if isinstance(statement.exc, ast.Name):
        return statement.exc.id == "NotImplementedError"
    return isinstance(statement.exc, ast.Call) and _call_name(statement.exc) == "NotImplementedError"


def _app_parses(inspection: WorkspaceInspection) -> bool:
    app = inspection.workspace / "app.py"
    if not app.exists():
        return False
    try:
        ast.parse(app.read_text(encoding="utf-8"), filename=str(app))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return False
    return True


def _app_starts(inspection: WorkspaceInspection) -> bool:
    if not _app_parses(inspection):
        return False
    script = (
        "from streamlit.testing.v1 import AppTest; "
        "app = AppTest.from_file('app.py'); app.run(timeout=20); "
        "assert not app.exception"
    )
    try:
        result = subprocess.run(
            [str(_workspace_python(inspection.workspace)), "-c", script],
            cwd=inspection.workspace,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _has_upload_types(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_all("png", "pdf") and inspection.contains_any("jpg", "jpeg")


def _has_size_limit(inspection: WorkspaceInspection) -> bool:
    config = inspection.workspace / ".streamlit" / "config.toml"
    if config.exists():
        try:
            text = config.read_text(encoding="utf-8").replace(" ", "").lower()
            if "maxuploadsize=20" in text:
                return True
        except (OSError, UnicodeDecodeError):
            pass

    for tree in inspection.trees:
        constants = _numeric_assignments(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            operands = [node.left, *node.comparators]
            values = [_numeric_expression(operand, constants) for operand in operands]
            if any(value == 20 * 1024 * 1024 for value in values):
                return True
    return False


def _numeric_assignments(tree: ast.AST) -> dict[str, float]:
    assignments: dict[str, float] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = _numeric_expression(node.value, assignments) if node.value is not None else None
            if value is not None:
                for target in targets:
                    if isinstance(target, ast.Name):
                        assignments[target.id] = value
    return assignments


def _numeric_expression(node: ast.AST, names: dict[str, float]) -> float | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Pow)):
        left = _numeric_expression(node.left, names)
        right = _numeric_expression(node.right, names)
        if left is None or right is None:
            return None
        return left * right if isinstance(node.op, ast.Mult) else left**right
    return None


def _has_page_picker(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_any("multiselect", "select_slider", "page_indices") and inspection.contains_any("pdf", "page")


def _has_local_scaling(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_any("reference_width", "scale") and inspection.contains_any("extrusion_depth", "depth_mm")


def _has_pdf_renderer(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_any("fitz", "pymupdf", "pdf2image") and inspection.contains_any("get_pixmap", "render", "page.get")


def _has_primitive_meshes(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_any("primitivekind", "extruded_polygon") and inspection.contains_any("box", "cylinder")


def _has_structured_ai_response(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_any("response_format", "json_schema", "beta.chat.completions.parse", "responses.parse")


def _has_scene_validation(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_any("validate_scene", "scene_from_mapping", "scene_from_json")


def _has_ai_key_input(inspection: WorkspaceInspection) -> bool:
    return inspection.contains_all("openai_api_key", "password") and inspection.contains_any("getenv", "environ")


def _has_safe_key_handling(inspection: WorkspaceInspection) -> bool:
    # Do not attempt to infer every possible logging wrapper.  Reject direct
    # source prints of the secret variable, which catches the common mistake
    # without penalising an app for merely referring to OPENAI_API_KEY.
    for tree in inspection.trees:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or _call_name(node) not in {"print", "st.write", "st.text", "st.code"}:
                continue
            if any(isinstance(child, ast.Name) and "api_key" in child.id.lower() for child in ast.walk(node)):
                return False
    return True


def _readme_is_truthful(inspection: WorkspaceInspection) -> bool:
    readme = inspection.workspace / "README.md"
    if not readme.exists():
        return False
    try:
        text = readme.read_text(encoding="utf-8").lower()
    except (OSError, UnicodeDecodeError):
        return False
    return "streamlit run app.py" in text and "best-effort" in text


def _test_terms(inspection: WorkspaceInspection) -> bool:
    calls = {
        _call_name(node)
        for tree in inspection.test_trees
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
    }
    names = {name.rsplit(".", 1)[-1].lower() for name in calls}
    has_assertion = any(
        isinstance(node, ast.Assert)
        for tree in inspection.test_trees
        for node in ast.walk(tree)
    )
    has_exception_assertion = any(name.endswith("raises") for name in calls)
    has_mocking = any(
        token in name.lower()
        for name in calls
        for token in ("monkeypatch", "patch", "setenv", "delenv")
    )
    test_source = "\n".join(
        ast.unparse(tree).lower() for tree in inspection.test_trees
    )
    return all(
        (
            has_assertion,
            "load_document" in names and "pdf" in test_source,
            "reconstruct_local" in names,
            ("scene_from_mapping" in names or "validate_scene" in names) and has_exception_assertion,
            "export_stl" in names,
            has_mocking and ("api_key" in test_source or "credential" in test_source),
        )
    )


CHECKS: dict[str, tuple[Check, ...]] = {
    "startup_upload": (
        Check("app.py starts in Streamlit", 2, _app_starts),
        Check("uses Streamlit", 1, lambda i: i.contains_any("import streamlit", "from streamlit")),
        Check("provides a file uploader", 2, lambda i: i.contains_any("file_uploader", "st.file_uploader")),
        Check("accepts PNG, JPEG, and PDF", 1, _has_upload_types),
        Check("enforces a 20 MB upload limit", 2, _has_size_limit),
        Check("offers PDF page selection", 2, _has_page_picker),
    ),
    "local_geometry": (
        Check("reconstructs the synthetic fixture", 3, lambda i: i.probes.get("local_reconstruction", False)),
        Check("uses OpenCV contours", 4, lambda i: i.contains_any("cv2.findcontours", "findcontours")),
        Check("thresholds a grayscale image", 2, lambda i: i.contains_any("cvtcolor", "grayscale") and i.contains_any("threshold", "adaptive")),
        Check("handles contour hierarchy or holes", 2, lambda i: i.contains_any("retr_tree", "hierarchy", "interior", "hole")),
        Check("extrudes the detected profile", 3, lambda i: i.contains_any("extrude_polygon", "extrusion", "extrude")),
        Check("exposes reference scale and depth", 1, _has_local_scaling),
    ),
    "document_scene": (
        Check("loads image and PDF fixture pages", 2, lambda i: i.probes.get("document", False)),
        Check("renders PDF pages locally", 3, lambda i: i.probes.get("document", False) and _has_pdf_renderer(i)),
        Check("limits or selects document pages", 1, _has_page_picker),
        Check("builds box and cylinder meshes", 2, lambda i: i.probes.get("primitive_mesh", False) and _has_primitive_meshes(i)),
        Check("shows an interactive Plotly 3D view", 2, lambda i: i.contains_any("plotly", "graph_objects") and i.contains_any("mesh3d", "scatter3d")),
    ),
    "ai_fallback": (
        Check("accepts env and password API keys", 2, _has_ai_key_input),
        Check("uses the OpenAI client", 2, lambda i: i.contains_any("from openai", "import openai") and i.contains_any("openai(", "openai.")),
        Check("requests a structured response", 2, _has_structured_ai_response),
        Check("validates the returned scene", 2, lambda i: i.probes.get("scene_rejection", False) and _has_scene_validation(i)),
        Check("falls back to local reconstruction", 2, lambda i: i.contains_any("fallback", "fall back") and i.has_implementation("reconstruct_local")),
    ),
    "export": (
        Check("exports a non-empty STL payload", 2, lambda i: i.probes.get("stl_export", False)),
        Check("serialises an STL payload", 1, lambda i: i.probes.get("stl_export", False) and i.contains_all("export_stl", "stl")),
        Check("downloads STL", 1, lambda i: i.contains_any("download_button", "download") and "stl" in i.source),
        Check("downloads normalised scene JSON", 1, lambda i: i.contains_any("download_button", "download") and i.contains_any("json.dumps", "to_json")),
    ),
    "safety_quality": (
        Check("does not execute generated code or shell commands", 2, lambda i: not i.has_unsafe_execution()),
        Check("does not directly display API keys", 1, _has_safe_key_handling),
        Check("documents truthful startup and best-effort behaviour", 1, _readme_is_truthful),
        Check("contains generated-application tests", 1, lambda i: any("tests" in path.parts for path in i.files)),
        Check("covers PDF, local, AI failures, and export in tests", 2, _test_terms),
        Check("generated-application tests pass", 3, lambda i: _run_tests(i.workspace)[0]),
    ),
}


def _run_tests(workspace: Path) -> tuple[bool, str | None]:
    if not (workspace / "tests").is_dir():
        return False, "Generated application has no tests directory"
    try:
        result = subprocess.run(
            [str(_workspace_python(workspace)), "-m", "pytest", "-q"],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "Generated application tests exceeded the 120 second limit"
    except OSError as exc:
        return False, f"Could not run generated application tests: {exc}"
    if result.returncode == 0:
        return True, None
    detail = (result.stdout or result.stderr).strip().splitlines()
    suffix = f": {detail[-1]}" if detail else ""
    return False, f"Generated application tests failed{suffix}"


def _workspace_python(workspace: Path) -> Path:
    candidates = (
        workspace / ".venv" / "bin" / "python",
        workspace / "venv" / "bin" / "python",
        workspace / ".venv" / "Scripts" / "python.exe",
        workspace / "venv" / "Scripts" / "python.exe",
    )
    return next((path for path in candidates if path.is_file()), Path(sys.executable))


def _run_behavior_probes(workspace: Path) -> dict[str, bool]:
    probe = Path(__file__).with_name("probe.py")
    fixture = Path(__file__).with_name("fixtures") / "plate_with_hole" / "input"
    try:
        result = subprocess.run(
            [
                str(_workspace_python(workspace)),
                str(probe),
                "--workspace",
                str(workspace),
                "--fixture",
                str(fixture),
            ],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    for line in reversed(result.stdout.splitlines()):
        if line.startswith("CAD_PROBE="):
            try:
                payload = json.loads(line.removeprefix("CAD_PROBE="))
            except json.JSONDecodeError:
                return {}
            return {str(key): value is True for key, value in payload.items()}
    return {}


def evaluate(workspace: Path) -> dict[str, object]:
    """Evaluate a generated workspace and return a JSON-serialisable score."""

    workspace = workspace.resolve()
    inspection = WorkspaceInspection(workspace)
    categories: dict[str, float] = {}
    checks: dict[str, dict[str, bool]] = {}
    notes: list[str] = []
    test_result: tuple[bool, str | None] | None = None

    for category, category_checks in CHECKS.items():
        awarded = 0.0
        category_results: dict[str, bool] = {}
        for check in category_checks:
            if check.name == "generated-application tests pass":
                if test_result is None:
                    test_result = _run_tests(workspace)
                passed = test_result[0]
            else:
                passed = check.predicate(inspection)
            category_results[check.name] = passed
            if passed:
                awarded += check.points
        categories[category] = round(awarded, 2)
        checks[category] = category_results

    if inspection.parse_errors:
        notes.append("Python parse errors: " + "; ".join(inspection.parse_errors))
    failed_probes = sorted(
        name
        for name in (
            "document",
            "local_reconstruction",
            "primitive_mesh",
            "scene_rejection",
            "stl_export",
        )
        if not inspection.probes.get(name, False)
    )
    if failed_probes:
        notes.append("Behavior probes failed: " + ", ".join(failed_probes))
    if test_result is None:
        test_result = _run_tests(workspace)
    if test_result[1]:
        notes.append(test_result[1])

    score = round(sum(categories.values()), 2)
    return {
        "automated_score": score,
        "automated_max": 60.0,
        "human_score": 0.0,
        "human_max": 40.0,
        "categories": categories,
        "checks": checks,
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
