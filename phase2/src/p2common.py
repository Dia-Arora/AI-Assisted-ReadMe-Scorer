"""Shared helpers for the Phase 2 model risk and quality assessment.

Read-only access to Phase 1: this module loads the saved Model A files and the
Phase 1 data splits. It never writes to models/, data/ or reports/.
"""
import hashlib
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

PHASE2_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = PHASE2_ROOT.parent
PHASE1_SRC = PROJECT_ROOT / "src"
MODELS_DIR = PROJECT_ROOT / "models"
DATA_DIR = PROJECT_ROOT / "data" / "processed"
REPORT_DIR = PHASE2_ROOT / "reports"
FIG_DIR = REPORT_DIR / "figures"

# The pickled pipelines reference Phase 1 modules (features.StructureFeatures).
if str(PHASE1_SRC) not in sys.path:
    sys.path.insert(0, str(PHASE1_SRC))

MODEL_FILES = ["classifier.joblib", "regressor.joblib", "selection.json"]


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def model_checksums():
    return {name: md5(MODELS_DIR / name) for name in MODEL_FILES}


@lru_cache(maxsize=1)
def selection():
    return json.loads((MODELS_DIR / "selection.json").read_text())


def threshold():
    """Current "good" threshold used by Model A (61, the train-set median)."""
    return float(selection()["good_threshold"])


@lru_cache(maxsize=1)
def load_models():
    """(classifier, regressor) exactly as saved in Phase 1."""
    import joblib
    clf = joblib.load(MODELS_DIR / "classifier.joblib")
    reg = joblib.load(MODELS_DIR / "regressor.joblib")
    return clf, reg


def load_split(name):
    df = pd.read_csv(DATA_DIR / f"{name}.csv",
                     dtype={"content": "string", "repo_full_name": "string"})
    df["content"] = df["content"].fillna("").astype(str)
    return df


def predict_frame(texts, models=None):
    """Raw Model A predictions for a list of strings (no input checking).

    score_raw is the regressor's raw output; score is clipped to 0-100 exactly as
    Phase 1 evaluate.py does. `models` = (classifier, regressor) to use instead of the
    loaded ones (Phase 3 uses it to test a registry version before a rollback).
    """
    clf, reg = models if models is not None else load_models()
    texts = list(texts)
    prob = clf.predict_proba(texts)[:, list(clf.classes_).index(1)]
    raw = reg.predict(texts)
    return pd.DataFrame({
        "prob_good": prob,
        "cls": clf.predict(texts).astype(int),
        "score_raw": raw,
        "score": np.clip(raw, 0, 100),
    })


def save_json(obj, path):
    Path(path).write_text(json.dumps(obj, indent=2, default=_json_default))


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))
