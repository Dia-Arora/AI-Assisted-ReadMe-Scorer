"""Retraining pipeline: train CANDIDATE models with the established Model A recipe.

It never touches models/, never registers or promotes anything, and never changes the
threshold (61) or borderline band (56-66). Candidates go to
phase3/outputs/candidates/<candidate_id>/ and are logged to a separate MLflow experiment.

Steps
  1. approved training data         data/processed/train.csv (DVC-tracked; Model A's data)
  2. eligible production data       feedback rows with label_source=human_validated,
                                    validation_status=validated and consented README text
                                    (+ optionally the configured dataset's human_validated
                                    rows). Simulated labels are refused.
  3. schema / label checks          non-empty text, label good/bad, score 0-100, label
                                    consistent with score at 61
  4. combine                        de-duplicated by text hash; rows identical to an
                                    evaluation-split README are dropped (no leakage)
  5. preprocessing + features       the Phase 1 pipeline: TF-IDF (params.yaml) +
                                    StructureFeatures + StandardScaler (src/train.py)
  6. train                          Logistic Regression (C from models/selection.json,
                                    class_weight=balanced) and LightGBM (selection.json
                                    hyperparameters + src/lgbm.py fixed settings)
  7. record                         config, seed, data hashes (+ dvc.lock), code commit,
                                    dependency versions -> manifest.json + MLflow
  8. evaluate vs production         same frozen evaluation split (phase3/pipeline/compare.py)
  9. save                           candidate artifacts + status "pending_review"

    python -m phase3.pipeline.retrain [--purpose reproducibility_check] [--no-mlflow]
"""
import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import pandas as pd  # noqa: E402

from phase3.core.audit import record_event  # noqa: E402
from phase3.core.settings import PROJECT_ROOT, load_config, project_path  # noqa: E402
from phase3.core.storage import Store  # noqa: E402
from phase3.core.versioning import (code_version, dependency_versions, describe_file,  # noqa: E402
                                    git_details)
from phase3.pipeline import compare as cmp  # noqa: E402

for p in (PROJECT_ROOT / "src", PROJECT_ROOT / "phase2" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

THRESHOLD = 61.0
BORDERLINE = [56.0, 66.0]


class RetrainError(RuntimeError):
    pass


def text_hash(t):
    return hashlib.sha256(str(t).encode("utf-8", errors="surrogatepass")).hexdigest()


# ---------------------------------------------------------------- 1-2: data
def load_split(name):
    path = PROJECT_ROOT / "data" / "processed" / f"{name}.csv"
    df = pd.read_csv(path, keep_default_na=False, dtype={"content": str})   # as src/train.py
    return df


def approved_training_data(split):
    df = load_split(split)
    return pd.DataFrame({"text": df["content"], "score": df["readme_quality_score"].astype(float),
                         "label": None, "source": f"phase1_{split}",
                         "label_source": "original_dataset"})


def eligible_feedback_data(store, eligible_sources):
    rows = [r for r in store.get_feedback(validation_status="validated")
            if r["label_source"] in eligible_sources]
    usable = [r for r in rows if r["readme_text"] and r["consent_to_store_text"]]
    df = pd.DataFrame([{"text": r["readme_text"], "score": r["actual_score"],
                        "label": r["actual_label"], "source": "validated_feedback",
                        "label_source": r["label_source"], "feedback_id": r["feedback_id"]}
                       for r in usable])
    return df, {"validated_feedback_rows": len(rows), "with_consented_text": len(usable)}


def eligible_dataset_rows(eligible_sources, config_path=None):
    """Human-validated rows from the configured production dataset (if connected)."""
    from phase3.pipeline.dataset_interface import (CONFIG, DatasetNotConfigured,
                                                   load_dataset)
    try:
        ds = load_dataset(config_path=config_path or CONFIG)
    except DatasetNotConfigured as e:
        return pd.DataFrame(), {"dataset": f"not used: {e}"}
    f = ds.frame[ds.frame.label_source.isin(eligible_sources)]
    df = pd.DataFrame({"text": f.readme_text, "score": f.ground_truth_score,
                       "label": f.ground_truth_label, "source": "production_dataset",
                       "label_source": f.label_source})
    return df, {"dataset": ds.summary(), "eligible_rows": len(df)}


# ---------------------------------------------------------------- 3-4: checks + combine
def check_schema(df):
    """Return (clean_rows, report). Bad rows are dropped and counted, never repaired."""
    report = {}
    df = df.copy()
    if "label_source" in df and (df.label_source == "synthetic_simulated").any():
        raise RetrainError("simulated labels cannot be used for retraining")
    empty = df.text.isna() | (df.text.astype(str).str.strip() == "")
    report["dropped_empty_text"] = int(empty.sum())
    df = df[~empty]
    df["score"] = pd.to_numeric(df["score"], errors="coerce")
    out_of_range = df.score.notna() & ~df.score.between(0, 100)
    report["dropped_score_out_of_range"] = int(out_of_range.sum())
    df = df[~out_of_range]
    lab = df["label"].where(df["label"].isin(["good", "bad"]), None)
    bad_label = df["label"].notna() & lab.isna()
    report["dropped_unknown_label"] = int(bad_label.sum())
    df = df[~bad_label]
    derived = df.score.map(lambda s: None if pd.isna(s) else ("good" if s >= THRESHOLD else "bad"))
    contra = df.label.notna() & derived.notna() & (df.label != derived)
    report["dropped_label_score_contradiction"] = int(contra.sum())
    df = df[~contra]
    df["label"] = df["label"].where(df["label"].notna(), derived)
    no_target = df.label.isna() & df.score.isna()
    report["dropped_no_target"] = int(no_target.sum())
    df = df[~no_target]
    df["y_cls"] = (df.label == "good").astype(int)
    return df.reset_index(drop=True), report


def combine(base, extras, eval_texts):
    parts = [base] + [e for e in extras if len(e)]
    df = pd.concat(parts, ignore_index=True)
    df["hash"] = df.text.map(text_hash)
    eval_hashes = set(map(text_hash, eval_texts))
    leak = df.hash.isin(eval_hashes) & (df.source != base.source.iloc[0])
    dup = df.hash.duplicated(keep="first")
    report = {"dropped_identical_to_evaluation_readme": int(leak.sum()),
              "dropped_duplicates": int((dup & ~leak).sum())}
    df = df[~leak & ~dup].reset_index(drop=True)
    report["rows_by_source"] = df.source.value_counts().to_dict()
    report["classifier_rows"] = int(len(df))
    report["regressor_rows"] = int(df.score.notna().sum())
    return df, report


# ---------------------------------------------------------------- 5-6: train
def model_a_recipe():
    """Hyperparameters of the finalized Model A (models/selection.json) + params.yaml."""
    from common import load_params
    params = load_params()
    sel = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    if float(sel["good_threshold"]) != THRESHOLD:
        raise RetrainError("selection.json threshold is not 61; refusing to retrain")
    if sel["classification"]["algorithm"] != "tfidf_structure_logreg" or \
            sel["regression"]["algorithm"] != "tfidf_structure_lightgbm":
        raise RetrainError("models/selection.json does not describe Model A")
    return params, sel


def build_pipelines(params, sel, seed):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    from lgbm import LGBMRegressor, lightgbm_available, lightgbm_settings
    from train import text_plus_structure        # Phase 1 feature pipeline, unchanged
    if not lightgbm_available():
        raise RetrainError("LightGBM cannot be imported (see scripts/fix_lightgbm_macos.sh)")
    c = sel["classification"]["params"]
    clf = Pipeline([("features", text_plus_structure(params)),
                    ("model", LogisticRegression(C=c["C"], max_iter=2000,
                                                 class_weight="balanced"))])
    r = sel["regression"]["params"]
    reg = Pipeline([("features", text_plus_structure(params)),
                    ("model", LGBMRegressor(num_leaves=r["num_leaves"],
                                            learning_rate=r["learning_rate"],
                                            n_estimators=r["n_estimators"],
                                            **lightgbm_settings(seed)))])
    return clf, reg


# ---------------------------------------------------------------- main
def run(purpose="retraining", trigger_event_id=None, use_mlflow=True, mlflow_uri=None,
        store=None, include_dataset=True, dataset_config=None, actor="retrain_pipeline"):
    cfg = load_config()["retraining"]
    store = store or Store()
    seed = int(cfg["seed"])
    params, sel = model_a_recipe()
    started = datetime.now(timezone.utc)
    candidate_id = f"{started:%Y%m%dT%H%M%SZ}_{purpose}"

    base = approved_training_data(cfg["training_split"])
    fb, fb_report = eligible_feedback_data(store, cfg["eligible_label_sources"])
    extras, data_report = [fb], {"feedback": fb_report}
    if include_dataset:
        ds_rows, ds_report = eligible_dataset_rows(cfg["eligible_label_sources"], dataset_config)
        extras.append(ds_rows)
        data_report["dataset"] = ds_report
    base, base_checks = check_schema(base)
    checked_extras, extra_checks = [], []
    for e in extras:
        if len(e):
            ce, rep = check_schema(e)
            checked_extras.append(ce)
            extra_checks.append(rep)
    ev = load_split(cfg["evaluation_split"])
    data, combine_report = combine(base, checked_extras, ev["content"])

    clf, reg = build_pipelines(params, sel, seed)
    t0 = time.perf_counter()
    clf.fit(data.text, data.y_cls)
    reg_rows = data[data.score.notna()]
    reg.fit(reg_rows.text, reg_rows.score)
    train_seconds = time.perf_counter() - t0

    import p2common
    prod_clf, prod_reg = p2common.load_models()
    cand_eval = cmp.evaluate(clf, reg, ev["content"], ev["readme_quality_score"])
    prod_eval = cmp.evaluate(prod_clf, prod_reg, ev["content"], ev["readme_quality_score"])
    comparison = cmp.compare(cand_eval, prod_eval, THRESHOLD, BORDERLINE)

    out = project_path(cfg["candidates_dir"]) / candidate_id
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, out / "classifier.joblib")
    joblib.dump(reg, out / "regressor.joblib")
    manifest = {
        "candidate_id": candidate_id, "purpose": purpose, "created_at": started.isoformat(),
        "trigger_event_id": trigger_event_id, "seed": seed,
        "recipe": {"classifier": {"algorithm": sel["classification"]["algorithm"],
                                  "params": sel["classification"]["params"],
                                  "class_weight": "balanced", "max_iter": 2000},
                   "regressor": {"algorithm": sel["regression"]["algorithm"],
                                 "params": sel["regression"]["params"]},
                   "tfidf": params["tfidf"], "threshold": THRESHOLD,
                   "borderline_band": BORDERLINE},
        "data": {"training_split": describe_file(f"data/processed/{cfg['training_split']}.csv"),
                 "evaluation_split": describe_file(
                     f"data/processed/{cfg['evaluation_split']}.csv"),
                 "extra_sources": data_report, "schema_checks": {
                     "approved_training": base_checks, "extra": extra_checks},
                 "combine": combine_report,
                 "training_rows_sha256": hashlib.sha256(
                     "".join(sorted(data.hash)).encode()).hexdigest()},
        "code": {"version": code_version(), **git_details()},
        "dependencies": dependency_versions(),
        "production_models_md5": p2common.model_checksums(),
        "train_seconds": round(train_seconds, 2),
        "artifacts": {"classifier": str(out / "classifier.joblib"),
                      "regressor": str(out / "regressor.joblib")},
    }
    evaluation = {"candidate": {k: cand_eval[k] for k in ("classification", "regression", "n")},
                  "production": {k: prod_eval[k] for k in ("classification", "regression",
                                                           "n")}}
    (out / "manifest.json").write_text(cmp.dumps(manifest))
    (out / "evaluation.json").write_text(cmp.dumps(evaluation))
    (out / "comparison.json").write_text(cmp.dumps(comparison))
    (out / "comparison.md").write_text(cmp.to_markdown(comparison, f"Candidate {candidate_id}"))
    (out / "status.json").write_text(json.dumps({
        "status": "pending_review", "promoted": False,
        "note": "Not promoted. Needs review: python -m phase3.pipeline.governance review"}))

    run_id = None
    if use_mlflow:
        run_id = _log_mlflow(cfg, mlflow_uri, manifest, comparison, out)
    manifest["mlflow_run_id"] = run_id
    (out / "manifest.json").write_text(cmp.dumps(manifest))

    model_name = "Model A recipe (candidate)"
    record_event("training_run", actor, store=store, model_name=model_name,
                 model_version=candidate_id, run_id=run_id, record_ref=candidate_id,
                 action=f"Retraining run produced candidate {candidate_id} ({purpose})",
                 details={"purpose": purpose, "seed": seed, "rows": combine_report,
                          "trigger_event_id": trigger_event_id})
    record_event("candidate_created", actor, store=store, model_name=model_name,
                 model_version=candidate_id, run_id=run_id, record_ref=candidate_id,
                 details={"artifacts": manifest["artifacts"], "status": "pending_review"})
    record_event("evaluation", actor, store=store, model_name=model_name,
                 model_version=candidate_id, run_id=run_id, record_ref=candidate_id,
                 details={"evaluation_split": cfg["evaluation_split"],
                          "candidate": comparison["candidate"],
                          "production": comparison["production"],
                          "eligible_for_review": comparison["eligible_for_review"],
                          "identical_predictions_to_production":
                              comparison["identical_predictions_to_production"]})
    return {"candidate_id": candidate_id, "dir": str(out), "comparison": comparison,
            "manifest": manifest, "mlflow_run_id": run_id}


def _log_mlflow(cfg, uri, manifest, comparison, out):
    import mlflow
    from common import load_params

    from phase3.core.mlflow_utils import use_tracking_uri
    if uri is None:
        uri = load_params()["mlflow"]["tracking_uri"]
        if uri.startswith("sqlite:///") and not uri.startswith("sqlite:////"):
            uri = "sqlite:///" + str(PROJECT_ROOT / uri[len("sqlite:///"):])
    with use_tracking_uri(uri):
        name = cfg["mlflow_experiment"]
        if mlflow.get_experiment_by_name(name) is None:
            local = uri == "sqlite:///" + str(PROJECT_ROOT / "mlflow.db")
            mlflow.create_experiment(
                name, artifact_location=(PROJECT_ROOT / "mlartifacts").as_uri() if local else None)
        mlflow.set_experiment(name)
        with mlflow.start_run(run_name=f"candidate-{manifest['candidate_id']}") as run:
            rec = manifest["recipe"]
            mlflow.log_params({"seed": manifest["seed"], "threshold": rec["threshold"],
                               "clf_C": rec["classifier"]["params"]["C"],
                               **{f"reg_{k}": v for k, v in rec["regressor"]["params"].items()},
                               **{f"tfidf_{k}": str(v) for k, v in rec["tfidf"].items()}})
            mlflow.set_tags({
                "purpose": manifest["purpose"], "candidate_id": manifest["candidate_id"],
                "code_version": manifest["code"]["version"],
                "git_commit": manifest["code"]["commit"],
                "train_md5": manifest["data"]["training_split"]["md5"],
                "eval_md5": manifest["data"]["evaluation_split"]["md5"],
                "training_rows_sha256": manifest["data"]["training_rows_sha256"],
                "promoted": "false", "production_approved": "false",
                "eligible_for_review": str(comparison["eligible_for_review"]).lower()})
            mlflow.log_metrics({
                "cand_test_f1_macro": comparison["candidate"]["classification"]["f1_macro"],
                "cand_test_mae": comparison["candidate"]["regression"]["mae"],
                "prod_test_f1_macro": comparison["production"]["classification"]["f1_macro"],
                "prod_test_mae": comparison["production"]["regression"]["mae"]})
            for f in ("manifest.json", "comparison.json", "comparison.md", "evaluation.json",
                      "classifier.joblib", "regressor.joblib"):
                mlflow.log_artifact(str(out / f))
            return run.info.run_id


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--purpose", default="retraining")
    ap.add_argument("--trigger-event-id")
    ap.add_argument("--no-mlflow", action="store_true")
    ap.add_argument("--no-dataset", action="store_true",
                    help="do not read the configured production dataset")
    args = ap.parse_args(argv)
    res = run(purpose=args.purpose, trigger_event_id=args.trigger_event_id,
              use_mlflow=not args.no_mlflow, include_dataset=not args.no_dataset)
    print(cmp.to_markdown(res["comparison"], f"Candidate {res['candidate_id']}"))
    print(f"\nSaved to {res['dir']}  (MLflow run: {res['mlflow_run_id']})")


if __name__ == "__main__":
    main()
