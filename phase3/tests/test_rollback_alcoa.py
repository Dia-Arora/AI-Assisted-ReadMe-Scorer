"""Model rollback, audit trail and ALCOA+ controls.

Uses a TEMPORARY MLflow registry and database; the project's mlflow.db and phase3.db are
never touched. The registry holds:
    v1  Model A                                   approved          (rollback target)
    v2  Model A classifier + a constant-42 regressor  approved, @production
        (a deliberately different model, so we can prove which version predicts)
    v3  Model A                                   not approved
    v4  Model A                                   rejected
    v5  Model A with a changed threshold tag      approved          (must be refused)
"""
import importlib.util
import json
import os
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import text

from phase3.core import audit as audit_mod
from phase3.core import model_registry as mr
from phase3.core.audit import AuditError, record_event, sanitize
from phase3.core.integrity import integrity_report, missing_audit_fields, verify_audit_chain
from phase3.core.storage import Store
from phase3.tests.conftest import ROOT, needs_models
from phase3.tests.helpers import success_record

README = ("# demo-tool\n\nA command line tool.\n\n## Installation\n\npip install demo-tool\n\n"
          "## Usage\n\n```\ndemo-tool --help\n```\n\n## License\n\nMIT\n")
ADMIN, AUDITOR = "adm-secret-123", "aud-secret-456"
TAGS = {"good_threshold": "61.0", "borderline_band": "56-66", "model_family": "Model A (test)"}


# ====================================================================== audit / storage
def test_audit_tables_are_append_only(store):
    pid = store.insert_prediction(success_record())
    record_event("monitoring_run", "nannyml_job", store=store, record_ref="r1")
    store.insert_monitoring_run({"run_label": "production", "status": "completed"})
    fid = store.insert_feedback({"prediction_id": pid, "actual_label": "good",
                                 "label_source": "human_validated", "feedback_source": "t",
                                 "validation_status": "pending", "consent_to_store_text": False})
    store.set_feedback_validation(fid, "validated", "Reviewer A")
    refused = ["UPDATE audit_events SET actor='x'", "DELETE FROM audit_events",
               "UPDATE predictions SET score=1", "DELETE FROM predictions",
               "UPDATE monitoring_runs SET status='x'", "DELETE FROM monitoring_runs",
               "UPDATE feedback_reviews SET to_status='x'", "DELETE FROM feedback_reviews",
               "UPDATE feedback SET actual_label='bad'", "DELETE FROM feedback"]
    for sql in refused:
        with pytest.raises(Exception, match="append-only|only the review fields"):
            with store.engine.begin() as c:
                c.execute(text(sql))
    assert store.get_prediction(pid)["score"] == 70.0
    assert sorted(store.installed_guards()) == sorted(
        __import__("phase3.core.storage", fromlist=["x"]).GUARD_TRIGGERS)


def test_feedback_review_history_preserved(store):
    pid = store.insert_prediction(success_record())
    from phase3.pipeline.feedback import submit_feedback, validate_feedback
    fid = submit_feedback(pid, actual_label="good", label_source="human_validated",
                          feedback_source="teacher", store=store)
    validate_feedback(fid, "validated", "Reviewer A", store=store)
    validate_feedback(fid, "rejected", "Reviewer B", notes="label was wrong", store=store)
    hist = store.get_feedback_reviews(fid)
    assert [(h["from_status"], h["to_status"], h["reviewed_by"]) for h in hist] == [
        ("pending", "validated", "Reviewer A"), ("validated", "rejected", "Reviewer B")]
    ev = store.query_audit("feedback_validated")
    assert ev[-1]["details"]["previous_status"] == "validated"
    assert ev[-1]["record_ref"] == fid and ev[-1]["reason"] == "label was wrong"


def test_required_alcoa_fields_present_for_every_event_type(store):
    for et in audit_mod.EVENT_TYPES:
        needs_reason = et in audit_mod.REASON_REQUIRED
        record_event(et, "Tester", store=store, model_version="1",
                     reason="a reason for the test" if needs_reason else None,
                     record_ref="ref-1")
    rows = store.query_audit()
    assert len(rows) == len(audit_mod.EVENT_TYPES)
    for r in rows:
        for f in ("event_id", "seq", "created_at", "event_type", "actor", "actor_type",
                  "action", "outcome", "code_version", "record_hash", "prev_hash"):
            assert r[f] not in (None, ""), (r["event_type"], f)
    assert missing_audit_fields(store) == []
    assert [r["seq"] for r in rows] == list(range(1, len(rows) + 1))
    ids = {r["event_id"] for r in rows}
    assert len(ids) == len(rows)


@pytest.mark.parametrize("kwargs,msg", [
    ({"event_type": "made_up"}, "unknown event_type"),
    ({"actor": " "}, "actor is required"),
    ({"event_type": "rollback", "reason": None}, "reason is required"),
    ({"event_type": "approval", "model_version": None, "reason": "ok reason"},
     "model_version is required"),
    ({"outcome": "maybe"}, "outcome must be"),
])
def test_incomplete_events_are_refused(store, kwargs, msg):
    args = {"event_type": "rollback", "actor": "A", "model_version": "1",
            "reason": "a valid reason", **kwargs}
    et = args.pop("event_type")
    actor = args.pop("actor")
    with pytest.raises(AuditError, match=msg):
        record_event(et, actor, store=store, **args)
    assert store.query_audit() == []                      # nothing written


def test_caller_cannot_set_audit_timestamp(store):
    with pytest.raises(ValueError, match="set by the server"):
        store.insert_audit({"event_type": "evaluation", "actor": "t",
                            "created_at": "2020-01-01T00:00:00+00:00"})


def test_secrets_and_readme_text_redacted(store):
    record_event("feedback_added", "api", store=store, details={
        "readme_text": "# private README", "nested": {"x_admin_token": "abc", "n": 1},
        "registry": "https://user:pw@dagshub.com/x.mlflow"})
    d = store.query_audit()[0]["details"]
    assert d["readme_text"] == "[redacted]" and d["nested"] == {"x_admin_token": "[redacted]",
                                                                 "n": 1}
    assert "pw" not in d["registry"]
    assert sanitize("x" * 5000).endswith("chars cut]")


def test_hash_chain_detects_edits_and_deletions(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'chain.db'}")
    for i in range(4):
        record_event("monitoring_run", "nannyml_job", store=store, record_ref=f"r{i}")
    assert verify_audit_chain(store)["ok"]
    # a privileged user bypasses the guards: the chain still shows it
    with store.engine.begin() as c:
        c.execute(text("DROP TRIGGER audit_events_no_update"))
        c.execute(text("DROP TRIGGER audit_events_no_delete"))
        c.execute(text("UPDATE audit_events SET actor='someone else' WHERE seq=2"))
    res = verify_audit_chain(store)
    assert not res["ok"] and any("seq 2" in p and "hash" in p for p in res["problems"])
    with store.engine.begin() as c:
        c.execute(text("DELETE FROM audit_events WHERE seq=4"))
    assert any("deleted" in p for p in verify_audit_chain(store)["problems"])
    rep = integrity_report(Store(f"sqlite:///{tmp_path / 'chain.db'}"))
    original = next(p for p in rep["principles"] if p["principle"] == "Original")
    assert not original["checks_passed"] and not rep["all_checks_passed"]


def test_legacy_database_upgraded_without_rewriting_history(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE audit_events (id INTEGER PRIMARY KEY AUTOINCREMENT, event_id "
                "VARCHAR(36) NOT NULL UNIQUE, created_at DATETIME NOT NULL, event_type "
                "VARCHAR(48) NOT NULL, actor VARCHAR(128) NOT NULL, model_name VARCHAR(128), "
                "model_version VARCHAR(128), run_id VARCHAR(64), code_version VARCHAR(64), "
                "details JSON)")
    con.execute("INSERT INTO audit_events (event_id, created_at, event_type, actor, details) "
                "VALUES ('old-1', '2026-11-01 10:00:00.000000', 'evaluation', 'old', '{}')")
    con.commit()
    con.close()
    store = Store(f"sqlite:///{db}")
    record_event("monitoring_run", "nannyml_job", store=store)
    rows = store.query_audit()
    assert rows[0]["event_id"] == "old-1" and rows[0]["actor"] == "old"
    assert rows[0]["record_hash"] is None and rows[1]["seq"] == 1
    chain = verify_audit_chain(store)
    assert chain["ok"] and chain["legacy_events"] == 1 and chain["chained_events"] == 1


def test_integrity_report_passes_on_clean_store(store):
    pid = store.insert_prediction(success_record())
    from phase3.pipeline.feedback import submit_feedback, validate_feedback
    fid = submit_feedback(pid, actual_label="good", label_source="human_validated",
                          feedback_source="teacher", store=store)
    validate_feedback(fid, "validated", "Reviewer A", store=store)
    rep = integrity_report(store)
    assert rep["all_checks_passed"], [c for p in rep["principles"] for c in p["checks"]
                                      if not c["passed"]]
    names = [p["principle"] for p in rep["principles"]]
    assert names == ["Attributable", "Legible", "Contemporaneous", "Original", "Accurate",
                     "Complete", "Consistent", "Enduring", "Available"]
    assert {p["status"] for p in rep["principles"]} <= {"implemented", "partial"}
    assert "not a claim of compliance" in rep["disclaimer"]


# ====================================================================== registry fixture
def _register(client, mlflow, name, model, tags):
    from train import log_model
    with mlflow.start_run():
        log_model(model)
        run = mlflow.active_run()
    mv = mlflow.register_model(f"runs:/{run.info.run_id}/model", name, tags=tags)
    return mv


@pytest.fixture(scope="module")
def registry(tmp_path_factory):
    import mlflow
    from mlflow import MlflowClient
    from sklearn.dummy import DummyRegressor
    from sklearn.pipeline import Pipeline

    import p2common
    from phase3.core.mlflow_utils import use_tracking_uri

    tmp = tmp_path_factory.mktemp("rollback")
    uri = f"sqlite:///{tmp / 'mlflow.db'}"
    store = Store(f"sqlite:///{tmp / 'p3.db'}")
    clf, reg = p2common.load_models()
    const = DummyRegressor(strategy="constant", constant=42.0).fit(np.zeros((2, 1)), [42, 42])
    reg42 = Pipeline(reg.steps[:-1] + [("model", const)])
    client = MlflowClient(tracking_uri=uri)
    with use_tracking_uri(uri):
        mlflow.set_experiment("rollback-tests")
        for name, model_v1, model_v2 in ((mr.MODEL_NAMES[0], clf, clf),
                                         (mr.MODEL_NAMES[1], reg, reg42)):
            v1 = _register(client, mlflow, name, model_v1, TAGS)
            _register(client, mlflow, name, model_v2, TAGS)
            for _ in (3, 4):
                client.create_model_version(name, v1.source, run_id=v1.run_id, tags=TAGS)
            client.create_model_version(name, v1.source, run_id=v1.run_id,
                                        tags={**TAGS, "good_threshold": "60.0"})
    for v in (1, 2, 5):
        mr.set_approval(v, "approve", "Approver T", "approved for the tests", uri=uri,
                        store=store)
    mr.set_approval(4, "reject", "Approver T", "rejected for the tests", uri=uri, store=store)
    for name in mr.MODEL_NAMES:
        client.set_registered_model_alias(name, "production", "2")
    yield {"uri": uri, "store": store, "client": client, "tmp": tmp}


def _set_production(registry, version):
    for name in mr.MODEL_NAMES:
        registry["client"].set_registered_model_alias(name, "production", str(version))


@needs_models
def test_versions_approval_and_eligibility(registry):
    out = mr.list_versions(uri=registry["uri"])
    v = {x["version"]: x for x in out["versions"]}
    assert out["active"]["version"] == 2 and out["active"]["approved"]
    assert v[1]["eligible_for_rollback"] and v[1]["approval_status"] == "approved"
    assert v[1]["approved_by"] == "Approver T"
    assert not v[2]["eligible_for_rollback"] and v[2]["is_active"]
    assert v[3]["approval_status"] == "not_approved" and not v[3]["eligible_for_rollback"]
    assert v[4]["approval_status"] == "rejected" and not v[4]["eligible_for_rollback"]
    assert any("good_threshold" in r for r in v[5]["not_eligible_because"])
    ok, reasons = mr.eligibility(99, uri=registry["uri"])
    assert not ok and "no version 99" in reasons[0]
    smoke = mr.smoke_test(2, uri=registry["uri"])
    assert smoke["passed"] and smoke["scores"] == [42.0, 42.0, 42.0]


@needs_models
def test_cli_rollback_dry_run_then_execute(registry):
    from phase3.pipeline import governance
    store, uri = registry["store"], registry["uri"]
    plan = governance.rollback(1, "CLI Admin", "dry run from the CLI test", uri=uri,
                               store=store)
    assert "dry_run" in plan and mr.active_version(uri=uri)["version"] == 2
    plan = governance.rollback(1, "CLI Admin", "rollback from the CLI test", uri=uri,
                               store=store, execute=True)
    assert plan["previous_version"] == 2 and plan["selected_version"] == 1
    assert mr.active_version(uri=uri)["version"] == 1
    ev = store.query_audit("rollback")[-1]
    assert ev["outcome"] == "success" and ev["actor"] == "CLI Admin"
    assert ev["details"]["os_user"] and ev["details"]["auth_method"] == "cli"
    _set_production(registry, 2)


@needs_models
def test_failed_post_switch_verification_moves_alias_back(registry):
    store, uri = registry["store"], registry["uri"]
    with pytest.raises(mr.RollbackError) as e:
        mr.rollback(1, "Admin", "verification must fail here", uri=uri, store=store,
                    execute=True, reload_fn=lambda: None,
                    verify_fn=lambda: {"ok": True, "versions": {n: 2 for n in mr.MODEL_NAMES}})
    assert e.value.outcome == "failed" and e.value.status == 500
    assert mr.active_version(uri=uri)["version"] == 2           # reverted
    ev = store.query_audit("rollback")[-1]
    assert ev["outcome"] == "failed" and ev["details"]["reverted_to"] == 2


# ====================================================================== unchanged behaviour
@needs_models
def test_files_mode_api_refuses_rollback_and_keeps_phase2_behaviour(monkeypatch):
    """Runs before the registry-mode API fixture exists (pytest keeps file order)."""
    from fastapi.testclient import TestClient
    monkeypatch.setenv("MODEL_SOURCE", "files")
    import main
    assert main.service.source == "files"
    monkeypatch.setenv("PHASE3_ADMIN_TOKENS", f"Admin One={ADMIN}")
    with TestClient(main.app) as c:
        r = _post_rollback(c, 1)
        assert r.status_code == 409 and r.json()["error"]["code"] == "not_serving_production"
        a = c.get("/model/active").json()
        assert a["serving"]["source"] == "files" and a["rollback_available"] is False
        assert c.get("/").json()["threshold"] == 61
        body = c.post("/predict", json={"text": README}).json()
        assert body["threshold"] == 61.0 and body["borderline_band"] == [56.0, 66.0]


# ====================================================================== API
@pytest.fixture(scope="module")
def api(registry):
    """A second copy of the FastAPI app serving @production from the temporary registry."""
    import mlflow
    from fastapi.testclient import TestClient

    import p2common
    mp = pytest.MonkeyPatch()
    prev_uri = mlflow.get_tracking_uri()
    original_loader = p2common.load_models
    from prometheus_client import CollectorRegistry

    from phase3.core import integration, metrics
    # a second app in the same process needs its own Prometheus registry
    mp.setattr(integration, "Metrics", lambda: metrics.Metrics(CollectorRegistry()))
    mp.setenv("MODEL_SOURCE", "registry")
    mp.setenv("MODEL_REGISTRY_ALIAS", "production")
    mp.setenv("MLFLOW_TRACKING_URI", registry["uri"])
    mp.setenv("PHASE3_DB_URL", registry["store"].url)
    mp.setenv("PHASE3_ADMIN_TOKENS", f"Admin One={ADMIN}")
    mp.setenv("PHASE3_AUDITOR_TOKENS", f"Auditor One={AUDITOR}")
    spec = importlib.util.spec_from_file_location(
        "main_rollback_under_test", ROOT / "phase2" / "app" / "backend" / "main.py")
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    try:
        with TestClient(main.app) as c:
            yield c, main
    finally:
        p2common.load_models = original_loader           # other tests use Model A files
        try:
            from phase3.explain import shap_explainer
            shap_explainer._explainers.cache_clear()
        except Exception:
            pass
        mp.undo()
        mlflow.set_tracking_uri(prev_uri)
        if os.environ.get("MLFLOW_TRACKING_URI") == registry["uri"]:
            os.environ.pop("MLFLOW_TRACKING_URI")


def _post_rollback(c, version, reason="restore an earlier approved version", token=ADMIN,
                   dry_run=False):
    h = {"X-Admin-Token": token} if token else {}
    return c.post("/admin/rollback", headers=h,
                  json={"target_version": version, "reason": reason, "dry_run": dry_run})


@needs_models
def test_api_serves_production_v2(api):
    c, main = api
    a = c.get("/model/active").json()
    assert a["serving"]["model_version"] == "registry@production:clf-v2+reg-v2"
    assert a["consistent_with_registry"] and a["serving_approved_for_production"]
    r = c.post("/predict", json={"text": README})
    assert r.status_code == 200 and r.json()["score"] == 42.0
    rec = main.phase3.logger.store.get_prediction(r.headers["X-Prediction-ID"])
    assert rec["model_version"] == "registry@production:clf-v2+reg-v2"
    dep = main.phase3.logger.store.query_audit("deployment")[-1]
    assert dep["actor"] == "api-startup" and "clf-v2+reg-v2" in dep["model_version"]


@needs_models
def test_api_unauthorised_users_cannot_roll_back(api, registry):
    c, main = api
    store = main.phase3.logger.store
    assert _post_rollback(c, 1, token=None).status_code == 401
    assert _post_rollback(c, 1, token="wrong-token").status_code == 401
    r = _post_rollback(c, 1, token=AUDITOR)
    assert r.status_code == 403 and "auditor" in r.json()["error"]["message"]
    assert mr.active_version(uri=registry["uri"])["version"] == 2     # nothing changed
    denied = store.query_audit("admin_access_denied")
    assert [d["actor"] for d in denied[-3:]] == ["unknown (no valid token)"] * 2 + ["Auditor One"]
    assert all(d["outcome"] == "denied" for d in denied[-3:])
    # reading needs a token too; auditors may read
    assert c.get("/admin/audit").status_code == 401
    assert c.get("/admin/audit", headers={"X-Admin-Token": AUDITOR}).status_code == 200
    assert c.get("/admin/whoami", headers={"X-Admin-Token": ADMIN}).json()["role"] == "admin"


@needs_models
def test_api_admin_disabled_without_tokens(api, monkeypatch):
    c, _ = api
    monkeypatch.delenv("PHASE3_ADMIN_TOKENS")
    monkeypatch.delenv("PHASE3_AUDITOR_TOKENS")
    assert _post_rollback(c, 1).status_code == 503
    assert c.get("/admin/models", headers={"X-Admin-Token": ADMIN}).status_code == 503


@needs_models
@pytest.mark.parametrize("version,reason,status,msg", [
    (3, None, 422, "not approved"),
    (4, None, 422, "rejected"),
    (5, None, 422, "good_threshold"),
    (99, None, 404, "no version 99"),
    (2, None, 422, "already active"),
    (1, "short", 422, "at least 10 characters"),
])
def test_api_rejects_invalid_rollback_targets(api, registry, version, reason, status, msg):
    c, main = api
    before = main.phase3.logger.store.query_audit("rollback")
    r = _post_rollback(c, version, reason=reason or "restore an earlier approved version")
    assert r.status_code == status and msg in r.json()["error"]["message"]
    assert mr.active_version(uri=registry["uri"])["version"] == 2
    assert c.get("/model/active").json()["serving"]["model_version"].endswith("clf-v2+reg-v2")
    after = main.phase3.logger.store.query_audit("rollback")
    assert len(after) == len(before) + 1 and after[-1]["outcome"] == "rejected"
    assert after[-1]["actor"] == "Admin One"


@needs_models
def test_api_dry_run_changes_nothing(api, registry):
    c, _ = api
    r = _post_rollback(c, 1, dry_run=True)
    assert r.status_code == 200 and "dry_run" in r.json()
    assert mr.active_version(uri=registry["uri"])["version"] == 2


@needs_models
def test_api_rollback_restores_previous_approved_model(api, registry):
    c, main = api
    store = main.phase3.logger.store
    r = _post_rollback(c, 1, reason="v2 scores every README 42; restore approved v1")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["previous_version"] == 2 and res["selected_version"] == 1
    assert res["post_switch_verification"]["ok"]
    assert res["serving_now"]["model_version"] == "registry@production:clf-v1+reg-v1"
    # the registry and the running API both changed
    assert mr.active_version(uri=registry["uri"])["per_model"] == {n: 1 for n in mr.MODEL_NAMES}
    a = c.get("/model/active").json()
    assert a["consistent_with_registry"] and a["serving"]["classifier_version"] == "1"
    # future predictions use the restored model (Model A, not the constant 42)
    p = c.post("/predict", json={"text": README})
    import p2common
    expected = float(np.clip(p2common.predict_frame([README])["score"][0], 0, 100))
    assert p.json()["score"] != 42.0 and p.json()["score"] == pytest.approx(expected, abs=0.05)
    rec = store.get_prediction(p.headers["X-Prediction-ID"])
    assert rec["model_version"] == "registry@production:clf-v1+reg-v1"
    # the audit trail has the full record
    ev = store.query_audit("rollback", outcome="success")[-1]
    assert ev["actor"] == "Admin One" and ev["actor_type"] == "user"
    assert ev["reason"] == "v2 scores every README 42; restore approved v1"
    assert ev["model_version"] == "1" and ev["created_at"] is not None
    assert ev["details"]["previous_version"] == 2 and ev["details"]["selected_version"] == 1
    assert ev["details"]["auth_method"] == "api_token" and "os_user" not in ev["details"]
    assert ev["event_id"] == res["audit_event_id"]
    reload_ev = store.query_audit("deployment")[-1]
    assert reload_ev["actor"] == "api" and "clf-v1+reg-v1" in reload_ev["model_version"]
    # history endpoint and integrity evidence
    hist = c.get("/admin/rollbacks", headers={"X-Admin-Token": AUDITOR}).json()["rollbacks"]
    assert hist[0]["outcome"] == "success" and hist[0]["previous_version"] == 2
    integ = c.get("/admin/integrity", headers={"X-Admin-Token": AUDITOR}).json()
    assert integ["audit_chain"]["ok"] and integ["all_checks_passed"], json.dumps(
        [c_ for p_ in integ["principles"] for c_ in p_["checks"] if not c_["passed"]])


@needs_models
def test_audit_history_preserved_after_rollbacks(api):
    c, main = api
    store = main.phase3.logger.store
    first = store.query_audit()
    assert _post_rollback(c, 2, reason="return to v2 for the history test").status_code == 200
    later = store.query_audit()
    assert later[:len(first)] == first                           # nothing rewritten
    assert verify_audit_chain(store)["ok"]
    outcomes = [r["outcome"] for r in c.get("/admin/rollbacks", headers={
        "X-Admin-Token": ADMIN}).json()["rollbacks"]]
    assert {"success", "rejected", "dry_run", "failed"} <= set(outcomes)


def test_real_registry_and_model_files_untouched():
    """These tests never change the project's registry or Model A files."""
    import p2common
    expected = json.loads((ROOT / "phase2" / "model_checksums.json").read_text())
    if (ROOT / "models" / "classifier.joblib").exists():
        assert p2common.model_checksums() == expected
    if (ROOT / "mlflow.db").exists():
        st = mr.list_versions(uri=f"sqlite:///{ROOT / 'mlflow.db'}")
        assert st["active"]["version"] is None                     # no production alias
        assert [(v["version"], v["aliases"], v["production_approved"]) for v in
                st["versions"]] == [(1, ["candidate"], False)]
