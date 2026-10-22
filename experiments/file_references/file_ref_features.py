"""README file-reference features for the file-reference experiment.

The per-README table comes from src/readme_references.py: every in-repository
link in the README (documentation.csv, collected 2026-06-27) is checked against
the repository's default-branch file tree from the GitHub Git Trees API
(src/github_inventory_full.py, collected 2026-10-22). It never reads
readme_quality_score, the label, or any validation/test result.

    file_reference_match_rate = found / (found + not_found)
    NaN when found + not_found == 0 (no checkable reference). External links,
    anchors and `uncheckable` references (other branch/tag, malformed, truncated
    tree, ...) are not counted as found or missing.
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from common import PROJECT_ROOT
from readme_features import readme_transformer

FEATURES_CSV = PROJECT_ROOT / "data" / "github_inventory" / "readme_file_reference_features.csv"

RATE = ["file_reference_match_rate"]
COUNTS = ["n_checkable_file_refs", "n_file_refs_found"]
FEATURE_SETS = {  # experiment name -> extra input columns (besides README content)
    "model_a": [],
    "model_a+match_rate": RATE,
    "model_a+match_rate+counts": RATE + COUNTS,
}


def load_reference_features(path=FEATURES_CSV):
    """Per-README table (key: documentation id) with the derived counts recomputed."""
    f = pd.read_csv(path)
    f["n_checkable_file_refs"] = f["n_file_refs_found"] + f["n_file_refs_not_found"]
    rate = f["n_file_refs_found"] / f["n_checkable_file_refs"].where(f["n_checkable_file_refs"] > 0)
    if not np.allclose(rate.fillna(-1), f["file_reference_match_rate"].fillna(-1)):
        raise RuntimeError("file_reference_match_rate does not equal found / (found + not_found)")
    return f[["id", "file_reference_match_rate", "n_checkable_file_refs", "n_file_refs_found"]]


def add_reference_features(split_df, feats):
    """Left-join by README id. Every split row must find exactly one feature row."""
    joined = split_df.merge(feats, on="id", how="left", validate="one_to_one", indicator=True)
    if len(joined) != len(split_df) or (joined.pop("_merge") != "both").any():
        raise RuntimeError("some README ids have no file-reference feature row")
    return joined


def transformer(extra, tfidf_vectorizer):
    """Model A's TF-IDF + structure, plus the extra columns.

    Missing match rates are filled with the TRAINING median (SimpleImputer is
    fitted inside the pipeline, so only on training rows). Counts are log1p-scaled.
    """
    ct = readme_transformer([], tfidf_vectorizer)  # exactly Model A's features
    parts = list(ct.transformers)
    rate = [c for c in extra if c in RATE]
    counts = [c for c in extra if c in COUNTS]
    if rate:
        parts.append(("match_rate", make_pipeline(SimpleImputer(strategy="median"),
                                                  StandardScaler()), rate))
    if counts:
        parts.append(("ref_counts", make_pipeline(
            FunctionTransformer(np.log1p, feature_names_out="one-to-one"), StandardScaler()),
            counts))
    return ColumnTransformer(parts, sparse_threshold=1.0)
