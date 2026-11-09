"""Phase 2, Part A: register the final Model A in the MLflow Model Registry.

No retraining and no parameter changes. This script:
  1. checks the MD5 of models/classifier.joblib, regressor.joblib and selection.json
     against phase2/model_checksums.json (and so against dvc.lock),
  2. loads the two saved Phase 1 pipelines with joblib, exactly as saved,
  3. logs them unchanged with mlflow.sklearn.log_model in ONE new run of a separate
     experiment ("readme-quality-registry"), together with the Phase 1 evaluation
     metrics (read from reports/, never recomputed) and the Phase 1 + Phase 2 reports,
  4. registers them as
        readme-quality-classifier   (TF-IDF + structure + Logistic Regression)
        readme-quality-regressor    (TF-IDF + structure + LightGBM)
     with descriptions, tags and the alias "candidate" (NOT production),
  5. writes phase2/app/registry/registry_summary.json.

Running it again creates a new version only if the model files changed; otherwise it
reports the existing version and exits (so the registry is not filled with duplicates).

Usage (project root, venv active):  python phase2/app/registry/register_models.py
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import mlflow  # noqa: E402
import mlflow.sklearn  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402
import skops.io  # noqa: E402
from mlflow import MlflowClient  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                      # project root
sys.path.insert(0, str(ROOT / "phase2" / "src"))
import p2common  # noqa: E402  (adds src/ to sys.path for features.StructureFeatures)

TRACKING_URI = f"sqlite:///{ROOT / 'mlflow.db'}"
ARTIFACT_DIR = ROOT / "mlartifacts"
EXPERIMENT = "readme-quality-registry"
ALIAS = "candidate"
CLS_NAME = "readme-quality-classifier"
REG_NAME = "readme-quality-regressor"
SUMMARY_PATH = HERE / "registry_summary.json"

# Phase 1 / Phase 2 files logged as run artifacts (read-only; missing ones are reported)
PHASE1_FILES = [
    "reports/phase1_summary.md", "reports/round2_summary.md",
    "reports/test_metrics.json", "reports/final_test_results.csv",
    "reports/classification_report.txt", "reports/model_comparison.csv",
    "reports/classification_comparison.csv", "reports/regression_comparison.csv",
    "reports/error_analysis.md", "reports/feature_importance_classification.csv",
    "reports/feature_importance_regression.csv", "reports/split_summary.json",
    "reports/eda_report.md",
    "reports/figures/confusion_matrix.png", "reports/figures/regression_test.png",
    "reports/figures/importance_classification.png",
    "reports/figures/importance_regression.png",
    "reports/figures/importance_structure_permutation.png",
    "reports/figures/score_distribution.png", "reports/figures/structure_vs_score.png",
    "models/selection.json",
]
PHASE2_DIR = ROOT / "phase2" / "reports"
PHASE2_EXTRA = ["phase2/model_checksums.json"]


def phase1_metrics():
    """Phase 1 metrics exactly as written by src/evaluate.py (no recomputation)."""
    df = pd.read_csv(ROOT / "reports" / "final_test_results.csv")
    out = {}
    cols = {"classification": ["accuracy", "precision_macro", "recall_macro", "f1_macro"],
            "regression": ["mae", "rmse", "r2"]}
    for _, r in df.iterrows():
        prefix = "val" if r["split"] == "validation" else r["split"]
        for c in cols[r["task"]]:
            out.setdefault(r["task"], {})[f"{prefix}_{c}"] = float(r[c])
    return out


def trusted_types(pipe):
    # Every untrusted type was created by Phase 1 training (src/features.py, LightGBM).
    return skops.io.get_untrusted_types(data=skops.io.dumps(pipe))


def find_existing(client, name, md5):
    for v in client.search_model_versions(f"name='{name}'"):
        if v.tags.get("model_file_md5") == md5:
            return v
    return None


def main():
    # 1. integrity check: refuse to register anything but the approved files
    expected = json.loads((ROOT / "phase2" / "model_checksums.json").read_text())
    actual = p2common.model_checksums()
    if actual != expected:
        sys.exit(f"Model files differ from phase2/model_checksums.json:\n{actual}\n{expected}")

    mlflow.set_tracking_uri(TRACKING_URI)
    client = MlflowClient()
    sel = p2common.selection()
    metrics = phase1_metrics()

    existing = (find_existing(client, CLS_NAME, actual["classifier.joblib"]),
                find_existing(client, REG_NAME, actual["regressor.joblib"]))
    if all(existing):
        print(f"Already registered: {CLS_NAME} v{existing[0].version}, "
              f"{REG_NAME} v{existing[1].version}. Nothing to do.")
        write_summary(client)
        return

    # 2. load the saved pipelines unchanged
    clf = joblib.load(p2common.MODELS_DIR / "classifier.joblib")
    reg = joblib.load(p2common.MODELS_DIR / "regressor.joblib")

    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=ARTIFACT_DIR.as_uri())
    mlflow.set_experiment(EXPERIMENT)

    risk = "phase2/reports/model_risk_assessment.md"
    common_tags = {
        "project": "README Quality Analyzer (AI Assistant for Technical Documentation)",
        "model_family": "Model A (final)",
        "final_model": "true",
        "deployment_status": "candidate",
        "production_approved": "false",
        "retrained": "false",
        "good_threshold": str(sel["good_threshold"]),
        "borderline_band": "56-66",
        "target": "readme_quality_score (dataset's rule-based score, not human judgement)",
        "risk_assessment": risk,
    }
    # input: a 1-D list/Series of README strings; output: one value per README
    from mlflow.models import ModelSignature
    from mlflow.types.schema import ColSpec, Schema, TensorSpec
    import numpy as np
    sig_cls = ModelSignature(inputs=Schema([ColSpec("string", "readme")]),
                             outputs=Schema([TensorSpec(np.dtype("int64"), (-1,))]))
    sig_reg = ModelSignature(inputs=Schema([ColSpec("string", "readme")]),
                             outputs=Schema([TensorSpec(np.dtype("float64"), (-1,))]))

    with mlflow.start_run(run_name="register-model-a") as run:
        mlflow.set_tags({**common_tags, "purpose": "registry registration of saved Model A",
                         "source_classifier_run_id": sel["classification"]["run_id"],
                         "source_regressor_run_id": sel["regression"]["run_id"],
                         **{f"md5_{k}": v for k, v in actual.items()}})
        mlflow.log_params({"cls_algorithm": sel["classification"]["algorithm"],
                           "cls_C": sel["classification"]["params"]["C"],
                           "reg_algorithm": sel["regression"]["algorithm"],
                           **{f"reg_{k}": v for k, v in sel["regression"]["params"].items()},
                           "good_threshold": sel["good_threshold"]})
        mlflow.log_metrics({f"cls_{k}": v for k, v in metrics["classification"].items()})
        mlflow.log_metrics({f"reg_{k}": v for k, v in metrics["regression"].items()})

        # reports and figures
        missing = []
        for rel in PHASE1_FILES:
            p = ROOT / rel
            if p.exists():
                sub = "phase1/figures" if "figures" in rel else (
                    "phase1/model" if rel.startswith("models") else "phase1/reports")
                mlflow.log_artifact(str(p), sub)
            else:
                missing.append(rel)
        mlflow.log_artifacts(str(PHASE2_DIR), "phase2/reports")
        for rel in PHASE2_EXTRA:
            mlflow.log_artifact(str(ROOT / rel), "phase2")
        mlflow.log_artifact(str(HERE / "MODEL_CARD.md"), "model_card")
        if missing:
            mlflow.set_tag("missing_report_files", ", ".join(missing))

        code = [str(ROOT / "src" / "features.py")]
        reqs = [f"scikit-learn=={sklearn.__version__}", "pandas", "numpy"]
        cls_info = mlflow.sklearn.log_model(
            clf, name="classifier", code_paths=code, skops_trusted_types=trusted_types(clf),
            pip_requirements=reqs, signature=sig_cls, registered_model_name=CLS_NAME)
        import lightgbm
        reg_info = mlflow.sklearn.log_model(
            reg, name="regressor", code_paths=code, skops_trusted_types=trusted_types(reg),
            pip_requirements=reqs + [f"lightgbm=={lightgbm.__version__}"],
            signature=sig_reg, registered_model_name=REG_NAME)
        run_id = run.info.run_id

    # 3. descriptions, tags, alias
    limitation = ("Predicts the dataset's rule-based readme_quality_score, which follows README "
                  "length and structure. It is NOT validated against human judgement. Padding "
                  "can inflate the score; short well-written and non-English READMEs score low. "
                  f"See {risk} (risks R1-R10).")
    specs = [
        (CLS_NAME, cls_info, "classification", "file", "classifier.joblib",
         "Model A classifier: TF-IDF (1-2 grams, 20k features) + README structure features "
         "+ Logistic Regression (C=1, class_weight=balanced). Predicts good (score >= 61) vs "
         "bad. Phase 1 test macro-F1 0.9003 (141 READMEs), validation macro-F1 0.8964."),
        (REG_NAME, reg_info, "regression", "file", "regressor.joblib",
         "Model A regressor: TF-IDF (1-2 grams, 20k features) + README structure features "
         "+ LightGBM (7 leaves, lr 0.05, 300 trees). Predicts the 0-100 quality score "
         "(clip to 0-100). Phase 1 test MAE 4.1762, RMSE 5.8087, R2 0.9399 (141 READMEs)."),
    ]
    for name, info, task, _, fname, desc in specs:
        client.update_registered_model(
            name, description=desc + " FINAL Phase 1 model, registered as a deployment "
            "CANDIDATE (alias 'candidate'), not approved for production. " + limitation)
        for k, v in {**common_tags, "task": task}.items():
            client.set_registered_model_tag(name, k, v)
        v = info.registered_model_version
        client.update_model_version(name, v, description=(
            f"{desc} Logged unchanged from models/{fname} (MD5 {actual[fname]}), no retraining. "
            f"Original training run: {sel[task]['run_id']}. Registration run: {run_id}. "
            "Status: candidate for deployment, NOT production-approved. " + limitation))
        mv_tags = {**common_tags, "task": task, "model_file": f"models/{fname}",
                   "model_file_md5": actual[fname], "source_run_id": sel[task]["run_id"],
                   "registration_run_id": run_id, "validation_status": "phase2-risk-assessed",
                   **{f"phase1_{k}": f"{val:.4f}" for k, val in metrics[task].items()}}
        for k, val in mv_tags.items():
            client.set_model_version_tag(name, v, k, val)
        client.set_registered_model_alias(name, ALIAS, v)
        print(f"Registered {name} version {v} (alias '{ALIAS}')")
    write_summary(client)


def write_summary(client):
    out = {"tracking_uri": "sqlite:///mlflow.db (project root)", "alias": ALIAS, "models": {}}
    for name in (CLS_NAME, REG_NAME):
        rm = client.get_registered_model(name)
        final = client.get_model_version_by_alias(name, ALIAS)
        out["models"][name] = {
            "final_version": final.version,
            "load_uri": f"models:/{name}@{ALIAS}",
            "all_versions": sorted(int(v.version) for v in
                                   client.search_model_versions(f"name='{name}'")),
            "registered_model_tags": dict(rm.tags),
            "version_tags": dict(final.tags),
            "version_description": final.description,
            "source_run_id": final.run_id,
        }
    SUMMARY_PATH.write_text(json.dumps(out, indent=2))
    print(f"Wrote {SUMMARY_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
