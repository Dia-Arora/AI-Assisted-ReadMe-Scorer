"""Do extra README-level features improve Model A? (validation only)

Controlled experiments on the SAME train/validation split as Model A, using
only documentation.csv (no repository metadata):
  1. Model A again (TF-IDF + structure), refit here as a check that the
     comparison starts from the same numbers.
  2. Model A + ONE feature group at a time (params.yaml -> readme_features.groups,
     defined in src/readme_features.py).
  3. Combinations, only of groups that improved validation on their own.
Every experiment keeps Model A's algorithm and hyperparameters
(models/selection.json), so the only thing that changes is the input features.

The best experiment per task is chosen on validation, preferring fewer groups
when results are within the selection tolerance. It is only RECOMMENDED over
Model A if its gain is larger than that tolerance; otherwise Model A stays.
The test set is not read here; evaluate_readme_features.py uses it once.

Usage:  python src/train_readme_features.py
Writes: models/readme_features_classifier.joblib, models/readme_features_regressor.joblib,
        models/readme_features_selection.json, reports/readme_feature_experiments.csv,
        reports/readme_feature_importance.csv, reports/figures/readme_feature_importance.png
"""
import json
import os
import time

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mlflow  # noqa: E402
import mlflow.sklearn  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402
import skops.io  # noqa: E402
from sklearn.metrics import f1_score, mean_absolute_error  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402

from common import PROJECT_ROOT, load_documentation, load_params, to_label  # noqa: E402
from readme_features import features_for, readme_transformer  # noqa: E402
from train import (classification_metrics, data_version, load_split,  # noqa: E402
                   regression_metrics, setup_mlflow, tfidf)
from train_metadata import TASKS, combinations_to_try, gain, model_a_estimator  # noqa: E402


# ---------------------------------------------------------------- data
def add_file_size(split_df, docs):
    """Attach documentation.csv's file_size to a split by document id (no new rows)."""
    joined = split_df.merge(docs[["id", "file_size"]], on="id", how="left",
                            validate="one_to_one")
    if len(joined) != len(split_df) or joined["file_size"].isna().any():
        raise RuntimeError("file_size join changed rows or left missing values")
    return joined


def load_splits(params, names=("train", "val")):
    docs = load_documentation(PROJECT_ROOT / params["data"]["raw_dir"] / "documentation.csv")
    return {n: add_file_size(load_split(n, params), docs) for n in names}


INPUTS = ["content", "file_size"]  # the only columns any experiment reads


# ---------------------------------------------------------------- experiments
def log_model(pipe):
    """Like train.log_model, but also ships src/readme_features.py with the model."""
    trusted = skops.io.get_untrusted_types(data=skops.io.dumps(pipe))
    mlflow.sklearn.log_model(
        pipe, name="model",
        code_paths=[str(PROJECT_ROOT / "src" / f) for f in ("features.py", "readme_features.py")],
        skops_trusted_types=trusted,
        pip_requirements=[f"scikit-learn=={sklearn.__version__}", "pandas", "numpy"]
        + (["lightgbm"] if any("lightgbm" in t for t in trusted) else []))


def build_pipeline(task, groups, selection, params):
    return Pipeline([("features", readme_transformer(groups, tfidf(params))),
                     ("model", model_a_estimator(task, selection, params))])


def experiment_name(groups):
    return "model_a" if not groups else "model_a+" + "+".join(groups)


def run_experiment(task, groups, data, selection, params, tags):
    """Fit one feature set on train, score on validation, log to MLflow."""
    train, val, y_train, y_val = data
    metric_fn = classification_metrics if task == "classification" else regression_metrics
    pipe = build_pipeline(task, groups, selection, params)
    name = experiment_name(groups)
    feats = features_for(groups)
    with mlflow.start_run(run_name=f"{task}-{name}") as run:
        mlflow.set_tags({**tags, "task": task, "experiment": name, "selected": "false",
                         "feature_groups": ",".join(groups) or "none",
                         "algorithm": selection[task]["algorithm"]})
        mlflow.log_params({"algorithm": selection[task]["algorithm"],
                           **selection[task]["params"],
                           "feature_groups": ",".join(groups) or "none",
                           "extra_features": ",".join(feats) or "none",
                           "n_extra_features": len(feats)})
        start = time.perf_counter()
        pipe.fit(train[INPUTS], y_train)
        train_time = time.perf_counter() - start
        train_m = metric_fn(y_train, pipe.predict(train[INPUTS]))
        val_m = metric_fn(y_val, pipe.predict(val[INPUTS]))
        mlflow.log_metric("train_time_seconds", train_time)
        mlflow.log_metrics({f"train_{k}": v for k, v in train_m.items()})
        mlflow.log_metrics({f"val_{k}": v for k, v in val_m.items()})
        log_model(pipe)
    print(f"  {task:14s} {name:42s} {train_time:6.2f}s  val: "
          + ", ".join(f"{k}={v:.4f}" for k, v in val_m.items()))
    row = {"task": task, "experiment": name, "feature_groups": ",".join(groups) or "none",
           "n_groups": len(groups), "extra_features": ",".join(feats) or "none",
           "run_id": run.info.run_id, "train_time_s": round(train_time, 3),
           **{f"val_{k}": round(v, 4) for k, v in val_m.items()},
           **{f"train_{k}": round(v, 4) for k, v in train_m.items()}}
    return row, pipe


def select_best(rows, base, metric, higher_is_better, tolerance):
    """Best validation experiment (fewer groups win near-ties) and whether it beats Model A."""
    cands = [r for r in rows if r["n_groups"] > 0]
    best = max(gain(r, base, metric, higher_is_better) for r in cands)
    close = [r for r in cands if best - gain(r, base, metric, higher_is_better) <= tolerance + 1e-12]
    chosen = min(close, key=lambda r: (r["n_groups"], -gain(r, base, metric, higher_is_better)))
    g = gain(chosen, base, metric, higher_is_better)
    improves = g > tolerance
    why = (f"Among {len(cands)} feature experiments, the best validation {metric} gain over "
           f"Model A was {best:+.4f}. {len(close)} experiment(s) were within the tolerance "
           f"of {tolerance}; the best candidate is {chosen['experiment']} ({metric} = "
           f"{chosen[metric]:.4f}, gain {g:+.4f}) because it adds the fewest feature groups. ")
    why += ("The gain is larger than the tolerance, so it is recommended over Model A."
            if improves else
            "The gain is NOT larger than the tolerance, so it is not a meaningful improvement; "
            "Model A stays the recommended model.")
    return chosen, improves, why


# ---------------------------------------------------------------- importance
def feature_permutation_importance(pipe, task, X_val, y_val, seed, n_repeats=10):
    """Permutation importance of every non-TF-IDF feature on the validation set.

    The fitted feature step turns validation READMEs into one matrix; each
    structure / extra column is shuffled in turn and the drop in the score
    (macro-F1, or MAE increase) is recorded. TF-IDF columns are left alone.
    """
    ct, model = pipe.named_steps["features"], pipe.named_steps["model"]
    X = ct.transform(X_val)
    X = X.toarray() if hasattr(X, "toarray") else np.asarray(X)
    names = ct.get_feature_names_out()

    def score(M):
        p = model.predict(M)
        if task == "classification":
            return f1_score(y_val, p, average="macro")
        return -mean_absolute_error(y_val, np.clip(p, 0, 100))

    base = score(X)
    rng = np.random.default_rng(seed)
    rows = []
    for j, name in enumerate(names):
        block, feat = name.split("__", 1)
        if block == "tfidf":
            continue
        drops = []
        for _ in range(n_repeats):
            M = X.copy()
            M[:, j] = rng.permutation(M[:, j])
            drops.append(base - score(M))
        rows.append({"task": task, "block": block, "feature": feat,
                     "scoring": "f1_macro" if task == "classification" else "neg_mae",
                     "importance_mean": round(float(np.mean(drops)), 4),
                     "importance_std": round(float(np.std(drops)), 4)})
    df = pd.DataFrame(rows)
    return df.sort_values("importance_mean", ascending=False)


def plot_importance(table, path, top=15):
    fig, axes = plt.subplots(1, table.task.nunique(), figsize=(11, 5))
    for ax, (task, part) in zip(np.atleast_1d(axes), table.groupby("task")):
        part = part.head(top)
        colors = ["tab:orange" if b != "structure" else "tab:blue" for b in part.block]
        ax.barh(part.feature, part.importance_mean, xerr=part.importance_std, color=colors)
        ax.axvline(0, color="grey", lw=0.8)
        ax.invert_yaxis()
        ax.set(title=f"{task} (blue = Model A structure, orange = new)",
               xlabel=f"drop in {part.scoring.iloc[0]} when shuffled")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------- main
def setup_experiment(params):
    p = {**params, "mlflow": {**params["mlflow"],
                              "experiment_name": params["readme_features"]["experiment_name"]}}
    setup_mlflow(p)


def main():
    params = load_params()
    groups = params["readme_features"]["groups"]
    tol = params["selection"]
    seed = params["split"]["seed"]
    selection = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    threshold = selection["good_threshold"]

    splits = load_splits(params)
    train, val = splits["train"], splits["val"]
    setup_experiment(params)
    tags = {**data_version(params), "good_threshold": threshold, "n_train": len(train),
            "n_val": len(val), "split_seed": seed, "experiment_round": "readme_features",
            "split_method": "Model A split reused (repository + near-duplicate groups)",
            "inputs": "documentation.csv only (README content + file_size)"}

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
        base["matches_model_a_record"] = abs(base[metric] - selection[task][metric]) < 1e-3
        task_rows, models[base["run_id"]] = [base], pipe

        for g in groups:  # one feature group at a time
            row, pipe = run_experiment(task, [g], data, selection, params, tags)
            row["role"] = "single group"
            task_rows.append(row)
            models[row["run_id"]] = pipe
        singles = [r for r in task_rows if r["n_groups"] == 1]
        helpful = [r["feature_groups"] for r in
                   sorted(singles, key=lambda r: -gain(r, base, metric, higher))
                   if gain(r, base, metric, higher) > 0]
        print(f"  groups that improved validation on their own: {helpful or 'none'}")
        for combo in combinations_to_try(helpful):
            row, pipe = run_experiment(task, combo, data, selection, params, tags)
            row["role"] = "combination"
            task_rows.append(row)
            models[row["run_id"]] = pipe

        best, improves, why = select_best(task_rows, base, metric, higher, tol[tol_key])
        for r in task_rows:
            r[f"gain_vs_model_a ({metric})"] = round(gain(r, base, metric, higher), 4)
            r["best_candidate"] = r["run_id"] == best["run_id"]
        client = mlflow.MlflowClient()
        client.set_tag(best["run_id"], "selected", "true")
        client.set_tag(best["run_id"], "improves_over_model_a", str(improves))
        chosen[task] = {"experiment": best["experiment"],
                        "feature_groups": best["feature_groups"].split(","),
                        "algorithm": selection[task]["algorithm"],
                        "params": selection[task]["params"], "run_id": best["run_id"],
                        metric: best[metric], f"model_a_{metric}": base[metric],
                        "model_a_run_id": base["run_id"],
                        "improves_over_model_a_on_validation": bool(improves),
                        "recommended": best["experiment"] if improves else "model_a",
                        "helpful_single_groups": helpful, "reason": why}
        rows += task_rows
        print("  Best candidate:", why)

    table = pd.DataFrame(rows)
    front = ["task", "experiment", "role", "best_candidate", "feature_groups",
             "val_accuracy", "val_precision_macro", "val_recall_macro", "val_f1_macro",
             "val_mae", "val_rmse", "val_r2"]
    table = table[[c for c in front if c in table] + [c for c in table if c not in front]]
    reports = PROJECT_ROOT / "reports"
    table.to_csv(reports / "readme_feature_experiments.csv", index=False)

    models_dir = PROJECT_ROOT / "models"
    importance = []
    for task, info in chosen.items():
        pipe = models[info["run_id"]]
        short = "classifier" if task == "classification" else "regressor"
        joblib.dump(pipe, models_dir / f"readme_features_{short}.joblib")
        importance.append(feature_permutation_importance(pipe, task, val[INPUTS],
                                                         np.asarray(targets[task][1]), seed))
    importance = pd.concat(importance)
    importance.to_csv(reports / "readme_feature_importance.csv", index=False)
    plot_importance(importance, reports / "figures" / "readme_feature_importance.png")

    out = {"good_threshold": threshold, "selection_tolerance": tol, **chosen}
    (models_dir / "readme_features_selection.json").write_text(json.dumps(out, indent=2))
    print("\nSelection:", json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
