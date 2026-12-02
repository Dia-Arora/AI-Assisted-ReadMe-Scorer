"""Data loading for the Streamlit ML-monitoring dashboard (no Streamlit imports here,
so it can be unit-tested). Everything is read from files and the Phase 3 store; nothing
is computed or invented to fill gaps: missing data is reported as unavailable.
"""
import json
from pathlib import Path

import pandas as pd

from phase3.core.settings import OUTPUTS_DIR
from phase3.core.storage import Store

MON_DIR = OUTPUTS_DIR / "monitoring"
SHAP_DIR = OUTPUTS_DIR / "shap"
REF_META = OUTPUTS_DIR / "reference" / "reference_meta.json"

# How each kind of number must be labelled on the dashboard.
MEASURED, ESTIMATED, UNAVAILABLE = "MEASURED", "ESTIMATED", "UNAVAILABLE"
COMPONENT_KIND = {
    "univariate_drift": MEASURED,            # distances between real distributions
    "multivariate_drift": MEASURED,
    "estimated_performance_classifier": ESTIMATED,
    "estimated_performance_regressor": ESTIMATED,
    "actual_performance_classifier": MEASURED,
    "actual_performance_regressor": MEASURED,
}
RUN_LABEL_TEXT = {
    "production": "Production monitoring (logged API predictions)",
    "baseline_validation": "Baseline validation on Phase 1 held-out data (val -> test). "
                           "Real labelled data, but NOT production traffic.",
}


def run_label_text(label):
    if label.startswith("experiment:"):
        return (f"Drift experiment '{label.split(':', 1)[1]}'. Results depend on the "
                "experiment dataset; check its label source before drawing conclusions.")
    return RUN_LABEL_TEXT.get(label, label)


def list_runs(mon_dir=MON_DIR):
    """All monitoring runs (newest first) from run.json files."""
    runs = []
    for p in sorted(Path(mon_dir).glob("*/run.json"), reverse=True):
        try:
            m = json.loads(p.read_text())
        except Exception:
            continue
        m["_dir"] = str(p.parent)
        runs.append(m)
    return runs


def load_results(run):
    p = Path(run["_dir"]) / "results.csv"
    if not p.exists():
        return pd.DataFrame()
    df = pd.read_csv(p)
    df["kind"] = df["component"].map(COMPONENT_KIND).fillna(UNAVAILABLE)
    return df


def drift_table(results, component="univariate_drift"):
    d = results[(results.component == component) & (results.period == "analysis")]
    return d[["chunk_index", "key", "column", "method", "value", "upper_threshold",
              "alert"]].rename(columns={"key": "chunk"}) if len(d) else d


def performance_table(results, component):
    d = results[results.component == component]
    cols = ["period", "chunk_index", "key", "method", "value", "realized",
            "lower_confidence_boundary", "upper_confidence_boundary", "lower_threshold",
            "upper_threshold", "alert"]
    return d[[c for c in cols if c in d.columns]].rename(
        columns={"key": "chunk", "method": "metric"}) if len(d) else d


def actual_performance_status(run):
    """MEASURED numbers only when labels exist; otherwise say why they are unavailable."""
    act = run.get("actual_overall")
    if not act:
        return UNAVAILABLE, ("No labelled rows in this run. Actual performance needs "
                             "human-validated feedback (production) or dataset labels.")
    return MEASURED, act


def prediction_log_summary(store=None, traffic_type="production"):
    store = store or Store()
    rows = store.query_predictions(traffic_type=traffic_type)
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df.created_at, utc=True).dt.date
    return {
        "n": len(df),
        "by_status": df.request_status.value_counts().to_dict(),
        "by_label": df.status_label.value_counts().to_dict(),
        "by_model_version": df.model_version.value_counts().to_dict(),
        "per_day": df.groupby(["date", "request_status"]).size().unstack(fill_value=0),
        "scores": df.loc[df.request_status == "success", "score"].astype(float),
        "first": str(df.created_at.min()), "last": str(df.created_at.max()),
    }


def feedback_summary(store=None):
    store = store or Store()
    fb = store.get_feedback()
    if not fb:
        return None
    df = pd.DataFrame(fb)
    return {"n": len(df),
            "by_status_and_source": df.groupby(["validation_status", "label_source"])
                                      .size().rename("count").reset_index()}


def monitoring_history(store=None):
    store = store or Store()
    rows = store.query_monitoring_runs()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)[["created_at", "run_label", "status", "model_version",
                             "n_reference", "n_analysis", "chunk_size", "n_alerts"]]
    return df.sort_values("created_at", ascending=False)


def audit_log(store=None, limit=200):
    store = store or Store()
    rows = store.query_audit()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)[["created_at", "event_type", "actor", "model_name",
                             "model_version", "run_id", "details"]]
    return df.sort_values("created_at", ascending=False).head(limit)


def shap_global():
    p = SHAP_DIR / "global_importance_summary.json"
    if not p.exists():
        return None
    out = {"summary": json.loads(p.read_text()), "tables": {}, "images": {}}
    for task in ("classifier", "regressor"):
        t = SHAP_DIR / f"global_importance_{task}.csv"
        if t.exists():
            out["tables"][task] = pd.read_csv(t)
        img = SHAP_DIR / f"global_importance_{task}.png"
        if img.exists():
            out["images"][task] = str(img)
    return out


def reference_meta():
    return json.loads(REF_META.read_text()) if REF_META.exists() else None


def alerts(run, results):
    """Alerts of a run in plain words."""
    if run.get("status") != "completed":
        return [run.get("message") or f"Run status: {run.get('status')}"]
    msgs = []
    comp = run.get("components", {})
    uni = comp.get("univariate_drift", {})
    if uni.get("features_alerting_latest_chunk"):
        msgs.append("Input drift in the latest chunk: "
                    + ", ".join(uni["features_alerting_latest_chunk"]))
    if uni.get("predictions_alerting_any_chunk"):
        msgs.append("Prediction distribution changed in at least one chunk: "
                    + ", ".join(uni["predictions_alerting_any_chunk"]))
    mv = comp.get("multivariate_drift", {})
    if mv.get("n_alerts"):
        msgs.append(f"Multivariate (PCA reconstruction) drift alerts: {mv['n_alerts']} chunk(s)")
    for k, name in (("estimated_performance_classifier", "classifier"),
                    ("estimated_performance_regressor", "regressor")):
        e = comp.get(k, {})
        if e.get("n_alerts"):
            msgs.append(f"ESTIMATED {name} performance outside its reference range in "
                        f"{e['n_alerts']} chunk-metric(s) (estimate, not measured)")
    return msgs or ["No alerts in this run."]
