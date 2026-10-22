"""Tests for Model B: metadata join, preprocessing, leakage guards and pipelines."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from common import PROJECT_ROOT, load_params  # noqa: E402
from lgbm import LIGHTGBM_ERROR, lightgbm_available  # noqa: E402
from metadata import (MISSING_CATEGORY, check_no_forbidden, constant_columns,  # noqa: E402
                      join_metadata, metadata_transformer)
from train import text_plus_structure  # noqa: E402
from train_metadata import (build_pipeline, combinations_to_try, load_joined,  # noqa: E402
                            select_model_b)

needs_lgbm = pytest.mark.skipif(not lightgbm_available(),
                                reason=f"LightGBM not loadable: {LIGHTGBM_ERROR}")

GOOD = "# Project\n## Install\n```\npip install x\n```\n## Usage\nrun it [docs](u)\n" * 3
BAD = "tiny note about nothing"


def small_params():
    params = load_params()
    params["tfidf"]["min_df"] = 1
    return params


def toy_split(n=40):
    half = n // 2
    return pd.DataFrame({
        "id": range(n),
        "repo_full_name": [f"o/r{i}" for i in range(n)],
        "content": [GOOD + f" v{i}" for i in range(half)] + [BAD + f" v{i}" for i in range(half)],
        "readme_quality_score": [80 + i % 10 for i in range(half)] + [20 + i % 10 for i in range(half)],
        "stars": 1, "language": "x",  # stale copies from cleaning; join must replace them
    })


def toy_repos(n=40):
    return pd.DataFrame({
        "full_name": [f"o/r{i}" for i in range(n)],
        "stars": np.arange(n) * 100, "forks": np.arange(n) * 10, "archived": False,
        "license": ["MIT License" if i % 3 else None for i in range(n)],
        "language": ["Python" if i % 2 else "Go" for i in range(n)], "has_readme": True,
    })


def toy_docs(n=40):
    return pd.DataFrame({"id": range(n), "file_size": np.arange(n) + 500})


# --- join -----------------------------------------------------------------------
def test_join_keeps_rows_and_matches_every_key():
    joined, checks = join_metadata(toy_split(), toy_repos(), toy_docs())
    assert checks["rows_before"] == checks["rows_after"] == 40
    assert checks["repo_key_matched"] == 40 and checks["repo_key_unmatched"] == 0
    assert checks["file_size_matched"] == 40
    assert (joined["stars"] == np.arange(40) * 100).all()  # value from repositories.csv
    assert checks["missing_values"]["license"] == 14


def test_join_fills_missing_categories():
    joined, _ = join_metadata(toy_split(), toy_repos(), toy_docs())
    assert joined["license"].isna().sum() == 0
    assert (joined["license"] == MISSING_CATEGORY).sum() == 14


def test_join_reports_unmatched_keys():
    repos = toy_repos().iloc[:30]
    joined, checks = join_metadata(toy_split(), repos, toy_docs())
    assert checks["repo_key_unmatched"] == 10 and len(joined) == 40


def test_join_rejects_duplicate_repository_rows():
    repos = pd.concat([toy_repos(), toy_repos().iloc[:1]])
    with pytest.raises(pd.errors.MergeError):
        join_metadata(toy_split(), repos, toy_docs())


def test_real_join_preserves_existing_split():
    params = load_params()
    if not (PROJECT_ROOT / params["data"]["processed_dir"] / "train.csv").exists():
        pytest.skip("processed data not present (run dvc pull / dvc repro)")
    splits, checks = load_joined(params)
    for name in ["train", "val", "test"]:
        assert checks[name]["rows_before"] == checks[name]["rows_after"]
        assert checks[name]["repo_key_unmatched"] == 0
    ids = [set(splits[s]["id"]) for s in ["train", "val", "test"]]
    assert not (ids[0] & ids[1] or ids[0] & ids[2] or ids[1] & ids[2])
    repos = [set(splits[s]["repo_full_name"]) for s in ["train", "val", "test"]]
    assert not (repos[0] & repos[1] or repos[0] & repos[2] or repos[1] & repos[2])


# --- leakage guards ---------------------------------------------------------------
@pytest.mark.parametrize("col", ["readme_quality_score", "repo_full_name", "id", "full_name"])
def test_target_and_identifiers_are_rejected(col):
    with pytest.raises(ValueError):
        check_no_forbidden(["stars", col])
    with pytest.raises(ValueError):
        metadata_transformer([col], small_params())


def test_constant_columns_detected():
    joined, _ = join_metadata(toy_split(), toy_repos(), toy_docs())
    assert constant_columns(joined, ["archived", "stars", "license"]) == ["archived"]


# --- preprocessing ----------------------------------------------------------------
def test_empty_metadata_reproduces_model_a_features():
    params = small_params()
    joined, _ = join_metadata(toy_split(), toy_repos(), toy_docs())
    a = text_plus_structure(params).fit_transform(joined["content"]).toarray()
    b = metadata_transformer([], params).fit_transform(joined[["content"]]).toarray()
    np.testing.assert_allclose(a, b)


def test_preprocessing_learns_from_training_rows_only():
    params = small_params()
    joined, _ = join_metadata(toy_split(), toy_repos(), toy_docs())
    train, other = joined.iloc[:30], joined.iloc[30:].copy()
    ct = metadata_transformer(["stars", "language"], params).fit(train[["content", "stars", "language"]])
    scaler = ct.named_transformers_["numeric"][-1]
    assert scaler.mean_[0] == pytest.approx(np.log1p(train["stars"]).mean())
    other["language"] = "NeverSeenLanguage"  # unseen category must not crash
    out = ct.transform(other[["content", "stars", "language"]])
    assert out.shape[0] == len(other) and out.shape[1] == ct.transform(train[["content", "stars", "language"]]).shape[1]


# --- pipelines + selection --------------------------------------------------------
@pytest.mark.parametrize("task,algo,hp", [
    ("classification", "tfidf_structure_logreg", {"C": 1.0}),
    ("regression", "tfidf_structure_ridge", {"alpha": 1.0}),
    pytest.param("regression", "tfidf_structure_lightgbm",
                 {"num_leaves": 7, "learning_rate": 0.1, "n_estimators": 20}, marks=needs_lgbm),
])
def test_model_b_pipeline_fits_and_predicts(task, algo, hp):
    params = small_params()
    joined, _ = join_metadata(toy_split(), toy_repos(), toy_docs())
    cols = ["stars", "license"]
    y = joined.readme_quality_score if task == "regression" else (joined.readme_quality_score >= 50).astype(int)
    pipe = build_pipeline(task, cols, {task: {"algorithm": algo, "params": hp}}, params)
    pipe.fit(joined[["content"] + cols], y)
    pred = pipe.predict(joined[["content"] + cols])
    assert pred.shape == (len(joined),)


def test_combinations_only_from_helpful_features():
    assert combinations_to_try([]) == [] and combinations_to_try(["stars"]) == []
    assert combinations_to_try(["stars", "forks"]) == [["stars", "forks"]]
    assert combinations_to_try(["a", "b", "c"]) == [["a", "b"], ["a", "b", "c"]]


def row(name, n, f1):
    return {"experiment": name, "n_metadata_features": n, "val_f1_macro": f1}


def test_model_b_selection_prefers_fewer_features_and_flags_noise():
    base = row("model_a", 0, 0.80)
    rows = [base, row("a", 1, 0.805), row("a+b", 2, 0.81)]
    chosen, improves, _ = select_model_b(rows, base, "val_f1_macro", True, 0.01)
    assert chosen["experiment"] == "a" and improves is False


def test_model_b_selection_reports_real_improvement():
    base = row("model_a", 0, 0.80)
    rows = [base, row("a", 1, 0.85), row("b", 1, 0.79)]
    chosen, improves, _ = select_model_b(rows, base, "val_f1_macro", True, 0.01)
    assert chosen["experiment"] == "a" and improves is True
