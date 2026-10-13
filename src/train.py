"""Step 5: train and compare baseline models, tracking every run in MLflow.

Two tasks are trained on the SAME train/validation split:
  * classification: good (score >= threshold) vs bad
  * regression:     predict the 0-100 score directly

Each candidate model (and each hyperparameter value) is one MLflow run.
The best model per task is chosen on the VALIDATION set only (see select_model:
best validation score, but a simpler model wins if it is within a small
tolerance). The test set is not touched here; evaluate.py scores the chosen
models on it once.

Usage:  python src/train.py
Writes: models/classifier.joblib, models/regressor.joblib, models/selection.json,
        reports/classification_comparison.csv, reports/regression_comparison.csv,
        reports/model_comparison.csv (both tasks in one file)
"""
import hashlib
import json
import os
import time
import warnings

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import mlflow  # noqa: E402
import mlflow.sklearn  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402
import skops.io  # noqa: E402
from sklearn.dummy import DummyClassifier, DummyRegressor  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression, Ridge  # noqa: E402
from sklearn.metrics import (accuracy_score, f1_score, mean_absolute_error,  # noqa: E402
                             mean_squared_error, precision_score, r2_score, recall_score)
from sklearn.naive_bayes import MultinomialNB  # noqa: E402
from sklearn.pipeline import FeatureUnion, Pipeline, make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import LinearSVC  # noqa: E402

from common import PROJECT_ROOT, good_threshold, load_params, to_label  # noqa: E402
from features import StructureFeatures  # noqa: E402
from lgbm import (LIGHTGBM_ERROR, LGBMClassifier, LGBMRegressor,  # noqa: E402
                  lightgbm_available, lightgbm_settings)

warnings.filterwarnings("ignore", category=UserWarning, module="mlflow")


# ---------------------------------------------------------------- data helpers
def load_split(name, params):
    path = PROJECT_ROOT / params["data"]["processed_dir"] / f"{name}.csv"
    return pd.read_csv(path, keep_default_na=False, dtype={"content": str})


def file_md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


def data_version(params):
    """Hashes of the files the models were trained on (logged to MLflow)."""
    proc = PROJECT_ROOT / params["data"]["processed_dir"]
    info = {f"data_md5_{s}": file_md5(proc / f"{s}.csv") for s in ["train", "val", "test"]}
    info["data_md5_raw_documentation"] = file_md5(
        PROJECT_ROOT / params["data"]["raw_dir"] / "documentation.csv")
    return info


# ---------------------------------------------------------------- models
# How "simple" each model family is (lower = simpler: fewer features, linear,
# easier to explain). Used only to break near-ties during model selection.
COMPLEXITY = {
    "majority_baseline": 0, "mean_baseline": 0,
    "tfidf_multinomial_nb": 1, "structure_ridge": 1,
    "tfidf_logreg": 2, "tfidf_linear_svm": 2, "tfidf_ridge": 2,
    "tfidf_structure_logreg": 3, "tfidf_structure_ridge": 3,
    "structure_hist_gb": 4, "structure_lightgbm": 4,
    "tfidf_structure_lightgbm": 5,
}

def tfidf(params):
    t = params["tfidf"]
    return TfidfVectorizer(lowercase=True, ngram_range=tuple(t["ngram_range"]),
                           min_df=t["min_df"], max_features=t["max_features"],
                           sublinear_tf=True)


def text_plus_structure(params):
    """TF-IDF words + scaled structure features, side by side."""
    return FeatureUnion([
        ("tfidf", tfidf(params)),
        ("structure", make_pipeline(StructureFeatures(), StandardScaler())),
    ])


def classification_candidates(params):
    """(model_name, hyperparameters, pipeline) for every classifier we try."""
    seed = params["split"]["seed"]
    out = [("majority_baseline", {"strategy": "most_frequent"},
            Pipeline([("model", DummyClassifier(strategy="most_frequent"))]))]
    for C in [0.1, 1.0, 10.0]:
        out.append(("tfidf_logreg", {"C": C}, Pipeline([
            ("features", tfidf(params)),
            ("model", LogisticRegression(C=C, max_iter=2000, class_weight="balanced"))])))
        out.append(("tfidf_linear_svm", {"C": C}, Pipeline([
            ("features", tfidf(params)),
            ("model", LinearSVC(C=C, class_weight="balanced", random_state=seed))])))
        out.append(("tfidf_structure_logreg", {"C": C}, Pipeline([
            ("features", text_plus_structure(params)),
            ("model", LogisticRegression(C=C, max_iter=2000, class_weight="balanced"))])))
    for alpha in [0.1, 1.0]:
        out.append(("tfidf_multinomial_nb", {"alpha": alpha}, Pipeline([
            ("features", tfidf(params)), ("model", MultinomialNB(alpha=alpha))])))
    for lr in [0.05, 0.1]:
        out.append(("structure_hist_gb", {"learning_rate": lr, "max_iter": 200}, Pipeline([
            ("features", StructureFeatures()),
            ("model", HistGradientBoostingClassifier(learning_rate=lr, max_iter=200,
                                                     random_state=seed))])))
    out += lightgbm_candidates(params, LGBMClassifier)
    return out


def regression_candidates(params):
    """(model_name, hyperparameters, pipeline) for every regressor we try."""
    seed = params["split"]["seed"]
    out = [("mean_baseline", {"strategy": "mean"},
            Pipeline([("model", DummyRegressor(strategy="mean"))]))]
    for alpha in [0.1, 1.0, 10.0]:
        out.append(("tfidf_ridge", {"alpha": alpha}, Pipeline([
            ("features", tfidf(params)), ("model", Ridge(alpha=alpha))])))
        out.append(("structure_ridge", {"alpha": alpha}, Pipeline([
            ("features", make_pipeline(StructureFeatures(), StandardScaler())),
            ("model", Ridge(alpha=alpha))])))
        out.append(("tfidf_structure_ridge", {"alpha": alpha}, Pipeline([
            ("features", text_plus_structure(params)), ("model", Ridge(alpha=alpha))])))
    for lr in [0.05, 0.1]:
        out.append(("structure_hist_gb", {"learning_rate": lr, "max_iter": 200}, Pipeline([
            ("features", StructureFeatures()),
            ("model", HistGradientBoostingRegressor(learning_rate=lr, max_iter=200,
                                                    random_state=seed))])))
    out += lightgbm_candidates(params, LGBMRegressor)
    return out


def lightgbm_candidates(params, model_class):
    """LightGBM on structure features (small grid) and on TF-IDF + structure.

    Returns [] when LightGBM cannot be imported, so the rest still runs.
    """
    if not lightgbm_available():
        print(f"  LightGBM skipped: {LIGHTGBM_ERROR}")
        return []
    grid = params["lightgbm"]
    fixed = lightgbm_settings(params["split"]["seed"])
    out = []
    for leaves in grid["num_leaves"]:
        for lr in grid["learning_rate"]:
            hp = {"num_leaves": leaves, "learning_rate": lr, "n_estimators": grid["n_estimators"]}
            out.append(("structure_lightgbm", hp, Pipeline([
                ("features", StructureFeatures()),
                ("model", model_class(**hp, **fixed))])))
    for lr in grid["learning_rate"]:
        hp = {"num_leaves": min(grid["num_leaves"]), "learning_rate": lr,
              "n_estimators": grid["n_estimators"]}
        out.append(("tfidf_structure_lightgbm", hp, Pipeline([
            ("features", text_plus_structure(params)),
            ("model", model_class(**hp, **fixed))])))
    return out


# ---------------------------------------------------------------- metrics
def classification_metrics(y_true, y_pred):
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision_macro": precision_score(y_true, y_pred, average="macro", zero_division=0),
        "recall_macro": recall_score(y_true, y_pred, average="macro", zero_division=0),
        "f1_macro": f1_score(y_true, y_pred, average="macro", zero_division=0),
    }


def regression_metrics(y_true, y_pred):
    y_pred = np.clip(y_pred, 0, 100)  # the score cannot leave 0-100
    return {
        "mae": mean_absolute_error(y_true, y_pred),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": r2_score(y_true, y_pred),
    }


# ---------------------------------------------------------------- MLflow
def setup_mlflow(params):
    """Use a local SQLite database + local artifact folder (no server needed)."""
    cfg = params["mlflow"]
    uri = cfg["tracking_uri"]
    if uri.startswith("sqlite:///") and not uri.startswith("sqlite:////"):
        uri = "sqlite:///" + str(PROJECT_ROOT / uri[len("sqlite:///"):])
    mlflow.set_tracking_uri(uri)
    name = cfg["experiment_name"]
    if mlflow.get_experiment_by_name(name) is None:
        mlflow.create_experiment(
            name, artifact_location=(PROJECT_ROOT / cfg["artifact_dir"]).as_uri())
    mlflow.set_experiment(name)


def log_model(pipe):
    """Save the fitted pipeline as an MLflow model artifact."""
    # Every type inside this pipeline was created by us in this run, so it is
    # safe to mark them as trusted for skops (MLflow's default model format).
    trusted = skops.io.get_untrusted_types(data=skops.io.dumps(pipe))
    mlflow.sklearn.log_model(
        pipe, name="model",
        # our custom transformer lives in src/features.py; ship it with the model
        code_paths=[str(PROJECT_ROOT / "src" / "features.py")],
        skops_trusted_types=trusted,
        pip_requirements=[f"scikit-learn=={sklearn.__version__}", "pandas", "numpy"]
        + (["lightgbm"] if any("lightgbm" in t for t in trusted) else []))


def run_candidates(task, candidates, X_train, y_train, X_val, y_val, metric_fn, tags):
    """Fit every candidate, log it to MLflow, return a results table + fitted models."""
    rows, fitted = [], {}
    for name, hparams, pipe in candidates:
        with mlflow.start_run(run_name=f"{task}-{name}") as run:
            mlflow.set_tags({**tags, "task": task, "algorithm": name, "selected": "false",
                             "complexity_rank": COMPLEXITY.get(name, 99)})
            mlflow.log_params({"algorithm": name, **hparams})
            row = {"task": task, "algorithm": name, "params": json.dumps(hparams),
                   "complexity_rank": COMPLEXITY.get(name, 99), "run_id": run.info.run_id}
            try:
                start = time.perf_counter()
                pipe.fit(X_train, y_train)
                train_time = time.perf_counter() - start
            except Exception as e:  # record a failure instead of hiding it
                mlflow.set_tag("status", f"failed: {e}")
                print(f"  FAILED {name} {hparams}: {e}")
                rows.append({**row, "error": str(e)})
                continue
            train_m = metric_fn(y_train, pipe.predict(X_train))
            val_m = metric_fn(y_val, pipe.predict(X_val))
            mlflow.log_metric("train_time_seconds", train_time)
            mlflow.log_metrics({f"train_{k}": v for k, v in train_m.items()})
            mlflow.log_metrics({f"val_{k}": v for k, v in val_m.items()})
            log_model(pipe)
            fitted[run.info.run_id] = pipe
            rows.append({**row, "train_time_s": round(train_time, 3),
                         **{f"val_{k}": round(v, 4) for k, v in val_m.items()},
                         **{f"train_{k}": round(v, 4) for k, v in train_m.items()}})
            print(f"  {name:24s} {hparams}  {train_time:6.2f}s  val: "
                  + ", ".join(f"{k}={v:.3f}" for k, v in val_m.items()))
    return pd.DataFrame(rows), fitted


def select_model(table, metric, higher_is_better, tolerance):
    """Pick one row of the comparison table using VALIDATION results only.

    1. Find the best validation score.
    2. Keep every model within `tolerance` of it (a near-tie).
    3. Among those, choose the simplest family (lowest complexity_rank);
       if still tied, the better score; if still tied, the one trained first.
    Returns (selected_row, explanation_text).
    """
    ok = table.dropna(subset=[metric]).reset_index(drop=True)
    best = ok[metric].max() if higher_is_better else ok[metric].min()
    gap = (best - ok[metric]) if higher_is_better else (ok[metric] - best)
    close = ok[gap <= tolerance + 1e-12].copy()
    close["order"] = close.index
    close["sort_score"] = -close[metric] if higher_is_better else close[metric]
    chosen = close.sort_values(["complexity_rank", "sort_score", "order"]).iloc[0]
    top = ok.loc[ok[metric].idxmax() if higher_is_better else ok[metric].idxmin()]
    why = (f"Best validation {metric} was {best:.4f} ({top.algorithm} {top.params}). "
           f"{len(close)} candidate(s) were within the tolerance of {tolerance}: "
           + ", ".join(f"{r.algorithm} {r.params} = {r[metric]:.4f}" for _, r in close.iterrows())
           + f". Chose {chosen.algorithm} {chosen.params} ({metric} = {chosen[metric]:.4f}) "
           "because it is the simplest model family in that group.")
    if len(close) == 1:
        why = (f"{chosen.algorithm} {chosen.params} had the best validation {metric} "
               f"({chosen[metric]:.4f}) and no other model was within {tolerance} of it.")
    return chosen, why


def main():
    params = load_params()
    train, val = load_split("train", params), load_split("val", params)
    X_train, X_val = train["content"], val["content"]
    y_train_score, y_val_score = train["readme_quality_score"], val["readme_quality_score"]

    threshold = good_threshold(y_train_score, params)
    y_train_cls, y_val_cls = to_label(y_train_score, threshold), to_label(y_val_score, threshold)

    setup_mlflow(params)
    split_summary = json.loads((PROJECT_ROOT / "reports" / "split_summary.json").read_text())
    tags = {**data_version(params), "good_threshold": threshold,
            "n_train": len(train), "n_val": len(val), "n_test": split_summary["rows"]["test"],
            "split_method": "GroupShuffleSplit by repository + near-duplicate group",
            "split_seed": params["split"]["seed"],
            "near_dup_threshold": params["split"]["near_dup_threshold"],
            "experiment_round": params["mlflow"].get("round", 1),
            "lightgbm_status": "available" if lightgbm_available() else LIGHTGBM_ERROR}

    print(f"Classification (good = score >= {threshold:g})")
    cls_table, cls_models = run_candidates(
        "classification", classification_candidates(params),
        X_train, y_train_cls, X_val, y_val_cls, classification_metrics, tags)
    print("Regression (predict score 0-100)")
    reg_table, reg_models = run_candidates(
        "regression", regression_candidates(params),
        X_train, y_train_score, X_val, y_val_score, regression_metrics, tags)

    # Model selection uses validation metrics only.
    sel = params["selection"]
    best_cls, why_cls = select_model(cls_table, "val_f1_macro", True, sel["f1_tolerance"])
    best_reg, why_reg = select_model(reg_table, "val_mae", False, sel["mae_tolerance"])

    models_dir = PROJECT_ROOT / "models"
    models_dir.mkdir(exist_ok=True)
    joblib.dump(cls_models[best_cls.run_id], models_dir / "classifier.joblib")
    joblib.dump(reg_models[best_reg.run_id], models_dir / "regressor.joblib")
    selection = {
        "good_threshold": threshold,
        "classification": {"algorithm": best_cls.algorithm, "params": json.loads(best_cls.params),
                           "run_id": best_cls.run_id,
                           "selected_by": f"highest val_f1_macro, simpler model if within "
                                          f"{sel['f1_tolerance']}",
                           "val_f1_macro": float(best_cls.val_f1_macro), "reason": why_cls},
        "regression": {"algorithm": best_reg.algorithm, "params": json.loads(best_reg.params),
                       "run_id": best_reg.run_id,
                       "selected_by": f"lowest val_mae, simpler model if within "
                                      f"{sel['mae_tolerance']}",
                       "val_mae": float(best_reg.val_mae), "reason": why_reg},
    }
    (models_dir / "selection.json").write_text(json.dumps(selection, indent=2))
    for run_id in (best_cls.run_id, best_reg.run_id):
        mlflow.MlflowClient().set_tag(run_id, "selected", "true")

    reports = PROJECT_ROOT / "reports"
    for name, tbl, best in [("classification", cls_table, best_cls),
                            ("regression", reg_table, best_reg)]:
        tbl = tbl.copy()
        tbl.insert(3, "selected", tbl.run_id == best.run_id)
        tbl.to_csv(reports / f"{name}_comparison.csv", index=False)
    table = pd.concat([cls_table, reg_table], ignore_index=True)
    table.to_csv(reports / "model_comparison.csv", index=False)
    print("\nSelected:", json.dumps(selection, indent=2))


if __name__ == "__main__":
    main()
