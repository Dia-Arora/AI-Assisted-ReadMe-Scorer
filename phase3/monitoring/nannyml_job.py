"""NannyML model monitoring for Model A (run in .venv-monitoring, never in the API).

Compatibility with Model A (checked in phase3/docs/NANNYML_COMPATIBILITY.md)
  Classifier (Logistic Regression, binary, has predict_proba)
    -> CBPE (confidence-based performance estimation): ESTIMATES roc_auc, f1 (class
       "good") and accuracy without labels. It assumes y_pred = (prob_good >= 0.5), which
       holds for Logistic Regression (checked at run time), and calibrates on the
       reference data. Macro-F1 (the Phase 1 headline metric) is not a CBPE metric.
  Regressor (LightGBM on 20,014 columns)
    -> DLE (direct loss estimation): ESTIMATES mae/rmse by training its own small model on
       the monitored features + prediction. DLE cannot use the 20,000 TF-IDF columns, so it
       uses the 14 structure features + vocab_coverage + tfidf_nonzero. Its estimate is
       therefore approximate; it is reported as an estimate, never as actual MAE.
  Inputs
    -> univariate drift (KS / Jensen-Shannon for continuous, chi2 / JS for 0/1 features)
       on the monitored features and on the predictions (prob_good, score, y_pred), and
       multivariate drift (PCA data-reconstruction error) on the monitored features.
  Actual (realized) performance
    -> only for rows that have labels. For production these come ONLY from
       human-validated feedback. Labels' origin is written into every run.

Chunks: size-based (config monitoring.chunk_size). With fewer than
monitoring.min_analysis_rows logged predictions the run is recorded as
"insufficient_data" and NO drift or performance numbers are produced.

CLI (project root):
    .venv-monitoring/bin/python -m phase3.monitoring.nannyml_job production
    .venv-monitoring/bin/python -m phase3.monitoring.nannyml_job baseline-validation
"""
import argparse
import json
import os
import warnings
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("NML_DISABLE_USAGE_LOGGING", "1")      # no NannyML telemetry

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from phase3.core.settings import OUTPUTS_DIR, load_config  # noqa: E402
from phase3.core.storage import Store, new_id  # noqa: E402

MON_DIR = OUTPUTS_DIR / "monitoring"
REF_PATH = OUTPUTS_DIR / "reference" / "reference.csv"
PREDICTION_COLUMNS = ["prob_good", "score", "y_pred"]
RUN_LABELS = ("production", "baseline_validation")      # plus "experiment:<name>"


class CompatibilityError(ValueError):
    pass


# ---------------------------------------------------------------- checks
def check_compatibility(reference, analysis, cfg):
    """Raise CompatibilityError for problems NannyML would silently mis-handle."""
    feats = cfg["feature_columns"]
    need_ref = feats + PREDICTION_COLUMNS + ["y_true", "y_true_score"]
    missing = [c for c in need_ref if c not in reference.columns]
    if missing:
        raise CompatibilityError(f"reference is missing columns: {missing}")
    missing = [c for c in feats + PREDICTION_COLUMNS if c not in analysis.columns]
    if missing:
        raise CompatibilityError(f"analysis is missing columns: {missing}")
    for name, df in (("reference", reference), ("analysis", analysis)):
        p = df["prob_good"].astype(float)
        if p.isna().any() or (p < 0).any() or (p > 1).any():
            raise CompatibilityError(f"{name}: prob_good must be in [0, 1]")
        # CBPE assumes the class prediction is prob >= 0.5 (true for LogisticRegression)
        if not ((p >= 0.5).astype(int) == df["y_pred"].astype(int)).all():
            raise CompatibilityError(f"{name}: y_pred is not prob_good >= 0.5; CBPE invalid")
    if reference["y_true"].nunique() < 2:
        raise CompatibilityError("reference needs both classes for CBPE calibration")
    return True


def ks_critical_value(n, m, alpha):
    """Two-sample Kolmogorov-Smirnov critical D for sample sizes n and m."""
    c = np.sqrt(-0.5 * np.log(alpha / 2))
    return float(c * np.sqrt((n + m) / (n * m)))


# ---------------------------------------------------------------- results
def flatten(result_df, component):
    """NannyML result (2- or 3-level columns) -> long table, one row per chunk/metric."""
    df = result_df
    chunk_cols = [c for c in df.columns if c[0] == "chunk"]
    chunk = pd.DataFrame({c[-1]: df[c].to_numpy() for c in chunk_cols})
    rows = []
    groups = {}
    for c in df.columns:
        if c[0] == "chunk":
            continue
        key = c[:-1]                       # (column, method) or (metric,)
        groups.setdefault(key, {})[c[-1]] = df[c].to_numpy()
    for key, fields in groups.items():
        part = chunk.copy()
        part["component"] = component
        part["column"] = key[0]
        part["method"] = key[1] if len(key) > 1 else key[0]
        for f in ("value", "realized", "sampling_error", "upper_threshold",
                  "lower_threshold", "upper_confidence_boundary",
                  "lower_confidence_boundary", "alert", "targets_missing_rate"):
            part[f] = fields.get(f, [np.nan] * len(part))
        rows.append(part)
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    if not out.empty:
        out["alert"] = out["alert"].fillna(False).astype(bool)
    return out


def actual_metrics(analysis):
    """Overall actual metrics on rows that have labels (sklearn), or None."""
    from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error
    out = {}
    lab = analysis.dropna(subset=["y_true"]) if "y_true" in analysis else analysis.iloc[0:0]
    if len(lab) and lab["y_true"].nunique() >= 1:
        out["n_labelled"] = int(len(lab))
        out["macro_f1"] = float(f1_score(lab.y_true.astype(int), lab.y_pred.astype(int),
                                         average="macro", zero_division=0))
        out["accuracy"] = float(accuracy_score(lab.y_true.astype(int), lab.y_pred.astype(int)))
    sc = (analysis.dropna(subset=["y_true_score"]) if "y_true_score" in analysis
          else analysis.iloc[0:0])
    if len(sc):
        out["n_scored"] = int(len(sc))
        out["mae"] = float(mean_absolute_error(sc.y_true_score, sc.score))
    return out or None


# ---------------------------------------------------------------- run
def run_monitoring(reference, analysis, run_label, *, label_source, cfg=None,
                   chunk_size=None, out_root=MON_DIR, store=None, model_version=None,
                   record=True, notes=None):
    import nannyml as nml
    cfg = cfg or load_config()["monitoring"]
    chunk_size = chunk_size or cfg["chunk_size"]
    run_id = new_id()
    out_dir = Path(out_root) / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{run_id[:8]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    feats = cfg["feature_columns"]
    cats = cfg["categorical_columns"]
    meta = {"run_id": run_id, "run_label": run_label,
            "is_production": run_label == "production",
            "label_source": label_source, "chunk_size": chunk_size,
            "n_reference": int(len(reference)), "n_analysis": int(len(analysis)),
            "model_version": model_version, "nannyml_version": nml.__version__,
            "created_at": datetime.now(timezone.utc).isoformat(), "notes": notes,
            "feature_columns": feats, "status": "completed", "components": {},
            "ks_alpha": cfg.get("ks_alpha", 0.01)}

    if len(analysis) < cfg["min_analysis_rows"]:
        meta["status"] = "insufficient_data"
        meta["message"] = (f"{len(analysis)} analysis rows < min_analysis_rows "
                           f"({cfg['min_analysis_rows']}). No drift or performance results "
                           "were computed: drift is a property of a batch, not of a few "
                           "READMEs.")
        return _finish(meta, out_dir, pd.DataFrame(), store, record)

    check_compatibility(reference, analysis, cfg)
    ref = reference.reset_index(drop=True).copy()
    ana = analysis.reset_index(drop=True).copy()
    for df in (ref, ana):
        for c in cats + ["y_pred"]:
            df[c] = df[c].astype(int)
    # A remainder chunk of a few rows would produce meaningless alerts; merge it into the
    # previous chunk instead ("append").
    chunker = nml.SizeBasedChunker(chunk_size=chunk_size, incomplete="append")
    results = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        uni = nml.UnivariateDriftCalculator(
            column_names=feats + PREDICTION_COLUMNS, treat_as_categorical=cats + ["y_pred"],
            chunker=chunker, continuous_methods=cfg["continuous_methods"],
            thresholds={"kolmogorov_smirnov": nml.thresholds.ConstantThreshold(
                upper=ks_critical_value(chunk_size, len(ref), cfg.get("ks_alpha", 0.01)))},
            categorical_methods=cfg["categorical_methods"]).fit(ref).calculate(ana)
        results.append(flatten(uni.to_df(), "univariate_drift"))

        mv = nml.DataReconstructionDriftCalculator(
            column_names=feats, chunker=chunker).fit(ref).calculate(ana)
        results.append(flatten(mv.to_df(), "multivariate_drift"))

        cbpe = nml.CBPE(y_pred_proba="prob_good", y_pred="y_pred", y_true="y_true",
                        problem_type="classification_binary", metrics=cfg["cbpe_metrics"],
                        chunker=chunker).fit(ref)
        results.append(flatten(cbpe.estimate(ana).to_df(), "estimated_performance_classifier"))

        dle = nml.DLE(feature_column_names=feats, y_pred="score", y_true="y_true_score",
                      metrics=cfg["dle_metrics"], chunker=chunker).fit(ref)
        results.append(flatten(dle.estimate(ana).to_df(), "estimated_performance_regressor"))

        has_labels = "y_true" in ana and ana["y_true"].notna().any()
        if has_labels:
            pc = nml.PerformanceCalculator(
                y_pred_proba="prob_good", y_pred="y_pred", y_true="y_true",
                problem_type="classification_binary", metrics=["f1", "accuracy", "roc_auc"],
                chunker=chunker).fit(ref)
            results.append(flatten(pc.calculate(ana).to_df(), "actual_performance_classifier"))
        if "y_true_score" in ana and ana["y_true_score"].notna().any():
            pr = nml.PerformanceCalculator(
                y_pred="score", y_true="y_true_score", problem_type="regression",
                metrics=["mae", "rmse"], chunker=chunker).fit(ref)
            results.append(flatten(pr.calculate(ana).to_df(), "actual_performance_regressor"))
    long = pd.concat(results, ignore_index=True)
    meta["nannyml_warnings"] = sorted({str(w.message) for w in caught})[:20]
    meta["actual_overall"] = actual_metrics(ana)
    meta["components"] = summarise(long, feats)
    return _finish(meta, out_dir, long, store, record)


def summarise(long, feats):
    ana = long[long.period == "analysis"]
    ref = long[long.period == "reference"]
    s = {}
    uni = ana[ana.component == "univariate_drift"]
    if len(uni):
        last = uni[uni.chunk_index == uni.chunk_index.max()]
        drifted_last = sorted(last[last.alert & last.column.isin(feats)].column.unique())
        s["univariate_drift"] = {
            "n_alerts": int(uni.alert.sum()),
            "features_alerting_any_chunk": sorted(uni[uni.alert & uni.column.isin(feats)]
                                                  .column.unique()),
            "predictions_alerting_any_chunk": sorted(uni[uni.alert & ~uni.column.isin(feats)]
                                                     .column.unique()),
            "features_alerting_latest_chunk": drifted_last}
    for comp in ("multivariate_drift", "estimated_performance_classifier",
                 "estimated_performance_regressor", "actual_performance_classifier",
                 "actual_performance_regressor"):
        part = ana[ana.component == comp]
        if not len(part):
            continue
        entry = {"n_alerts": int(part.alert.sum())}
        for metric, g in part.groupby("method"):
            last = g[g.chunk_index == g.chunk_index.max()]
            r = ref[(ref.component == comp) & (ref.method == metric)]
            entry[metric] = {
                "analysis_mean": _f(g.value.mean()),
                "latest_chunk": _f(last.value.iloc[0]) if len(last) else None,
                "latest_chunk_alert": bool(last.alert.iloc[0]) if len(last) else False,
                "reference_mean": _f(r.value.mean()) if len(r) else None,
                "realized_mean": _f(g.realized.mean()) if g.realized.notna().any() else None}
        s[comp] = entry
    s["total_alerts"] = int(ana.alert.sum())
    return s


def _f(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)


def _finish(meta, out_dir, long, store, record):
    if not long.empty:
        long.to_csv(out_dir / "results.csv", index=False)
        alerts = long[(long.period == "analysis") & long.alert]
        alerts.to_csv(out_dir / "alerts.csv", index=False)
    meta["output_dir"] = str(out_dir)
    (out_dir / "run.json").write_text(json.dumps(meta, indent=2, default=str))
    if record:
        store = store or Store()
        store.insert_monitoring_run({
            "run_id": meta["run_id"], "run_label": meta["run_label"], "status": meta["status"],
            "model_version": meta.get("model_version"), "n_reference": meta["n_reference"],
            "n_analysis": meta["n_analysis"], "chunk_size": meta["chunk_size"],
            "n_alerts": (meta.get("components") or {}).get("total_alerts", 0),
            "output_dir": str(out_dir), "summary": meta.get("components")})
        from phase3.core.audit import record_event
        record_event("monitoring_run", "nannyml_job", store=store,
                     model_version=meta.get("model_version"), run_id=meta["run_id"],
                     record_ref=meta["run_id"],
                     action=f"NannyML monitoring run '{meta['run_label']}' {meta['status']}",
                     details={"run_label": meta["run_label"], "status": meta["status"],
                              "n_analysis": meta["n_analysis"]})
    return meta


# ---------------------------------------------------------------- entry points
def load_reference(path=REF_PATH):
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} not found. Build it in the MAIN venv first: "
                                "python -m phase3.monitoring.reference")
    return pd.read_csv(path)


def run_production(model_version=None, since=None, store=None, chunk_size=None):
    from phase3.monitoring.export import analysis_frame
    store = store or Store()
    ref = load_reference()
    ana = analysis_frame(store, traffic_type="production", model_version=model_version,
                         start=since)
    versions = sorted(ana.model_version.unique()) if len(ana) else []
    if len(versions) > 1:
        raise ValueError(f"production log contains several model versions {versions}; "
                         "pass --model-version to monitor one at a time")
    return run_monitoring(ref, ana, "production", chunk_size=chunk_size, store=store,
                          label_source="human_validated feedback only (others unlabelled)",
                          model_version=versions[0] if versions else model_version)


def run_baseline_validation(store=None, chunk_size=20):
    """reference = val, analysis = test: real labelled Phase 1 data, NOT production.

    Shows how CBPE/DLE estimates compare with the actual metrics on held-out data from the
    same distribution, i.e. how far the estimators can be trusted when nothing drifts.
    """
    ref = load_reference()
    return run_monitoring(ref[ref.split == "val"], ref[ref.split == "test"],
                          "baseline_validation", chunk_size=chunk_size, store=store,
                          label_source="original_dataset (Phase 1 test split)",
                          model_version="Model A (files)",
                          notes="Baseline validation on Phase 1 held-out data. Not "
                                "production monitoring and not a drift experiment.")


def main(argv=None):
    ap = argparse.ArgumentParser(description="NannyML monitoring for Model A")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("production")
    p.add_argument("--model-version")
    p.add_argument("--since", help="ISO date/time; only predictions after it")
    p.add_argument("--chunk-size", type=int)
    b = sub.add_parser("baseline-validation")
    b.add_argument("--chunk-size", type=int, default=20)
    args = ap.parse_args(argv)
    if args.cmd == "production":
        meta = run_production(args.model_version, args.since, chunk_size=args.chunk_size)
    else:
        meta = run_baseline_validation(chunk_size=args.chunk_size)
    print(json.dumps({k: meta[k] for k in ("run_id", "run_label", "status", "n_analysis",
                                           "output_dir")}, indent=2))
    if meta.get("message"):
        print(meta["message"])


if __name__ == "__main__":
    main()
