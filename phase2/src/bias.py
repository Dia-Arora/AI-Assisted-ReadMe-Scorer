"""Area 3: bias and model limitations.

Main evaluation split: VALIDATION (139 READMEs). Because groups are small, the
held-out test set is added as a SECONDARY, report-only view (val+test pooled).
Nothing here selects or tunes anything, so this does not leak.

Two different questions are kept apart:
  * Model bias:  does the model's error differ by group (pred - true)?
  * Label bias:  does the dataset's score itself differ by group? The model
                 reproduces the label, so a label bias is inherited, not created.
"""
import re

import numpy as np
import pandas as pd
from scipy.stats import kruskal, spearmanr
from sklearn.metrics import f1_score

from p2common import PROJECT_ROOT, load_split, predict_frame, threshold  # sets sys.path
from features import structure_frame  # noqa: E402  (Phase 1 module, read-only)

MIN_GROUP = 8  # groups smaller than this are pooled into "other" (too few to compare)

LIST_WORDS = r"awesome|curated|list|resources|cheatsheet|interview|roadmap|internship|collection"
LEARN_WORDS = r"tutorial|course|learn|book|guide|education|sample|example|exercise|lesson"


def repo_type(name, description, topics):
    """Rule-based repository type (an ASSUMPTION, not a ground-truth label)."""
    text = " ".join(str(x) for x in (name, description, topics) if isinstance(x, str)).lower()
    if re.search(LIST_WORDS, text):
        return "list_or_resources"
    if re.search(LEARN_WORDS, text):
        return "learning_material"
    return "software"


def scored_frame(splits=("val",)):
    """Predictions + group columns for the given splits."""
    d = pd.concat([load_split(s).assign(split=s) for s in splits], ignore_index=True)
    p = predict_frame(d.content)
    thr = threshold()
    repos = pd.read_csv(PROJECT_ROOT / "data" / "raw" / "repositories.csv",
                        usecols=["full_name", "name", "description", "topics"])
    d = d.merge(repos, left_on="repo_full_name", right_on="full_name", how="left")
    d["repo_type"] = [repo_type(n, de, t) for n, de, t in zip(d.name, d.description, d.topics)]
    d["n_words"] = structure_frame(d.content).n_words.to_numpy()
    d["pred_score"] = p.score.to_numpy()
    d["pred_cls"] = p.cls.to_numpy()
    d["true_cls"] = (d.readme_quality_score >= thr).astype(int)
    d["error"] = d.pred_score - d.readme_quality_score
    d["abs_error"] = d.error.abs()
    lang = d.language.fillna("unknown")
    counts = lang.value_counts()
    d["language_group"] = lang.where(lang.map(counts) >= MIN_GROUP, "other")
    d["length_band"] = pd.qcut(d.n_words, 4, labels=["Q1 shortest", "Q2", "Q3", "Q4 longest"])
    return d


def group_table(d, col):
    def agg(g):
        both = g.true_cls.nunique() == 2
        return pd.Series({
            "n": len(g),
            "mean_true_score": round(g.readme_quality_score.mean(), 1),
            "mean_pred_score": round(g.pred_score.mean(), 1),
            "mae": round(g.abs_error.mean(), 2),
            "mean_signed_error": round(g.error.mean(), 2),
            "true_good_rate": round(g.true_cls.mean(), 3),
            "pred_good_rate": round(g.pred_cls.mean(), 3),
            "accuracy": round((g.pred_cls == g.true_cls).mean(), 3),
            "f1_macro": round(f1_score(g.true_cls, g.pred_cls, average="macro"), 3) if both else None,
            "median_words": int(g.n_words.median()),
        })
    return d.groupby(col, observed=True).apply(agg, include_groups=False).reset_index()


def kruskal_p(d, col, value="abs_error"):
    groups = [g[value].to_numpy() for _, g in d.groupby(col, observed=True) if len(g) >= MIN_GROUP]
    if len(groups) < 2:
        return None
    return round(float(kruskal(*groups).pvalue), 4)


def length_analysis(d):
    return {
        "spearman_words_vs_true_score": round(spearmanr(d.n_words, d.readme_quality_score)[0], 3),
        "spearman_words_vs_pred_score": round(spearmanr(d.n_words, d.pred_score)[0], 3),
        "spearman_words_vs_signed_error": round(spearmanr(d.n_words, d.error)[0], 3),
        "kruskal_p_abs_error_by_length_band": kruskal_p(d, "length_band"),
        "kruskal_p_signed_error_by_length_band": kruskal_p(d, "length_band", "error"),
    }


def short_well_structured(d):
    """Shortest-quartile READMEs that still have install AND usage sections."""
    s = structure_frame(d.content)
    mask = ((d.length_band == "Q1 shortest").to_numpy()
            & (s.has_install_section == 1).to_numpy() & (s.has_usage_section == 1).to_numpy())
    sub = d[mask]
    return {
        "n": int(mask.sum()),
        "mean_true_score": round(sub.readme_quality_score.mean(), 1) if len(sub) else None,
        "mean_pred_score": round(sub.pred_score.mean(), 1) if len(sub) else None,
        "true_good_rate": round(sub.true_cls.mean(), 3) if len(sub) else None,
        "pred_good_rate": round(sub.pred_cls.mean(), 3) if len(sub) else None,
        "rows": sub[["repo_full_name", "n_words", "readme_quality_score", "pred_score",
                     "pred_cls"]].round(1).to_dict("records"),
    }


def run():
    out = {}
    for label, splits in [("val", ("val",)), ("val_plus_test_report_only", ("val", "test"))]:
        d = scored_frame(splits)
        out[label] = {
            "n": len(d),
            "by_language": group_table(d, "language_group").to_dict("records"),
            "kruskal_p_abs_error_by_language": kruskal_p(d, "language_group"),
            "kruskal_p_signed_error_by_language": kruskal_p(d, "language_group", "error"),
            "kruskal_p_true_score_by_language": kruskal_p(d, "language_group",
                                                          "readme_quality_score"),
            "by_length_band": group_table(d, "length_band").to_dict("records"),
            "length": length_analysis(d),
            "by_repo_type": group_table(d, "repo_type").to_dict("records"),
            "kruskal_p_abs_error_by_repo_type": kruskal_p(d, "repo_type"),
            "kruskal_p_true_score_by_repo_type": kruskal_p(d, "repo_type",
                                                           "readme_quality_score"),
            "short_well_structured": short_well_structured(d),
        }
    return out
