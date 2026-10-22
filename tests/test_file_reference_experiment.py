"""Tests for the file-reference experiment's features (experiments/file_references)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "experiments" / "file_references"), str(ROOT / "src")]

from file_ref_features import (FEATURE_SETS, add_reference_features,  # noqa: E402
                               load_reference_features, transformer)
from readme_references import Tree, run_checks  # noqa: E402
from train import tfidf  # noqa: E402
from common import load_params  # noqa: E402

TREE = Tree("ok", [("README.md", "blob", 1), ("docs", "tree", None), ("docs/a.md", "blob", 1)],
            default_branch="main")


def features_from(contents, trees):
    docs = pd.DataFrame({"id": range(len(contents)), "repo_full_name": ["o/r"] * len(contents),
                         "file_name": ["README.md"] * len(contents), "content": contents})
    return run_checks(docs, trees)[1].set_index("id")


def test_match_rate_is_found_over_checkable():
    f = features_from(["[a](docs/a.md) [b](docs/b.md) [c](docs) [x](https://x.org) [h](#top)"],
                      {"o/r": TREE})
    assert f.loc[0, "n_file_refs_found"] == 2 and f.loc[0, "n_file_refs_not_found"] == 1
    assert f.loc[0, "file_reference_match_rate"] == pytest.approx(2 / 3)


def test_zero_references_and_only_external_links_are_missing_not_zero():
    f = features_from(["no links at all", "[x](https://example.com) [y](#a)"], {"o/r": TREE})
    assert f["n_internal_file_refs"].tolist() == [0, 0]
    assert f["file_reference_match_rate"].isna().all()


def test_uncheckable_references_are_not_counted_as_missing():
    f = features_from(["[v1](https://github.com/o/r/blob/v1/docs/old.md) [a](docs/a.md)"],
                      {"o/r": TREE})
    assert (f.loc[0, "n_file_refs_uncheckable"], f.loc[0, "n_file_refs_not_found"]) == (1, 0)
    assert f.loc[0, "file_reference_match_rate"] == 1.0


def test_incorrect_paths_are_not_found():
    f = features_from(["[a](docs/A.md) [b](./docs/a.md/extra) [c](../../outside.md)"], {"o/r": TREE})
    # case mismatch and a bogus sub-path are not_found; ../../ leaves the repo -> not a file ref
    assert (f.loc[0, "n_file_refs_found"], f.loc[0, "n_file_refs_not_found"]) == (0, 2)
    assert f.loc[0, "file_reference_match_rate"] == 0.0


def test_repository_without_tree_gives_missing_rate():
    f = features_from(["[a](docs/a.md)"], {})
    assert f.loc[0, "n_file_refs_uncheckable"] == 1 and np.isnan(f.loc[0, "file_reference_match_rate"])


def test_join_requires_every_readme(tmp_path):
    feats = pd.DataFrame({"id": [1], "file_reference_match_rate": [0.5],
                          "n_checkable_file_refs": [2], "n_file_refs_found": [1]})
    assert len(add_reference_features(pd.DataFrame({"id": [1]}), feats)) == 1
    with pytest.raises(RuntimeError):
        add_reference_features(pd.DataFrame({"id": [1, 2]}), feats)


def test_load_reference_features_checks_the_rate(tmp_path):
    good = pd.DataFrame({"id": [1, 2], "repo_full_name": ["o/r"] * 2, "n_internal_file_refs": [2, 0],
                         "n_file_refs_found": [1, 0], "n_file_refs_not_found": [1, 0],
                         "n_file_refs_uncheckable": [0, 0], "file_reference_match_rate": [0.5, np.nan]})
    good.to_csv(tmp_path / "f.csv", index=False)
    f = load_reference_features(tmp_path / "f.csv")
    assert f["n_checkable_file_refs"].tolist() == [2, 0]
    good.loc[0, "file_reference_match_rate"] = 0.9
    good.to_csv(tmp_path / "bad.csv", index=False)
    with pytest.raises(RuntimeError):
        load_reference_features(tmp_path / "bad.csv")


def test_imputer_uses_training_median_only():
    params = load_params()
    params["tfidf"]["min_df"] = 1
    train = pd.DataFrame({"content": ["# a\ntext"] * 3, "file_reference_match_rate": [0.0, 1.0, 1.0]})
    ct = transformer(FEATURE_SETS["model_a+match_rate"], tfidf(params)).fit(train)
    imputer = ct.named_transformers_["match_rate"].named_steps["simpleimputer"]
    assert imputer.statistics_.tolist() == [1.0]
    test = pd.DataFrame({"content": ["# b"], "file_reference_match_rate": [np.nan]})
    X = ct.transform(test)
    X = X.toarray() if hasattr(X, "toarray") else X
    assert np.isfinite(X).all()  # NaN was filled, not passed to the model
