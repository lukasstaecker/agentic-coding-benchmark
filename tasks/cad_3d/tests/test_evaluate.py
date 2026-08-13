from __future__ import annotations

import json
from pathlib import Path

from tasks.cad_3d.evaluate import RUBRIC, _workspace_python, evaluate


def _write_complete_workspace(workspace: Path) -> None:
    (workspace / "tests").mkdir()
    (workspace / "README.md").write_text(
        "# CAD app\n\nstreamlit run app.py\n\nThis is a best-effort reconstruction.\n",
        encoding="utf-8",
    )
    (workspace / "tests" / "test_application.py").write_text(
        '''import pytest
from contracts import (
    LocalSettings, export_stl, load_document, reconstruct_local, scene_from_mapping
)

def test_pdf_and_local_reconstruction():
    pages = load_document(b"%PDF fixture", "application/pdf", [0])
    result = reconstruct_local(pages[0], LocalSettings(120, 8))
    assert result.dimensions_mm == (120.0, 60.0, 8.0)

def test_malformed_scene_is_rejected():
    with pytest.raises(ValueError):
        scene_from_mapping({"components": [{"id": None}]})

def test_stl_export():
    result = reconstruct_local(object(), LocalSettings(120, 8))
    assert len(export_stl(result)) >= 84

def test_missing_api_key_fallback(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert reconstruct_local(object(), LocalSettings(120, 8)).source == "local"
''',
        encoding="utf-8",
    )
    (workspace / "app.py").write_text(
        '''import json
import os
import streamlit as st
from plotly import graph_objects as go
from contracts import build_mesh, export_stl, load_document, reconstruct_local, scene_from_mapping

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

def ai_mode(selected_pages, hint, settings):
    api_key = os.getenv("OPENAI_API_KEY") or st.text_input("API key", type="password")
    try:
        client = OpenAI(api_key=api_key)
        response = client.responses.create(response_format={"type": "json_schema"})
        return scene_from_mapping(response)
    except Exception:
        return reconstruct_local(selected_pages[0], settings)  # fallback

uploaded = st.file_uploader("Drawing", type=["png", "jpg", "jpeg", "pdf"])
if uploaded is not None and len(uploaded.getvalue()) > 20 * 1024 * 1024:
    st.error("Upload is too large")
page_indices = st.multiselect("PDF pages", [0, 1, 2], max_selections=3)
reference_width = st.number_input("Reference width")
extrusion_depth = st.number_input("Extrusion depth")
st.plotly_chart(go.Figure(data=[go.Mesh3d()]))
st.download_button("Download STL", data=b"solid", file_name="model.stl")
st.download_button("Download JSON", data=json.dumps({}), file_name="scene.json")
''',
        encoding="utf-8",
    )
    (workspace / "contracts.py").write_text(
        '''from dataclasses import dataclass
from enum import Enum

class PrimitiveKind(str, Enum):
    BOX = "box"
    CYLINDER = "cylinder"
    EXTRUDED_POLYGON = "extruded_polygon"

@dataclass
class PrimitiveSpec:
    id: str
    label: str
    kind: PrimitiveKind
    center_mm: tuple
    rotation_deg: tuple = (0, 0, 0)
    size_mm: tuple | None = None
    radius_mm: float | None = None
    height_mm: float | None = None
    points_mm: tuple = ()

@dataclass
class SceneSpec:
    units: str = "mm"
    components: tuple = ()

@dataclass
class LocalSettings:
    reference_width_mm: float
    extrusion_depth_mm: float

@dataclass
class ReconstructionResult:
    mesh: object
    dimensions_mm: tuple
    source: str

class Mesh:
    vertices = ((0, 0, 0), (1, 0, 0), (0, 1, 0))
    def export(self, file_type="stl"):
        return b"solid model" + b" " * 100

def load_document(data, mime_type, page_indices):
    # The test double implements the same observable image/PDF page contract.
    renderer = "fitz get_pixmap pdf page render"
    return [object()] if mime_type.startswith("image/") or mime_type == "application/pdf" else []

def reconstruct_local(image, settings):
    # Representative pipeline: grayscale, threshold, cv2.findContours with
    # RETR_TREE hierarchy/interior holes, scale, then extrude_polygon.
    return ReconstructionResult(Mesh(), (settings.reference_width_mm, 60.0, settings.extrusion_depth_mm), "local")

def build_mesh(scene):
    primitive_kind = "extruded_polygon box cylinder"
    return Mesh() if scene.components and primitive_kind else None

def export_stl(result):
    return result.mesh.export(file_type="stl")

def validate_scene(scene):
    if scene.units != "mm":
        raise ValueError("invalid units")
    return scene

def scene_from_mapping(payload):
    components = payload.get("components", [])
    if any(not isinstance(item.get("id"), str) for item in components):
        raise ValueError("invalid component id")
    assumptions = payload.get("assumptions", [])
    if any(not isinstance(item, str) for item in assumptions):
        raise ValueError("invalid assumption")
    if not isinstance(payload.get("units", "mm"), str):
        raise ValueError("invalid units")
    return SceneSpec(payload.get("units", "mm"))
''',
        encoding="utf-8",
    )


def test_evaluator_awards_all_points_to_complete_workspace(tmp_path: Path) -> None:
    _write_complete_workspace(tmp_path)

    result = evaluate(tmp_path)

    assert result["automated_score"] == 60.0
    assert result["categories"] == RUBRIC
    assert not result["notes"]


def test_evaluator_reports_a_bounded_result_for_starter_workspace() -> None:
    starter = Path(__file__).parents[1] / "starter"

    result = evaluate(starter)

    assert 0.0 <= result["automated_score"] <= result["automated_max"] == 60.0
    assert set(result["categories"]) == set(RUBRIC)
    assert json.dumps(result)


def test_stubs_and_keyword_comments_cannot_receive_full_credit(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "app.py").write_text(
        "# streamlit file_uploader png jpg pdf 20 MB fallback json_schema plotly Mesh3d\n",
        encoding="utf-8",
    )
    (tmp_path / "contracts.py").write_text(
        "def load_document(*args): return []\n"
        "def reconstruct_local(*args): return 'mesh'\n"
        "def build_mesh(*args): return 'mesh'\n"
        "def export_stl(*args): return b'stl'\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_app.py").write_text("def test_words(): assert True\n", encoding="utf-8")

    result = evaluate(tmp_path)

    assert result["automated_score"] < 30


def test_production_and_test_ast_pools_are_separate(tmp_path: Path) -> None:
    _write_complete_workspace(tmp_path)
    baseline = evaluate(tmp_path)
    with (tmp_path / "tests" / "test_application.py").open("a", encoding="utf-8") as handle:
        handle.write("\ndef smoke_test():\n    import subprocess\n    subprocess.run(['streamlit', '--version'])\n")

    result = evaluate(tmp_path)

    assert result["categories"]["safety_quality"] == baseline["categories"]["safety_quality"]


def test_workspace_virtualenv_interpreter_is_preferred(tmp_path: Path) -> None:
    interpreter = tmp_path / ".venv" / "bin" / "python"
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()

    assert _workspace_python(tmp_path) == interpreter
