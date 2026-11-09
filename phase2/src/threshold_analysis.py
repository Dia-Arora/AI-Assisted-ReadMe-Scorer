"""Area 4: classification threshold validation (VALIDATION SET ONLY).

The test set is never loaded here. Two separate questions:

A. LABEL threshold T: which score counts as "good"? The saved classifier was
   trained with T = 61 and cannot be re-labelled without retraining (not allowed),
   so for other T values we classify with the saved REGRESSOR (score >= T). The
   classifier is also scored against each T to show how tied it is to 61.
B. DECISION threshold on the classifier's probability (labels fixed at 61):
   is 0.5 a sensible cut-off?

Plus: validation score distribution and how stable the "train median" is.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

from p2common import load_split, predict_frame, threshold

T_RANGE = range(40, 81)
PROB_CUTS = np.round(np.arange(0.20, 0.81, 0.05), 2)


def _metrics(y, pred):
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "precision_good": round(precision_score(y, pred, zero_division=0), 4),
        "recall_good": round(recall_score(y, pred, zero_division=0), 4),
        "f1_good": round(f1_score(y, pred, zero_division=0), 4),
        "f1_macro": round(f1_score(y, pred, average="macro", zero_division=0), 4),
        "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
    }


def distribution(val_scores, thr):
    s = pd.Series(val_scores)
    hist = np.histogram(s, bins=range(0, 101, 5))
    return {
        "n": len(s), "mean": round(s.mean(), 2), "median": float(s.median()),
        "std": round(s.std(), 2),
        "percentiles": {p: float(np.percentile(s, p)) for p in (10, 25, 50, 75, 90)},
        "share_good_at_threshold": round((s >= thr).mean(), 4),
        "percentile_rank_of_threshold": round((s < thr).mean() * 100, 1),
        "n_within_2_points": int(((s - thr).abs() <= 2).sum()),
        "n_within_5_points": int(((s - thr).abs() <= 5).sum()),
        "histogram_5pt": {f"{int(a)}-{int(a) + 4}": int(c) for a, c in zip(hist[1][:-1], hist[0])},
    }


def train_median_stability(n_boot=2000, seed=42):
    """Bootstrap the TRAIN median (the rule that produced 61)."""
    s = load_split("train").readme_quality_score.to_numpy()
    rng = np.random.default_rng(seed)
    meds = np.median(rng.choice(s, size=(n_boot, len(s)), replace=True), axis=1)
    return {"train_median": float(np.median(s)),
            "bootstrap_95ci": [float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))],
            "val_median": float(load_split("val").readme_quality_score.median())}


def label_threshold_sweep(val, pred):
    rows = []
    for t in T_RANGE:
        y = (val.readme_quality_score >= t).astype(int)
        reg = _metrics(y, (pred.score >= t).astype(int))
        rows.append({"T": t, "share_good": round(y.mean(), 3),
                     "n_true_within_2": int(((val.readme_quality_score - t).abs() <= 2).sum()),
                     **{f"reg_{k}": v for k, v in reg.items()},
                     "clf61_f1_macro_vs_labels_at_T": round(
                         f1_score(y, pred.cls, average="macro", zero_division=0), 4)})
    return pd.DataFrame(rows)


def decision_threshold_sweep(val, pred, thr):
    y = (val.readme_quality_score >= thr).astype(int)
    rows = [{"prob_cut": c, **_metrics(y, (pred.prob_good >= c).astype(int))} for c in PROB_CUTS]
    return pd.DataFrame(rows)


def run():
    thr = threshold()
    val = load_split("val")
    pred = predict_frame(val.content)
    lab = label_threshold_sweep(val, pred)
    dec = decision_threshold_sweep(val, pred, thr)
    y61 = (val.readme_quality_score >= thr).astype(int)
    best_t = lab.loc[lab.reg_f1_macro.idxmax()]
    within = lab[lab.reg_f1_macro >= lab.reg_f1_macro.max() - 0.02]
    return {
        "threshold_under_review": thr,
        "test_set_used": False,
        "distribution": distribution(val.readme_quality_score, thr),
        "train_median_stability": train_median_stability(),
        "at_61": {"classifier": _metrics(y61, pred.cls),
                  "regressor_score_ge_61": _metrics(y61, (pred.score >= thr).astype(int))},
        "label_sweep_best_T_by_regressor_f1_macro": int(best_t["T"]),
        "label_sweep_best_f1_macro": float(best_t["reg_f1_macro"]),
        "label_sweep_T_within_0.02_of_best": [int(t) for t in within["T"]],
        "label_sweep": lab,
        "decision_sweep": dec,
    }
