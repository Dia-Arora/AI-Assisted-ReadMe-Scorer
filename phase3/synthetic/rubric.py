"""Synthetic labeling rubric: "original-score pattern" (chosen by DA on 2026-12-02).

Why this rubric
  The original label `readme_quality_score` (0-100, from the Kaggle dataset) is not
  documented. On the Phase 1 training split it follows README length, code blocks,
  headings, badges and the presence of Install / Usage / License / Contributing sections.
  DA chose to copy that pattern (option 2) instead of an independent quality rubric.

How the points were set (reproducible: ``fit_original_pattern()``)
  A linear formula on the 14 Phase 1 README structure features (log(1 + count), the
  same feature code Phase 1 uses: src/features.py), fitted to readme_quality_score on the
  Phase 1 TRAIN split only (653 READMEs), with non-negative weights so that every point is
  a reward (nothing is penalised). Weights are rounded to 2 decimals and frozen below.
  On the validation split it reproduces the original score with MAE 6.08 and agrees with
  the original good/bad label (>= 61) on 89.9 % of READMEs. Length (n_chars, n_lines)
  and tables got weight 0 because words, headings and code blocks already carry them.

Independence from Model A
  The formula uses only the README text (through the Phase 1 feature extractor) and the
  original dataset labels. It never uses Model A, its predictions, probabilities or scores.
  Model A also uses these structure features (plus 20,000 TF-IDF words), so agreement
  between Model A and these labels is expected to be high on typical READMEs; that is a
  property of the chosen rubric, not evidence of real-world quality.

Known consequence (accepted by DA): like the original score, this rubric rewards length
and structure and cannot tell real content from filler, so padded READMEs can be "good".

Labels are SIMULATED ground truth (label_source = synthetic_simulated): not human
annotations, never human feedback, never used for retraining.
"""
import math
import sys

from phase3.core.settings import PROJECT_ROOT

if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
from features import structure_features  # noqa: E402  (Phase 1 code, unchanged)

RUBRIC_VERSION = "original-pattern-v1"
GOOD_THRESHOLD = 61.0

# points = INTERCEPT + sum(weight * log(1 + feature))   (0/1 features: log(2) * weight)
INTERCEPT = 2.68
WEIGHTS = {
    "n_words": 3.58, "n_headings": 2.76, "n_code_blocks": 6.62, "n_links": 1.95,
    "n_images": 0.53, "n_list_items": 0.97, "has_badges": 9.35, "has_install_section": 7.51,
    "has_usage_section": 5.29, "has_license_section": 7.47, "has_contributing_section": 4.15,
    "n_chars": 0.0, "n_lines": 0.0, "n_table_rows": 0.0,
}
FIT_REPORT = {"fitted_on": "data/processed/train.csv (653 rows, readme_quality_score)",
              "method": "LinearRegression(positive=True) on log1p(structure features)",
              "val_mae_vs_original": 6.08, "val_agreement_at_61": 0.899,
              "val_macro_f1_vs_original_label": 0.898}


def score_components(text):
    f = structure_features(text)
    return {k: round(w * math.log1p(f[k]), 3) for k, w in WEIGHTS.items() if w}, f


def score(text):
    comp, feats = score_components(text)
    raw = INTERCEPT + sum(comp.values())
    return int(min(100, max(0, round(raw)))), comp, feats


def label(text):
    s, comp, _ = score(text)
    return {"ground_truth_score": float(s),
            "ground_truth_label": "good" if s >= GOOD_THRESHOLD else "bad",
            "rubric_components": comp, "rubric_version": RUBRIC_VERSION}


def fit_original_pattern():
    """Re-derive the weights from the Phase 1 train split (used by the tests)."""
    import numpy as np
    import pandas as pd
    from features import structure_frame
    from sklearn.linear_model import LinearRegression
    tr = pd.read_csv(PROJECT_ROOT / "data" / "processed" / "train.csv")
    X = np.log1p(structure_frame(tr["content"].fillna("").astype(str).tolist()))
    m = LinearRegression(positive=True).fit(X, tr["readme_quality_score"])
    return round(float(m.intercept_), 2), {c: round(float(w), 2) for c, w in zip(X.columns, m.coef_)}
