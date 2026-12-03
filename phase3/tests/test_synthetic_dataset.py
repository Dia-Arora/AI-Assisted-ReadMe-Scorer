"""Synthetic production dataset: generation, labeling rubric, validation, integration,
experiment analysis, triggers, dashboard labelling and traffic separation (main venv)."""
import json
import random
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from phase3.pipeline import dataset_interface as di
from phase3.pipeline import drift_experiment as dx
from phase3.synthetic import build_dataset as B
from phase3.synthetic import generator as G
from phase3.synthetic import rubric as R
from phase3.tests.conftest import ROOT


@pytest.fixture(scope="module")
def small():
    return B.generate(seed=123, n_normal=40, n_drifted=25)


# ---------------------------------------------------------------- generation
def test_generation_is_deterministic(small):
    again = B.generate(seed=123, n_normal=40, n_drifted=25)
    pd.testing.assert_frame_equal(small, again)
    other = B.generate(seed=124, n_normal=40, n_drifted=25)
    assert not small.readme_text.equals(other.readme_text)


def test_schema_and_metadata(small):
    assert list(small.columns) == B.COLUMNS
    assert small.sample_id.is_unique
    assert (small.readme_text.str.strip() != "").all()
    assert set(small.scenario) == {"normal", "drifted"}
    assert set(small[small.scenario == "drifted"].drift_type) == set(G.DRIFT_TYPES)
    assert (small[small.scenario == "normal"].drift_type == "none").all()
    assert small.generation_seed.eq(123).all() and small.generator_version.eq(G.GENERATOR_VERSION).all()
    # drifted rows come after normal rows in time
    ts = pd.to_datetime(small.timestamp)
    assert ts[small.scenario == "normal"].max() < ts[small.scenario == "drifted"].min()
    for a in small.quality_attributes:
        json.loads(a)
    assert small.ground_truth_label.isna().all()          # unlabelled until the label step


def test_no_duplicate_texts(small):
    assert not small.readme_text.str.strip().str.lower().duplicated().any()


def test_drift_variants_change_structure():
    rng = random.Random("t")
    short = [G.generate_drifted(random.Random(f"s{i}"), "length") for i in range(30)]
    words = {m["drift_variant"]: len(t.split()) for t, _, m in short}
    assert "very_short" in words and words["very_short"] < 120
    t, a, m = G.generate_drifted(rng, "structure")
    assert m["drift_type"] == "structure"


# ---------------------------------------------------------------- labeling rubric
def test_rubric_never_uses_model_a():
    src = (ROOT / "phase3" / "synthetic" / "rubric.py").read_text()
    for forbidden in ("p2common", "joblib", "load_models", "predict_proba", "classifier.joblib"):
        assert forbidden not in src


def test_rubric_weights_reproduce_from_train_split():
    if not (ROOT / "data" / "processed" / "train.csv").exists():
        pytest.skip("Phase 1 data not available (dvc pull)")
    intercept, weights = R.fit_original_pattern()
    assert intercept == R.INTERCEPT
    assert weights == R.WEIGHTS


def test_rubric_label_matches_threshold_and_pattern():
    short = "# x\n\nA tool."
    rich = ("# Tool\n\n![badge](https://img.shields.io/badge/x-y-z)\n\n## Installation\n\n```bash\npip install x\n```\n\n"
            "## Usage\n\n```python\nimport x\n```\n\n## License\n\nMIT\n\n## Contributing\n\nPRs welcome.\n\n"
            + " ".join(["word"] * 600))
    for text in (short, rich):
        lab = R.label(text)
        assert lab["ground_truth_label"] == ("good" if lab["ground_truth_score"] >= 61 else "bad")
    assert R.label(short)["ground_truth_label"] == "bad"
    assert R.label(rich)["ground_truth_label"] == "good"
    # documented consequence of copying the original pattern: padding raises the score
    assert R.score(rich + " filler" * 2000)[0] >= R.score(rich)[0]


def test_labelled_rows_are_simulated(small):
    lab = B.apply_labels(small)
    assert set(lab.label_source) == {"synthetic_simulated"}
    assert set(lab.rubric_version) == {R.RUBRIC_VERSION}
    assert ((lab.ground_truth_score >= 61) == (lab.ground_truth_label == "good")).all()


# ---------------------------------------------------------------- validation
def test_validation_detects_duplicates_and_empty(small):
    lab = B.apply_labels(small)
    checks, _ = B.validate(lab)
    assert "expected 500 normal + 500 drifted rows" in checks["errors"]  # small sample
    assert checks["duplicate_texts"] == 0 and checks["rubric_recompute_mismatches"] == 0
    assert checks["dataset_interface"]["status"] == "passed"
    bad = pd.concat([lab, lab.iloc[[0]]], ignore_index=True)
    bad.loc[len(bad) - 1, "sample_id"] = "dup-text"
    bad.loc[1, "readme_text"] = "   "
    checks, _ = B.validate(bad)
    assert checks["duplicate_texts"] >= 1 and checks["empty_texts"] == 1
    assert not checks["passed"]


def test_validation_detects_tampered_labels(small):
    lab = B.apply_labels(small)
    lab.loc[0, "ground_truth_label"] = "good" if lab.loc[0, "ground_truth_label"] == "bad" else "bad"
    checks, _ = B.validate(lab)
    assert checks["rubric_recompute_mismatches"] >= 1


def test_real_dataset_file_matches_manifest():
    if not B.DATA_FILE.exists():
        pytest.skip("synthetic dataset not generated / not pulled")
    from phase3.core.versioning import file_md5
    man = json.loads(B.MANIFEST.read_text())
    assert file_md5(B.DATA_FILE) == man["md5"] and man["n_rows"] == 1000
    val = json.loads(B.VALIDATION.read_text())
    assert val["passed"] and val["duplicate_texts"] == 0 and val["empty_texts"] == 0


# ---------------------------------------------------------------- integration
def test_interface_passes_extra_columns(small, tmp_path):
    lab = B.apply_labels(small)
    p = tmp_path / "syn.csv"
    lab.to_csv(p, index=False)
    cfg = di.load_config()
    cfg["path"] = str(p)
    ds = di.load_dataset(config=cfg)
    assert ds.frame.is_simulated_label.all()
    assert (ds.frame.drift_type.to_numpy() == lab.drift_type.to_numpy()).all()
    cfg["extra_columns"] = ["not_there"]
    assert any("not_there" in w for w in di.load_dataset(config=cfg).warnings)


def _scored_like(small):
    lab = B.apply_labels(small)
    rng = random.Random(0)
    df = lab.drop(columns=["readme_text"]).copy()
    df["y_true"] = (df.ground_truth_label == "good").astype(float)
    df["y_true_score"] = df.ground_truth_score
    df["score"] = [s + rng.uniform(-6, 6) for s in df.ground_truth_score]
    df["prob_good"] = [min(1, max(0, (s - 40) / 40)) for s in df.score]
    df["y_pred"] = (df.prob_good >= 0.5).astype(int)
    return df


def test_experiment_groups(small):
    df = _scored_like(small)
    names = [g for g, _ in dx.experiment_groups(df, by="drift_type", timeline=True)]
    assert names[:2] == ["drifted", "normal"] and "timeline" in names
    assert {f"drifted.{t}" for t in G.DRIFT_TYPES} <= set(names)
    assert [g for g, _ in dx.experiment_groups(df, reference_source="normal")][0] == "drifted"
    (g, part), = dx.experiment_groups(df, reference_source="normal_half")
    assert g == "normal.second_half" and len(part) == 20


def test_actual_performance_separates_tasks_and_tags_simulated(small):
    df = _scored_like(small)
    res = dx.actual_performance(df, "synthetic_simulated")
    assert res["kind"] == "actual (simulated labels)"
    assert {"accuracy", "precision_good", "recall_good", "f1_good", "macro_f1"} <= set(res["classification"])
    assert {"mae", "rmse"} <= set(res["regression"])


# ---------------------------------------------------------------- triggers
def test_trigger_rules_on_experiment_run_are_simulated(store):
    from phase3.pipeline import triggers
    run = {"run_id": "r1", "summary": {"univariate_drift": {
        "features_alerting_latest_chunk": ["n_words", "n_links", "n_headings"]}}}
    d = triggers.evaluate(store, run=run, actuals={"n_labels": 100, "macro_f1": 0.5, "mae": 9.0},
                          actual_kind="SIMULATED actual")
    assert d["triggered"] and any(r.startswith("SIMULATED actual macro-F1") for r in d["reasons"])
    assert not d["retrain_recommended"]                    # synthetic labels are never eligible
    assert any("eligible" in b for b in d["blocked_by"])
    assert d["checks"]["new_eligible_samples"] == 0
    assert store.query_audit() == []                        # evaluate() records nothing itself


def test_cooldown_blocks_repeat(store):
    from phase3.core.audit import record_event
    from phase3.pipeline import triggers
    run = {"run_id": "r1", "summary": {"univariate_drift": {
        "features_alerting_latest_chunk": ["a", "b", "c"]}}}
    record_event("retrain_trigger_evaluated", "test", store=store, details={"triggered": True})
    now = datetime.now(timezone.utc)
    d1 = triggers.evaluate(store, run=run, actuals={"n_labels": 0}, now=now + timedelta(days=1))
    d2 = triggers.evaluate(store, run=run, actuals={"n_labels": 0}, now=now + timedelta(days=20))
    assert any("cooldown" in b for b in d1["blocked_by"])
    assert not any("cooldown" in b for b in d2["blocked_by"])


# ---------------------------------------------------------------- dashboard + traffic
def test_dashboard_marks_experiment_runs_simulated(tmp_path):
    from phase3.dashboard import data
    exp = tmp_path / "exp" / "e1" / "monitoring" / "r1"
    exp.mkdir(parents=True)
    (exp / "run.json").write_text(json.dumps({
        "run_id": "r1", "run_label": "experiment:e1:phase1->drifted", "status": "completed",
        "created_at": "2026-12-02", "label_source": "synthetic_simulated",
        "actual_overall": {"macro_f1": 0.9}}))
    pd.DataFrame([{"component": "actual_performance_classifier", "period": "analysis"},
                  {"component": "univariate_drift", "period": "analysis"}]).to_csv(exp / "results.csv", index=False)
    runs = data.list_runs(tmp_path / "none", exp_dir=tmp_path / "exp")
    assert len(runs) == 1 and runs[0]["_simulated"]
    kind, _ = data.actual_performance_status(runs[0])
    assert kind == data.SIMULATED
    res = data.load_results(runs[0])
    assert res.set_index("component").kind.to_dict() == {
        "actual_performance_classifier": data.SIMULATED, "univariate_drift": data.MEASURED}
    assert data.run_label_text(runs[0]["run_label"]).startswith("SIMULATED")


def test_experiment_overview_columns_are_tagged(tmp_path):
    from phase3.dashboard import data
    analysis = {"references": {"phase1": {"reference_rows": 280, "groups": {"drifted": {
        "n": 500, "n_features_shifted_p_lt_alpha": 3,
        "prediction_shares": {"other": {"share_good_classifier": 0.4, "mean_score": 55}},
        "actual_performance": {"classification": {"accuracy": 0.9, "macro_f1": 0.9, "f1_good": 0.88},
                               "regression": {"mae": 5.0, "rmse": 6.0}},
        "estimated_vs_actual": [{"component": "estimated_performance_regressor", "metric": "mae",
                                 "estimated": 3.5, "actual": 5.0}]}}}}}
    ov = data.experiment_overview({"analysis": analysis})
    row = ov.iloc[0]
    assert row["MAE [SIMULATED]"] == 5.0 and row["MAE [ESTIMATED, DLE]"] == 3.5
    assert all(any(tag in c for tag in ("MEASURED", "SIMULATED", "ESTIMATED")) or c in
               ("reference", "group", "n") for c in ov.columns)


def test_synthetic_api_traffic_is_not_production(store):
    from phase3.monitoring.export import predictions_frame
    from phase3.tests.helpers import success_record
    store.insert_prediction(success_record(traffic_type="synthetic_experiment"))
    assert predictions_frame(store, traffic_type="production").empty
    assert len(predictions_frame(store, traffic_type="synthetic_experiment")) == 1


def test_traffic_sender_refuses_remote_hosts():
    from phase3.synthetic import send_traffic
    with pytest.raises(SystemExit, match="non-local"):
        send_traffic.main(["--base-url", "https://example.com"])


def test_grafana_queries_filter_by_job_and_alerts_are_production_only():
    import re
    import yaml
    dash = json.loads((ROOT / "phase3/monitoring/grafana/dashboards/readme_quality_api.json").read_text())
    exprs = [t["expr"] for p in dash["panels"] for t in p.get("targets", []) if "expr" in t]
    for e in exprs:
        for m in re.finditer(r"(readme_api_[a-z_]+|up)\{([^}]*)\}", e):
            assert 'job=~"$job"' in m.group(2), e
    assert dash["templating"]["list"][0]["name"] == "job"
    rules = yaml.safe_load((ROOT / "phase3/monitoring/prometheus/alert_rules.yml").read_text())
    for r in rules["groups"][0]["rules"]:
        assert 'job="readme-quality-api"' in r["expr"], r["alert"]
    prom = yaml.safe_load((ROOT / "phase3/monitoring/prometheus/prometheus.yml").read_text())
    jobs = {j["job_name"]: j for j in prom["scrape_configs"]}
    assert jobs["readme-quality-api-synthetic"]["static_configs"][0]["labels"]["traffic_type"] == "synthetic_experiment"
