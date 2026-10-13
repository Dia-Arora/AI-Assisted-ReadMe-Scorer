"""Small helpers shared by the pipeline scripts."""
from pathlib import Path

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_params(path=PROJECT_ROOT / "params.yaml"):
    """Read params.yaml into a dict."""
    with open(path) as f:
        return yaml.safe_load(f)


def load_documentation(path):
    """Load documentation.csv with explicit dtypes so text is never parsed as numbers."""
    return pd.read_csv(
        path,
        dtype={"repo_full_name": "string", "file_name": "string", "content": "string"},
        keep_default_na=True,
    )


def is_readme(file_name):
    """True if a file name is a README (README, README.md, readme.rst, ...).

    Only files whose name *starts* with "readme" count; e.g. "README.zh-CN.md"
    is still a README, but "CONTRIBUTING.md" is not.
    """
    if not isinstance(file_name, str):
        return False
    base = file_name.strip().split("/")[-1].lower()
    return base.startswith("readme")


def good_threshold(train_scores, params):
    """Score at or above which a README is labelled "good".

    params.yaml -> classification.threshold is either a number or "train_median".
    "train_median" uses only the TRAINING scores, so val/test labels never
    influence the threshold.
    """
    thr = params["classification"]["threshold"]
    if thr == "train_median":
        return float(pd.Series(train_scores).median())
    return float(thr)


def to_label(scores, threshold):
    """1 = good (score >= threshold), 0 = bad."""
    return (pd.Series(scores) >= threshold).astype(int).to_numpy()
