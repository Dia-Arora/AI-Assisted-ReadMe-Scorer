"""Tests for round-2 additions: LightGBM, metrics, timing/selection, prediction shapes."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from analyze import feature_names, model_importance, structure_permutation  # noqa: E402
from common import load_params, to_label  # noqa: E402
from features import StructureFeatures  # noqa: E402
from lgbm import LIGHTGBM_ERROR, lightgbm_available  # noqa: E402
from train import (COMPLEXITY, classification_candidates, classification_metrics,  # noqa: E402
                   lightgbm_candidates, regression_candidates, regression_metrics,
                   select_model)

needs_lgbm = pytest.mark.skipif(not lightgbm_available(),
                                reason=f"LightGBM not loadable: {LIGHTGBM_ERROR}")


def toy_data(n=40):
    good = "# Project\n## Install\n```\npip install x\n```\n## Usage\nrun it [docs](u)\n" * 3
    bad = "tiny note about nothing"
    X = pd.Series([good + f" v{i}" for i in range(n // 2)] + [bad + f" v{i}" for i in range(n // 2)])
    scores = np.array([80 + i % 10 for i in range(n // 2)] + [20 + i % 10 for i in range(n // 2)])
    return X, scores


def small_params():
    params = load_params()
    params["tfidf"]["min_df"] = 1
    return params


# --- LightGBM integration ------------------------------------------------------
@needs_lgbm
def test_lightgbm_candidates_built_for_both_tasks():
    params = small_params()
    names_c = [n for n, _, _ in classification_candidates(params)]
    names_r = [n for n, _, _ in regression_candidates(params)]
    g = params["lightgbm"]
    expected = len(g["num_leaves"]) * len(g["learning_rate"]) + len(g["learning_rate"])
    for names in (names_c, names_r):
        assert sum("lightgbm" in n for n in names) == expected
        assert {"structure_lightgbm", "tfidf_structure_lightgbm"} <= set(names)


@needs_lgbm
def test_lightgbm_fits_and_prediction_shapes():
    from lgbm import LGBMClassifier, LGBMRegressor
    params = small_params()
    X, scores = toy_data()
    y = to_label(scores, 50)
    for _, _, pipe in lightgbm_candidates(params, LGBMClassifier):
        pred = pipe.fit(X, y).predict(X)
        assert pred.shape == (len(X),) and set(pred) <= {0, 1}
        assert pipe.predict_proba(X).shape == (len(X), 2)
    for _, _, pipe in lightgbm_candidates(params, LGBMRegressor):
        pred = pipe.fit(X, scores).predict(X)
        assert pred.shape == (len(X),) and np.isfinite(pred).all()


@needs_lgbm
def test_lightgbm_is_reproducible():
    from lgbm import LGBMRegressor
    X, scores = toy_data()
    _, _, pipe_a = lightgbm_candidates(small_params(), LGBMRegressor)[0]
    _, _, pipe_b = lightgbm_candidates(small_params(), LGBMRegressor)[0]
    assert np.array_equal(pipe_a.fit(X, scores).predict(X), pipe_b.fit(X, scores).predict(X))


def test_every_candidate_has_a_complexity_rank():
    params = small_params()
    for name, _, _ in classification_candidates(params) + regression_candidates(params):
        assert name in COMPLEXITY


# --- metric calculation ------------------------------------------------------
def test_classification_metrics_known_values():
    m = classification_metrics([0, 0, 1, 1], [0, 1, 1, 1])
    assert m["accuracy"] == pytest.approx(0.75)
    # class 0: P=1, R=0.5 ; class 1: P=2/3, R=1
    assert m["precision_macro"] == pytest.approx((1 + 2 / 3) / 2)
    assert m["recall_macro"] == pytest.approx(0.75)
    assert m["f1_macro"] == pytest.approx((2 / 3 + 0.8) / 2)


def test_regression_metrics_known_values_and_clipping():
    m = regression_metrics(np.array([10, 20, 30]), np.array([12, 18, 30]))
    assert m["mae"] == pytest.approx(4 / 3)
    assert m["rmse"] == pytest.approx(np.sqrt(8 / 3))
    # predictions outside 0-100 are clipped before scoring
    assert regression_metrics(np.array([100.0, 0.0]), np.array([150.0, -20.0]))["mae"] == 0


# --- model selection --------------------------------------------------------------
def make_table(rows):
    return pd.DataFrame(rows, columns=["algorithm", "params", "complexity_rank", "val_score"])


def test_selection_prefers_simpler_model_within_tolerance():
    t = make_table([("big", "{}", 5, 0.900), ("small", "{}", 2, 0.895), ("worst", "{}", 0, 0.5)])
    chosen, why = select_model(t, "val_score", True, tolerance=0.01)
    assert chosen.algorithm == "small" and "simplest" in why


def test_selection_keeps_best_when_others_are_far():
    t = make_table([("big", "{}", 5, 0.95), ("small", "{}", 2, 0.80)])
    assert select_model(t, "val_score", True, tolerance=0.01)[0].algorithm == "big"


def test_selection_lower_is_better_for_mae():
    t = make_table([("a", "{}", 3, 4.0), ("b", "{}", 3, 3.3), ("c", "{}", 1, 3.35)])
    assert select_model(t, "val_score", False, tolerance=0.1)[0].algorithm == "c"
    assert select_model(t, "val_score", False, tolerance=0.01)[0].algorithm == "b"


# --- feature importance helpers ------------------------------------------------
def test_importance_names_match_columns():
    params = small_params()
    X, scores = toy_data()
    y = to_label(scores, 50)
    pipe = dict((n, p) for n, _, p in classification_candidates(params))["tfidf_structure_logreg"]
    pipe.fit(X, y)
    names = feature_names(pipe.named_steps["features"])
    assert len(names) == pipe.named_steps["features"].transform(X).shape[1]
    imp = model_importance(pipe)
    assert len(imp) == len(names) and imp.feature.str.startswith("structure").sum() == 14
    perm, base = structure_permutation(pipe, X, y, lambda a, b: (a == b).mean(), True, seed=0,
                                       repeats=2)
    assert len(perm) == len(StructureFeatures().get_feature_names_out()) and 0 <= base <= 1
