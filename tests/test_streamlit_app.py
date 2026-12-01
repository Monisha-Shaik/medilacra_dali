"""Optional UI smoke tests; install requirements-ui.txt to run."""
from pathlib import Path
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "medi_lacra_app.py"


def test_workbench_navigation(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDILACRA_DB_PATH", str(tmp_path / "dali.duckdb"))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception and not app.error
    for page in ("Reality Explorer", "SQL Viewer", "Reference Data", "Generation Runs",
                 "Documentation Generator", "Attachment Lab", "Record Comparison"):
        app.radio[0].set_value(page).run()
        assert not app.exception and not app.error
    app.radio[0].set_value("Generate Reality").run()
    assert not app.exception and not app.error


def test_generate_and_explore(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDILACRA_DB_PATH", str(tmp_path / "dali.duckdb"))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    next(b for b in app.button if b.label == "Generate and persist").click().run()
    assert not app.exception and not app.error
    assert any("Persisted generation run" in s.value for s in app.success)
    for page in ("Reality Explorer", "Generation Runs", "Reference Data", "SQL Viewer"):
        app.radio[0].set_value(page).run()
        assert not app.exception and not app.error
    next(b for b in app.button if b.label == "Run query").click().run()
    assert not app.exception and not app.error


def test_documentation_attachment_workbench(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDILACRA_DB_PATH", str(tmp_path / "dali.duckdb"))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    next(b for b in app.button if b.label == "Generate and persist").click().run()
    assert not app.exception and not app.error
    app.radio[0].set_value("Documentation Generator").run()
    next(b for b in app.button if b.label == "Generate and persist documentation").click().run()
    assert not app.exception and not app.error
    assert any("Persisted documentation run" in s.value for s in app.success)
    app.radio[0].set_value("Attachment Lab").run()
    next(b for b in app.button if b.label == "Apply and persist attachment").click().run()
    assert not app.exception and not app.error
    assert any("Persisted attachment run" in s.value for s in app.success)
    app.radio[0].set_value("Record Comparison").run()
    assert not app.exception and not app.error
    assert any("Control:" in s.value for s in app.success)
