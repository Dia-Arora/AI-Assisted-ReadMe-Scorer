"""Evaluate models and compare a candidate with the production Model A.

Both are scored on the SAME frozen evaluation split (config retraining.evaluation_split,
default test.csv: the split behind Model A's reported macro-F1 0.9003 / MAE 4.1762).
Labels are the dataset's: good = readme_quality_score >= 61 (threshold never changes).

Caveat (documented): re-using the test split for every candidate comparison slowly turns
it into a selection set. Keep comparisons few, and add a fresh human-validated
evaluation set when one exists.
"""
import json

import numpy as np
from sklearn.metrics import (accuracy_score, f1_score, mean_absolute_error,
                             mean_squared_error, precision_score, r2_score, recall_score)

from phase3.core.settings import load_config

THRESHOLD = 61.0
BORDERLINE = (56.0, 66.0)


def evaluate(classifier, regressor, texts, scores, threshold=THRESHOLD):
    texts = list(texts)
    y_score = np.asarray(scores, dtype=float)
    y_true = (y_score >= threshold).astype(int)
    y_pred = classifier.predict(texts).astype(int)
    reg = np.clip(regressor.predict(texts), 0, 100)
    return {
        "n": len(texts),
        "classification": {
            "f1_macro": float(f1_score(y_true, y_pred, average="macro")),
            "accuracy": float(accuracy_score(y_true, y_pred)),
            "precision_macro": float(precision_score(y_true, y_pred, average="macro",
                                                     zero_division=0)),
            "recall_macro": float(recall_score(y_true, y_pred, average="macro",
                                               zero_division=0))},
        "regression": {
            "mae": float(mean_absolute_error(y_score, reg)),
            "rmse": float(np.sqrt(mean_squared_error(y_score, reg))),
            "r2": float(r2_score(y_score, reg))},
        "predictions": {"classifier": y_pred.tolist(), "regressor": reg.round(6).tolist()},
    }


def compare(candidate_eval, production_eval, candidate_threshold, candidate_band,
            gov=None):
    """Promotion-criteria check. Passing makes a candidate eligible for HUMAN review only."""
    gov = gov or load_config()["governance"]
    c, p = candidate_eval, production_eval
    d_f1 = c["classification"]["f1_macro"] - p["classification"]["f1_macro"]
    d_mae = c["regression"]["mae"] - p["regression"]["mae"]
    checks = {
        "macro_f1_not_worse_than_tolerance": d_f1 >= -gov["max_macro_f1_drop"],
        "mae_not_worse_than_tolerance": d_mae <= gov["max_mae_increase"],
        "threshold_unchanged": float(candidate_threshold) == float(gov["required_threshold"]),
        "borderline_band_unchanged": [float(x) for x in candidate_band]
        == [float(x) for x in gov["required_borderline_band"]],
        "same_evaluation_rows": c["n"] == p["n"],
    }
    same_preds = (c["predictions"]["classifier"] == p["predictions"]["classifier"] and
                  np.allclose(c["predictions"]["regressor"], p["predictions"]["regressor"],
                              atol=1e-6))
    return {
        "candidate": {k: c[k] for k in ("classification", "regression", "n")},
        "production": {k: p[k] for k in ("classification", "regression", "n")},
        "delta": {"f1_macro": d_f1, "mae": d_mae},
        "criteria": {"max_macro_f1_drop": gov["max_macro_f1_drop"],
                     "max_mae_increase": gov["max_mae_increase"]},
        "checks": checks,
        "eligible_for_review": all(checks.values()),
        "identical_predictions_to_production": bool(same_preds),
        "decision": "eligible for human review (NOT promoted)" if all(checks.values())
        else "not eligible: " + ", ".join(k for k, v in checks.items() if not v),
    }


def to_markdown(comp, title="Candidate vs production"):
    c, p, d = comp["candidate"], comp["production"], comp["delta"]
    lines = [f"# {title}", "",
             f"Evaluation rows: {c['n']} (same rows for both models)", "",
             "| metric | production | candidate | change |", "|---|---|---|---|",
             f"| macro-F1 | {p['classification']['f1_macro']:.4f} | "
             f"{c['classification']['f1_macro']:.4f} | {d['f1_macro']:+.4f} |",
             f"| accuracy | {p['classification']['accuracy']:.4f} | "
             f"{c['classification']['accuracy']:.4f} | |",
             f"| MAE | {p['regression']['mae']:.4f} | {c['regression']['mae']:.4f} | "
             f"{d['mae']:+.4f} |",
             f"| RMSE | {p['regression']['rmse']:.4f} | {c['regression']['rmse']:.4f} | |",
             "", "Checks:", ""]
    lines += [f"- {'PASS' if v else 'FAIL'}: {k}" for k, v in comp["checks"].items()]
    lines += ["", f"**Decision:** {comp['decision']}",
              f"Identical predictions to production: {comp['identical_predictions_to_production']}",
              "", "Promotion always needs explicit human approval "
              "(python -m phase3.pipeline.governance review ...)."]
    return "\n".join(lines)


def dumps(obj):
    return json.dumps(obj, indent=2, default=float)
