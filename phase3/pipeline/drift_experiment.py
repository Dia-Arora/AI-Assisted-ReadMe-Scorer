"""Drift and performance-degradation experiment framework (ready; NOT run yet).

The experiment compares reference data, normal production data and drifted production
data. It needs the teammate's dataset (phase3/config/production_dataset.yaml), which has
not been delivered, so no results exist and none are generated here.

Steps once the dataset is connected
  1. score     (MAIN venv)       Model A predictions + monitoring features for every row
               python -m phase3.pipeline.drift_experiment score --name exp1
  2. monitor   (.venv-monitoring) one NannyML run per scenario against the reference
               .venv-monitoring/bin/python -m phase3.pipeline.drift_experiment monitor --name exp1
  3. analyse   (either venv)     feature/prediction shift, actual vs estimated performance
               python -m phase3.pipeline.drift_experiment analyse --name exp1

Honesty rules built in
  * Every table says where its labels came from (human_validated / original_dataset /
    synthetic_simulated). Metrics computed on simulated labels are reported as
    "actual (simulated labels)", never as real-world performance.
  * Experiment predictions are written to the experiment folder only, never into the
    production prediction log, so they cannot be mistaken for production monitoring.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from phase3.core.settings import OUTPUTS_DIR, load_config

EXP_DIR = OUTPUTS_DIR / "experiments"
GOOD_THRESHOLD = 61.0


# ---------------------------------------------------------------- reusable analysis
def feature_shift(reference, other, columns):
    """Per-feature distribution change: KS statistic/p-value, medians, means."""
    from scipy.stats import ks_2samp
    rows = []
    for c in columns:
        a = pd.to_numeric(reference[c], errors="coerce").dropna()
        b = pd.to_numeric(other[c], errors="coerce").dropna()
        if len(a) == 0 or len(b) == 0:
            continue
        ks = ks_2samp(a, b)
        rows.append({"feature": c, "n_reference": len(a), "n_other": len(b),
                     "ks_statistic": float(ks.statistic), "ks_pvalue": float(ks.pvalue),
                     "median_reference": float(a.median()), "median_other": float(b.median()),
                     "mean_reference": float(a.mean()), "mean_other": float(b.mean())})
    return pd.DataFrame(rows).sort_values("ks_statistic", ascending=False, ignore_index=True)


def prediction_shift(reference, other):
    """Change in Model A's outputs: score/probability distribution and label shares."""
    out = feature_shift(reference, other, ["score", "prob_good"])
    shares = {}
    for name, df in (("reference", reference), ("other", other)):
        s = df["score"].astype(float)
        shares[name] = {"share_good_classifier": float((df["y_pred"] == 1).mean()),
                        "share_borderline_56_66": float(s.between(56, 66).mean()),
                        "mean_score": float(s.mean())}
    return out, shares


def actual_performance(df, label_source):
    """Metrics on rows with labels, tagged with the labels' origin. None if no labels."""
    from sklearn.metrics import f1_score, mean_absolute_error
    res = {"label_source": label_source,
           "kind": "actual (simulated labels)" if label_source == "synthetic_simulated"
           else "actual"}
    lab = df.dropna(subset=["y_true"])
    if len(lab):
        res["n_labelled"] = int(len(lab))
        res["macro_f1"] = float(f1_score(lab.y_true.astype(int), lab.y_pred.astype(int),
                                         average="macro", zero_division=0))
    sc = df.dropna(subset=["y_true_score"])
    if len(sc):
        res["n_scored"] = int(len(sc))
        res["mae"] = float(mean_absolute_error(sc.y_true_score, sc.score))
    return res if ("macro_f1" in res or "mae" in res) else None


def estimated_vs_actual(run_meta):
    """From a NannyML run.json: estimated metric vs realized metric (where labels exist)."""
    rows = []
    for comp in ("estimated_performance_classifier", "estimated_performance_regressor"):
        for metric, v in (run_meta.get("components", {}).get(comp) or {}).items():
            if not isinstance(v, dict):
                continue
            est, real = v.get("analysis_mean"), v.get("realized_mean")
            rows.append({"component": comp, "metric": metric, "estimated": est,
                         "actual": real,
                         "difference": None if est is None or real is None else est - real})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- step 1: score
def score_dataset(name, config_path=None):
    """MAIN venv. Loads the configured dataset and scores it with Model A."""
    from phase3.core.versioning import code_version, dependency_versions
    from phase3.monitoring.reference import p2common, score_texts
    from phase3.pipeline.dataset_interface import CONFIG, load_dataset
    ds = load_dataset(config_path=config_path or CONFIG)
    df = ds.frame
    scored = score_texts(df["readme_text"].tolist())
    out = pd.concat([df.drop(columns=["readme_text"]).reset_index(drop=True), scored], axis=1)
    out["y_true"] = out.ground_truth_label.map({"good": 1, "bad": 0})
    out["y_true"] = out["y_true"].where(out["y_true"].notna(), np.where(
        out.ground_truth_score.notna(), (out.ground_truth_score >= GOOD_THRESHOLD).astype(float),
        np.nan))
    out["y_true_score"] = out["ground_truth_score"]
    d = EXP_DIR / name
    d.mkdir(parents=True, exist_ok=True)
    out.to_csv(d / "scored.csv", index=False)
    meta = {"name": name, "created_at": datetime.now(timezone.utc).isoformat(),
            "dataset": ds.summary(), "code_version": code_version(),
            "models_md5": p2common.model_checksums(), "dependencies": dependency_versions(),
            "note": "Experiment predictions; NOT written to the production prediction log."}
    (d / "experiment.json").write_text(json.dumps(meta, indent=2, default=str))
    return d


# ---------------------------------------------------------------- step 2: monitor
def _label_source(df):
    src = df["label_source"].dropna().unique().tolist()
    return src[0] if len(src) == 1 else ("mixed: " + ", ".join(sorted(src)) if src else "none")


def monitor_experiment(name, reference_source="phase1", chunk_size=None):
    """.venv-monitoring. One NannyML run per non-reference scenario."""
    from phase3.monitoring.nannyml_job import load_reference, run_monitoring
    d = EXP_DIR / name
    scored = pd.read_csv(d / "scored.csv")
    if reference_source == "dataset":
        ref = scored[scored.scenario == "reference"]
        if ref.empty:
            raise ValueError("no 'reference' scenario rows in the dataset")
    else:
        ref = load_reference()
    runs = {}
    for scenario, part in scored[scored.scenario != "reference"].groupby("scenario"):
        part = part.sort_values("timestamp") if part["timestamp"].notna().any() else part
        meta = run_monitoring(ref, part, f"experiment:{name}:{scenario}",
                              label_source=_label_source(part), chunk_size=chunk_size,
                              out_root=d / "monitoring", model_version="Model A (files)",
                              notes=f"Drift experiment {name}, scenario {scenario}")
        runs[scenario] = meta["output_dir"]
    (d / "monitoring_runs.json").write_text(json.dumps(runs, indent=2))
    return runs


# ---------------------------------------------------------------- step 3: analyse
def analyse_experiment(name, reference=None):
    d = EXP_DIR / name
    scored = pd.read_csv(d / "scored.csv")
    cfg = load_config()["monitoring"]
    if reference is None:
        from phase3.monitoring.nannyml_job import REF_PATH
        reference = (scored[scored.scenario == "reference"]
                     if (scored.scenario == "reference").any() else pd.read_csv(REF_PATH))
    report = {"experiment": name, "scenarios": {}}
    runs = json.loads((d / "monitoring_runs.json").read_text()) \
        if (d / "monitoring_runs.json").exists() else {}
    for scenario, part in scored.groupby("scenario"):
        if scenario == "reference":
            continue
        fs = feature_shift(reference, part, cfg["feature_columns"])
        ps, shares = prediction_shift(reference, part)
        fs.to_csv(d / f"feature_shift_{scenario}.csv", index=False)
        entry = {"n": int(len(part)), "label_source": _label_source(part),
                 "top_shifted_features": fs.head(5)[["feature", "ks_statistic", "ks_pvalue"]]
                 .to_dict(orient="records"),
                 "prediction_shift": ps.to_dict(orient="records"), "prediction_shares": shares,
                 "actual_performance": actual_performance(part, _label_source(part))}
        if scenario in runs and (Path(runs[scenario]) / "run.json").exists():
            meta = json.loads((Path(runs[scenario]) / "run.json").read_text())
            entry["estimated_vs_actual"] = estimated_vs_actual(meta).to_dict(orient="records")
        report["scenarios"][scenario] = entry
    (d / "analysis.json").write_text(json.dumps(report, indent=2, default=str))
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cmd", choices=["score", "monitor", "analyse"])
    ap.add_argument("--name", required=True)
    ap.add_argument("--reference-source", choices=["phase1", "dataset"], default="phase1")
    ap.add_argument("--chunk-size", type=int)
    args = ap.parse_args(argv)
    if args.cmd == "score":
        print(score_dataset(args.name))
    elif args.cmd == "monitor":
        print(json.dumps(monitor_experiment(args.name, args.reference_source,
                                            args.chunk_size), indent=2))
    else:
        print(json.dumps(analyse_experiment(args.name), indent=2, default=str)[:5000])


if __name__ == "__main__":
    main()
