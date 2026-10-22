"""Tests for the extra README-level features and their experiment pipeline."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from common import load_params  # noqa: E402
from lgbm import LIGHTGBM_ERROR, lightgbm_available  # noqa: E402
from readme_features import (FEATURE_GROUPS, ExtraTextFeatures, features_for,  # noqa: E402
                             readme_transformer, text_features)
from train import text_plus_structure, tfidf  # noqa: E402
from train_readme_features import INPUTS, add_file_size, build_pipeline  # noqa: E402

needs_lgbm = pytest.mark.skipif(not lightgbm_available(),
                                reason=f"LightGBM not loadable: {LIGHTGBM_ERROR}")

README = """# My Tool

[![build](https://img.shields.io/badge/build-passing-green.svg)](https://ci.example.com)

## Table of Contents
- [Install](#install)
- [Examples](#examples)

My tool converts files. It is fast and simple to use for everyone.

It also has a second paragraph with a few more words in it.

## Install
Run `pip install mytool` first. See [the docs](docs/README.md) or https://example.com/help.

## Examples
```
mytool convert a.txt
```

| option | meaning |
|---|---|
| -v | verbose |

Broken: [todo]() and [later](#).
"""


def small_params():
    params = load_params()
    params["tfidf"]["min_df"] = 1
    return params


def test_text_features_counts():
    f = text_features(README)
    assert f["n_paragraphs"] == 4              # headings, lists, code and table are not prose
    assert f["n_external_links"] == 1          # https://ci.example.com (badge image excluded)
    assert f["n_relative_links"] == 1          # docs/README.md
    assert f["n_anchor_links"] == 2            # #install, #examples
    assert f["n_empty_links"] == 2             # () and (#)
    assert f["n_bare_urls"] == 1               # https://example.com/help
    assert f["has_examples_section"] == 1 and f["has_toc"] == 1
    assert f["n_badges"] == 1 and f["n_tables"] == 1
    assert f["n_inline_code"] == 1             # `pip install mytool`, not the ``` block
    assert f["has_title"] == 1 and f["max_heading_depth"] == 2
    assert 0 < f["code_char_share"] < 1 and f["non_ascii_share"] == 0
    assert f["mean_sentence_words"] > 0 and f["mean_word_chars"] > 0


def test_text_features_empty_and_missing():
    for text in ["", None, "   "]:
        f = text_features(text)
        assert all(np.isfinite(v) for v in f.values())
        assert f["n_paragraphs"] == 0 and f["flesch_reading_ease"] == 0


def test_feature_groups_cover_all_features():
    names = [f for fs in FEATURE_GROUPS.values() for f in fs]
    assert len(names) == len(set(names))
    assert set(names) - {"file_size"} == set(text_features("x").keys())
    assert features_for([]) == []
    with pytest.raises(ValueError):
        features_for(["not_a_group"])


def test_extra_transformer_shape_and_logs_counts():
    X = ExtraTextFeatures(("n_badges", "non_ascii_share")).fit_transform(pd.Series([README, ""]))
    assert X.shape == (2, 2)
    assert X[0, 0] == pytest.approx(np.log1p(1))     # count -> log1p
    assert X[0, 1] == 0.0                            # ratio passed through


def test_no_group_reproduces_model_a_features():
    params = small_params()
    df = pd.DataFrame({"content": [README, "short text", README + " more"], "file_size": [1, 2, 3]})
    a = text_plus_structure(params).fit_transform(df["content"]).toarray()
    b = readme_transformer([], tfidf(params)).fit_transform(df[INPUTS])
    b = b.toarray() if hasattr(b, "toarray") else b
    assert np.allclose(a, b)


def test_inputs_exclude_target_and_identifiers():
    assert set(INPUTS) == {"content", "file_size"}
    df = pd.DataFrame({"content": [README, "x"], "file_size": [10, 20],
                       "readme_quality_score": [90, 10], "repo_full_name": ["a/b", "c/d"]})
    ct = readme_transformer(list(FEATURE_GROUPS), tfidf(small_params())).fit(df[INPUTS])
    names = ct.get_feature_names_out()
    assert not any("score" in n or "repo" in n for n in names)


def test_add_file_size_keeps_rows():
    split = pd.DataFrame({"id": [1, 2], "content": ["a", "b"]})
    docs = pd.DataFrame({"id": [1, 2, 3], "file_size": [5, 6, 7]})
    out = add_file_size(split, docs)
    assert len(out) == 2 and out.file_size.tolist() == [5, 6]
    with pytest.raises(RuntimeError):
        add_file_size(pd.DataFrame({"id": [9], "content": ["z"]}), docs)


def toy_data(n=30):
    half = n // 2
    return pd.DataFrame({
        "content": [README + f" v{i}" for i in range(half)] + [f"tiny note {i}" for i in range(half)],
        "file_size": [1000 + i for i in range(half)] + [10 + i for i in range(half)],
        "score": [80 + i % 10 for i in range(half)] + [20 + i % 10 for i in range(half)],
    })


@pytest.mark.parametrize("groups", [[], ["paragraphs"], ["file_size", "readability"]])
def test_logreg_pipeline_predicts(groups):
    df, params = toy_data(), small_params()
    sel = {"classification": {"algorithm": "tfidf_structure_logreg", "params": {"C": 1.0}}}
    pipe = build_pipeline("classification", groups, sel, params)
    pipe.fit(df[INPUTS], (df.score >= 50).astype(int))
    assert pipe.predict(df[INPUTS]).shape == (len(df),)


@needs_lgbm
def test_lightgbm_regression_pipeline_predicts():
    df, params = toy_data(), small_params()
    sel = {"regression": {"algorithm": "tfidf_structure_lightgbm",
                          "params": {"num_leaves": 7, "learning_rate": 0.1, "n_estimators": 20}}}
    pipe = build_pipeline("regression", ["formatting"], sel, params)
    pipe.fit(df[INPUTS], df.score)
    pred = pipe.predict(df[INPUTS])
    assert pred.shape == (len(df),) and np.isfinite(pred).all()
