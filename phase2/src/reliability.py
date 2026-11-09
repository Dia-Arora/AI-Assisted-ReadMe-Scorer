"""Area 2: prediction reliability.

1. Perturbation test: small edits to VALIDATION READMEs and how far predictions move.
2. Consistency: does the classifier agree with "regressor score >= threshold"?
   Are probabilities ordered sensibly and calibrated? Are predictions deterministic?
3. New READMEs: hand-written inputs never seen in training (no ground truth).
"""
import re

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import brier_score_loss, f1_score, roc_auc_score

from p2common import load_split, predict_frame, threshold
from samples import LOREM, NEW_READMES

HEADING = re.compile(r"^\s*#{1,6}\s+")


def _typos(text, rng, rate=0.02):
    words = text.split(" ")
    for i in rng.choice(len(words), size=max(1, int(len(words) * rate)), replace=False):
        w = words[i]
        if len(w) > 3 and w.isalpha():
            j = rng.integers(0, len(w) - 1)
            words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def _drop_random_line(text, rng, want_heading):
    lines = text.split("\n")
    idx = [i for i, l in enumerate(lines)
           if l.strip() and bool(HEADING.match(l)) == want_heading]
    if not idx:
        return text
    k = rng.choice(idx)
    return "\n".join(l for i, l in enumerate(lines) if i != k)


# name -> (kind, function(text, rng)). "small" edits should barely change a README's quality.
PERTURBATIONS = {
    "trailing_whitespace": ("small", lambda t, r: t + "\n\n   \n"),
    "windows_line_endings": ("small", lambda t, r: t.replace("\n", "\r\n")),
    "extra_blank_lines": ("small", lambda t, r: t.replace("\n\n", "\n\n\n")),
    "lowercase_all": ("small", lambda t, r: t.lower()),
    "typos_2pct_words": ("small", lambda t, r: _typos(t, r)),
    "drop_one_text_line": ("small", lambda t, r: _drop_random_line(t, r, want_heading=False)),
    "drop_one_heading_line": ("small_structural", lambda t, r: _drop_random_line(t, r, True)),
    "add_one_short_section": ("small_structural",
                              lambda t, r: t + "\n\n## Notes\n\nSee the docs folder.\n"),
    "duplicate_whole_readme": ("large", lambda t, r: t + "\n\n" + t),
    "append_5_filler_sections": ("large", lambda t, r: t + "".join(
        f"\n\n## Extra {i}\n\n{LOREM * 2}\n\n```\ncode\n```\n" for i in range(5))),
}


def perturbation_results(seed=0):
    """Per-README deltas for every perturbation on the validation set."""
    val = load_split("val")
    base = predict_frame(val.content)
    thr = threshold()
    rows = []
    for name, (kind, fn) in PERTURBATIONS.items():
        rng = np.random.default_rng(seed)
        texts = [fn(t, rng) for t in val.content]
        p = predict_frame(texts)
        for i in range(len(val)):
            rows.append({
                "perturbation": name, "kind": kind, "id": val.id.iloc[i],
                "base_score": base.score.iloc[i], "new_score": p.score.iloc[i],
                "delta_score": p.score.iloc[i] - base.score.iloc[i],
                "base_prob": base.prob_good.iloc[i], "new_prob": p.prob_good.iloc[i],
                "cls_flip": int(base.cls.iloc[i] != p.cls.iloc[i]),
                "far_from_threshold": int(abs(base.score.iloc[i] - thr) > 10),
            })
    return pd.DataFrame(rows)


def summarise_perturbations(df):
    def agg(g):
        a = g.delta_score.abs()
        far = g[g.far_from_threshold == 1]
        return pd.Series({
            "kind": g.kind.iloc[0], "n": len(g),
            "mean_delta": round(g.delta_score.mean(), 2),
            "mean_abs_delta": round(a.mean(), 2), "median_abs_delta": round(a.median(), 2),
            "p95_abs_delta": round(a.quantile(0.95), 2), "max_abs_delta": round(a.max(), 2),
            "share_abs_delta_gt5": round((a > 5).mean(), 3),
            "share_abs_delta_gt10": round((a > 10).mean(), 3),
            "class_flip_rate": round(g.cls_flip.mean(), 3),
            "flip_rate_far_from_threshold": round(far.cls_flip.mean(), 3) if len(far) else None,
            "mean_abs_prob_change": round((g.new_prob - g.base_prob).abs().mean(), 3),
        })
    order = list(PERTURBATIONS)
    out = df.groupby("perturbation").apply(agg, include_groups=False)
    return out.loc[order].reset_index()


def consistency(split="val"):
    """Classifier vs regressor agreement, ranking, calibration and determinism."""
    d = load_split(split)
    thr = threshold()
    p = predict_frame(d.content)
    p2 = predict_frame(d.content)
    single = pd.concat([predict_frame([t]) for t in d.content.iloc[:30]], ignore_index=True)
    y = (d.readme_quality_score >= thr).astype(int).to_numpy()
    reg_cls = (p.score >= thr).astype(int)
    agree = (p.cls == reg_cls)
    dis = p[~agree]
    bins = pd.cut(p.prob_good, [0, .1, .3, .5, .7, .9, 1.0], include_lowest=True)
    calib = (pd.DataFrame({"bin": bins.astype(str), "prob": p.prob_good, "y": y})
             .groupby("bin", observed=True)
             .agg(n=("y", "size"), mean_prob=("prob", "mean"), share_good=("y", "mean"))
             .round(3).reset_index())
    return {
        "split": split, "n": len(d),
        "agreement_classifier_vs_regressor_at_threshold": round(agree.mean(), 4),
        "n_disagreements": int((~agree).sum()),
        "disagreements_within_5_points_of_threshold": int(((dis.score - thr).abs() < 5).sum()),
        "disagreements_detail": [
            {"id": int(d.id.iloc[i]), "true_score": float(d.readme_quality_score.iloc[i]),
             "reg_score": round(float(p.score.iloc[i]), 1),
             "clf_label": int(p.cls.iloc[i]), "prob_good": round(float(p.prob_good.iloc[i]), 3)}
            for i in np.where(~agree)[0]],
        "spearman_prob_vs_regressor_score": round(spearmanr(p.prob_good, p.score)[0], 4),
        "classifier_f1_macro": round(f1_score(y, p.cls, average="macro"), 4),
        "regressor_as_classifier_f1_macro": round(f1_score(y, reg_cls, average="macro"), 4),
        "classifier_roc_auc": round(roc_auc_score(y, p.prob_good), 4),
        "regressor_score_roc_auc": round(roc_auc_score(y, p.score), 4),
        "brier_score": round(brier_score_loss(y, p.prob_good), 4),
        "share_prob_extreme_lt_0.05_or_gt_0.95": round(
            ((p.prob_good < .05) | (p.prob_good > .95)).mean(), 3),
        "calibration_bins": calib.to_dict("records"),
        "deterministic_repeat_identical": bool(np.array_equal(p.to_numpy(), p2.to_numpy())),
        "batch_vs_single_max_score_diff": float(
            (single.score - p.score.iloc[:30].reset_index(drop=True)).abs().max()),
        "raw_regressor_min": round(float(p.score_raw.min()), 2),
        "raw_regressor_max": round(float(p.score_raw.max()), 2),
    }


def new_readme_results():
    p = predict_frame([v["text"] for v in NEW_READMES.values()])
    rows = []
    for (name, v), (_, r) in zip(NEW_READMES.items(), p.iterrows()):
        rows.append({"readme": name, "n_words": len(v["text"].split()),
                     "our_expectation": v["expected"], "reg_score": round(r.score, 1),
                     "clf_label": "good" if r.cls == 1 else "bad",
                     "prob_good": round(r.prob_good, 3)})
    return pd.DataFrame(rows)
