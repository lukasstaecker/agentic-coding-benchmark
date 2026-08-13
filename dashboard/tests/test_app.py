import subprocess
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_dashboard_renders_available_runs_without_exceptions():
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(app_path, default_timeout=10).run()
    assert not app.exception
    assert app.selectbox
    assert set(app.selectbox[0].options) == {"Vanilla", "Skills", "Subagents"}


def test_dashboard_can_execute_when_only_its_directory_is_on_python_path(tmp_path):
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    command = """
import runpy
import sys

app_path = sys.argv[1]
app_directory = sys.argv[2]
sys.path = [app_directory] + [entry for entry in sys.path if entry != '']
runpy.run_path(app_path, run_name='__main__')
"""

    result = subprocess.run(
        [sys.executable, "-c", command, str(app_path), str(app_path.parent)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "ModuleNotFoundError" not in result.stderr
