"""Feature engineering: simple, human-readable structure features of a README.

These are combined with TF-IDF text features inside the scikit-learn Pipeline
built in train.py. Everything here is a pure function of one README, so it
cannot leak information between data splits.
"""
import re

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

# Sections people usually expect in a README (matched in heading text)
SECTIONS = {
    "install": r"install|setup|getting started|quick ?start",
    "usage": r"usage|example|how to use|tutorial",
    "license": r"licen[cs]e",
    "contributing": r"contribut",
}


def structure_features(text):
    """Return a dict of numeric features describing one README's structure."""
    text = text or ""
    headings = re.findall(r"^\s*#{1,6}\s+(.*)$", text, flags=re.M)
    heading_text = " ".join(headings).lower()
    words = text.split()
    feats = {
        "n_chars": len(text),
        "n_words": len(words),
        "n_lines": text.count("\n") + 1,
        "n_headings": len(headings),
        "n_code_blocks": text.count("```") // 2,
        "n_links": len(re.findall(r"\]\(", text)),
        "n_images": len(re.findall(r"!\[", text)) + len(re.findall(r"<img", text, flags=re.I)),
        "n_list_items": len(re.findall(r"^\s*([-*+]|\d+\.)\s+", text, flags=re.M)),
        "n_table_rows": len(re.findall(r"^\s*\|.*\|\s*$", text, flags=re.M)),
        "has_badges": int(bool(re.search(r"shields\.io|badge", text, flags=re.I))),
    }
    for name, pattern in SECTIONS.items():
        feats[f"has_{name}_section"] = int(bool(re.search(pattern, heading_text)))
    return feats


def structure_frame(texts):
    """Structure features for many READMEs as a DataFrame."""
    return pd.DataFrame([structure_features(t) for t in texts])


class StructureFeatures(BaseEstimator, TransformerMixin):
    """scikit-learn transformer: README text -> log-scaled structure features."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        return np.log1p(structure_frame(list(X)).to_numpy(dtype=float))

    def get_feature_names_out(self, input_features=None):
        return np.array(list(structure_features("").keys()))
