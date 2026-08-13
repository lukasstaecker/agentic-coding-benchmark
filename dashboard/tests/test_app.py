from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_dashboard_renders_available_runs_without_exceptions():
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(app_path, default_timeout=10).run()
    assert not app.exception
    assert app.selectbox
    assert len(app.selectbox[0].options) >= 1
