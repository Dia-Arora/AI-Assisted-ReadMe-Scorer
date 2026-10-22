"""Do README Accuracy Checker features improve Model A? A separate experiment.

Same train/val/test split, seed, target and algorithm family as Model A
(models/selection.json); only the inputs change (see checker_features.FEATURE_SETS).
Classification also tunes the logistic-regression C on a small grid for EVERY
feature set, the baseline included, so tuning gains are not credited to features.
Regression keeps Model A's LightGBM hyperparameters.

Selection uses validation only, with the project's tolerances (0.01 macro-F1,
0.1 MAE): a candidate replaces Model A only if it beats Model A's validation score by
more than the tolerance. Test metrics are computed once per model and reported, but
never used for any choice. Model A's files, DVC stages and earlier MLflow runs are
not touched; runs go to the MLflow experiment `readme-quality-accuracy-checker`.

Usage (project root):  python experiments/accuracy_checker/run_experiment.py
Writes: experiments/accuracy_checker/outputs/
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]

import mlflow  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402

from checker_features import (FEATURE_SETS, add_checker_features,  # noqa: E402
                              load_checker_features, transformer)
from common import PROJECT_ROOT, load_params, to_label  # noqa: E402
from train import (classification_metrics, data_version, load_split,  # noqa: E402
                   regression_metrics, setup_mlflow, tfidf)
from train_metadata import TASKS, model_a_estimator  # noqa: E402

OUT = HERE / "outputs"
EXPERIMENT = "readme-quality-accuracy-checker"
C_GRID = [0.3, 1.0, 3.0]


def metrics(task, y, pred):
    return classification_metrics(y, pred) if task == "classification" else regression_metrics(y, pred)


def estimators(task, selection, params):
    base = model_a_estimator(task, selection, params)
    if task == "classification":
        return [({"C": c}, clone(base).set_params(C=c)) for c in C_GRID]
    return [(selection[task]["params"], base)]


def main():
    params = load_params()
    selection = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    threshold, tol = selection["good_threshold"], params["selection"]
    feats = load_checker_features()
    splits = {n: add_checker_features(load_split(n, params), feats) for n in ["train", "val", "test"]}
    coverage = {n: {"n": len(d), "has_tree": int(d["has_tree"].sum()),
                    "with_accuracy_score": int(d["accuracy_score"].notna().sum()),
                    "with_reliable_score": int(d["reliable_score"].notna().sum())}
                for n, d in splits.items()}
    setup_mlflow({**params, "mlflow": {**params["mlflow"], "experiment_name": EXPERIMENT}})
    tags = {**data_version(params), "good_threshold": threshold, "split_method": "Model A split reused",
            "readme_snapshot": "2026-06-27", "file_tree_snapshot": "2026-10-22 (cached, no file contents)"}

    rows, chosen = [], {}
    for task, (metric, higher, tol_key) in TASKS.items():
        y = {n: (to_label(d.readme_quality_score, threshold) if task == "classification"
                 else d.readme_quality_score.to_numpy()) for n, d in splits.items()}
        task_rows = []
        for name, extra in FEATURE_SETS.items():
            cols = ["content"] + extra
            for hp, est in estimators(task, selection, params):
                pipe = Pipeline([("features", transformer(extra, tfidf(params))), ("model", est)])
                with mlflow.start_run(run_name=f"{task}-{name}-{hp}") as run:
                    mlflow.set_tags({**tags, "task": task, "experiment": name,
                                     "algorithm": selection[task]["algorithm"]})
                    mlflow.log_params({**hp, "extra_features": ",".join(extra) or "none"})
                    t0 = time.perf_counter()
                    pipe.fit(splits["train"][cols], y["train"])
                    m = {s: metrics(task, y[s], pipe.predict(splits[s][cols])) for s in ["val", "test"]}
                    mlflow.log_metric("train_time_seconds", time.perf_counter() - t0)
                    for s in m:
                        mlflow.log_metrics({f"{s}_{k}": v for k, v in m[s].items()})
                row = {"task": task, "experiment": name, "hyperparameters": json.dumps(hp),
                       "extra_features": ",".join(extra) or "none", "run_id": run.info.run_id,
                       **{f"{s}_{k}": round(v, 4) for s in m for k, v in m[s].items()}}
                task_rows.append(row)
                print(f"{task:14s} {name:30s} {json.dumps(hp):40s} {metric}={row[metric]} "
                      f"test_{metric[4:]}={row['test_' + metric[4:]]}")
        base = next(r for r in task_rows if r["experiment"] == "model_a"
                    and json.loads(r["hyperparameters"]) == selection[task]["params"])
        base["is_model_a_baseline"] = True
        sign = 1 if higher else -1
        for r in task_rows:
            r["val_gain_vs_model_a"] = round(sign * (r[metric] - base[metric]), 4)
            r["test_gain_vs_model_a"] = round(sign * (r["test_" + metric[4:]] - base["test_" + metric[4:]]), 4)
            r["beats_tolerance_on_val"] = r["val_gain_vs_model_a"] > tol[tol_key]
        best = max(task_rows, key=lambda r: sign * r[metric])
        winner = best if best["beats_tolerance_on_val"] else base
        chosen[task] = {"selected": winner["experiment"], "hyperparameters": winner["hyperparameters"],
                        "best_val_candidate": best["experiment"], "best_val_hyperparameters": best["hyperparameters"],
                        "best_val_gain": best["val_gain_vs_model_a"], "tolerance": tol[tol_key],
                        "selected_test": {k[5:]: winner[k] for k in winner if k.startswith("test_") and "gain" not in k},
                        "model_a_test": {k[5:]: base[k] for k in base if k.startswith("test_") and "gain" not in k}}
        rows += task_rows

    OUT.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "results.csv", index=False)
    (OUT / "coverage.json").write_text(json.dumps(coverage, indent=2) + "\n")
    (OUT / "selection.json").write_text(json.dumps(chosen, indent=2) + "\n")
    print(json.dumps(coverage), json.dumps(chosen, indent=2), sep="\n")


if __name__ == "__main__":
    main()
