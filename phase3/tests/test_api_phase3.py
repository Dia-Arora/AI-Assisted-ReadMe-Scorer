"""Phase 3 inside the existing FastAPI app: logging, metrics, feedback, compatibility."""
import json
import re

import pytest

from phase3.tests.conftest import needs_models

pytestmark = needs_models
README = ("# demo-tool\n\nA command line tool.\n\n## Installation\n\npip install demo-tool\n\n"
          "## Usage\n\n```\ndemo-tool --help\n```\n\n## License\n\nMIT\n")


@pytest.fixture(scope="module")
def app_client():
    from fastapi.testclient import TestClient
    import main
    with TestClient(main.app) as c:
        yield c, main


def test_phase3_is_active(app_client):
    _, main = app_client
    assert main.phase3 is not None


def test_predict_body_unchanged_and_header_added(app_client):
    c, main = app_client
    r = c.post("/predict", json={"text": README})
    assert r.status_code == 200
    expected = json.loads(json.dumps(main.service.predict(README)))
    assert r.json() == expected                       # identical to the Phase 2 service output
    pid = r.headers["X-Prediction-ID"]
    rec = main.phase3.logger.store.get_prediction(pid)
    assert rec["request_status"] == "success" and rec["score"] == r.json()["score"]
    assert rec["features"]["n_headings"] == 4 and 0 < rec["features"]["vocab_coverage"] <= 1
    assert rec["traffic_type"] == "test"


def test_existing_endpoints_and_openapi_paths(app_client):
    c, _ = app_client
    assert c.get("/health").json()["models_loaded"] is True
    assert c.get("/").json()["threshold"] == 61
    paths = set(c.get("/openapi.json").json()["paths"])
    assert {"/", "/health", "/predict", "/predict/file"} <= paths
    assert c.get("/ui/").status_code == 200


def test_file_upload_logged(app_client):
    c, main = app_client
    r = c.post("/predict/file", files={"file": ("README.md", README.encode())})
    assert r.status_code == 200 and "X-Prediction-ID" in r.headers
    r = c.post("/predict/file", files={"file": ("x.pdf", b"%PDF")})
    assert r.status_code == 415
    recs = main.phase3.logger.store.query_predictions(request_status="rejected")
    assert any(x["http_status"] == 415 and x["endpoint"] == "/predict/file" for x in recs)


def test_rejections_logged_without_header(app_client):
    c, main = app_client
    r = c.post("/predict", json={"text": "   "})
    assert r.status_code == 422 and "X-Prediction-ID" not in r.headers
    assert r.json()["error"]["code"] == "invalid_input"


def test_logging_failure_does_not_break_prediction(app_client, monkeypatch):
    c, main = app_client
    def boom(rec):
        raise OSError("database locked")
    monkeypatch.setattr(main.phase3.logger.store, "insert_prediction", boom)
    r = c.post("/predict", json={"text": README})
    assert r.status_code == 200 and "X-Prediction-ID" not in r.headers
    assert "readme_api_prediction_log_failures_total 1.0" in c.get("/metrics").text


def test_metrics_endpoint(app_client):
    c, _ = app_client
    c.post("/predict", json={"text": README})
    text = c.get("/metrics").text
    for name in ("readme_api_http_requests_total", "readme_api_http_request_duration_seconds",
                 "readme_api_predictions_total", "readme_api_prediction_score",
                 "readme_api_models_loaded", "readme_api_build_info"):
        assert name in text
    assert 'route="/predict"' in text and 'status_code="200"' in text
    assert "readme_api_models_loaded 1.0" in text
    # no high-cardinality labels: no README content, no prediction ids
    assert "demo-tool" not in text
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", text)


def test_metrics_token(app_client, monkeypatch):
    c, _ = app_client
    monkeypatch.setenv("PHASE3_METRICS_TOKEN", "tok")
    assert c.get("/metrics").status_code == 401
    assert c.get("/metrics", headers={"Authorization": "Bearer tok"}).status_code == 200


def test_unmatched_routes_use_one_label(app_client):
    c, _ = app_client
    c.get("/does-not-exist-123")
    text = c.get("/metrics").text
    assert 'route="unmatched"' in text and "does-not-exist-123" not in text


def test_feedback_endpoint(app_client, monkeypatch):
    c, main = app_client
    r = c.post("/predict", json={"text": README})
    pid = r.headers["X-Prediction-ID"]
    body = {"prediction_id": pid, "actual_label": "good", "label_source": "human_validated",
            "feedback_source": "pytest"}
    monkeypatch.delenv("PHASE3_FEEDBACK_TOKEN", raising=False)
    assert c.post("/feedback", json=body).status_code == 503
    monkeypatch.setenv("PHASE3_FEEDBACK_TOKEN", "fb")
    assert c.post("/feedback", json=body, headers={"X-Feedback-Token": "no"}).status_code == 401
    ok = c.post("/feedback", json=body, headers={"X-Feedback-Token": "fb"})
    assert ok.status_code == 200 and ok.json()["validation_status"] == "pending"
    bad = c.post("/feedback", json={**body, "label_source": "model_prediction"},
                 headers={"X-Feedback-Token": "fb"})
    assert bad.status_code == 422
    assert main.phase3.logger.store.get_prediction(pid)["score"] == r.json()["score"]


def test_explain_endpoint(app_client):
    c, _ = app_client
    r = c.post("/explain", json={"text": README, "top_k": 3})
    assert r.status_code == 200
    b = r.json()
    assert {"classifier", "regressor", "plain_language_summary", "caveat"} <= set(b)
    assert c.post("/explain", json={"text": ""}).status_code == 422
