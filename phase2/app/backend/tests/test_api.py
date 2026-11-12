"""API tests for the README Quality Analyzer backend.

Run from the project root:  pytest phase2/app/backend/tests
"""
import json

import numpy as np
import pytest

import p2common
import safe_predict
from samples import NEW_READMES

NORMAL = NEW_READMES["long_well_written"]["text"]
KEYS = {"status", "score", "threshold", "borderline_band", "classifier", "regressor",
        "models_agree", "disagreement", "warnings", "input_stats", "disclaimer", "model"}


def codes(body):
    return [w["code"] for w in body["warnings"]]


def err(r):
    return r.json()["error"]["code"]


# ------------------------------------------------------------------ info endpoints
def test_root(client):
    b = client.get("/").json()
    assert b["name"] == "README Quality Analyzer API"
    assert b["threshold"] == 61
    assert b["borderline_band"] == [56, 66]
    assert "not production" in b["deployment_status"]
    assert "rule-based" in b["disclaimer"]


def test_health(client):
    b = client.get("/health").json()
    assert b["status"] == "ok" and b["models_loaded"] is True
    assert b["model"]["source"] == "files"
    assert b["model"]["md5"] == json.loads(
        (p2common.PHASE2_ROOT / "model_checksums.json").read_text())


def test_swagger_and_openapi(client):
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/", "/health", "/predict", "/predict/file"} <= set(paths)


def test_frontend_is_served(client):
    r = client.get("/ui/")
    assert r.status_code == 200 and "README Quality Analyzer" in r.text


# ------------------------------------------------------------------ normal predictions
def test_predict_normal(client):
    r = client.post("/predict", json={"text": NORMAL})
    assert r.status_code == 200
    b = r.json()
    # every original field is still there; the only addition is the optional
    # improvement_suggestions field
    assert set(b) == KEYS | {"improvement_suggestions"}
    assert 0 <= b["score"] <= 100
    assert b["classifier"]["label"] in ("good", "bad")
    assert 0 <= b["classifier"]["probability_good"] <= 1
    assert b["regressor"]["score"] == b["score"]
    assert b["status"] in ("good", "bad", "borderline")


def test_api_equals_safe_predict(client, val_texts):
    """The API adds no model logic: score, label and probability come from safe_predict."""
    for text in val_texts[:20] + [NORMAL]:
        api = client.post("/predict", json={"text": text}).json()
        ref = safe_predict.predict_readme(text)
        assert api["score"] == ref["score"]
        assert api["classifier"]["label"] == ref["label"]
        assert api["classifier"]["probability_good"] == ref["prob_good"]
        assert set(ref["warnings"]) <= set(codes(api))


def test_api_equals_saved_models(client, val_texts):
    texts = val_texts[:30]
    clf, reg = p2common.load_models()
    exp_score = np.round(np.clip(reg.predict(texts), 0, 100), 2)
    exp_label = clf.predict(texts)
    for t, s, lab in zip(texts, exp_score, exp_label):
        b = client.post("/predict", json={"text": t}).json()
        assert b["score"] == pytest.approx(float(s), abs=1e-9)
        assert b["classifier"]["label"] == ("good" if lab == 1 else "bad")


def test_deterministic(client):
    a = client.post("/predict", json={"text": NORMAL}).json()
    b = client.post("/predict", json={"text": NORMAL}).json()
    assert a == b


def test_status_rules_on_validation(client, val_texts):
    """borderline iff 56 <= score <= 66; otherwise the classifier label. Disagreement never hidden."""
    n_dis = 0
    for t in val_texts:
        b = client.post("/predict", json={"text": t}).json()
        s = b["score"]
        border = 56 <= s <= 66
        assert (b["status"] == "borderline") == border
        assert ("borderline" in codes(b)) == border
        if not border:
            assert b["status"] == b["classifier"]["label"]
        reg_label = "good" if s >= 61 else "bad"
        assert b["regressor"]["label_at_threshold"] == reg_label
        agree = reg_label == b["classifier"]["label"]
        assert b["models_agree"] == agree
        assert ("models_disagree" in codes(b)) == (not agree)
        assert (b["disagreement"] is None) == agree
        n_dis += not agree
    assert n_dis == 14          # same as the Phase 2 risk report (14/139 on validation)


def test_disagreement_outside_band_is_shown(client, val_texts):
    b = client.post("/predict", json={"text": val_texts[89]}).json()
    assert b["score"] > 66 and b["classifier"]["label"] == "bad"
    assert b["models_agree"] is False
    assert "models_disagree" in codes(b)
    assert "classifier says 'bad'" in b["disagreement"]


def test_borderline_example(client, val_texts):
    b = client.post("/predict", json={"text": val_texts[93]}).json()
    assert 56 <= b["score"] <= 66 and b["status"] == "borderline"


# ------------------------------------------------------------------ unusual but valid inputs
@pytest.mark.parametrize("text,warning", [
    ("# x\n\nhello", "very_short"),
    ("just one line of plain text without any heading at all " * 5, "no_headings"),
    ("# Title\n\n" + "!@#$%^&*()_+{}[] " * 50, "mostly_non_text"),
    ("# Title\n\nhello\x00world " * 30, "control_chars"),
])
def test_unusual_inputs_warn(client, text, warning):
    r = client.post("/predict", json={"text": text})
    assert r.status_code == 200
    assert warning in codes(r.json())


@pytest.mark.parametrize("text", [
    NEW_READMES["non_english_good"]["text"],
    "# 🚀 Emoji project\n\n✨ Fast ✨ simple ✨\n\n## Install\n\n`pip install x` 🎉\n",
    "<h1>HTML only</h1><p>Some <b>README</b> written in HTML.</p>",
    "```\n" + "print('only code')\n" * 50 + "```\n",
    "# Repeated\n\n" + "Same sentence again. " * 2000,
])
def test_unusual_inputs_score_in_range(client, text):
    r = client.post("/predict", json={"text": text})
    assert r.status_code == 200
    assert 0 <= r.json()["score"] <= 100


def test_large_but_allowed(client):
    text = "# Big\n\n" + "word " * 150_000            # 750k chars, under the 1M limit
    r = client.post("/predict", json={"text": text})
    assert r.status_code == 200 and "very_long" in codes(r.json())


# ------------------------------------------------------------------ invalid inputs
@pytest.mark.parametrize("body", [{"text": None}, {"text": 5}, {"text": ["a"]},
                                  {"text": {"a": 1}}, {}, {"readme": "x"}])
def test_invalid_json_bodies(client, body):
    r = client.post("/predict", json=body)
    assert r.status_code == 422 and err(r) == "invalid_request"
    assert "text" in r.json()["error"]["message"]


def test_not_json(client):
    r = client.post("/predict", content=b"not json", headers={"content-type": "application/json"})
    assert r.status_code == 422 and err(r) == "invalid_request"


@pytest.mark.parametrize("text", ["", "   ", "\n\n\t"])
def test_empty_text(client, text):
    r = client.post("/predict", json={"text": text})
    assert r.status_code == 422 and err(r) == "invalid_input"
    assert "empty" in r.json()["error"]["message"]


def test_too_large_text(client):
    r = client.post("/predict", json={"text": "a" * (safe_predict.MAX_CHARS + 1)})
    assert r.status_code == 413 and err(r) == "input_too_large"


def test_body_too_large_rejected_before_parsing(client):
    import main
    r = client.post("/predict", content=b"x" * (main.MAX_BODY_BYTES + 1),
                    headers={"content-type": "application/json"})
    assert r.status_code == 413 and err(r) == "payload_too_large"


# ------------------------------------------------------------------ file upload
def upload(client, name, data):
    return client.post("/predict/file", files={"file": (name, data, "text/markdown")})


def test_upload_matches_text(client):
    a = upload(client, "README.md", NORMAL.encode()).json()
    b = client.post("/predict", json={"text": NORMAL}).json()
    assert a == b


@pytest.mark.parametrize("name", ["README.md", "readme.MARKDOWN", "notes.txt", "README.rst"])
def test_upload_allowed_extensions(client, name):
    assert upload(client, name, NORMAL.encode()).status_code == 200


def test_upload_bom(client):
    a = upload(client, "README.md", b"\xef\xbb\xbf" + NORMAL.encode()).json()
    assert a["score"] == client.post("/predict", json={"text": NORMAL}).json()["score"]


@pytest.mark.parametrize("name,data,status,code", [
    ("logo.png", b"\x89PNG", 415, "unsupported_file_type"),
    ("README", b"# x", 415, "unsupported_file_type"),
    ("README.md", b"", 422, "invalid_input"),
    ("README.md", b"   \n", 422, "invalid_input"),
    ("README.md", b"\xff\xfe\x00bad", 422, "invalid_input"),
])
def test_upload_errors(client, name, data, status, code):
    r = upload(client, name, data)
    assert r.status_code == status and err(r) == code


def test_upload_too_large(client):
    import main
    r = upload(client, "README.md", b"a" * (main.MAX_UPLOAD_BYTES + 1))
    assert r.status_code == 413


def test_upload_missing_file(client):
    r = client.post("/predict/file")
    assert r.status_code == 422 and err(r) == "invalid_request"


# ------------------------------------------------------------------ design checks
def test_no_preprocessing_in_api():
    """The API must not re-implement features: no TF-IDF, structure features or sklearn
    transformers (mlflow.sklearn is only used to load the registered pipelines)."""
    import main
    import service
    for mod in (main, service):
        src = open(mod.__file__).read()
        for word in ("Tfidf", "structure_features", "StructureFeatures", "from sklearn",
                     "import sklearn", "joblib.load", ".fit("):
            assert word not in src, f"{word} found in {mod.__name__}"


def test_threshold_matches_selection(svc):
    assert svc.THRESHOLD == p2common.threshold() == 61


def test_registry_source_gives_same_predictions(val_texts):
    """MODEL_SOURCE=registry (models:/...@candidate) predicts exactly like the files."""
    import mlflow
    from mlflow import MlflowClient
    import service
    mlflow.set_tracking_uri(f"sqlite:///{service.PROJECT_ROOT / 'mlflow.db'}")
    try:
        MlflowClient().get_model_version_by_alias(service.REGISTRY_NAMES[0], "candidate")
    except Exception:
        pytest.skip("models not registered; run phase2/app/registry/register_models.py")
    original = p2common.load_models
    try:
        s = service.ModelService("registry").load()
        assert s.info["source"] == "registry"
        for name in service.REGISTRY_NAMES:
            assert s.info["models"][name]["production_approved"] == "false"
        reg_out = [s.predict(t) for t in val_texts[:15]]
    finally:
        p2common.load_models = original
    file_out = [service.ModelService("files").load().predict(t) for t in val_texts[:15]]
    for a, b in zip(reg_out, file_out):
        a, b = dict(a), dict(b)
        a.pop("model"), b.pop("model")
        assert a == b
