"""Prediction logging (privacy, failure isolation) and feedback association."""
import pytest

from phase3.core.metrics import new_isolated_metrics
from phase3.core.prediction_logger import PredictionLogger, describe_models, input_hash
from phase3.pipeline.feedback import FeedbackError, submit_feedback, validate_feedback
from phase3.tests.helpers import success_record

RESPONSE = {"status": "good", "score": 72.5, "models_agree": True,
            "classifier": {"label": "good", "probability_good": 0.91},
            "regressor": {"score": 72.5, "label_at_threshold": "good"},
            "warnings": [{"code": "near_threshold", "message": "..."}]}
TEXT = "# secret-project\n\nPrivate details that must not be stored.\n\n## Install\n\npip x\n"
INFO = {"source": "files", "md5": {}}


def make_logger(store, metrics=None):
    lg = PredictionLogger(store=store, metrics=metrics)
    lg._features = lambda text: {"n_words": len(text.split())}     # no model needed here
    return lg


def test_record_contains_no_readme_text(store):
    lg = make_logger(store)
    pid = lg.log(endpoint="/predict", raw_input=TEXT, clean_text=TEXT, response=RESPONSE,
                 request_status="success", http_status=200, latency_ms=5, service_info=INFO,
                 app_version="1.0.0")
    rec = store.get_prediction(pid)
    assert rec["input_sha256"] == input_hash(TEXT) and len(rec["input_sha256"]) == 64
    assert all("Private details" not in str(v) for v in rec.values())
    assert rec["score"] == 72.5 and rec["classifier_label"] == "good"
    assert rec["warnings"] == ["near_threshold"] and rec["traffic_type"] == "test"
    assert rec["code_version"] and rec["model_version"].startswith("files:")


def test_hash_salt(monkeypatch):
    plain = input_hash("abc")
    monkeypatch.setenv("PHASE3_HASH_SALT", "s3cret")
    assert input_hash("abc") != plain


def test_rejected_and_error_records(store):
    lg = make_logger(store)
    lg.log(endpoint="/predict", raw_input="", clean_text=None, response=None,
           request_status="rejected", http_status=422, latency_ms=0.1, service_info=INFO,
           app_version="1", error=ValueError("empty README"))
    lg.log(endpoint="/predict", raw_input="x", clean_text="x", response=None,
           request_status="error", http_status=500, latency_ms=1, service_info=INFO,
           app_version="1", error=RuntimeError("boom"))
    rej, err = store.query_predictions()
    assert rej["request_status"] == "rejected" and rej["error_message"] == "empty README"
    assert err["error_type"] == "RuntimeError" and err["score"] is None


def test_store_failure_never_raises_and_is_counted():
    class Broken:
        def insert_prediction(self, rec):
            raise OSError("disk full")
    m = new_isolated_metrics()
    lg = make_logger(Broken(), m)
    assert lg.log(endpoint="/predict", raw_input=TEXT, clean_text=TEXT, response=RESPONSE,
                  request_status="success", http_status=200, latency_ms=1, service_info=INFO,
                  app_version="1") is None
    assert m.log_failures._value.get() == 1
    assert m.store_available._value.get() == 0


def test_describe_models_registry_and_files():
    reg = {"source": "registry", "alias": "candidate", "models": {
        "readme-quality-classifier": {"version": "1"}, "readme-quality-regressor": {"version": "1"}}}
    assert describe_models(reg) == ("registry", "1", "1", "registry@candidate:clf-v1+reg-v1")
    assert describe_models({"source": "files", "md5": {"classifier.joblib": "deadbeef00"}})[1] \
        in ("md5-deadbeef", "1")


# ---------------------------------------------------------------- feedback
def test_feedback_linked_and_prediction_unchanged(store):
    pid = store.insert_prediction(success_record())
    before = store.get_prediction(pid)
    fid = submit_feedback(pid, actual_label="bad", actual_score=40, label_source="human_validated",
                          feedback_source="teacher", store=store)
    assert store.get_prediction(pid) == before                  # original never modified
    fb = store.get_feedback(feedback_id=fid)[0]
    assert fb["prediction_id"] == pid and fb["validation_status"] == "pending"
    assert fb["readme_text"] is None
    validate_feedback(fid, "validated", "Reviewer A", store=store)
    assert store.get_feedback(feedback_id=fid)[0]["validation_status"] == "validated"
    assert store.get_prediction(pid) == before
    events = [e["event_type"] for e in store.query_audit()]
    assert events == ["feedback_added", "feedback_validated"]


@pytest.mark.parametrize("kwargs,msg", [
    ({"label_source": "model_prediction"}, "never be used"),
    ({"label_source": "guess"}, "label_source must be"),
    ({"actual_label": "good", "actual_score": 20}, "contradicts"),
    ({"actual_label": "excellent"}, "good' or 'bad"),
    ({"actual_label": None, "actual_score": None}, "give actual_label"),
    ({"feedback_source": " "}, "feedback_source is required"),
])
def test_feedback_validation_rules(store, kwargs, msg):
    pid = store.insert_prediction(success_record())
    args = {"actual_label": "good", "label_source": "human_validated",
            "feedback_source": "teacher", **kwargs}
    with pytest.raises(FeedbackError, match=msg):
        submit_feedback(pid, store=store, **args)


def test_feedback_unknown_or_failed_prediction(store):
    with pytest.raises(FeedbackError, match="unknown"):
        submit_feedback("nope", actual_label="good", label_source="human_validated",
                        feedback_source="t", store=store)
    pid = store.insert_prediction(success_record(request_status="rejected"))
    with pytest.raises(FeedbackError, match="successful"):
        submit_feedback(pid, actual_label="good", label_source="human_validated",
                        feedback_source="t", store=store)


def test_feedback_text_only_with_consent_and_matching_hash(store):
    pid = store.insert_prediction(success_record(input_sha256=input_hash(TEXT)))
    with pytest.raises(FeedbackError, match="does not match"):
        submit_feedback(pid, actual_label="good", label_source="human_validated",
                        feedback_source="t", readme_text="other text", store=store)
    f1 = submit_feedback(pid, actual_label="good", label_source="human_validated",
                         feedback_source="t", readme_text=TEXT, store=store)
    f2 = submit_feedback(pid, actual_label="good", label_source="human_validated",
                         feedback_source="t", readme_text=TEXT, consent_to_store_text=True,
                         store=store)
    assert store.get_feedback(feedback_id=f1)[0]["readme_text"] is None
    assert store.get_feedback(feedback_id=f2)[0]["readme_text"] == TEXT


def test_simulated_labels_never_become_human_ground_truth(store):
    from phase3.monitoring.export import validated_labels
    pid = store.insert_prediction(success_record())
    fid = submit_feedback(pid, actual_label="bad", label_source="synthetic_simulated",
                          feedback_source="simulator", store=store)
    validate_feedback(fid, "validated", "Reviewer", store=store)
    assert "synthetic" in store.get_feedback(feedback_id=fid)[0]["notes"]
    assert validated_labels(store).empty            # not used as actual labels
