"""Data interface for the future dataset, and the reusable drift-analysis functions.

The teammate's dataset is not available. These tests use REAL Phase 1 rows (val/test)
written to a temporary file in the expected layout, only to check the interface; no
synthetic README or label is generated.
"""
import pandas as pd
import pytest
import yaml

from phase3.pipeline import dataset_interface as di
from phase3.pipeline import drift_experiment as dx
from phase3.tests.conftest import ROOT, needs_models


def _unconnected_config(tmp_path):
    """The project config with path: null (how it shipped before the synthetic dataset
    was connected). The not-configured behaviour must keep working for any config."""
    raw = yaml.safe_load(di.CONFIG.read_text())
    raw["dataset"]["path"] = None
    p = tmp_path / "unconnected.yaml"
    p.write_text(yaml.safe_dump(raw))
    return p


def test_dataset_not_configured(tmp_path):
    # Changed on 2026-12-02: the project config is now connected to the synthetic dataset
    # (see test_project_config_points_to_simulated_dataset), so the not-configured
    # behaviour is checked on a config with path: null instead of the project config.
    cfg = _unconnected_config(tmp_path)
    assert di.load_config(cfg)["path"] is None
    with pytest.raises(di.DatasetNotConfigured, match="not connected"):
        di.load_dataset(config_path=cfg)
    assert di.main(["validate", "--config", str(cfg)]) == 2


def test_project_config_points_to_simulated_dataset():
    cfg = di.load_config()
    assert cfg["path"] == "data/synthetic/production_synthetic_v1.csv"
    assert "synthetic_simulated" in cfg["label_source_values"]
    if (ROOT / cfg["path"]).exists():
        ds = di.load_dataset()
        assert len(ds.frame) == 1000 and ds.frame.is_simulated_label.all()
        assert set(ds.frame.label_source) == {"synthetic_simulated"}
        assert {"drift_type", "drift_variant", "generation_seed"} <= set(ds.frame.columns)


def _real_rows(n=30):
    v = pd.read_csv(ROOT / "data" / "processed" / "val.csv").head(n)
    return pd.DataFrame({"id": v["id"].astype(str), "text": v["content"],
                         "scen": ["normal"] * n, "when": v["collected_at"],
                         "lab": (v.readme_quality_score >= 61).map({True: "good", False: "bad"}),
                         "sc": v.readme_quality_score, "src": "rule_based"})


def _cfg(path):
    cfg = di.load_config()
    cfg.update(path=str(path), columns={
        "sample_id": "id", "readme_text": "text", "scenario": "scen", "timestamp": "when",
        "ground_truth_label": "lab", "ground_truth_score": "sc", "label_source": "src"})
    return cfg


@needs_models
def test_load_with_column_mapping(tmp_path):
    p = tmp_path / "d.csv"
    _real_rows().to_csv(p, index=False)
    ds = di.load_dataset(config=_cfg(p))
    f = ds.frame
    assert list(f.columns[:7]) == list(di.CANONICAL)
    assert set(f.label_source) == {"original_dataset"} and not f.is_simulated_label.any()
    assert f.timestamp.notna().all() and ds.summary()["n_labelled"] == 30


@needs_models
@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d.assign(lab=d.lab.where(d.index != 0, "excellent")), "unknown label"),
    (lambda d: d.assign(src=d.src.where(d.index != 0, "")), "without a label_source"),
    (lambda d: d.assign(sc=d.sc.where(d.index != 0, 150)), "outside 0-100"),
    (lambda d: d.assign(id="same"), "duplicate"),
    (lambda d: d.assign(text=d.text.where(d.index != 0, " ")), "empty readme_text"),
    (lambda d: d.assign(lab=d.lab.map({"good": "bad", "bad": "good"})), "contradicts"),
])
def test_validation_errors(tmp_path, mutate, msg):
    p = tmp_path / "d.csv"
    mutate(_real_rows()).to_csv(p, index=False)
    with pytest.raises(di.DatasetValidationError, match=msg):
        di.load_dataset(config=_cfg(p))


def test_missing_required_column(tmp_path):
    p = tmp_path / "d.csv"
    pd.DataFrame({"id": ["1"], "text": ["# a"]}).to_csv(p, index=False)
    with pytest.raises(di.DatasetValidationError, match="scenario"):
        di.load_dataset(config=_cfg(p))


def test_simulated_flag(tmp_path):
    raw = pd.DataFrame({"id": ["1", "2"], "text": ["# a\nx", "# b\ny"], "scen": ["drifted"] * 2,
                        "lab": ["good", "bad"], "src": ["synthetic", "human"]})
    ds = di.normalise(raw, _cfg("unused"))
    assert ds.frame.is_simulated_label.tolist() == [True, False]
    assert ds.frame.scenario.tolist() == ["drifted", "drifted"]


@needs_models
def test_reusable_shift_and_performance_functions():
    ref = pd.read_csv(ROOT / "phase3" / "outputs" / "reference" / "reference.csv") \
        if (ROOT / "phase3" / "outputs" / "reference" / "reference.csv").exists() else None
    if ref is None:
        from phase3.monitoring.reference import build_reference
        ref, _ = build_reference()
    a, b = ref[ref.split == "val"], ref[ref.split == "test"]
    fs = dx.feature_shift(a, b, ["n_words", "n_headings"])
    assert set(fs.feature) == {"n_words", "n_headings"} and fs.ks_pvalue.between(0, 1).all()
    shift, shares = dx.prediction_shift(a, b)
    assert 0 <= shares["other"]["share_borderline_56_66"] <= 1
    perf = dx.actual_performance(b, "original_dataset")
    assert abs(perf["macro_f1"] - 0.9003) < 1e-3 and abs(perf["mae"] - 4.1762) < 1e-3
    assert dx.actual_performance(b, "synthetic_simulated")["kind"] == "actual (simulated labels)"
    assert dx.actual_performance(b.assign(y_true=float("nan"), y_true_score=float("nan")),
                                 "none") is None


def test_estimated_vs_actual_table():
    meta = {"components": {"estimated_performance_classifier": {
        "n_alerts": 0, "f1": {"analysis_mean": 0.9, "realized_mean": 0.88}}}}
    t = dx.estimated_vs_actual(meta)
    assert abs(t.difference.iloc[0] - 0.02) < 1e-9


def test_experiment_requires_dataset(tmp_path):
    with pytest.raises(di.DatasetNotConfigured):
        dx.score_dataset("should-not-run", config_path=_unconnected_config(tmp_path))
