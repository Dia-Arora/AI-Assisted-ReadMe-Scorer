"""Retraining pipeline, candidate comparison and governance (temporary MLflow/registry)."""
import copy
import json

import pandas as pd
import pytest

from phase3.core.settings import load_config
from phase3.pipeline import compare, governance, retrain
from phase3.tests.conftest import ROOT, needs_models

pytestmark = needs_models


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("retrain")
    cfg = copy.deepcopy(load_config())
    cfg["retraining"]["candidates_dir"] = str(tmp / "candidates")
    mp = pytest.MonkeyPatch()
    for mod in (retrain, governance):
        mp.setattr(mod, "load_config", lambda: cfg)
    from phase3.core.storage import Store
    store = Store(f"sqlite:///{tmp / 'p3.db'}")
    uri = f"sqlite:///{tmp / 'mlflow.db'}"
    md5_before = json.loads((ROOT / "phase2" / "model_checksums.json").read_text())
    res = retrain.run(purpose="test", store=store, mlflow_uri=uri, include_dataset=False)
    yield {"res": res, "store": store, "uri": uri, "md5": md5_before, "tmp": tmp}
    mp.undo()


def test_candidate_reproduces_model_a(env):
    import platform
    comp = env["res"]["comparison"]
    assert comp["eligible_for_review"] is True
    if platform.system() == "Darwin":
        assert comp["identical_predictions_to_production"] is True
        assert abs(comp["candidate"]["classification"]["f1_macro"] - 0.9003) < 1e-4
        assert abs(comp["candidate"]["regression"]["mae"] - 4.1762) < 1e-4
    else:
        # Cross-platform BLAS/LightGBM (Linux x86_64 vs macOS ARM64) can differ
        # slightly beyond 1e-6 even with identical data and seed.
        assert abs(comp["delta"]["f1_macro"]) < 0.015
        assert abs(comp["delta"]["mae"]) < 0.1


def test_production_models_untouched(env):
    import p2common
    assert p2common.model_checksums() == env["md5"]


def test_manifest_traceability(env):
    m = env["res"]["manifest"]
    assert m["seed"] == 42 and m["recipe"]["threshold"] == 61.0
    assert m["recipe"]["borderline_band"] == [56.0, 66.0]
    assert m["data"]["training_split"]["md5"] == m["data"]["training_split"]["dvc_lock_md5"]
    assert m["code"]["commit"] and m["dependencies"]["scikit-learn"] == "1.7.2"
    assert m["dependencies"]["lightgbm"] == "4.7.0"
    assert m["mlflow_run_id"]
    status = json.loads((pd.io.common.Path(env["res"]["dir"]) / "status.json").read_text())
    assert status == {"status": "pending_review", "promoted": False,
                      "note": status["note"]}


def test_audit_events_recorded(env):
    types = [e["event_type"] for e in env["store"].query_audit()]
    assert types[:3] == ["training_run", "candidate_created", "evaluation"]


def test_mlflow_uri_not_leaked(env):
    import os
    assert os.environ.get("MLFLOW_TRACKING_URI") != env["uri"]


def test_mlflow_run_logged_separately(env):
    import mlflow
    c = mlflow.MlflowClient(tracking_uri=env["uri"])
    run = c.get_run(env["res"]["mlflow_run_id"])
    assert run.data.tags["promoted"] == "false" and run.data.tags["production_approved"] == "false"
    assert "cand_test_f1_macro" in run.data.metrics


def test_schema_checks_and_combine():
    df = pd.DataFrame({"text": ["# a", " ", "# c", "# d", "# e"],
                       "score": [70, 50, 150, None, 30], "label": [None, None, None, "good", "good"],
                       "source": "x", "label_source": "human_validated"})
    clean, rep = retrain.check_schema(df)
    assert rep == {"dropped_empty_text": 1, "dropped_score_out_of_range": 1,
                   "dropped_unknown_label": 0, "dropped_label_score_contradiction": 1,
                   "dropped_no_target": 0}
    assert clean.label.tolist() == ["good", "good"] and clean.y_cls.tolist() == [1, 1]
    with pytest.raises(retrain.RetrainError, match="simulated"):
        retrain.check_schema(df.assign(label_source="synthetic_simulated"))
    base = pd.DataFrame({"text": ["# base"], "score": [61.0], "label": ["good"],
                         "source": "phase1_train", "label_source": "original_dataset"})
    extra = pd.DataFrame({"text": ["# base", "# eval", "# new"], "score": [61.0, 50.0, 80.0],
                          "label": ["good", "bad", "good"], "source": "validated_feedback",
                          "label_source": "human_validated"})
    combined, rep = retrain.combine(base, [extra], ["# eval"])
    assert combined.text.tolist() == ["# base", "# new"]
    assert rep["dropped_identical_to_evaluation_readme"] == 1 and rep["dropped_duplicates"] == 1


def test_compare_flags_worse_candidate():
    good = {"n": 10, "classification": {"f1_macro": 0.90, "accuracy": 0.9},
            "regression": {"mae": 4.0, "rmse": 5.0}, "predictions": {"classifier": [1],
                                                                     "regressor": [1.0]}}
    worse = copy.deepcopy(good)
    worse["classification"]["f1_macro"] = 0.85
    c = compare.compare(worse, good, 61.0, [56, 66])
    assert c["eligible_for_review"] is False and "macro_f1" in c["decision"]
    c = compare.compare(good, good, 60.0, [56, 66])
    assert c["checks"]["threshold_unchanged"] is False


def test_governance_review_promote_rollback(env):
    cid, uri, store = env["res"]["candidate_id"], env["uri"], env["store"]
    with pytest.raises(governance.GovernanceError, match="no approval"):
        governance.promote(cid, "tester", uri=uri, store=store)
    governance.review(cid, "approve", "Reviewer A", "reproduces Model A", store=store)
    plan = governance.promote(cid, "tester", uri=uri, store=store)          # dry run
    assert "dry_run" in plan
    status = governance.registry_status(uri)
    assert all("error" in v for v in status.values())                       # nothing registered
    governance.promote(cid, "tester", uri=uri, store=store, execute=True)
    governance.promote(cid, "tester", uri=uri, store=store, execute=True)   # -> version 2
    st = governance.registry_status(uri)
    assert st["readme-quality-classifier"]["aliases"] == {"production": 2}
    assert st["readme-quality-classifier"]["versions"][0]["production_approved"] == "true"
    plan = governance.rollback(1, "tester", "test rollback", uri=uri, store=store, execute=True)
    assert plan["from_versions"]["readme-quality-regressor"] == 2
    assert governance.registry_status(uri)["readme-quality-regressor"]["aliases"] == \
        {"production": 1}
    types = [e["event_type"] for e in store.query_audit()]
    assert types[-4:] == ["approval", "promotion", "promotion", "rollback"]


def test_review_rejects_failed_candidate_without_override(env, tmp_path):
    d = governance.candidate_dir(env["res"]["candidate_id"])
    comp = json.loads((d / "comparison.json").read_text())
    (d / "comparison.json").write_text(json.dumps({**comp, "eligible_for_review": False,
                                                   "decision": "not eligible: test"}))
    try:
        with pytest.raises(governance.GovernanceError, match="failed the promotion"):
            governance.review(env["res"]["candidate_id"], "approve", "A", "r",
                              store=env["store"])
    finally:
        (d / "comparison.json").write_text(json.dumps(comp))


def test_real_registry_unchanged():
    """The project's own registry still serves v1 @candidate, not production-approved."""
    if not (ROOT / "mlflow.db").exists():
        pytest.skip("local mlflow.db not present")
    st = governance.registry_status(f"sqlite:///{ROOT / 'mlflow.db'}")
    for name in governance.MODEL_NAMES:
        assert st[name]["aliases"] == {"candidate": 1}
        assert [v["production_approved"] for v in st[name]["versions"]] == ["false"]
