"""Input validation wrapper around Model A (proposal for deployment).

The saved Phase 1 pipelines accept only Python strings: None, NaN, numbers and
bytes crash them, and empty or extreme inputs are silently scored. This wrapper
does NOT change the models. It checks the input first, then calls the saved
models unchanged, and attaches warnings the caller can show to the user.

Result dict:
    status       "ok" or "rejected"
    reason       why the input was rejected (None when ok)
    score        regressor score, clipped to 0-100
    label        "good" / "bad" from the classifier
    prob_good    classifier probability of "good"
    warnings     list of short codes (see WARNINGS)
"""
import math
from functools import lru_cache

import numpy as np
import pandas as pd

from p2common import load_split, predict_frame, threshold

MAX_CHARS = 1_000_000          # hard limit: reject larger inputs (abuse / memory)
NEAR_THRESHOLD = 5             # score points: "close call" zone around the threshold

WARNINGS = {
    "very_short": "README is shorter than almost all training READMEs",
    "very_long": "README is longer than any training README",
    "no_headings": "README has no Markdown headings",
    "mostly_non_text": "Most characters are not letters or digits",
    "control_chars": "README contains control / null characters",
    "models_disagree": "Classifier label and regressor score fall on different sides of the threshold",
    "near_threshold": "Score is within 5 points of the threshold; the label is uncertain",
    "score_clipped": "Raw regressor output was outside 0-100 and was clipped",
}


@lru_cache(maxsize=1)
def train_length_bounds():
    """1st percentile and maximum word count of the TRAINING READMEs."""
    words = load_split("train")["content"].str.split().str.len()
    return float(np.percentile(words, 1)), float(words.max())


def validate(text):
    """Return (clean_text, reason). reason is None when the input is usable."""
    if text is None:
        return None, "missing input (None)"
    if isinstance(text, float) and math.isnan(text):
        return None, "missing input (NaN)"
    if text is pd.NA or text is pd.NaT:
        return None, "missing input (pandas NA)"
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("utf-8")
        except UnicodeDecodeError:
            return None, "bytes are not valid UTF-8 text"
    if not isinstance(text, str):
        return None, f"unsupported input type: {type(text).__name__}"
    if not text.strip():
        return None, "empty README (no visible text)"
    if len(text) > MAX_CHARS:
        return None, f"README too long ({len(text):,} characters > {MAX_CHARS:,})"
    return text, None


def input_warnings(text):
    w = []
    n_words = len(text.split())
    low, high = train_length_bounds()
    if n_words < low:
        w.append("very_short")
    if n_words > high:
        w.append("very_long")
    if not any(line.lstrip().startswith("#") for line in text.splitlines()):
        w.append("no_headings")
    visible = [c for c in text if not c.isspace()]
    if visible and sum(c.isalnum() for c in visible) / len(visible) < 0.5:
        w.append("mostly_non_text")
    if any(ord(c) < 32 and c not in "\n\r\t" for c in text):
        w.append("control_chars")
    return w


def predict_readme(text):
    clean, reason = validate(text)
    if reason:
        return {"status": "rejected", "reason": reason, "score": None, "label": None,
                "prob_good": None, "warnings": []}
    p = predict_frame([clean]).iloc[0]
    thr = threshold()
    w = input_warnings(clean)
    if p.score_raw < 0 or p.score_raw > 100:
        w.append("score_clipped")
    if int(p.cls) != int(p.score >= thr):
        w.append("models_disagree")
    if abs(p.score - thr) < NEAR_THRESHOLD:
        w.append("near_threshold")
    return {"status": "ok", "reason": None, "score": round(float(p.score), 2),
            "label": "good" if p.cls == 1 else "bad",
            "prob_good": round(float(p.prob_good), 4), "warnings": w}
