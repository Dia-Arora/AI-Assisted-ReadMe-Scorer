"""Retraining-trigger logic. The monitoring summaries below are unit-test inputs that
exercise each rule; they are not monitoring results."""
from datetime import datetime, timedelta, timezone

import pytest

from phase3.core.settings import load_config
from phase3.pipeline import triggers
from phase3.tests.helpers import success_record

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def add_run(store, summary):
    store.insert_monitoring_run({"run_label": "production", "status": "completed",
                                 "n_analysis": 200, "summary": summary})


def drift_summary(n_features=4, f1_drop=0.0, mae_inc=0.0, mv_alert=False):
    return {"univariate_drift": {"features_alerting_latest_chunk":
                                 [f"f{i}" for i in range(n_features)]},
            "multivariate_drift": {"reconstruction_error": {"latest_chunk_alert": mv_alert}},
            "estimated_performance_classifier": {"f1": {"reference_mean": 0.9,
                                                        "latest_chunk": 0.9 - f1_drop}},
            "estimated_performance_regressor": {"mae": {"reference_mean": 3.3,
                                                        "latest_chunk": 3.3 + mae_inc}}}


def test_no_monitoring_no_trigger(store):
    d = triggers.evaluate(store, now=NOW)
    assert d["triggered"] is False and "no completed production" in d["checks"]["monitoring"]
    assert d["validated_thresholds"] is False


@pytest.mark.parametrize("summary,expected", [
    (drift_summary(n_features=4), "input drift"),
    (drift_summary(n_features=0, mv_alert=True), "multivariate"),
    (drift_summary(n_features=0, f1_drop=0.10), "ESTIMATED f1"),
    (drift_summary(n_features=0, mae_inc=2.0), "ESTIMATED MAE"),
])
def test_each_rule_records_a_reason(store, summary, expected):
    add_run(store, summary)
    d = triggers.evaluate(store, now=NOW)
    assert d["triggered"] and any(expected in r for r in d["reasons"])
    assert d["retrain_recommended"] is False                 # no new validated data
    assert any("new eligible" in b for b in d["blocked_by"])


def test_below_thresholds_does_not_trigger(store):
    add_run(store, drift_summary(n_features=2, f1_drop=0.01, mae_inc=0.2))
    assert triggers.evaluate(store, now=NOW)["triggered"] is False


def test_cooldown_and_new_data(store, monkeypatch):
    cfg = dict(load_config()["triggers"], min_new_eligible_samples=2)
    add_run(store, drift_summary(n_features=5))
    for i in range(2):
        pid = store.insert_prediction(success_record())
        fid = store.insert_feedback({"prediction_id": pid, "actual_label": "good",
                                     "label_source": "human_validated", "feedback_source": "t",
                                     "validation_status": "pending", "readme_text": f"# r{i}",
                                     "consent_to_store_text": True})
        store.set_feedback_validation(fid, "validated", "rev")
    d = triggers.evaluate(store, now=datetime.now(timezone.utc), cfg=cfg)
    assert d["retrain_recommended"] is True
    store.insert_audit({"event_type": "retrain_trigger_evaluated", "actor": "t",
                        "details": {"triggered": True}})
    d = triggers.evaluate(store, now=datetime.now(timezone.utc), cfg=cfg)
    assert d["retrain_recommended"] is False and any("cooldown" in b for b in d["blocked_by"])
    later = datetime.now(timezone.utc) + timedelta(days=cfg["cooldown_days"] + 1)
    assert triggers.evaluate(store, now=later, cfg=cfg)["retrain_recommended"] is True


def test_actual_performance_rule_needs_enough_labels(store):
    cfg = dict(load_config()["triggers"], min_validated_labels=3)
    for _ in range(3):
        pid = store.insert_prediction(success_record(classifier_label="good", score=80.0))
        fid = store.insert_feedback({"prediction_id": pid, "actual_label": "bad",
                                     "actual_score": 30.0, "label_source": "human_validated",
                                     "feedback_source": "t", "validation_status": "pending",
                                     "consent_to_store_text": False})
        store.set_feedback_validation(fid, "validated", "rev")
    d = triggers.evaluate(store, now=NOW, cfg=cfg)
    assert any("ACTUAL macro-F1" in r for r in d["reasons"])
    assert any("ACTUAL MAE" in r for r in d["reasons"])
