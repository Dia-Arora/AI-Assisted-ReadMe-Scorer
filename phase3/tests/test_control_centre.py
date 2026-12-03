"""MLOps Control Centre endpoints (phase3/core/control_centre*.py).

Checks the things that matter for an admin UI over real records: who may read what,
that README text and tokens never leave the server, that exports are themselves
audited, that figure paths cannot escape their folders, and that the lifecycle view
reports what really happened (no production claims for a registry without @production).
"""
import json

import pytest

from phase3.core import control_centre as cc
from phase3.tests.conftest import needs_models
from phase3.tests.helpers import success_record

ADMIN, AUDITOR = "cc-admin-token-1", "cc-auditor-token-1"
SECRET_TEXT = "TOP-SECRET-README-BODY-do-not-leak"
READ_ENDPOINTS = ["/admin/context", "/admin/overview", "/admin/data", "/admin/development",
                  "/admin/mlflow", "/admin/delivery", "/admin/monitoring",
                  "/admin/explainability", "/admin/feedback", "/admin/predictions",
                  "/admin/reproducibility", "/admin/governance-docs",
                  "/admin/lifecycle/stages"]


# ====================================================================== unit level
def test_figure_paths_are_allow_listed():
    assert cc.figure_path("../../etc/passwd") is None
    assert cc.figure_path("eda/../../mlflow.db") is None
    assert cc.figure_path("nope/x.png") is None
    assert cc.figure_path("eda/not_a_real_file.png") is None
    assert cc.figure_path("eda/..%2Fsecret.png") is None


def test_feedback_view_never_returns_readme_text(store):
    from phase3.pipeline.feedback import submit_feedback
    from phase3.pipeline.feedback import input_hash
    pid = store.insert_prediction(success_record(input_sha256=input_hash(SECRET_TEXT)))
    submit_feedback(pid, actual_label="good", label_source="human_validated",
                    feedback_source="teacher", readme_text=SECRET_TEXT,
                    consent_to_store_text=True, store=store)
    out = cc.feedback_and_retraining(store)
    dumped = json.dumps(out, default=str)
    assert SECRET_TEXT not in dumped and "readme_text" not in dumped
    assert any(r.get("has_consented_text") for r in out["feedback"])


def test_prediction_rows_have_no_text_column(store):
    store.insert_prediction(success_record())
    rows = cc.prediction_rows(store)["predictions"]
    assert rows and all("readme_text" not in r and "text" not in r for r in rows)
    assert set(rows[0]) <= set(cc.PREDICTION_FIELDS)


def test_lifecycle_is_honest_without_production_alias(store):
    reg = {"active": None, "versions": [
        {"version": 1, "approval_status": "not_approved", "production_approved": False,
         "aliases": ["candidate"], "eligible_for_rollback": False}]}
    stages = cc.lifecycle_stages(store, reg, {"mode": "project"})["stages"]
    assert len(stages) == 10 and [s["step"] for s in stages] == list(range(1, 11))
    by = {s["key"]: s for s in stages}
    assert by["promotion"]["state"] == "not_yet"
    assert by["decision"]["state"] == "not_yet"
    assert by["rollback"]["state"] == "not_yet"
    assert by["monitoring"]["state"] in ("partial", "done")
    assert all(s["state"] in ("done", "partial", "simulated", "demo", "not_yet")
               for s in stages)


def test_lifecycle_marks_demo_registry_as_demo(store):
    reg = {"active": {"version": 2}, "versions": [
        {"version": 1, "approval_status": "approved", "production_approved": True,
         "aliases": [], "eligible_for_rollback": True},
        {"version": 2, "approval_status": "approved", "production_approved": True,
         "aliases": ["production"], "eligible_for_rollback": False}]}
    by = {s["key"]: s for s in cc.lifecycle_stages(store, reg, {"mode": "demo"})["stages"]}
    assert by["promotion"]["state"] == "demo" and "DEMO" in by["promotion"]["summary"]


def test_environment_detects_demo(monkeypatch):
    monkeypatch.setenv("PHASE3_ENVIRONMENT", "demo")
    assert cc.environment()["mode"] == "demo"
    monkeypatch.setenv("PHASE3_ENVIRONMENT", "")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "sqlite:////x/phase3/outputs/rollback_demo/mlflow.db")
    assert cc.environment()["mode"] == "demo"


def test_redact_hides_credentials():
    out = cc.redact("https://user:s3cret@dagshub.com/x.dvc?token=abc123")
    assert "s3cret" not in out and "abc123" not in out


# ====================================================================== API level
@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("MODEL_SOURCE", "files")
    monkeypatch.setenv("PHASE3_ADMIN_TOKENS", f"Admin One={ADMIN}")
    monkeypatch.setenv("PHASE3_AUDITOR_TOKENS", f"Auditor One={AUDITOR}")
    import main
    with TestClient(main.app) as c:
        yield c, main


def _get(c, path, token=AUDITOR, **kw):
    return c.get(path, headers={"X-Admin-Token": token} if token else {}, **kw)


@needs_models
@pytest.mark.parametrize("path", READ_ENDPOINTS)
def test_read_endpoints_need_a_token_and_allow_auditors(client, path):
    c, _ = client
    assert _get(c, path, token=None).status_code == 401
    assert _get(c, path, token="wrong").status_code == 401
    r = _get(c, path)
    assert r.status_code == 200, r.text
    for tok in (ADMIN, AUDITOR):
        assert tok not in r.text


@needs_models
def test_admin_disabled_without_tokens(client, monkeypatch):
    c, _ = client
    monkeypatch.delenv("PHASE3_ADMIN_TOKENS")
    monkeypatch.delenv("PHASE3_AUDITOR_TOKENS")
    assert _get(c, "/admin/overview").status_code == 503


@needs_models
def test_export_is_audited_and_has_no_text(client):
    c, main = client
    store = main.phase3.logger.store
    c.post("/predict", json={"text": "# Demo\n\n" + SECRET_TEXT + " install usage " * 20})
    before = len(store.query_audit("data_export"))
    r = _get(c, "/admin/export/predictions", params={"format": "csv"})
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    assert "attachment" in r.headers.get("content-disposition", "")
    assert SECRET_TEXT not in r.text
    r = _get(c, "/admin/export/audit", params={"format": "json"})
    assert r.status_code == 200 and SECRET_TEXT not in r.text
    ev = store.query_audit("data_export")
    assert len(ev) == before + 2 and ev[-1]["actor"] == "Auditor One"
    assert _get(c, "/admin/export/secrets").status_code == 404


@needs_models
def test_figures_endpoint_blocks_traversal(client):
    c, _ = client
    assert _get(c, "/admin/figures/eda/..%2F..%2Fmlflow.db").status_code == 404
    assert _get(c, "/admin/figures/nope/x.png").status_code == 404
    assert _get(c, "/admin/figures/eda/x.png", token=None).status_code == 401


@needs_models
def test_rollback_still_refused_for_auditor(client):
    c, _ = client
    r = c.post("/admin/rollback", headers={"X-Admin-Token": AUDITOR},
               json={"target_version": 1, "reason": "auditor should not be able to do this"})
    assert r.status_code == 403


@needs_models
def test_public_frontend_and_prediction_unchanged(client):
    c, _ = client
    assert "README Quality Analyzer" in c.get("/ui/").text
    for f in ("js/core.js", "js/admin-b.js", "js/admin-gov.js", "styles.css"):
        assert c.get(f"/ui/{f}").status_code == 200
    root = c.get("/").json()
    assert root["threshold"] == 61
    body = c.post("/predict", json={"text": "# T\n\nSome text " * 30}).json()
    assert body["threshold"] == 61.0 and body["borderline_band"] == [56.0, 66.0]
