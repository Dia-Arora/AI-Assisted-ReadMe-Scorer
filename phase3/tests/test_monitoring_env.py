"""NannyML integration + Streamlit dashboard (run in .venv-monitoring).

    .venv-monitoring/bin/python -m pytest phase3/tests/test_monitoring_env.py

Uses the REAL reference table (Phase 1 val + test with Model A predictions) built by
`python -m phase3.monitoring.reference` in the main venv. Nothing is generated.
"""
import json
import os

import pandas as pd
import pytest

nml = pytest.importorskip("nannyml")
from phase3.monitoring import nannyml_job as job  # noqa: E402
from phase3.tests.conftest import ROOT  # noqa: E402

REF = ROOT / "phase3" / "outputs" / "reference" / "reference.csv"
pytestmark = pytest.mark.skipif(not REF.exists(), reason="build the reference table first")


@pytest.fixture(scope="module")
def ref():
    return pd.read_csv(REF)


@pytest.fixture(scope="module")
def baseline(ref, tmp_path_factory):
    from phase3.core.storage import Store
    store = Store(f"sqlite:///{tmp_path_factory.mktemp('m') / 'p3.db'}")
    meta = job.run_monitoring(ref[ref.split == "val"], ref[ref.split == "test"],
                              "baseline_validation", label_source="original_dataset",
                              chunk_size=20, out_root=tmp_path_factory.mktemp("runs"),
                              store=store)
    return meta, store


def test_compatibility_checks(ref):
    cfg = job.load_config()["monitoring"]
    assert job.check_compatibility(ref, ref, cfg)
    with pytest.raises(job.CompatibilityError, match="y_pred is not"):
        job.check_compatibility(ref, ref.assign(y_pred=1 - ref.y_pred), cfg)
    with pytest.raises(job.CompatibilityError, match="missing"):
        job.check_compatibility(ref.drop(columns=["y_true"]), ref, cfg)


def test_insufficient_data_produces_no_results(ref, tmp_path):
    meta = job.run_monitoring(ref, ref.head(5), "production", label_source="none",
                              out_root=tmp_path, record=False)
    assert meta["status"] == "insufficient_data" and meta["components"] == {}
    assert not any(tmp_path.rglob("results.csv"))


def test_baseline_run_components(baseline):
    meta, store = baseline
    assert meta["status"] == "completed"
    comps = meta["components"]
    for k in ("univariate_drift", "multivariate_drift", "estimated_performance_classifier",
              "estimated_performance_regressor", "actual_performance_classifier",
              "actual_performance_regressor"):
        assert k in comps
    act = meta["actual_overall"]
    assert round(act["macro_f1"], 4) == 0.9003 and round(act["mae"], 4) == 4.1762
    runs = store.query_monitoring_runs("baseline_validation")
    assert len(runs) == 1 and runs[0]["n_analysis"] == 141


def test_cbpe_estimate_close_to_actual_on_same_distribution(baseline):
    est = baseline[0]["components"]["estimated_performance_classifier"]["accuracy"]
    assert abs(est["analysis_mean"] - est["realized_mean"]) < 0.03


def test_no_remainder_chunk(baseline):
    res = pd.read_csv(os.path.join(baseline[0]["output_dir"], "results.csv"))
    ana = res[(res.period == "analysis") & (res.component == "univariate_drift")]
    first = ana.drop_duplicates("chunk_index")
    assert (first.end_index - first.start_index + 1).min() >= 20


def test_ks_threshold_formula():
    assert abs(job.ks_critical_value(40, 280, 0.01) - 0.2752) < 1e-3


def test_flatten_two_and_three_level(baseline):
    res = pd.read_csv(os.path.join(baseline[0]["output_dir"], "results.csv"))
    assert {"component", "column", "method", "value", "alert", "period"} <= set(res.columns)


def test_export_uses_only_human_validated_labels(tmp_path):
    from phase3.core.storage import Store
    from phase3.monitoring.export import analysis_frame
    from phase3.tests.helpers import success_record
    s = Store(f"sqlite:///{tmp_path / 'x.db'}")
    a = s.insert_prediction(success_record(traffic_type="production"))
    b = s.insert_prediction(success_record(traffic_type="production"))
    s.insert_prediction(success_record(traffic_type="test"))
    for pid, src in ((a, "human_validated"), (b, "synthetic_simulated")):
        f = s.insert_feedback({"prediction_id": pid, "actual_label": "bad",
                               "label_source": src, "feedback_source": "t",
                               "validation_status": "pending", "consent_to_store_text": False})
        s.set_feedback_validation(f, "validated", "r")
    df = analysis_frame(s, traffic_type="production")
    assert len(df) == 2
    assert df.set_index("prediction_id").loc[a, "y_true"] == 0
    assert pd.isna(df.set_index("prediction_id").loc[b, "y_true"])


def test_streamlit_pages_render(baseline, monkeypatch):
    st_testing = pytest.importorskip("streamlit.testing.v1")
    from phase3.dashboard import data
    monkeypatch.setattr(data, "MON_DIR", os.path.dirname(baseline[0]["output_dir"]))
    pages = ["Overview", "Data drift", "Prediction distribution", "Performance",
             "Explainability (SHAP)", "History & audit"]
    for page in pages:
        at = st_testing.AppTest.from_file(str(ROOT / "phase3" / "dashboard" / "app.py"),
                                          default_timeout=60)
        at.run()
        at.sidebar.radio[0].set_value(page)
        at.run()
        assert not at.exception, (page, [e.value for e in at.exception])
