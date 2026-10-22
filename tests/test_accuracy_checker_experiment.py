"""Tests for the accuracy-checker feature experiment (no network, no MLflow)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "experiments" / "accuracy_checker"), str(ROOT / "src")]

import checker_features as cf  # noqa: E402
from readme_accuracy import RepoSnapshot  # noqa: E402
from train import tfidf  # noqa: E402
from common import load_params  # noqa: E402

ENTRIES = [("README.md", "blob", 1), ("docs/a.md", "blob", 1), ("requirements.txt", "blob", 1),
           ("app.py", "blob", 1)]


def test_readme_row_counts_and_low_evidence(monkeypatch):
    snap = RepoSnapshot(ENTRIES, cf._no_contents, full_name="o/r")
    monkeypatch.setattr(cf, "snapshot", lambda name: snap)
    md = "[a](docs/a.md) [b](docs/b.md)\n```\npip install -r requirements.txt\npip install numpy\n```\n"
    row = cf.readme_row(md, "o/r", "README.md")
    assert (row["n_verified"], row["n_mismatch"]) == (2, 1)
    assert row["n_unverified"] == 1  # numpy: requirements.txt contents not collected -> unverified
    assert row["accuracy_score"] == 100 * 2 / 3 and row["reliable_score"] == row["accuracy_score"]
    assert row["low_evidence"] == 0
    few = cf.readme_row("[a](docs/a.md)", "o/r", "README.md")
    assert few["low_evidence"] == 1 and np.isnan(few["reliable_score"])


def test_missing_tree_gives_nan_row(monkeypatch):
    monkeypatch.setattr(cf, "snapshot", lambda name: None)
    assert cf.readme_row("x", "o/r", "README.md") == {"has_tree": 0}


def test_transformer_imputes_with_training_rows_only():
    train = pd.DataFrame({"content": ["# a\ntext", "# b\nmore text", "# c\nwords"],
                          "reliable_score": [50.0, np.nan, 100.0], "low_evidence": [0, 1, 0],
                          "n_verified": [1, np.nan, 3]})
    ct = cf.transformer(["reliable_score", "low_evidence", "n_verified"], tfidf(load_params()))
    out = ct.fit_transform(train)
    assert out.shape[0] == 3 and not np.isnan(out.toarray()).any()
    imputer = ct.named_transformers_["checker_rates"].steps[0][1]
    assert imputer.statistics_[0] == 75.0  # median of the training rows only


def test_feature_sets_start_with_model_a():
    assert list(cf.FEATURE_SETS)[0] == "model_a" and cf.FEATURE_SETS["model_a"] == []
