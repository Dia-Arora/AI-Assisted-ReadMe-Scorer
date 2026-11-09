"""Area 1: input validation and edge cases for Model A.

Tests marked xfail(strict=True) are KNOWN PROBLEMS: they describe the behaviour we
want before deployment, and they currently fail. strict=True means the suite will
flag it if one of them unexpectedly starts passing.
"""
import time

import numpy as np
import pandas as pd
import pytest

from edge_cases import edge_inputs
from p2common import predict_frame
from safe_predict import MAX_CHARS, predict_readme
from samples import NEW_READMES

STRING_CASES = [(c, v) for c, cat, v in edge_inputs() if isinstance(v, str)]
NON_STRING_CASES = [(c, v) for c, cat, v in edge_inputs()
                    if not isinstance(v, str) and c != "bytes_utf8"]


# ---------------------------------------------------------------- raw saved models
@pytest.mark.parametrize("case,text", STRING_CASES, ids=[c for c, _ in STRING_CASES])
def test_raw_models_return_valid_output_for_any_string(case, text):
    p = predict_frame([text]).iloc[0]
    assert 0 <= p.prob_good <= 1
    assert p.cls in (0, 1)
    assert np.isfinite(p.score_raw)
    assert 0 <= p.score <= 100


@pytest.mark.parametrize("case,value", NON_STRING_CASES, ids=[c for c, _ in NON_STRING_CASES])
def test_raw_models_crash_on_non_string_input(case, value):
    """Documents a FACT: the saved pipelines cannot handle None/NaN/numbers/bytes/lists."""
    with pytest.raises(Exception):
        predict_frame([value])


def test_raw_models_one_missing_value_breaks_whole_batch():
    batch = ["# Tool\n\nA tool.", None, "# Other\n\nText."]
    with pytest.raises(Exception):
        predict_frame(batch)


@pytest.mark.parametrize("text", ["", "   \n\t  "])
def test_raw_models_score_empty_readme_as_bad(text):
    p = predict_frame([text]).iloc[0]
    assert p.cls == 0 and p.score < 20


def test_raw_models_handle_one_million_characters_quickly():
    text = ("word " * 200_000)[:MAX_CHARS]
    t0 = time.perf_counter()
    predict_frame([text])
    assert time.perf_counter() - t0 < 5


def test_missing_sections_lower_the_score():
    good = NEW_READMES["long_well_written"]["text"]
    no_headings = "\n".join(l for l in good.splitlines() if not l.lstrip().startswith("#"))
    s = predict_frame([good, no_headings]).score
    assert s[1] < s[0] - 10


def test_windows_line_endings_do_not_change_prediction_much():
    t = NEW_READMES["short_but_well_written"]["text"]
    s = predict_frame([t, t.replace("\n", "\r\n")]).score
    assert abs(s[0] - s[1]) < 1


# ---------------------------------------------------------------- proposed wrapper
@pytest.mark.parametrize("value,reason", [
    (None, "None"), (float("nan"), "NaN"), (pd.NA, "NA"), (12345, "int"),
    (["# a"], "list"), ({"c": "# a"}, "dict"), (b"\xff\xfe\x00", "UTF-8"),
    ("", "empty"), ("  \n\t", "empty"), ("x" * (MAX_CHARS + 1), "too long"),
])
def test_wrapper_rejects_invalid_input_with_clear_reason(value, reason):
    r = predict_readme(value)
    assert r["status"] == "rejected"
    assert reason.lower() in r["reason"].lower()
    assert r["score"] is None and r["label"] is None


def test_wrapper_decodes_utf8_bytes():
    t = NEW_READMES["short_but_well_written"]["text"]
    assert predict_readme(t.encode("utf-8"))["score"] == predict_readme(t)["score"]


@pytest.mark.parametrize("case,text", STRING_CASES, ids=[c for c, _ in STRING_CASES])
def test_wrapper_never_crashes_on_strings(case, text):
    r = predict_readme(text)
    assert r["status"] in ("ok", "rejected")


@pytest.mark.parametrize("text,warning", [
    ("hello", "very_short"),
    ("# Tool\x00\n\ntext here", "control_chars"),
    ("plain text with no headings at all " * 20, "no_headings"),
    ("🚀✨🔥 " * 100, "mostly_non_text"),
])
def test_wrapper_flags_suspicious_input(text, warning):
    assert warning in predict_readme(text)["warnings"]


def test_wrapper_output_matches_raw_models():
    t = NEW_READMES["long_well_written"]["text"]
    r, p = predict_readme(t), predict_frame([t]).iloc[0]
    assert r["score"] == round(float(p.score), 2)
    assert r["label"] == ("good" if p.cls == 1 else "bad")


# ---------------------------------------------------------------- known problems
@pytest.mark.xfail(strict=True, reason="KNOWN RISK: model rewards structure; filler text with "
                                        "headings/code/lists is rated good")
def test_structured_nonsense_is_not_rated_good():
    p = predict_frame([NEW_READMES["structured_nonsense"]["text"]]).iloc[0]
    assert p.cls == 0 and p.score < 61


@pytest.mark.xfail(strict=True, reason="KNOWN LIMITATION: short but complete READMEs score low "
                                        "(label is driven by length)")
def test_short_well_written_readme_is_rated_good():
    p = predict_frame([NEW_READMES["short_but_well_written"]["text"]]).iloc[0]
    assert p.score >= 50


@pytest.mark.xfail(strict=True, reason="KNOWN RISK: a 1M-character random-word input is "
                                        "classified good while the regressor says ~29")
def test_huge_random_text_is_not_classified_good():
    text = " ".join(np.random.default_rng(0).choice(["data", "the", "run"], 300_000))[:MAX_CHARS]
    assert predict_frame([text]).iloc[0].cls == 0
