"""Export logged predictions from the Phase 3 store as a NannyML analysis table.

Runs in either environment (no model or NannyML imports). Only successful predictions of
the requested traffic type are exported. Labels (y_true / y_true_score) are attached ONLY
from feedback that is label_source="human_validated" AND validation_status="validated";
everything else stays NaN, so actual performance is never computed from unvalidated or
simulated labels, and never from the model's own predictions.
"""
import numpy as np
import pandas as pd

from phase3.core.storage import Store

GOOD_THRESHOLD = 61.0


def predictions_frame(store=None, traffic_type="production", model_version=None,
                      start=None, end=None):
    store = store or Store()
    rows = store.query_predictions(start=start, end=end, model_version=model_version,
                                   request_status="success", traffic_type=traffic_type)
    if not rows:
        return pd.DataFrame()
    base = pd.DataFrame([{
        "prediction_id": r["prediction_id"], "timestamp": r["created_at"],
        "model_version": r["model_version"], "prob_good": r["prob_good"],
        "y_pred": 1 if r["classifier_label"] == "good" else 0, "score": r["score"],
        "status_label": r["status_label"]} for r in rows])
    feats = pd.DataFrame([r["features"] or {} for r in rows])
    df = pd.concat([base, feats], axis=1)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df


def validated_labels(store=None):
    """Latest human-validated label per prediction: prediction_id, y_true, y_true_score."""
    store = store or Store()
    fb = store.get_feedback(validation_status="validated", label_source="human_validated")
    if not fb:
        return pd.DataFrame(columns=["prediction_id", "y_true", "y_true_score"])
    df = pd.DataFrame(fb).sort_values("id").groupby("prediction_id").tail(1)
    score = df["actual_score"].astype(float)
    label = df["actual_label"].map({"good": 1, "bad": 0}).astype(float)
    label = label.where(label.notna(), np.where(score.notna(), (score >= GOOD_THRESHOLD)
                                                .astype(float), np.nan))
    return pd.DataFrame({"prediction_id": df["prediction_id"].to_numpy(),
                         "y_true": label.to_numpy(), "y_true_score": score.to_numpy()})


def analysis_frame(store=None, **filters):
    store = store or Store()
    df = predictions_frame(store, **filters)
    if df.empty:
        return df
    labels = validated_labels(store)
    df = df.merge(labels, on="prediction_id", how="left")
    return df.sort_values("timestamp").reset_index(drop=True)
