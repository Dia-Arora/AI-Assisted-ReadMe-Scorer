"""Persistent storage: inserts, queries by id/time/model version/status/feedback status."""
from datetime import datetime, timedelta, timezone

import pytest

from phase3.tests.helpers import success_record
from phase3.core.storage import Store


def test_tables_created_and_persist_across_instances(tmp_path):
    url = f"sqlite:///{tmp_path / 'x.db'}"
    pid = Store(url).insert_prediction(success_record())
    assert Store(url).get_prediction(pid)["score"] == 70.0      # survives a new engine


def test_query_by_id_time_version_status(store):
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    a = store.insert_prediction(success_record(created_at=t0))
    b = store.insert_prediction(success_record(created_at=t0 + timedelta(days=1),
                                               model_version="files:clf-v2+reg-v2"))
    c = store.insert_prediction(success_record(created_at=t0 + timedelta(days=2),
                                               request_status="rejected", score=None))
    assert store.get_prediction(a)["prediction_id"] == a
    assert [r["prediction_id"] for r in store.query_predictions(
        start=t0 + timedelta(hours=1))] == [b, c]
    assert [r["prediction_id"] for r in store.query_predictions(
        end=t0 + timedelta(hours=1))] == [a]
    assert [r["prediction_id"] for r in store.query_predictions(
        model_version="files:clf-v2+reg-v2")] == [b]
    assert [r["prediction_id"] for r in store.query_predictions(request_status="rejected")] == [c]


def test_query_by_feedback_status(store):
    a = store.insert_prediction(success_record())
    b = store.insert_prediction(success_record())
    c = store.insert_prediction(success_record())
    fb = store.insert_feedback({"prediction_id": a, "actual_label": "good",
                                "label_source": "human_validated", "feedback_source": "t",
                                "validation_status": "pending", "consent_to_store_text": False})
    store.insert_feedback({"prediction_id": b, "actual_label": "bad",
                           "label_source": "human_validated", "feedback_source": "t",
                           "validation_status": "pending", "consent_to_store_text": False})
    store.set_feedback_validation(fb, "validated", "reviewer")
    ids = lambda s: [r["prediction_id"] for r in store.query_predictions(feedback_status=s)]
    assert ids("validated") == [a]
    assert ids("pending") == [b]
    assert ids("none") == [c]
    with pytest.raises(ValueError):
        store.query_predictions(feedback_status="maybe")


def test_invalid_request_status_rejected(store):
    with pytest.raises(ValueError):
        store.insert_prediction(success_record(request_status="ok"))


def test_audit_and_monitoring_run_tables(store):
    store.insert_audit({"event_type": "evaluation", "actor": "t", "details": {"x": 1}})
    assert store.query_audit("evaluation")[0]["details"] == {"x": 1}
    store.insert_monitoring_run({"run_label": "production", "status": "insufficient_data",
                                 "n_analysis": 3, "summary": None})
    assert store.query_monitoring_runs("production")[0]["n_analysis"] == 3
