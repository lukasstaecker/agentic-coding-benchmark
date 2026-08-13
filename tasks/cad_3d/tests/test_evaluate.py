from __future__ import annotations

import json
from pathlib import Path

from tasks.cad_3d.evaluate import RUBRIC, evaluate


def _write_complete_workspace(workspace: Path) -> None:
    (workspace / "tests").mkdir()
    (workspace / "README.md").write_text(
        "# CAD app\n\nstreamlit run app.py\n\nThis is a best-effort reconstruction.\n",
        encoding="utf-8",
    )
    (workspace / "tests" / "test_application.py").write_text(
        "# PDF page local reconstruct malformed api_key stl export\ndef test_application():\n    assert True\n",
        encoding="utf-8",
    )
    (workspace / "app.py").write_text(
        '''import json
import os
import cv2
import fitz
import streamlit as st
import trimesh
from openai import OpenAI
from plotly import graph_objects as go

def load_document(data, mime_type, page_indices):
    document = fitz.open(stream=data, filetype="pdf")
    return [document[page].get_pixmap() for page in page_indices]

def reconstruct_local(image, settings):
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    _, binary = cv2.threshold(gray, 120, 255, cv2.THRESH_BINARY)
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    profile = trimesh.creation.extrude_polygon(contours[0], settings.extrusion_depth_mm)
    return profile  # reference_width and hole hierarchy are considered

def build_mesh(scene):
    primitive_kind = "extruded_polygon box cylinder"
    return primitive_kind

def export_stl(result):
    return result.export(file_type="stl")

def validate_scene(scene):
    return scene

def ai_mode(selected_pages, hint, settings):
    api_key = os.getenv("OPENAI_API_KEY") or st.text_input("API key", type="password")
    try:
        client = OpenAI(api_key=api_key)
        response = client.responses.create(response_format={"type": "json_schema"})
        return validate_scene(response)
    except Exception:
        return reconstruct_local(selected_pages[0], settings)  # fallback

uploaded = st.file_uploader("Drawing", type=["png", "jpg", "jpeg", "pdf"])
st.caption("20 MB maximum upload")
page_indices = st.multiselect("PDF pages", [0, 1, 2], max_selections=3)
reference_width = st.number_input("Reference width")
extrusion_depth = st.number_input("Extrusion depth")
st.plotly_chart(go.Figure(data=[go.Mesh3d()]))
st.download_button("Download STL", data=b"solid", file_name="model.stl")
st.download_button("Download JSON", data=json.dumps({}), file_name="scene.json")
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
