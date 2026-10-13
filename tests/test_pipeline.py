"""Basic tests for the Phase 1 pipeline. Run with:  pytest -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clean_data import (clean, drop_duplicate_content, drop_duplicate_repos,  # noqa: E402
                        drop_invalid_scores, drop_missing_text, filter_readmes)
from common import PROJECT_ROOT, is_readme, load_documentation, load_params, to_label  # noqa: E402
from features import structure_features  # noqa: E402
from split_data import make_splits  # noqa: E402
from train import classification_candidates, regression_candidates  # noqa: E402

RAW_DOCS = PROJECT_ROOT / "data" / "raw" / "documentation.csv"


def make_docs():
    """A tiny fake documentation.csv."""
    return pd.DataFrame({
        "id": [1, 2, 3, 4, 5, 6, 7],
        "repo_full_name": ["a/x", "a/x", "b/y", "c/z", "d/w", "e/v", "f/u"],
        "file_name": ["README.md", "README.md", "LICENSE", "README.md", "readme.rst",
                      "README.md", "README.md"],
        "content": ["# A\ntext", "# A\ntext", "MIT", "   ", "# D\nmore", "# E\nother",
                    "# A\ntext"],
        "readme_quality_score": [50, 50, 0, 10, 70, None, 50],
        "collected_at": ["2026-01-01", "2026-01-02", "2026-01-01", "2026-01-01",
                         "2026-01-01", "2026-01-01", "2026-01-01"],
    })


# --- dataset loading -------------------------------------------------------
@pytest.mark.skipif(not RAW_DOCS.exists(), reason="raw data not present (run `dvc pull`)")
def test_load_real_documentation():
    df = load_documentation(RAW_DOCS)
    expected = {"repo_full_name", "file_name", "content", "readme_quality_score"}
    assert expected.issubset(df.columns)
    assert len(df) > 0


def test_params_file_loads():
    params = load_params()
    assert {"data", "split", "classification", "mlflow"}.issubset(params)


# --- README filtering --------------------------------------------------------
def test_is_readme():
    assert is_readme("README.md") and is_readme("readme.rst") and is_readme("docs/README")
    assert not is_readme("LICENSE") and not is_readme("CONTRIBUTING.md") and not is_readme(None)


def test_filter_readmes_drops_other_files():
    out = filter_readmes(make_docs())
    assert "LICENSE" not in set(out.file_name)
    assert len(out) == 6


# --- missing values ------------------------------------------------------------
def test_drop_missing_text_removes_blank_and_nan():
    df = pd.DataFrame({"content": ["ok", "   ", None, ""]})
    assert drop_missing_text(df)["content"].tolist() == ["ok"]


def test_drop_invalid_scores():
    df = pd.DataFrame({"readme_quality_score": [10, None, -5, 101, 100]})
    assert drop_invalid_scores(df)["readme_quality_score"].tolist() == [10, 100]


# --- duplicates --------------------------------------------------------------
def test_duplicate_repo_keeps_latest():
    df = make_docs().iloc[:2]
    out = drop_duplicate_repos(df)
    assert len(out) == 1 and out.iloc[0]["collected_at"] == "2026-01-02"


def test_duplicate_content_removed():
    df = pd.DataFrame({"content": ["same ", "same", "other"]})
    assert len(drop_duplicate_content(df)) == 2


def test_full_clean_pipeline():
    out, log = clean(make_docs())
    # LICENSE, blank text, missing score, repeated repo and repeated text are all gone.
    # a/x and f/u share identical text; the earliest-collected copy (f/u) is kept.
    assert set(out.repo_full_name) == {"d/w", "f/u"}
    assert out.repo_full_name.is_unique and out.content.is_unique
    assert log[-1]["rows"] == len(out)


# --- splitting -----------------------------------------------------------------
def test_splits_have_no_repo_or_near_duplicate_overlap():
    rng = np.random.default_rng(0)
    letters = list("abcdefghijklmnopqrstuvwxyz")
    texts = [" ".join("".join(rng.choice(letters, 6)) for _ in range(60)) for _ in range(100)]
    texts[1] = texts[0] + " extra"  # a near-duplicate pair
    df = pd.DataFrame({"repo_full_name": [f"r/{i}" for i in range(100)], "content": texts,
                       "readme_quality_score": rng.integers(0, 100, 100)})
    train, val, test, _ = make_splits(df, 0.2, 0.2, seed=1, near_dup_threshold=0.8)
    assert len(train) + len(val) + len(test) == 100
    for a, b in [(train, val), (train, test), (val, test)]:
        assert not set(a.repo_full_name) & set(b.repo_full_name)
        assert not set(a.group) & set(b.group)
    # the near-duplicate pair must end up in the same split
    for part in (train, val, test):
        assert ("r/0" in set(part.repo_full_name)) == ("r/1" in set(part.repo_full_name))


# --- features, training and prediction ----------------------------------------
def test_structure_features():
    f = structure_features("# Title\n## Install\n```bash\npip x\n```\n[link](http://x)")
    assert f["n_headings"] == 2 and f["n_code_blocks"] == 1 and f["n_links"] == 1
    assert f["has_install_section"] == 1 and f["has_license_section"] == 0
    assert structure_features("")["n_chars"] == 0


def toy_data():
    good = "# Project\n## Install\n```\npip install x\n```\n## Usage\nrun it [docs](u)\n" * 3
    bad = "tiny note"
    X = pd.Series([good + str(i) for i in range(20)] + [bad + str(i) for i in range(20)])
    scores = np.array([80] * 20 + [20] * 20)
    return X, scores


def test_every_model_trains_and_predicts():
    params = load_params()
    params["tfidf"]["min_df"] = 1
    X, scores = toy_data()
    y = to_label(scores, 50)
    for name, _, pipe in classification_candidates(params):
        pred = pipe.fit(X, y).predict(X)
        assert len(pred) == len(X) and set(pred) <= {0, 1}, name
    for name, _, pipe in regression_candidates(params):
        pred = pipe.fit(X, scores).predict(X)
        assert len(pred) == len(X) and np.isfinite(pred).all(), name


def test_saved_classifier_predicts_if_present():
    path = PROJECT_ROOT / "models" / "classifier.joblib"
    if not path.exists():
        pytest.skip("run the pipeline first")
    import joblib
    pred = joblib.load(path).predict(pd.Series(["# Hello\nSome text"]))
    assert pred[0] in (0, 1)
