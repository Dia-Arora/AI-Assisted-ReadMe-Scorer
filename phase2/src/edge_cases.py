"""Area 1: input validation and edge cases.

Runs the RAW saved models (no wrapper) on unusual inputs and records whether
they crash, how long they take, and what they predict. Then runs the same
inputs through the proposed safe_predict wrapper.
"""
import time

import numpy as np
import pandas as pd

from p2common import load_split, predict_frame
from safe_predict import predict_readme
from samples import LONG_GOOD, SHORT_GOOD


def strip_headings(text):
    """Remove every Markdown heading line (simulates missing sections)."""
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))


def edge_inputs():
    """(case_id, category, value). Values are built deterministically."""
    val = load_split("val")
    longest_val = val.loc[val.content.str.len().idxmax(), "content"]
    rng = np.random.default_rng(0)
    vocab = ["install", "usage", "data", "model", "the", "run", "file", "api", "config"]
    return [
        ("empty_string", "empty", ""),
        ("whitespace_only", "empty", "   \n\t\n  "),
        ("newlines_only", "empty", "\n" * 500),
        ("one_word", "very_short", "hello"),
        ("title_only", "very_short", "# MyProject"),
        ("one_sentence", "very_short", "# tool\nA tool that converts CSV to JSON."),
        ("long_real_x20", "very_long", longest_val * 20),
        ("random_words_1M_chars", "very_long",
         " ".join(rng.choice(vocab, size=160_000))[:1_000_000]),
        ("single_char_500k", "very_long", "a" * 500_000),
        ("good_readme_no_headings", "missing_sections", strip_headings(LONG_GOOD)),
        ("good_readme_no_install_usage", "missing_sections",
         LONG_GOOD.split("## Installation")[0] + LONG_GOOD.split("## Dashboard")[1]),
        ("short_readme_no_code", "missing_sections", SHORT_GOOD.split("```")[0]),
        ("emoji_heavy", "special_chars", "# 🚀 Rocket 🚀\n\n" + "✨🔥💯 " * 200),
        ("html_only", "special_chars",
         "<div align='center'><h1>Tool</h1><img src='logo.png'><p>A tool.</p></div>" * 10),
        ("cjk_text", "special_chars", "# 项目\n\n这是一个用于处理数据的工具。" * 20),
        ("rtl_arabic", "special_chars", "# مشروع\n\nهذه أداة لمعالجة البيانات." * 20),
        ("null_and_control_chars", "special_chars", "# Tool\x00\x01\x02\n\nText\x0b here"),
        ("unclosed_code_fence", "unusual_formatting", "# Tool\n\n```python\nprint(1)\n" * 5),
        ("windows_line_endings", "unusual_formatting", SHORT_GOOD.replace("\n", "\r\n")),
        ("only_symbols", "unusual_formatting", "#$%^&*()!@" * 300),
        ("base64_blob", "unusual_formatting", "# img\n\n" + "QUJDRA==" * 5000),
        ("none", "invalid_type", None),
        ("nan", "missing_value", float("nan")),
        ("pandas_NA", "missing_value", pd.NA),
        ("integer", "invalid_type", 12345),
        ("bytes_utf8", "invalid_type", SHORT_GOOD.encode("utf-8")),
        ("bytes_invalid_utf8", "invalid_type", b"\xff\xfe\x00bad"),
        ("list_of_str", "invalid_type", ["# a", "# b"]),
        ("dict", "invalid_type", {"content": "# a"}),
    ]


def run_raw(value):
    t0 = time.perf_counter()
    try:
        p = predict_frame([value]).iloc[0]
        return {"raw_crashed": False, "raw_error": None,
                "raw_score": round(float(p.score), 2), "raw_score_unclipped": float(p.score_raw),
                "raw_label": "good" if p.cls == 1 else "bad",
                "raw_prob_good": round(float(p.prob_good), 4),
                "raw_seconds": round(time.perf_counter() - t0, 3)}
    except Exception as e:  # noqa: BLE001  record the exact failure
        return {"raw_crashed": True, "raw_error": f"{type(e).__name__}: {str(e)[:120]}",
                "raw_score": None, "raw_score_unclipped": None, "raw_label": None,
                "raw_prob_good": None, "raw_seconds": round(time.perf_counter() - t0, 3)}


def run_wrapper(value):
    try:
        r = predict_readme(value)
        return {"wrapper_crashed": False, "wrapper_status": r["status"],
                "wrapper_reason": r["reason"], "wrapper_warnings": ",".join(r["warnings"])}
    except Exception as e:  # noqa: BLE001
        return {"wrapper_crashed": True, "wrapper_status": "crash",
                "wrapper_reason": f"{type(e).__name__}: {e}", "wrapper_warnings": ""}


def run():
    rows = []
    for case_id, category, value in edge_inputs():
        length = len(value) if isinstance(value, (str, bytes)) else None
        rows.append({"case": case_id, "category": category, "input_type": type(value).__name__,
                     "length": length, **run_raw(value), **run_wrapper(value)})
    return pd.DataFrame(rows)
