"""Step 6: evaluate the models chosen in train.py on the untouched test set (once).

Usage:  python src/evaluate.py
Writes: reports/test_metrics.json, reports/final_test_results.csv,
        reports/classification_report.txt,
        reports/figures/confusion_matrix.png, reports/figures/regression_test.png
        and logs the test metrics to the selected MLflow runs.
"""
import json
import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mlflow  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import (ConfusionMatrixDisplay, classification_report,  # noqa: E402
                             confusion_matrix)

from common import PROJECT_ROOT, load_params, to_label  # noqa: E402
from train import (classification_metrics, load_split, regression_metrics,  # noqa: E402
                   setup_mlflow)


def main():
    params = load_params()
    models_dir = PROJECT_ROOT / "models"
    fig_dir = PROJECT_ROOT / "reports" / "figures"
    selection = json.loads((models_dir / "selection.json").read_text())
    threshold = selection["good_threshold"]

    test = load_split("test", params)
    X, y_score = test["content"], test["readme_quality_score"]
    y_cls = to_label(y_score, threshold)

    # Classification
    clf = joblib.load(models_dir / "classifier.joblib")
    pred_cls = clf.predict(X)
    cls_m = classification_metrics(y_cls, pred_cls)
    names = ["bad", "good"]
    report = classification_report(y_cls, pred_cls, target_names=names, digits=3,
                                   zero_division=0)
    cm = confusion_matrix(y_cls, pred_cls, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(4, 4))
    ConfusionMatrixDisplay(cm, display_labels=names).plot(ax=ax, colorbar=False)
    ax.set_title(f"Test confusion matrix\n{selection['classification']['algorithm']}")
    fig.tight_layout()
    fig.savefig(fig_dir / "confusion_matrix.png", dpi=120)
    plt.close(fig)

    # Regression
    reg = joblib.load(models_dir / "regressor.joblib")
    pred_score = np.clip(reg.predict(X), 0, 100)
    reg_m = regression_metrics(y_score, pred_score)
    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    ax.scatter(y_score, pred_score, s=10, alpha=0.6)
    ax.plot([0, 100], [0, 100], "r--", lw=1)
    ax.set(xlabel="true score", ylabel="predicted score",
           title=f"Test set: {selection['regression']['algorithm']}")
    fig.tight_layout()
    fig.savefig(fig_dir / "regression_test.png", dpi=120)
    plt.close(fig)

    results = {
        "n_test": len(test),
        "good_threshold": threshold,
        "classification": {"algorithm": selection["classification"]["algorithm"],
                           **{k: round(v, 4) for k, v in cls_m.items()},
                           "confusion_matrix [[TN, FP], [FN, TP]] (good=positive)": cm.tolist()},
        "regression": {"algorithm": selection["regression"]["algorithm"],
                       **{k: round(v, 4) for k, v in reg_m.items()}},
    }
    (PROJECT_ROOT / "reports" / "test_metrics.json").write_text(json.dumps(results, indent=2))
    (PROJECT_ROOT / "reports" / "classification_report.txt").write_text(report)

    # Validation (used for selection) next to test (final, used once) for the chosen models.
    comparison = pd.read_csv(PROJECT_ROOT / "reports" / "model_comparison.csv")
    rows = []
    for task, test_m in [("classification", cls_m), ("regression", reg_m)]:
        chosen = comparison[comparison.run_id == selection[task]["run_id"]].iloc[0]
        for split, metrics in [("validation", {k: chosen[f"val_{k}"] for k in test_m}),
                               ("test", test_m)]:
            rows.append({"task": task, "algorithm": chosen.algorithm, "params": chosen.params,
                         "split": split, **{k: round(float(v), 4) for k, v in metrics.items()}})
    pd.DataFrame(rows).to_csv(PROJECT_ROOT / "reports" / "final_test_results.csv", index=False)

    # Attach the test results to the selected MLflow runs.
    setup_mlflow(params)
    with mlflow.start_run(run_id=selection["classification"]["run_id"]):
        mlflow.log_metrics({f"test_{k}": v for k, v in cls_m.items()})
        mlflow.log_artifact(str(fig_dir / "confusion_matrix.png"))
        mlflow.log_text(report, "test_classification_report.txt")
    with mlflow.start_run(run_id=selection["regression"]["run_id"]):
        mlflow.log_metrics({f"test_{k}": v for k, v in reg_m.items()})
        mlflow.log_artifact(str(fig_dir / "regression_test.png"))

    print(json.dumps(results, indent=2))
    print(report)


if __name__ == "__main__":
    main()
