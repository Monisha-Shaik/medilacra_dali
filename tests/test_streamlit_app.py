"""Optional UI smoke tests; install requirements-ui.txt to run."""
from pathlib import Path
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest
from dataset_registry import dataset_registry

APP = Path(__file__).resolve().parents[1] / "medi_lacra_app.py"


def launch(tmp_path, monkeypatch):
    db = tmp_path / "dali.duckdb"
    monkeypatch.setenv("MEDILACRA_DB_PATH", str(db))
    return AppTest.from_file(str(APP), default_timeout=30).run(), db


def category(app, name, view=None):
    app.radio(key="category").set_value(name).run()
    if view is not None:
        keys = {"Reality": "reality_view", "Clinical Workflow": "clinical_view", "Experiments": "experiment_view", "Utilities": "utilities_view"}
        app.radio(key=keys[name]).set_value(view).run()
    assert not app.exception and not app.error


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception and not app.error


def test_workbench_navigation(tmp_path, monkeypatch):
    app, _ = launch(tmp_path, monkeypatch)
    assert not app.exception and not app.error
    for name, view in (("Reality", "Explore"), ("Reality", "Datasets"),
                       ("Utilities", "SQL Viewer"), ("Utilities", "Reference Data"),
                       ("Clinical Workflow", "Generate"), ("Experiments", "Attachment Lab"),
                       ("Experiments", "Record Comparison"), ("Reality", "Generate")):
        category(app, name, view)


def test_generate_and_explore(tmp_path, monkeypatch):
    app, db = launch(tmp_path, monkeypatch)
    click(app, "Generate and persist")
    assert any("Persisted generation run" in s.value for s in app.success)
    first = dataset_registry(db)[0]
    assert first["display_name"] == "Allergy exercise"
    category(app, "Reality", "Explore")
    assert any(m.label == "Patients" and m.value == "3" for m in app.metric)
    category(app, "Reality", "Datasets")
    click(app, "Load configuration into Generate")
    assert app.radio(key="reality_view").value == "Generate"
    assert next(w for w in app.text_input if w.label == "Dataset name").value == "Allergy exercise — repeat"
    click(app, "Generate and persist")
    second = dataset_registry(db)[0]
    assert second["run_id"] != first["run_id"]
    category(app, "Reality", "Explore")
    assert next(w for w in app.selectbox if w.label == "Reality dataset").value == second["run_id"]
    category(app, "Utilities", "Reference Data")
    category(app, "Utilities", "SQL Viewer")
    click(app, "Run query")


def test_documentation_attachment_workbench(tmp_path, monkeypatch):
    app, _ = launch(tmp_path, monkeypatch)
    click(app, "Generate and persist")
    category(app, "Clinical Workflow", "Generate")
    click(app, "Generate and persist documentation")
    assert any("Persisted documentation run" in s.value for s in app.success)
    category(app, "Experiments", "Attachment Lab")
    click(app, "Apply and persist attachment")
    assert any("Persisted attachment run" in s.value for s in app.success)
    category(app, "Experiments", "Record Comparison")
    assert any("Control:" in s.value for s in app.success)


def test_generation_manual_and_json_controls(tmp_path, monkeypatch):
    app, _ = launch(tmp_path, monkeypatch)
    mode = next(w for w in app.radio if w.label == "Generation mode")
    mode.set_value(False).run()
    assert not app.exception and not app.error
    assert any(w.label == "Allergy probability (%)" for w in app.number_input)
    next(w for w in app.number_input if w.label == "Allergy probability (%)").set_value(35.0).run()
    next(w for w in app.radio if w.label == "Configuration editor").set_value("Advanced JSON").run()
    import json
    raw = next(w for w in app.text_area if w.label == "Generation configuration JSON")
    cfg = json.loads(raw.value)
    assert cfg["allergy_probability"] == 0.35
    cfg["encounters_per_patient"] = 4
    raw.set_value(json.dumps(cfg)).run()
    assert not app.exception and not app.error
    next(w for w in app.radio if w.label == "Configuration editor").set_value("Manual controls").run()
    assert next(w for w in app.number_input if w.label == "Encounters per patient").value == 4
    click(app, "Reset to defaults")
    assert next(w for w in app.number_input if w.label == "Encounters per patient").value == 3


def test_clinical_workflow_context_and_packages(tmp_path, monkeypatch):
    from clinical_registry import clinical_registry
    app, db = launch(tmp_path, monkeypatch)
    click(app, "Generate and persist")
    reality = dataset_registry(db)[0]["run_id"]
    category(app, "Clinical Workflow", "Generate")
    assert next(w for w in app.text_input if w.label == "Clinical dataset name").value == "Allergy exercise · Clinical"
    click(app, "Generate and persist documentation")
    row = clinical_registry(db, reality)[0]
    assert row["record_count"] == 45
    assert row["display_name"] == "Allergy exercise · Clinical"
    category(app, "Clinical Workflow", "Chart Review")
    assert [tab.label for tab in app.tabs] == ["Clinical history", "Structured data"]
    category(app, "Clinical Workflow", "Datasets")
    click(app, "Prepare dataset packages")
    # Download controls are rendered after preparation; archive content is tested separately.
    assert app.session_state["prepared_clinical_packages"][1][:2] == b"PK"
    category(app, "Reality", "Generate")
    click(app, "Generate and persist")
    new_reality = dataset_registry(db)[0]["run_id"]
    assert new_reality != reality
    category(app, "Clinical Workflow", "Chart Review")
    assert not app.tabs
    assert any("No clinical dataset for this reality" in x.value for x in app.info)
