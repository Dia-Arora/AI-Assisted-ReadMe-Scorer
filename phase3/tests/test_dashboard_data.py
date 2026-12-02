"""Streamlit dashboard data layer: loads real files, labels kinds, never invents data."""
import json

from phase3.dashboard import data
from phase3.tests.helpers import success_record


def test_empty_state_is_unavailable(tmp_path, store):
    assert data.list_runs(tmp_path) == []
    assert data.prediction_log_summary(store) is None
    assert data.feedback_summary(store) is None
    assert data.monitoring_history(store).empty
    kind, msg = data.actual_performance_status({"actual_overall": None})
    assert kind == data.UNAVAILABLE and "human-validated" in msg


def test_insufficient_data_run(tmp_path):
    d = tmp_path / "20260101T000000Z_abc"
    d.mkdir()
    (d / "run.json").write_text(json.dumps({
        "run_id": "abc", "run_label": "production", "status": "insufficient_data",
        "message": "12 analysis rows < min_analysis_rows (80).", "created_at": "2026-01-01"}))
    runs = data.list_runs(tmp_path)
    assert len(runs) == 1 and data.load_results(runs[0]).empty
    assert data.alerts(runs[0], None) == ["12 analysis rows < min_analysis_rows (80)."]


def test_component_kinds():
    assert data.COMPONENT_KIND["estimated_performance_classifier"] == data.ESTIMATED
    assert data.COMPONENT_KIND["actual_performance_regressor"] == data.MEASURED
    assert "NOT production" in data.run_label_text("baseline_validation")
    assert "experiment" in data.run_label_text("experiment:x:drifted").lower()


def test_prediction_log_summary_counts(store):
    store.insert_prediction(success_record(traffic_type="production"))
    store.insert_prediction(success_record(traffic_type="production", request_status="rejected",
                                           score=None, status_label=None))
    store.insert_prediction(success_record(traffic_type="test"))
    s = data.prediction_log_summary(store)
    assert s["n"] == 2 and s["by_status"] == {"success": 1, "rejected": 1}
