"""Shared test helpers (unit-test inputs, not monitoring data)."""


def success_record(**over):
    rec = {"endpoint": "/predict", "traffic_type": "test", "request_status": "success",
           "http_status": 200, "input_sha256": "ab" * 32, "status_label": "good",
           "classifier_label": "good", "prob_good": 0.8, "score": 70.0,
           "regressor_label": "good", "models_agree": True, "warnings": [],
           "features": {"n_words": 500}, "model_source": "files",
           "model_version": "files:clf-v1+reg-v1", "classifier_version": "1",
           "regressor_version": "1", "app_version": "1.0.0", "code_version": "test",
           "latency_ms": 12.0}
    rec.update(over)
    return rec
