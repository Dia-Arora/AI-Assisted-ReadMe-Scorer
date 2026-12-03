"""Drift and performance-degradation experiment framework.

The experiment compares reference data, normal production data and drifted production
data from the dataset connected in phase3/config/production_dataset.yaml (currently the
SYNTHETIC production dataset v1, simulated labels).

Steps
  1. score     (MAIN venv)       Model A predictions + monitoring features for every row
               python -m phase3.pipeline.drift_experiment score --name exp1
  2. monitor   (.venv-monitoring) one NannyML run per group against a reference
               .venv-monitoring/bin/python -m phase3.pipeline.drift_experiment monitor \
                   --name exp1 --by drift_type --timeline                 # Phase 1 reference
               .venv-monitoring/bin/python -m phase3.pipeline.drift_experiment monitor \
                   --name exp1 --by drift_type --reference-source normal  # normal as reference
  3. analyse   (either venv)     feature/prediction shift, actual vs estimated performance
               python -m phase3.pipeline.drift_experiment analyse --name exp1 \
                   --references phase1,normal --by drift_type --timeline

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
    """Metrics on rows with labels, tagged with the labels' origin. None if no labels.

    Classification (classifier y_pred vs y_true) and regression (score vs y_true_score)
    are computed separately.
    """
    from sklearn.metrics import (accuracy_score, f1_score, mean_absolute_error,
                                 mean_squared_error, precision_score, recall_score)
    res = {"label_source": label_source,
           "kind": "actual (simulated labels)" if "synthetic_simulated" in str(label_source)
           else "actual"}
    lab = df.dropna(subset=["y_true"])
    if len(lab):
        yt, yp = lab.y_true.astype(int), lab.y_pred.astype(int)
        res["classification"] = {
            "n_labelled": int(len(lab)), "true_good_share": float(yt.mean()),
            "predicted_good_share": float(yp.mean()),
            "accuracy": float(accuracy_score(yt, yp)),
            "precision_good": float(precision_score(yt, yp, zero_division=0)),
            "recall_good": float(recall_score(yt, yp, zero_division=0)),
            "f1_good": float(f1_score(yt, yp, zero_division=0)),
            "macro_f1": float(f1_score(yt, yp, average="macro", zero_division=0))}
        res["n_labelled"] = res["classification"]["n_labelled"]
        res["macro_f1"] = res["classification"]["macro_f1"]
    sc = df.dropna(subset=["y_true_score"])
    if len(sc):
        err = sc.score.astype(float) - sc.y_true_score.astype(float)
        res["regression"] = {
            "n_scored": int(len(sc)),
            "mae": float(mean_absolute_error(sc.y_true_score, sc.score)),
            "rmse": float(np.sqrt(mean_squared_error(sc.y_true_score, sc.score))),
            "mean_error_pred_minus_true": float(err.mean()),
            "regressor_at_61_agreement": float(((sc.score >= GOOD_THRESHOLD) ==
                                                (sc.y_true_score >= GOOD_THRESHOLD)).mean())}
        res["n_scored"] = res["regression"]["n_scored"]
        res["mae"] = res["regression"]["mae"]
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


def experiment_groups(scored, by=None, timeline=False, reference_source="phase1"):
    """(group name, rows) pairs to monitor: each scenario, optionally each value of `by`
    (e.g. drift_type) inside the drifted scenario, and optionally the whole stream in time
    order (normal then drifted) as one run."""
    rest = scored[scored.scenario != "reference"]
    if reference_source == "normal":
        rest = rest[rest.scenario != "normal"]          # normal is the reference here
    if reference_source == "normal_half":
        # no-drift control: first half of normal (by time) is the reference, the second
        # half is analysed. Any alert here is a false alarm of the monitoring setup.
        normal = rest[rest.scenario == "normal"].sort_values("timestamp")
        return [("normal.second_half", normal.iloc[len(normal) // 2:])]
    groups = [(sc, part) for sc, part in rest.groupby("scenario")]
    if by and by in rest.columns:
        drifted = rest[rest.scenario == "drifted"]
        groups += [(f"drifted.{v}", part) for v, part in drifted.groupby(by)]
    if timeline and reference_source != "normal":
        groups.append(("timeline", rest))
    return groups


def _reference(scored, reference_source):
    from phase3.monitoring.nannyml_job import load_reference
    if reference_source == "dataset":
        ref = scored[scored.scenario == "reference"]
        if ref.empty:
            raise ValueError("no 'reference' scenario rows in the dataset")
        return ref
    if reference_source in ("normal", "normal_half"):
        ref = scored[scored.scenario == "normal"]
        if ref.empty:
            raise ValueError("no 'normal' scenario rows in the dataset")
        if reference_source == "normal_half":
            ref = ref.sort_values("timestamp").iloc[: len(ref) // 2]
        return ref
    return load_reference()


def monitor_experiment(name, reference_source="phase1", chunk_size=None, by=None,
                       timeline=False):
    """.venv-monitoring. One NannyML run per group (see experiment_groups)."""
    from phase3.monitoring.nannyml_job import run_monitoring
    d = EXP_DIR / name
    scored = pd.read_csv(d / "scored.csv")
    ref = _reference(scored, reference_source)
    runs_path = d / "monitoring_runs.json"
    runs = json.loads(runs_path.read_text()) if runs_path.exists() else {}
    for group, part in experiment_groups(scored, by, timeline, reference_source):
        part = part.sort_values("timestamp") if part["timestamp"].notna().any() else part
        key = f"{reference_source}->{group}"
        meta = run_monitoring(ref, part, f"experiment:{name}:{key}",
                              label_source=_label_source(part), chunk_size=chunk_size,
                              out_root=d / "monitoring", model_version="Model A (files)",
                              notes=f"Drift experiment {name}: reference={reference_source}, "
                                    f"analysis={group}. Labels: {_label_source(part)}.")
        runs[key] = meta["output_dir"]
    runs_path.write_text(json.dumps(runs, indent=2))
    return runs


# ---------------------------------------------------------------- step 3: analyse
def analyse_experiment(name, reference_sources=("phase1",), by=None, timeline=False):
    """Feature/prediction shift, actual performance and NannyML estimated-vs-actual for
    every group, against each reference. Reference metrics are included for comparison."""
    from phase3.monitoring.nannyml_job import REF_PATH
    d = EXP_DIR / name
    scored = pd.read_csv(d / "scored.csv")
    cfg = load_config()["monitoring"]
    runs = json.loads((d / "monitoring_runs.json").read_text()) \
        if (d / "monitoring_runs.json").exists() else {}
    report = {"experiment": name, "references": {}}
    for rs in reference_sources:
        reference = pd.read_csv(REF_PATH) if rs == "phase1" else _reference(scored, rs)
        ref_label = ("original_dataset (Phase 1 val+test)" if rs == "phase1"
                     else _label_source(reference))
        out = {"reference_rows": int(len(reference)), "reference_label_source": ref_label,
               "reference_actual_performance": actual_performance(reference, ref_label),
               "reference_prediction_shares": prediction_shift(reference, reference)[1]["reference"],
               "groups": {}}
        for group, part in experiment_groups(scored, by, timeline, rs):
            fs = feature_shift(reference, part, cfg["feature_columns"])
            ps, shares = prediction_shift(reference, part)
            fs.to_csv(d / f"feature_shift_{rs}_{group}.csv", index=False)
            alpha = cfg.get("ks_alpha", 0.01)
            entry = {"n": int(len(part)), "label_source": _label_source(part),
                     "n_features_shifted_p_lt_alpha": int((fs.ks_pvalue < alpha).sum()),
                     "top_shifted_features": fs.head(6)[["feature", "ks_statistic", "ks_pvalue",
                                                         "median_reference", "median_other"]]
                     .to_dict(orient="records"),
                     "prediction_shift": ps.to_dict(orient="records"),
                     "prediction_shares": shares,
                     "actual_performance": actual_performance(part, _label_source(part))}
            key = f"{rs}->{group}"
            if key in runs and (Path(runs[key]) / "run.json").exists():
                meta = json.loads((Path(runs[key]) / "run.json").read_text())
                entry["nannyml_run_id"] = meta["run_id"]
                entry["nannyml_summary"] = meta.get("components")
                entry["estimated_vs_actual"] = estimated_vs_actual(meta).to_dict(orient="records")
            out["groups"][group] = entry
        report["references"][rs] = out
    (d / "analysis.json").write_text(json.dumps(report, indent=2, default=str))
    return report


# ---------------------------------------------------------------- step 4: SHAP (main venv)
def shap_experiment(name, per_group=2, global_rows=100, seed=0):
    """SHAP for representative READMEs of each group, and mean |SHAP| per group.

    Representatives (deterministic): the correctly classified README closest to the
    group's median predicted score, and the misclassified README with the highest
    P(good) if there is one. SHAP explains Model A's feature contributions; it does not
    explain why the data drifted.
    """
    from phase3.explain.shap_explainer import explain_text, global_importance
    from phase3.pipeline.dataset_interface import load_dataset
    d = EXP_DIR / name
    scored = pd.read_csv(d / "scored.csv")
    texts = load_dataset().frame.set_index("sample_id")["readme_text"]
    groups = [("normal", scored[scored.scenario == "normal"])] + [
        (f"drifted.{t}", g) for t, g in scored[scored.scenario == "drifted"].groupby("drift_type")]
    examples, global_ = {}, {}
    for gname, g in groups:
        picks = []
        ok = g[g.y_pred == g.y_true]
        if len(ok):
            picks.append(("typical, correctly classified",
                          ok.iloc[(ok.score - g.score.median()).abs().argsort().iloc[0]]))
        wrong = g[g.y_pred != g.y_true].sort_values("prob_good", ascending=False)
        if len(wrong):
            picks.append(("misclassified (highest P(good))", wrong.iloc[0]))
        out = []
        for why, row in picks[:per_group]:
            ex = explain_text(texts[row.sample_id], top_k=6)
            out.append({"sample_id": row.sample_id, "why_selected": why,
                        "drift_variant": row.get("drift_variant"),
                        "simulated_label": row.ground_truth_label,
                        "simulated_score": row.ground_truth_score,
                        "predicted_label": "good" if row.y_pred == 1 else "bad",
                        "prob_good": round(float(row.prob_good), 4),
                        "predicted_score": round(float(row.score), 2),
                        "classifier_top_towards_good": ex["classifier"]["towards_good"][:4],
                        "classifier_top_towards_bad": ex["classifier"]["towards_bad"][:4],
                        "classifier_groups_log_odds": ex["classifier"]["groups_log_odds"],
                        "regressor_top_raising": ex["regressor"]["raising_score"][:4],
                        "regressor_top_lowering": ex["regressor"]["lowering_score"][:4],
                        "regressor_groups_points": ex["regressor"]["groups_points"],
                        "plain_language_summary": ex["plain_language_summary"]})
        examples[gname] = out
        sample = g.sample(n=min(global_rows, len(g)), random_state=seed)
        gi = global_importance([texts[i] for i in sample.sample_id])
        global_[gname] = {task: {"n_rows": v["n_rows"], "group_share": v["group_share"],
                                 "top10": v["table"].head(10)[["name", "group", "mean_abs_shap"]]
                                 .round(4).to_dict(orient="records")}
                          for task, v in gi.items()}
    res = {"experiment": name, "note": "SHAP explains Model A's feature contributions, not "
           "the cause of drift and not README quality. Labels are simulated.",
           "examples": examples, "global_by_group": global_}
    (d / "shap_results.json").write_text(json.dumps(res, indent=2, default=str))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cmd", choices=["score", "monitor", "analyse", "shap"])
    ap.add_argument("--name", required=True)
    ap.add_argument("--reference-source", choices=["phase1", "dataset", "normal", "normal_half"],
                    default="phase1", help="monitor: reference data (repeatable via analyse)")
    ap.add_argument("--references", default="phase1",
                    help="analyse: comma-separated reference sources, e.g. phase1,normal")
    ap.add_argument("--by", help="also split the drifted scenario by this column (drift_type)")
    ap.add_argument("--timeline", action="store_true",
                    help="also monitor all rows in time order as one stream")
    ap.add_argument("--chunk-size", type=int)
    args = ap.parse_args(argv)
    if args.cmd == "score":
        print(score_dataset(args.name))
    elif args.cmd == "monitor":
        print(json.dumps(monitor_experiment(args.name, args.reference_source, args.chunk_size,
                                            args.by, args.timeline), indent=2))
    elif args.cmd == "shap":
        res = shap_experiment(args.name)
        print(json.dumps({g: v["classifier"]["group_share"] for g, v in res["global_by_group"].items()}, indent=2))
    else:
        rep = analyse_experiment(args.name, tuple(args.references.split(",")), args.by,
                                 args.timeline)
        print(json.dumps(rep, indent=2, default=str)[:3000])


if __name__ == "__main__":
    main()
