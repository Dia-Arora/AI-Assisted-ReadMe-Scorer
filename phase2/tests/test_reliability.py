"""Area 2: prediction reliability on the VALIDATION set.

Tolerances (our choice, stated in the report): an "unusually large" change is more
than 10 score points, about 3x the validation MAE (3.30). Small edits should keep
95% of changes within 5 points and never flip a README that is more than 10 points
from the threshold.
"""
import numpy as np
import pytest

from p2common import load_split, predict_frame
from reliability import consistency, perturbation_results, summarise_perturbations


@pytest.fixture(scope="module")
def pert():
    return summarise_perturbations(perturbation_results()).set_index("perturbation")


@pytest.fixture(scope="module")
def cons():
    return consistency("val")


TRIVIAL = ["trailing_whitespace", "windows_line_endings", "extra_blank_lines",
           "lowercase_all", "typos_2pct_words", "drop_one_text_line"]
STRUCTURAL = ["drop_one_heading_line", "add_one_short_section"]


@pytest.mark.parametrize("name", TRIVIAL + STRUCTURAL)
def test_small_edits_cause_small_changes(pert, name):
    r = pert.loc[name]
    assert r.p95_abs_delta <= 5
    assert r.max_abs_delta <= 10


@pytest.mark.parametrize("name", TRIVIAL + STRUCTURAL)
def test_small_edits_never_flip_clear_cases(pert, name):
    assert pert.loc[name].flip_rate_far_from_threshold == 0


@pytest.mark.parametrize("name", TRIVIAL)
def test_trivial_edits_rarely_flip_class(pert, name):
    assert pert.loc[name].class_flip_rate <= 0.03


@pytest.mark.xfail(strict=True, reason="KNOWN RISK: pasting the README twice raises the score "
                                        "by ~7 points on average (length is rewarded)")
def test_duplicating_readme_does_not_inflate_score(pert):
    assert pert.loc["duplicate_whole_readme"].mean_delta < 3


@pytest.mark.xfail(strict=True, reason="KNOWN RISK: appending filler sections raises the score "
                                        "by ~10 points and flips ~22% of labels")
def test_filler_sections_do_not_inflate_score(pert):
    assert pert.loc["append_5_filler_sections"].mean_delta < 3


def test_predictions_are_deterministic(cons):
    assert cons["deterministic_repeat_identical"]
    assert cons["batch_vs_single_max_score_diff"] == 0


def test_raw_regressor_stays_inside_0_100_on_validation(cons):
    assert 0 <= cons["raw_regressor_min"] and cons["raw_regressor_max"] <= 100


def test_classifier_probability_ranks_well(cons):
    assert cons["classifier_roc_auc"] >= 0.9
    assert cons["brier_score"] <= 0.1


def test_classifier_and_regressor_scores_are_strongly_related(cons):
    assert cons["spearman_prob_vs_regressor_score"] >= 0.9


def test_most_disagreements_are_close_calls(cons):
    assert cons["disagreements_within_5_points_of_threshold"] >= 0.75 * cons["n_disagreements"]


@pytest.mark.xfail(strict=True, reason="KNOWN ISSUE: classifier and regressor>=61 disagree on "
                                        "~10% of validation READMEs")
def test_classifier_agrees_with_regressor_at_threshold(cons):
    assert cons["agreement_classifier_vs_regressor_at_threshold"] >= 0.95


def test_regressor_tracks_label_on_validation():
    val = load_split("val")
    p = predict_frame(val.content)
    assert np.mean(np.abs(p.score - val.readme_quality_score)) < 4.5
