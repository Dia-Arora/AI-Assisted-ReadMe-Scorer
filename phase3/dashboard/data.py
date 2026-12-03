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
EXP_DIR = OUTPUTS_DIR / "experiments"
SHAP_DIR = OUTPUTS_DIR / "shap"
REF_META = OUTPUTS_DIR / "reference" / "reference_meta.json"

# How each kind of number must be labelled on the dashboard.
# SIMULATED = computed against synthetic (simulated) labels or on synthetic data: real
# arithmetic, but not evidence about real-world production performance.
MEASURED, ESTIMATED, SIMULATED, UNAVAILABLE = "MEASURED", "ESTIMATED", "SIMULATED", "UNAVAILABLE"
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
        return (f"SIMULATED - drift experiment '{label.split(':', 1)[1]}' on the synthetic "
                "dataset. Actual metrics use simulated labels (synthetic_simulated), not "
                "human-validated feedback. Not production evidence.")
    return RUN_LABEL_TEXT.get(label, label)


def is_simulated(run):
    """True for runs on synthetic data or with simulated labels."""
    return (str(run.get("run_label", "")).startswith("experiment:")
            or "synthetic_simulated" in str(run.get("label_source", "")))


def list_runs(mon_dir=MON_DIR, exp_dir=None):
    """All monitoring runs (newest first) from run.json files: production/baseline runs
    and, marked as simulated, drift-experiment runs (from exp_dir; by default the
    project's experiments folder when mon_dir is the default monitoring folder)."""
    if exp_dir is None and Path(mon_dir) == MON_DIR:
        exp_dir = EXP_DIR
    paths = list(Path(mon_dir).glob("*/run.json"))
    if exp_dir is not None:
        paths += list(Path(exp_dir).glob("*/monitoring/*/run.json"))
    runs = []
    for p in paths:
        try:
            m = json.loads(p.read_text())
        except Exception:
            continue
        m["_dir"] = str(p.parent)
        m["_simulated"] = is_simulated(m)
        runs.append(m)
    return sorted(runs, key=lambda m: m.get("created_at", ""), reverse=True)


def load_results(run):
    p = Path(run["_dir"]) / "results.csv"
    if not p.exists():
        return pd.DataFrame()
    df = pd.read_csv(p)
    df["kind"] = df["component"].map(COMPONENT_KIND).fillna(UNAVAILABLE)
    if is_simulated(run):
        # actual metrics here are computed against simulated labels
        df.loc[df.component.str.startswith("actual_performance"), "kind"] = SIMULATED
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
    """MEASURED numbers only when real labels exist; SIMULATED when the labels are
    synthetic; otherwise say why they are unavailable."""
    act = run.get("actual_overall")
    if not act:
        return UNAVAILABLE, ("No labelled rows in this run. Actual performance needs "
                             "human-validated feedback (production) or dataset labels.")
    return (SIMULATED if is_simulated(run) else MEASURED), act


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
    df = pd.DataFrame(rows)
    for col in ("seq", "actor_type", "action", "outcome", "reason", "record_ref"):
        if col not in df:                      # older databases
            df[col] = None
    df = df[["seq", "created_at", "event_type", "actor", "actor_type", "outcome", "action",
             "reason", "model_name", "model_version", "record_ref", "run_id", "details"]]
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


# ---------------------------------------------------------------- drift experiment (SIMULATED)
def list_experiments(exp_dir=EXP_DIR):
    return sorted(p.name for p in Path(exp_dir).glob("*") if (p / "analysis.json").exists())


def load_experiment(name, exp_dir=EXP_DIR):
    """analysis.json, trigger_results.json, shap_results.json and experiment.json of one
    experiment (whatever exists). Everything in it is SIMULATED."""
    d = Path(exp_dir) / name
    out = {"name": name}
    for key, fname in (("analysis", "analysis.json"), ("triggers", "trigger_results.json"),
                       ("shap", "shap_results.json"), ("meta", "experiment.json")):
        p = d / fname
        out[key] = json.loads(p.read_text()) if p.exists() else None
    return out


def experiment_overview(exp):
    """One row per (reference, group): drift, prediction shift, simulated actual and
    NannyML estimated performance side by side."""
    rows = []
    for ref, o in ((exp.get("analysis") or {}).get("references") or {}).items():
        for g, e in o["groups"].items():
            ap = e.get("actual_performance") or {}
            c, r = ap.get("classification") or {}, ap.get("regression") or {}
            s = e.get("nannyml_summary") or {}
            uni = s.get("univariate_drift") or {}
            mv = s.get("multivariate_drift") or {}
            est = {(x["component"].endswith("classifier"), x["metric"]): x["estimated"]
                   for x in e.get("estimated_vs_actual") or []}
            rows.append({
                "reference": ref, "group": g, "n": e["n"],
                "features shifted (KS p<0.01) [MEASURED]": e.get("n_features_shifted_p_lt_alpha"),
                "NannyML univariate alerts [MEASURED]": uni.get("n_alerts"),
                "NannyML multivariate alerts [MEASURED]": mv.get("n_alerts"),
                "prediction columns alerting [MEASURED]": ", ".join(uni.get("predictions_alerting_any_chunk") or []),
                "predicted good share [MEASURED]": e["prediction_shares"]["other"]["share_good_classifier"],
                "mean predicted score [MEASURED]": e["prediction_shares"]["other"]["mean_score"],
                "accuracy [SIMULATED]": c.get("accuracy"), "macro-F1 [SIMULATED]": c.get("macro_f1"),
                "F1 good [SIMULATED]": c.get("f1_good"),
                "F1 good [ESTIMATED, CBPE]": est.get((True, "f1")),
                "accuracy [ESTIMATED, CBPE]": est.get((True, "accuracy")),
                "MAE [SIMULATED]": r.get("mae"), "MAE [ESTIMATED, DLE]": est.get((False, "mae")),
                "RMSE [SIMULATED]": r.get("rmse"),
            })
    return pd.DataFrame(rows)


def experiment_triggers(exp):
    t = exp.get("triggers")
    if not t:
        return pd.DataFrame(), None
    rows = [{"run": g, "triggered": r["triggered"], "retraining recommended": r["retrain_recommended"],
             "reasons": "; ".join(r["reasons"]), "blocked by": "; ".join(r["blocked_by"])}
            for g, r in t["runs"].items()]
    return pd.DataFrame(rows), t.get("cooldown_check")


def dataset_summary_markdown():
    from phase3.core.settings import PHASE3_ROOT
    p = PHASE3_ROOT / "docs" / "synthetic" / "DATASET_SUMMARY.md"
    return p.read_text() if p.exists() else None
