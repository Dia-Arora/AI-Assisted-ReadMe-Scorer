"""Does repository metadata improve Model A? Fuller experiment (validation only).

Extends Model B (src/train_metadata.py) under the same rules: same split,
seed, algorithm and hyperparameters as Model A (models/selection.json); only
the input features change.
  1. Model A again (TF-IDF + README structure), as a check.
  2. Model A + ONE metadata feature at a time
     (params.yaml -> repository_metadata.candidates; constant ones are skipped).
  3. Sensible combinations (params.yaml -> repository_metadata.combinations),
     plus Model B's rule (the best two / all features that helped alone),
     plus all usable metadata together.
The best candidate per task is chosen on validation (fewer metadata columns
win near-ties) and only counts as an improvement if its gain is larger than
the selection tolerance. The test set is not read here.

Usage:  python src/train_repo_metadata.py
Writes: models/repo_metadata_classifier.joblib, models/repo_metadata_regressor.joblib,
        models/repo_metadata_all_classifier.joblib, models/repo_metadata_all_regressor.joblib,
        models/repo_metadata_selection.json, reports/repo_metadata_checks.json,
        reports/repo_metadata_experiments.csv, reports/repo_metadata_importance.csv,
        reports/figures/repo_metadata_importance.png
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
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import f1_score, mean_absolute_error  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402

from common import PROJECT_ROOT, load_documentation, load_params, to_label  # noqa: E402
from metadata import constant_columns, repository_checks  # noqa: E402
from repo_metadata import (feature_groups, join_repository_metadata,  # noqa: E402
                           leakage_checks, repo_metadata_transformer)
from train import (classification_metrics, data_version, load_split, log_model,  # noqa: E402
                   regression_metrics, setup_mlflow)
from train_metadata import (TASKS, combinations_to_try, experiment_name, gain,  # noqa: E402
                            model_a_estimator, select_model_b)

SHORT = {"classification": "classifier", "regression": "regressor"}


# ---------------------------------------------------------------- data
def load_joined(params, names=("train", "val", "test")):
    """Splits with repository metadata joined, plus join checks."""
    raw = PROJECT_ROOT / params["data"]["raw_dir"]
    repos = pd.read_csv(raw / "repositories.csv")
    docs = load_documentation(raw / "documentation.csv")
    checks = {"whole_files": repository_checks(repos, docs)}
    splits = {}
    for n in names:
        splits[n], checks[n] = join_repository_metadata(load_split(n, params), repos, docs)
    return splits, checks


# ---------------------------------------------------------------- experiments
def build_pipeline(task, columns, selection, params):
    return Pipeline([("features", repo_metadata_transformer(columns, params)),
                     ("model", model_a_estimator(task, selection, params))])


def experiments_to_run(usable, combos, helpful):
    """Feature sets after the single-feature round, without repeats, in order."""
    out, seen = [], set()
    for cols in [[c for c in combo if c in usable] for combo in combos.values()] \
            + combinations_to_try(helpful) + [list(usable)]:
        if len(cols) >= 2 and frozenset(cols) not in seen:
            seen.add(frozenset(cols))
            out.append(cols)
    return out


def combo_role(cols, combos, usable):
    names = [n for n, c in combos.items() if set(c) == set(cols)]
    if names:
        return f"combination ({names[0]})"
    return "combination (all metadata)" if set(cols) == set(usable) else "combination (helped alone)"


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
    print(f"  {task:14s} {name:60s} {train_time:6.2f}s  val: "
          + ", ".join(f"{k}={v:.4f}" for k, v in val_m.items()))
    row = {"task": task, "experiment": name, "metadata_features": ",".join(columns) or "none",
           "n_metadata_features": len(columns), "run_id": run.info.run_id,
           "train_time_s": round(train_time, 3),
           **{f"val_{k}": round(v, 4) for k, v in val_m.items()},
           **{f"train_{k}": round(v, 4) for k, v in train_m.items()}}
    return row, pipe


# ---------------------------------------------------------------- importance
def group_permutation_importance(pipe, task, columns, X_val, y_val, seed, label, n_repeats=10):
    """Permutation importance of feature GROUPS on the validation set.

    The fitted feature step turns validation rows into one matrix. For each
    group (all TF-IDF columns, all structure columns, one metadata feature,
    all metadata together) the rows of just those columns are shuffled
    together and the drop in macro-F1 (or rise in MAE) is recorded.
    """
    ct, model = pipe.named_steps["features"], pipe.named_steps["model"]
    X = ct.transform(X_val)
    X = X.toarray() if hasattr(X, "toarray") else np.asarray(X)
    groups = feature_groups(ct.get_feature_names_out(), columns)
    meta = [j for g, idx in groups.items() if g in columns for j in idx]
    if len(columns) > 1:
        groups["all repository metadata"] = meta

    def score(M):
        p = model.predict(M)
        if task == "classification":
            return f1_score(y_val, p, average="macro")
        return -mean_absolute_error(y_val, np.clip(p, 0, 100))

    base = score(X)
    rng = np.random.default_rng(seed)
    rows = []
    for g, idx in groups.items():
        drops = []
        for _ in range(n_repeats):
            M = X.copy()
            M[:, idx] = X[rng.permutation(len(X))][:, idx]
            drops.append(base - score(M))
        kind = ("README" if g.startswith("README") else
                "metadata (all)" if g == "all repository metadata" else "metadata")
        rows.append({"task": task, "model": label, "group": g, "kind": kind,
                     "n_columns": len(idx),
                     "scoring": "f1_macro" if task == "classification" else "neg_mae",
                     "importance_mean": round(float(np.mean(drops)), 4),
                     "importance_std": round(float(np.std(drops)), 4)})
    return pd.DataFrame(rows)


def plot_importance(table, path):
    parts = list(table.groupby(["task", "model"], sort=False))
    fig, axes = plt.subplots(1, len(parts), figsize=(4.2 * len(parts), 4))
    for ax, ((task, label), part) in zip(np.atleast_1d(axes), parts):
        colors = ["tab:blue" if k == "README" else "tab:orange" for k in part.kind]
        ax.barh(part.group, part.importance_mean, xerr=part.importance_std, color=colors)
        ax.axvline(0, color="grey", lw=0.8)
        ax.invert_yaxis()
        ax.set_title(f"{task}\n{label}", fontsize=9)
        ax.set_xlabel(f"drop in {part.scoring.iloc[0]} when shuffled", fontsize=8)
        ax.tick_params(labelsize=7)
    fig.suptitle("Permutation importance on validation (blue = README, orange = metadata)",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------- main
def setup_experiment(params):
    p = {**params, "mlflow": {**params["mlflow"],
                              "experiment_name": params["repository_metadata"]["experiment_name"]}}
    setup_mlflow(p)


def main():
    params = load_params()
    cfg = params["repository_metadata"]
    tol = params["selection"]
    seed = params["split"]["seed"]
    selection = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    threshold = selection["good_threshold"]

    splits, checks = load_joined(params)
    train, val = splits["train"], splits["val"]
    constant = constant_columns(train, cfg["candidates"])
    usable = [c for c in cfg["candidates"] if c not in constant]
    checks["constant_in_train_skipped"] = constant
    checks["candidates_tested"] = usable
    checks["leakage"] = leakage_checks(train, usable)
    ids = [set(splits[s]["id"]) for s in ["train", "val", "test"]]
    repos = [set(splits[s]["repo_full_name"]) for s in ["train", "val", "test"]]
    checks["leakage"]["readme_ids_shared_between_splits"] = len(
        (ids[0] & ids[1]) | (ids[0] & ids[2]) | (ids[1] & ids[2]))
    checks["leakage"]["repositories_shared_between_splits"] = len(
        (repos[0] & repos[1]) | (repos[0] & repos[2]) | (repos[1] & repos[2]))
    reports = PROJECT_ROOT / "reports"
    (reports / "repo_metadata_checks.json").write_text(json.dumps(checks, indent=2))
    print("Skipped (constant in training data):", constant)
    print("Leakage checks:", json.dumps(checks["leakage"]["association_with_target_train"]))

    setup_experiment(params)
    tags = {**data_version(params), "good_threshold": threshold, "n_train": len(train),
            "n_val": len(val), "split_seed": seed, "experiment_round": "repository_metadata",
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
        base["matches_model_a_record"] = abs(base[metric] - selection[task][metric]) < 1e-3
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
        for cols in experiments_to_run(usable, cfg["combinations"], helpful):
            row, pipe = run_experiment(task, cols, data, selection, params, tags)
            row["role"] = combo_role(cols, cfg["combinations"], usable)
            task_rows.append(row)
            models[row["run_id"]] = pipe

        best, improves, why = select_model_b(task_rows, base, metric, higher, tol[tol_key])
        all_meta = next(r for r in task_rows if set(r["metadata_features"].split(",")) == set(usable))
        for r in task_rows:
            g = gain(r, base, metric, higher)
            r[f"gain_vs_model_a ({metric})"] = round(g, 4)
            r["passes_tolerance"] = bool(r["n_metadata_features"] and g > tol[tol_key])
            r["best_candidate"] = r["run_id"] == best["run_id"]
        client = mlflow.MlflowClient()
        client.set_tag(best["run_id"], "selected", "true")
        client.set_tag(best["run_id"], "improves_over_model_a", str(improves))
        chosen[task] = {"experiment": best["experiment"],
                        "metadata_features": best["metadata_features"].split(","),
                        "algorithm": selection[task]["algorithm"],
                        "params": selection[task]["params"], "run_id": best["run_id"],
                        metric: best[metric], f"model_a_{metric}": base[metric],
                        "model_a_run_id": base["run_id"],
                        "improves_over_model_a_on_validation": bool(improves),
                        "recommended": best["experiment"] if improves else "model_a",
                        "helpful_single_features": helpful, "reason": why,
                        "all_metadata_experiment": all_meta["experiment"],
                        "all_metadata_run_id": all_meta["run_id"]}
        rows += task_rows
        print("  Best candidate:", why)

    table = pd.DataFrame(rows)
    front = ["task", "experiment", "role", "best_candidate", "metadata_features",
             "val_accuracy", "val_precision_macro", "val_recall_macro", "val_f1_macro",
             "val_mae", "val_rmse", "val_r2"]
    table = table[[c for c in front if c in table] + [c for c in table if c not in front]]
    table.to_csv(reports / "repo_metadata_experiments.csv", index=False)

    models_dir = PROJECT_ROOT / "models"
    importance = []
    for task, info in chosen.items():
        y_val = np.asarray(targets[task][1])
        for label, run_id, suffix in [(f"best: {info['experiment']}", info["run_id"], ""),
                                      ("all metadata", info["all_metadata_run_id"], "_all")]:
            pipe = models[run_id]
            cols = [c for c in pipe.named_steps["features"].feature_names_in_ if c != "content"]
            joblib.dump(pipe, models_dir / f"repo_metadata{suffix}_{SHORT[task]}.joblib")
            importance.append(group_permutation_importance(
                pipe, task, cols, val[["content"] + cols], y_val, seed, label))
    importance = pd.concat(importance)
    importance.to_csv(reports / "repo_metadata_importance.csv", index=False)
    plot_importance(importance, reports / "figures" / "repo_metadata_importance.png")

    out = {"good_threshold": threshold, "selection_tolerance": tol, **chosen}
    (models_dir / "repo_metadata_selection.json").write_text(json.dumps(out, indent=2))
    print("\nSelection:", json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
