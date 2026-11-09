"""Areas 3 and 4: bias checks (validation set) and threshold checks (validation only)."""
import inspect
import json

import pytest

import threshold_analysis
from bias import MIN_GROUP, run as bias_run
from p2common import MODELS_DIR, PHASE2_ROOT, PROJECT_ROOT, model_checksums
from threshold_analysis import run as threshold_run


@pytest.fixture(scope="module")
def b():
    return bias_run()["val"]


@pytest.fixture(scope="module")
def th():
    return threshold_run()


# ---------------------------------------------------------------- integrity
def test_model_files_are_unchanged_phase1_files():
    expected = json.loads((PHASE2_ROOT / "model_checksums.json").read_text())
    assert model_checksums() == expected
    lock = (PROJECT_ROOT / "dvc.lock").read_text()
    assert expected["classifier.joblib"] in lock and expected["regressor.joblib"] in lock


def test_threshold_is_61():
    assert json.loads((MODELS_DIR / "selection.json").read_text())["good_threshold"] == 61.0


# ---------------------------------------------------------------- bias (validation)
def _overall_mae(b):
    rows = b["by_length_band"]
    return sum(r["mae"] * r["n"] for r in rows) / sum(r["n"] for r in rows)


def test_no_language_group_has_much_worse_error(b):
    overall = _overall_mae(b)
    for r in b["by_language"]:
        assert r["n"] >= MIN_GROUP
        assert r["mae"] <= 2 * overall, r


def test_error_does_not_differ_significantly_by_language(b):
    assert b["kruskal_p_abs_error_by_language"] > 0.05


def test_model_error_does_not_grow_with_length(b):
    assert abs(b["length"]["spearman_words_vs_signed_error"]) < 0.2
    maes = [r["mae"] for r in b["by_length_band"]]
    assert max(maes) / min(maes) < 2


def test_label_itself_is_strongly_tied_to_length(b):
    """Documents a FACT about the data: longer READMEs get higher labels."""
    assert b["length"]["spearman_words_vs_true_score"] > 0.6


def test_no_repo_type_has_much_worse_error(b):
    maes = [r["mae"] for r in b["by_repo_type"]]
    assert max(maes) / min(maes) < 2


# ---------------------------------------------------------------- threshold (validation only)
def test_threshold_analysis_never_loads_test_set():
    src = inspect.getsource(threshold_analysis)
    assert 'load_split("test")' not in src and "load_split('test')" not in src
    assert threshold_run.__module__ == "threshold_analysis"


def test_61_is_inside_bootstrap_ci_of_train_median(th):
    lo, hi = th["train_median_stability"]["bootstrap_95ci"]
    assert lo <= 61 <= hi


def test_61_is_near_best_label_threshold_in_balanced_range(th):
    lab = th["label_sweep"]
    mid = lab[(lab["T"] >= 50) & (lab["T"] <= 70)]
    at61 = lab.loc[lab["T"] == 61, "reg_f1_macro"].item()
    assert at61 >= mid.reg_f1_macro.max() - 0.03


def test_probability_cutoff_05_is_near_best(th):
    dec = th["decision_sweep"]
    at05 = dec.loc[dec.prob_cut == 0.5, "f1_macro"].item()
    assert at05 >= dec.f1_macro.max() - 0.03
