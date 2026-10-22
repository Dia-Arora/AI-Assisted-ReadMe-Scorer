"""Tests for the repository metadata experiment: join, duplicates, missing values,
derived features, preprocessing, leakage checks and pipelines."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from common import PROJECT_ROOT, load_params  # noqa: E402
from lgbm import LIGHTGBM_ERROR, lightgbm_available  # noqa: E402
from metadata import MISSING_CATEGORY, metadata_transformer  # noqa: E402
from repo_metadata import (derive_features, feature_groups,  # noqa: E402
                           join_repository_metadata, leakage_checks,
                           repo_metadata_transformer)
from train_repo_metadata import (build_pipeline, experiments_to_run,  # noqa: E402
                                 group_permutation_importance, load_joined)

needs_lgbm = pytest.mark.skipif(not lightgbm_available(),
                                reason=f"LightGBM not loadable: {LIGHTGBM_ERROR}")

GOOD = "# Project\n## Install\n```\npip install x\n```\n## Usage\nrun it [docs](u)\n" * 3
BAD = "tiny note about nothing"
N = 40


def small_params():
    params = load_params()
    params["tfidf"]["min_df"] = 1
    return params


def toy_split(n=N):
    half = n // 2
    return pd.DataFrame({
        "id": range(n),
        "repo_full_name": [f"o/r{i // 2}" for i in range(n)],  # two READMEs per repo
        "content": [GOOD + f" v{i}" for i in range(half)] + [BAD + f" v{i}" for i in range(half)],
        "readme_quality_score": [80 + i % 10 for i in range(half)] + [20 + i % 10 for i in range(half)],
        "stars": 1, "language": "x",
    })


def toy_repos(n=N // 2):
    return pd.DataFrame({
        "full_name": [f"o/r{i}" for i in range(n)],
        "stars": np.arange(n) * 100, "forks": np.arange(n) * 10, "archived": False,
        "license": ["MIT License" if i % 3 else None for i in range(n)],
        "language": ["Python" if i % 2 else "Go" for i in range(n)], "has_readme": True,
        "created_at": "2020-01-01T00:00:00Z",
        "updated_at": ["2026-06-26T00:00:00Z" if i % 2 else "2026-06-17T00:00:00Z" for i in range(n)],
        "topics": ["a,b,c" if i % 2 else None for i in range(n)],
        "description": ["A tool" if i % 4 else "" for i in range(n)],
        "collected_at": "2026-06-27 00:00:00.000001",
    })


def toy_docs(n=N):
    return pd.DataFrame({"id": range(n), "file_size": np.arange(n) + 500})


def joined():
    return join_repository_metadata(toy_split(), toy_repos(), toy_docs())


# --- join, duplicates, missing values ---------------------------------------------
def test_join_keeps_one_row_per_readme():
    df, checks = joined()
    assert checks["rows_before"] == checks["rows_after_derived"] == N
    assert checks["duplicate_readme_ids"] == 0 and checks["repo_key_unmatched"] == 0
    assert (df["stars"].to_numpy() == np.repeat(np.arange(N // 2) * 100, 2)).all()


def test_duplicate_repository_rows_are_rejected():
    repos = pd.concat([toy_repos(), toy_repos().iloc[:1]])
    with pytest.raises(pd.errors.MergeError):
        join_repository_metadata(toy_split(), repos, toy_docs())


def test_unmatched_repositories_are_counted_not_dropped():
    df, checks = join_repository_metadata(toy_split(), toy_repos().iloc[:15], toy_docs())
    assert len(df) == N and checks["repo_key_unmatched"] == 10
    assert checks["missing_values"]["stars"] == 10 and checks["missing_values"]["n_topics"] == 10


def test_missing_metadata_is_handled():
    df, checks = joined()
    assert checks["missing_values"]["license"] == 14
    assert (df["license"] == MISSING_CATEGORY).sum() == 14
    # unmatched repos leave NaN numbers; the pipeline imputes them with the train median
    df2, _ = join_repository_metadata(toy_split(), toy_repos().iloc[:15], toy_docs())
    cols = ["stars", "n_topics", "license"]
    out = repo_metadata_transformer(cols, small_params()).fit_transform(df2[["content"] + cols])
    assert np.isfinite(out.toarray()).all()


def test_derived_features():
    d = derive_features(toy_repos())
    assert d.loc[1, "n_topics"] == 3 and d.loc[0, "n_topics"] == 0
    assert d.loc[1, "days_since_update"] == pytest.approx(1, abs=1e-3)
    assert d.loc[0, "days_since_update"] == pytest.approx(10, abs=1e-3)
    assert d.loc[0, "repo_age_days"] > 2000
    assert d.loc[0, "has_description"] == 0 and d.loc[1, "has_description"] == 1


def test_real_join_has_no_duplicates_and_keeps_split():
    params = load_params()
    if not (PROJECT_ROOT / params["data"]["processed_dir"] / "train.csv").exists():
        pytest.skip("processed data not present (run dvc pull / dvc repro)")
    splits, checks = load_joined(params)
    for s in ["train", "val", "test"]:
        assert checks[s]["rows_before"] == checks[s]["rows_after_derived"]
        assert checks[s]["duplicate_readme_ids"] == 0 and checks[s]["repo_key_unmatched"] == 0
    repos = [set(splits[s]["repo_full_name"]) for s in ["train", "val", "test"]]
    assert not (repos[0] & repos[1] or repos[0] & repos[2] or repos[1] & repos[2])


# --- leakage ----------------------------------------------------------------------
@pytest.mark.parametrize("col", ["readme_quality_score", "repo_full_name", "id", "full_name",
                                 "repo_url", "created_at", "topics", "description"])
def test_identifiers_target_and_raw_fields_are_rejected(col):
    with pytest.raises(ValueError):
        repo_metadata_transformer([col], small_params())
    with pytest.raises(ValueError):
        leakage_checks(joined()[0], ["stars", col])


def test_file_size_is_not_allowed():
    with pytest.raises(ValueError):
        leakage_checks(joined()[0], ["file_size"])
    with pytest.raises(ValueError):
        repo_metadata_transformer(["file_size"], small_params())


def test_leakage_check_flags_a_copy_of_the_target():
    df = joined()[0]
    df["stars"] = df["readme_quality_score"] * 3  # a feature that copies the score
    assert leakage_checks(df, ["stars", "forks"])["flagged_as_possible_leak"] == ["stars"]


# --- preprocessing ----------------------------------------------------------------
def test_same_features_as_model_b_for_shared_columns():
    params, (df, _) = small_params(), joined()
    cols = ["stars", "forks", "license", "language"]
    a = metadata_transformer(cols, params).fit_transform(df[["content"] + cols]).toarray()
    b = repo_metadata_transformer(cols, params).fit_transform(df[["content"] + cols]).toarray()
    np.testing.assert_allclose(a, b)


def test_preprocessing_learns_from_training_rows_only():
    df = joined()[0]
    train, other = df.iloc[:30], df.iloc[30:].copy()
    cols = ["repo_age_days", "has_description", "language"]
    ct = repo_metadata_transformer(cols, small_params()).fit(train[["content"] + cols])
    assert ct.named_transformers_["numeric"][-1].mean_[0] == pytest.approx(
        np.log1p(train["repo_age_days"]).mean())
    other["language"] = "NeverSeen"
    assert ct.transform(other[["content"] + cols]).shape[1] == \
        ct.transform(train[["content"] + cols]).shape[1]


def test_feature_groups_cover_every_column():
    df = joined()[0]
    cols = ["stars", "license", "n_topics"]
    ct = repo_metadata_transformer(cols, small_params()).fit(df[["content"] + cols])
    names = ct.get_feature_names_out()
    groups = feature_groups(names, cols)
    assert set(groups) == {"README words (TF-IDF)", "README structure", *cols}
    assert sorted(j for idx in groups.values() for j in idx) == list(range(len(names)))
    assert len(groups["README structure"]) == 14


# --- experiments + pipelines ------------------------------------------------------
def test_combinations_are_deduplicated_and_limited_to_usable():
    usable = ["stars", "forks", "language"]
    combos = {"pop": ["stars", "forks"], "x": ["language", "archived"]}
    runs = experiments_to_run(usable, combos, helpful=["forks", "stars"])
    assert runs == [["stars", "forks"], ["stars", "forks", "language"]]


@pytest.mark.parametrize("task,algo,hp", [
    ("classification", "tfidf_structure_logreg", {"C": 1.0}),
    ("regression", "tfidf_structure_ridge", {"alpha": 1.0}),
    pytest.param("regression", "tfidf_structure_lightgbm",
                 {"num_leaves": 7, "learning_rate": 0.1, "n_estimators": 20}, marks=needs_lgbm),
])
def test_pipeline_fits_predicts_and_importance_runs(task, algo, hp):
    df = joined()[0]
    cols = ["stars", "days_since_update", "license"]
    y = df.readme_quality_score if task == "regression" else (df.readme_quality_score >= 50).astype(int)
    pipe = build_pipeline(task, cols, {task: {"algorithm": algo, "params": hp}}, small_params())
    pipe.fit(df[["content"] + cols], y)
    assert pipe.predict(df[["content"] + cols]).shape == (len(df),)
    imp = group_permutation_importance(pipe, task, cols, df[["content"] + cols],
                                       np.asarray(y), seed=0, label="t", n_repeats=2)
    assert set(imp.group) == {"README words (TF-IDF)", "README structure", *cols,
                              "all repository metadata"}
