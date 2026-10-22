"""Model B: does repository metadata improve Model A? (validation only)

Controlled experiments on the SAME train/validation split as Model A:
  1. Model A again (TF-IDF + README structure), refit through this script as
     a check that the comparison starts from the same numbers.
  2. Model A + ONE metadata feature at a time (params.yaml -> metadata.candidates).
  3. Combinations, only of features that improved validation on their own.
Every experiment keeps Model A's algorithm and hyperparameters
(models/selection.json), so the only thing that changes is the input features.

Model B (per task) = best validation experiment, preferring fewer metadata
columns when results are within the selection tolerance. The test set is not
read here; evaluate_metadata.py scores Model A and Model B on it once.

Usage:  python src/train_metadata.py
Writes: models/model_b_classifier.joblib, models/model_b_regressor.joblib,
        models/model_b_selection.json, reports/metadata_join_checks.json,
        reports/metadata_experiments.csv, reports/model_b_importance.csv,
        reports/model_b_weights.csv, reports/figures/model_b_importance.png
"""
import itertools
import json
import os
import time

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mlflow  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.linear_model import LogisticRegression, Ridge  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402

from common import PROJECT_ROOT, load_documentation, load_params, to_label  # noqa: E402
from lgbm import LGBMClassifier, LGBMRegressor, lightgbm_settings  # noqa: E402
from metadata import (constant_columns, join_metadata, metadata_transformer,  # noqa: E402
                      repository_checks)
from train import (classification_metrics, data_version, load_split, log_model,  # noqa: E402
                   regression_metrics)

TASKS = {
    # task: (metric used for selection, higher is better, tolerance key, label)
    "classification": ("val_f1_macro", True, "f1_tolerance"),
    "regression": ("val_mae", False, "mae_tolerance"),
}


# ---------------------------------------------------------------- data
def load_joined(params):
    """train/val/test with metadata joined, plus join checks for the report."""
    raw = PROJECT_ROOT / params["data"]["raw_dir"]
    repos = pd.read_csv(raw / "repositories.csv")
    docs = load_documentation(raw / "documentation.csv")
    checks = {"whole_files": repository_checks(repos, docs)}
    splits = {}
    for name in ["train", "val", "test"]:
        splits[name], checks[name] = join_metadata(load_split(name, params), repos, docs)
        if checks[name]["rows_after"] != checks[name]["rows_before"]:
            raise RuntimeError(f"join changed the number of {name} rows: {checks[name]}")
    return splits, checks


# ---------------------------------------------------------------- models
def model_a_estimator(task, selection, params):
    """A fresh copy of Model A's final estimator (same algorithm + hyperparameters)."""
    algo, hp = selection[task]["algorithm"], selection[task]["params"]
    seed = params["split"]["seed"]
    if algo == "tfidf_structure_logreg":
        return LogisticRegression(C=hp["C"], max_iter=2000, class_weight="balanced")
    if algo == "tfidf_structure_ridge":
        return Ridge(alpha=hp["alpha"])
    if algo == "tfidf_structure_lightgbm":
        cls = LGBMClassifier if task == "classification" else LGBMRegressor
        if cls is None:
            raise RuntimeError("Model A uses LightGBM but LightGBM cannot be imported "
                               "(see scripts/fix_lightgbm_macos.sh)")
        return cls(**hp, **lightgbm_settings(seed))
    raise ValueError(f"Model A algorithm {algo} is not a TF-IDF + structure model; "
                     "metadata experiments need one")


def build_pipeline(task, columns, selection, params):
    return Pipeline([("features", metadata_transformer(columns, params)),
                     ("model", model_a_estimator(task, selection, params))])


def experiment_name(columns):
    return "model_a" if not columns else "model_a+" + "+".join(columns)


# ---------------------------------------------------------------- experiments
def run_experiment(task, columns, data, selection, params, tags):
    """Fit one feature set on train, score on validation, log to MLflow."""
    train, val, y_train, y_val = data
    metric_fn = classification_metrics if task == "classification" else regression_metrics
    pipe = build_pipeline(task, columns, selection, params)
    name = experiment_name(columns)
    inputs = ["content"] + list(columns)
    with mlflow.start_run(run_name=f"{task}-{name}") as run:
        mlflow.set_tags({**tags, "task": task, "experiment": name, "selected": "false",
                         "metadata_features": ",".join(columns) or "none",
                         "algorithm": selection[task]["algorithm"]})
        mlflow.log_params({"algorithm": selection[task]["algorithm"],
                           **selection[task]["params"],
                           "metadata_features": ",".join(columns) or "none",
                           "n_metadata_features": len(columns)})
        start = time.perf_counter()
        pipe.fit(train[inputs], y_train)
        train_time = time.perf_counter() - start
        train_m = metric_fn(y_train, pipe.predict(train[inputs]))
        val_m = metric_fn(y_val, pipe.predict(val[inputs]))
        mlflow.log_metric("train_time_seconds", train_time)
        mlflow.log_metrics({f"train_{k}": v for k, v in train_m.items()})
        mlflow.log_metrics({f"val_{k}": v for k, v in val_m.items()})
        log_model(pipe)
    print(f"  {task:14s} {name:38s} {train_time:6.2f}s  val: "
          + ", ".join(f"{k}={v:.4f}" for k, v in val_m.items()))
    row = {"task": task, "experiment": name, "metadata_features": ",".join(columns) or "none",
           "n_metadata_features": len(columns), "run_id": run.info.run_id,
           "train_time_s": round(train_time, 3),
           **{f"val_{k}": round(v, 4) for k, v in val_m.items()},
           **{f"train_{k}": round(v, 4) for k, v in train_m.items()}}
    return row, pipe


def gain(row, base, metric, higher_is_better):
    """How much better than Model A on the validation metric (positive = better)."""
    return (row[metric] - base[metric]) if higher_is_better else (base[metric] - row[metric])


def combinations_to_try(helpful):
    """Feature sets for the combination round: only features that helped alone.

    helpful is sorted best-first. With 2+ helpful features we try the best two
    together and (if there are more) all of them together.
    """
    combos = []
    if len(helpful) >= 2:
        combos.append(helpful[:2])
    if len(helpful) >= 3:
        combos.append(helpful)
    return combos


def select_model_b(rows, base, metric, higher_is_better, tolerance):
    """Best validation metadata experiment; fewer metadata columns win near-ties."""
    cands = [r for r in rows if r["n_metadata_features"] > 0]
    best = max(gain(r, base, metric, higher_is_better) for r in cands)
    close = [r for r in cands if best - gain(r, base, metric, higher_is_better) <= tolerance + 1e-12]
    chosen = min(close, key=lambda r: (r["n_metadata_features"],
                                       -gain(r, base, metric, higher_is_better)))
    g = gain(chosen, base, metric, higher_is_better)
    improves = g > tolerance
    why = (f"Among {len(cands)} metadata experiments, the best validation {metric} gain over "
           f"Model A was {best:+.4f}. {len(close)} experiment(s) were within the tolerance "
           f"of {tolerance}; chose {chosen['experiment']} ({metric} = {chosen[metric]:.4f}, "
           f"gain {g:+.4f}) because it adds the fewest metadata columns. ")
    why += ("This gain is larger than the tolerance, so Model B is counted as an improvement "
            "on validation." if improves else
            "This gain is NOT larger than the tolerance, so it is not counted as a real "
            "improvement over Model A; the difference is within noise for this validation set.")
    return chosen, improves, why


# ---------------------------------------------------------------- importance
def input_importance(pipe, task, columns, val, y_val, seed):
    """Permutation importance of each INPUT column on the validation set.

    Shuffling `content` destroys all README information (TF-IDF + structure)
    at once; shuffling a metadata column destroys only that column.
    """
    inputs = ["content"] + list(columns)
    scoring = "f1_macro" if task == "classification" else "neg_mean_absolute_error"
    res = permutation_importance(pipe, val[inputs], y_val, scoring=scoring, n_repeats=10,
                                 random_state=seed)
    return pd.DataFrame({"task": task, "input": inputs, "scoring": scoring,
                         "importance_mean": res.importances_mean.round(4),
                         "importance_std": res.importances_std.round(4)})


def model_weights(pipe, task):
    """Weights the fitted model gives each non-TF-IDF feature.

    Logistic regression / Ridge: coefficient on the standardised feature.
    LightGBM: total split gain.
    """
    names = pipe.named_steps["features"].get_feature_names_out()
    model = pipe.named_steps["model"]
    if hasattr(model, "coef_"):
        weights, kind = model.coef_.ravel(), "coefficient (standardised feature)"
    else:
        weights, kind = model.booster_.feature_importance("gain"), "lightgbm total gain"
    df = pd.DataFrame({"task": task, "feature": names, "weight": weights, "weight_type": kind})
    df = df[~df.feature.str.startswith("tfidf__")]
    df["feature"] = df.feature.str.split("__", n=1).str[1]
    return df.reindex(df.weight.abs().sort_values(ascending=False).index)


def plot_importance(table, path):
    fig, axes = plt.subplots(1, len(table.task.unique()), figsize=(10, 3.5))
    for ax, (task, part) in zip(axes, table.groupby("task")):
        ax.barh(part.input, part.importance_mean, xerr=part.importance_std, color="tab:blue")
        ax.axvline(0, color="grey", lw=0.8)
        ax.invert_yaxis()
        ax.set(title=f"Model B {task}", xlabel=f"drop in {part.scoring.iloc[0]} when shuffled")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------- main
def setup_experiment(params):
    from train import setup_mlflow

    p = {**params, "mlflow": {**params["mlflow"],
                              "experiment_name": params["metadata"]["experiment_name"]}}
    setup_mlflow(p)


def main():
    params = load_params()
    meta = params["metadata"]
    tol = params["selection"]
    seed = params["split"]["seed"]
    selection = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    threshold = selection["good_threshold"]

    splits, checks = load_joined(params)
    train, val = splits["train"], splits["val"]
    constant = constant_columns(train, meta["candidates"])
    usable = [c for c in meta["candidates"] if c not in constant]
    checks["constant_in_train_skipped"] = constant
    checks["candidates_tested"] = usable
    reports = PROJECT_ROOT / "reports"
    (reports / "metadata_join_checks.json").write_text(json.dumps(checks, indent=2))
    print("Join checks:", json.dumps({k: checks[k] for k in ["train", "val", "test"]}))
    print("Skipped (constant in training data):", constant)

    setup_experiment(params)
    tags = {**data_version(params), "good_threshold": threshold, "n_train": len(train),
            "n_val": len(val), "split_seed": seed, "experiment_round": "model_b_metadata",
            "split_method": "Model A split reused (repository + near-duplicate groups)",
            "join": "documentation.repo_full_name == repositories.full_name (left join)"}

    targets = {"classification": (to_label(train.readme_quality_score, threshold),
                                  to_label(val.readme_quality_score, threshold)),
               "regression": (train.readme_quality_score, val.readme_quality_score)}
    rows, models, chosen = [], {}, {}
    for task, (metric, higher, tol_key) in TASKS.items():
        y_train, y_val = targets[task]
        data = (train, val, y_train, y_val)
        print(f"\n{task}: Model A = {selection[task]['algorithm']} {selection[task]['params']}")

        base, pipe = run_experiment(task, [], data, selection, params, tags)
        base["role"] = "Model A (baseline)"
        expected = selection[task][metric]
        base["matches_model_a_record"] = abs(base[metric] - expected) < 1e-3
        task_rows, models[base["run_id"]] = [base], pipe

        for col in usable:  # one metadata feature at a time
            row, pipe = run_experiment(task, [col], data, selection, params, tags)
            row["role"] = "single feature"
            task_rows.append(row)
            models[row["run_id"]] = pipe
        singles = [r for r in task_rows if r["n_metadata_features"] == 1]
        helpful = [r["metadata_features"] for r in
                   sorted(singles, key=lambda r: -gain(r, base, metric, higher))
                   if gain(r, base, metric, higher) > 0]
        print(f"  features that improved validation on their own: {helpful or 'none'}")
        for combo in combinations_to_try(helpful):
            row, pipe = run_experiment(task, combo, data, selection, params, tags)
            row["role"] = "combination"
            task_rows.append(row)
            models[row["run_id"]] = pipe

        best, improves, why = select_model_b(task_rows, base, metric, higher, tol[tol_key])
        for r in task_rows:
            r[f"gain_vs_model_a ({metric})"] = round(gain(r, base, metric, higher), 4)
            r["selected_model_b"] = r["run_id"] == best["run_id"]
        mlflow.MlflowClient().set_tag(best["run_id"], "selected", "true")
        mlflow.MlflowClient().set_tag(best["run_id"], "improves_over_model_a", str(improves))
        chosen[task] = {"experiment": best["experiment"],
                        "metadata_features": best["metadata_features"].split(","),
                        "algorithm": selection[task]["algorithm"],
                        "params": selection[task]["params"], "run_id": best["run_id"],
                        metric: best[metric], f"model_a_{metric}": base[metric],
                        "model_a_run_id": base["run_id"],
                        "improves_over_model_a_on_validation": bool(improves),
                        "helpful_single_features": helpful, "reason": why}
        rows += task_rows
        print("  Model B:", why)

    table = pd.DataFrame(rows)
    front = ["task", "experiment", "role", "selected_model_b", "metadata_features",
             "val_accuracy", "val_precision_macro", "val_recall_macro", "val_f1_macro",
             "val_mae", "val_rmse", "val_r2"]
    table = table[[c for c in front if c in table] + [c for c in table if c not in front]]
    table.to_csv(reports / "metadata_experiments.csv", index=False)

    models_dir = PROJECT_ROOT / "models"
    importance, weights = [], []
    for task, info in chosen.items():
        pipe = models[info["run_id"]]
        short = "classifier" if task == "classification" else "regressor"
        joblib.dump(pipe, models_dir / f"model_b_{short}.joblib")
        cols = [c for c in info["metadata_features"] if c != "none"]
        importance.append(input_importance(pipe, task, cols, val, targets[task][1], seed))
        weights.append(model_weights(pipe, task))
    importance, weights = pd.concat(importance), pd.concat(weights)
    importance.to_csv(reports / "model_b_importance.csv", index=False)
    weights.to_csv(reports / "model_b_weights.csv", index=False)
    plot_importance(importance, reports / "figures" / "model_b_importance.png")

    out = {"good_threshold": threshold, "selection_tolerance": tol, **chosen}
    (models_dir / "model_b_selection.json").write_text(json.dumps(out, indent=2))
    print("\nModel B selection:", json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
