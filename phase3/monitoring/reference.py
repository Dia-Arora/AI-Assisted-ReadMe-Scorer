"""Build NannyML reference data from real Phase 1 splits (MAIN venv: loads Model A).

Reference = the splits Model A was NOT fitted on (default val + test, 280 READMEs), with:
  * the monitoring features (phase3/core/features.py), exactly as the API logs them,
  * Model A's predictions (prob_good, y_pred, score),
  * the true labels from the dataset (y_true = score >= 61, y_true_score).

Output: phase3/outputs/reference/reference.csv + reference_meta.json

    python -m phase3.monitoring.reference
"""
import json
import sys

import numpy as np
import pandas as pd

from phase3.core.features import monitoring_frame
from phase3.core.settings import OUTPUTS_DIR, PROJECT_ROOT, load_config
from phase3.core.versioning import code_version, dependency_versions, describe_file

if str(PROJECT_ROOT / "phase2" / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "phase2" / "src"))
import p2common  # noqa: E402

REF_DIR = OUTPUTS_DIR / "reference"


def score_texts(texts):
    """Model A predictions + monitoring features for a list of README texts."""
    clf, _ = p2common.load_models()
    preds = p2common.predict_frame(texts)
    feats = monitoring_frame(texts, clf)
    return pd.concat([feats, pd.DataFrame({
        "prob_good": preds.prob_good.to_numpy(), "y_pred": preds.cls.to_numpy(),
        "score": preds.score.to_numpy().round(4)})], axis=1)


def build_reference(splits=None):
    splits = splits or load_config()["reference"]["splits"]
    thr = p2common.threshold()
    parts = []
    for s in splits:
        df = p2common.load_split(s)
        scored = score_texts(df["content"].tolist())
        scored.insert(0, "sample_id", df["id"].astype(str).to_numpy())
        scored.insert(1, "split", s)
        scored["y_true_score"] = df["readme_quality_score"].astype(float).to_numpy()
        scored["y_true"] = (scored["y_true_score"] >= thr).astype(int)
        parts.append(scored)
    ref = pd.concat(parts, ignore_index=True)
    meta = {"splits": splits, "n_rows": len(ref), "threshold": thr,
            "code_version": code_version(), "models_md5": p2common.model_checksums(),
            "data": [describe_file(f"data/processed/{s}.csv") for s in splits],
            "dependencies": dependency_versions(),
            "label_source": "original_dataset (rule-based readme_quality_score)",
            "positive_rate": float(ref.y_true.mean()),
            "mean_score": float(np.mean(ref.score))}
    return ref, meta


def main():
    ref, meta = build_reference()
    REF_DIR.mkdir(parents=True, exist_ok=True)
    ref.to_csv(REF_DIR / "reference.csv", index=False)
    (REF_DIR / "reference_meta.json").write_text(json.dumps(meta, indent=2))
    print(f"reference: {len(ref)} rows -> {REF_DIR / 'reference.csv'}")


if __name__ == "__main__":
    main()
