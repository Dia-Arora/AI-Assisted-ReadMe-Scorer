"""Does file_reference_match_rate improve Model A? A separate experiment.

Same train/val/test split, seed, target, algorithm and hyperparameters as
Model A (models/selection.json); only the inputs change:
    model_a                    Model A refit here (baseline, must match its record)
    model_a+match_rate         + file_reference_match_rate (train-median imputed)
    model_a+match_rate+counts  + number of checkable references and number found

Selection uses validation only, with the project's tolerances (0.01 macro-F1,
0.1 MAE). Test metrics are computed for every model and reported, but never
used for any choice. Model A's files, DVC stages and earlier MLflow runs are not
touched; runs go to the MLflow experiment `readme-quality-file-references`.

Usage (project root):  python experiments/file_references/run_experiment.py
Writes: experiments/file_references/outputs/
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]

import joblib  # noqa: E402
import mlflow  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402

from common import PROJECT_ROOT, load_params, to_label  # noqa: E402
from file_ref_features import (FEATURE_SETS, add_reference_features,  # noqa: E402
                               load_reference_features, transformer)
from train import (classification_metrics, data_version, load_split,  # noqa: E402
                   regression_metrics, setup_mlflow, tfidf)
from train_metadata import TASKS, gain, model_a_estimator  # noqa: E402

OUT = HERE / "outputs"
EXPERIMENT = "readme-quality-file-references"
SHORT = {"classification": "classifier", "regression": "regressor"}


def metrics(task, y, pred):
    return classification_metrics(y, pred) if task == "classification" else regression_metrics(y, pred)


def main():
    params = load_params()
    selection = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    threshold, tol = selection["good_threshold"], params["selection"]
    feats = load_reference_features()
    splits = {n: add_reference_features(load_split(n, params), feats) for n in ["train", "val", "test"]}
    OUT.mkdir(exist_ok=True)

    coverage = {n: {"n": len(d), "with_match_rate": int(d["file_reference_match_rate"].notna().sum())}
                for n, d in splits.items()}
    setup_mlflow({**params, "mlflow": {**params["mlflow"], "experiment_name": EXPERIMENT}})
    tags = {**data_version(params), "good_threshold": threshold,
            "split_method": "Model A split reused", "readme_snapshot": "2026-06-27",
            "file_tree_snapshot": "2026-10-22 (GitHub Git Trees API, default branch)"}

    rows = []
    for task, (metric, higher, tol_key) in TASKS.items():
        y = {n: (to_label(d.readme_quality_score, threshold) if task == "classification"
                 else d.readme_quality_score.to_numpy()) for n, d in splits.items()}
        # sanity check: the saved Model A on test, to compare with the refit baseline
        saved = joblib.load(PROJECT_ROOT / "models" / f"{SHORT[task]}.joblib")
        saved_test = metrics(task, y["test"], saved.predict(splits["test"]["content"]))
        base = None
        for name, extra in FEATURE_SETS.items():
            cols = ["content"] + extra
            pipe = Pipeline([("features", transformer(extra, tfidf(params))),
                             ("model", model_a_estimator(task, selection, params))])
            with mlflow.start_run(run_name=f"{task}-{name}") as run:
                mlflow.set_tags({**tags, "task": task, "experiment": name,
                                 "algorithm": selection[task]["algorithm"]})
                mlflow.log_params({**selection[task]["params"], "extra_features": ",".join(extra) or "none"})
                t0 = time.perf_counter()
                pipe.fit(splits["train"][cols], y["train"])
                m = {s: metrics(task, y[s], pipe.predict(splits[s][cols])) for s in ["val", "test"]}
                mlflow.log_metric("train_time_seconds", time.perf_counter() - t0)
                for s in m:
                    mlflow.log_metrics({f"{s}_{k}": v for k, v in m[s].items()})
            row = {"task": task, "experiment": name, "extra_features": ",".join(extra) or "none",
                   "run_id": run.info.run_id,
                   **{f"{s}_{k}": round(v, 4) for s in m for k, v in m[s].items()}}
            if base is None:
                base = row
                row["matches_model_a_val_record"] = abs(row[metric] - selection[task][metric]) < 1e-3
                row["matches_saved_model_a_test"] = all(
                    abs(row[f"test_{k}"] - round(v, 4)) < 1e-3 for k, v in saved_test.items())
            rows.append(row)
            print(f"{task:14s} {name:28s} " + ", ".join(
                f"{k}={row[k]}" for k in row if k.startswith(("val_", "test_"))))
        for r in rows:
            if r["task"] == task:
                r["val_gain"] = round(gain(r, base, metric, higher), 4)
                r["test_gain"] = round(gain(r, base, "test_" + metric[4:], higher), 4)
                r["beats_tolerance_on_val"] = r["val_gain"] > tol[tol_key]

    table = pd.DataFrame(rows)
    table.to_csv(OUT / "results.csv", index=False)
    (OUT / "coverage.json").write_text(json.dumps(coverage, indent=2) + "\n")
    print(json.dumps(coverage))


if __name__ == "__main__":
    main()
