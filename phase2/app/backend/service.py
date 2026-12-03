"""Prediction service: Model A behind the Phase 2 input wrapper (safe_predict.py).

This module contains NO preprocessing or feature code. Every prediction goes through
`safe_predict.predict_readme`, which validates the input and calls the saved Phase 1
pipelines (TF-IDF + structure features live inside those pipelines).

What this module adds on top of safe_predict is only presentation:
  * the "borderline" status for scores 56-66 (risk report, section 4d),
  * both model outputs side by side, with an explicit agreement flag,
  * human-readable warning messages and a disclaimer,
  * rule-based README improvement suggestions (phase2/app/improvement_suggestions.py).
    They are computed AFTER the prediction, from the same validated text, and are never
    passed to the models, so they cannot change the score or the label.

Model source (env var MODEL_SOURCE):
  files     (default) models/classifier.joblib + regressor.joblib, MD5-checked against
            phase2/model_checksums.json at start-up.
  registry  models:/readme-quality-classifier@<alias> and
            models:/readme-quality-regressor@<alias> from the local MLflow registry
            (mlflow.db, or MLFLOW_TRACKING_URI if set). The alias is MODEL_REGISTRY_ALIAS,
            default "candidate" (the Phase 2 registration, verified identical to the files
            by phase2/app/registry/verify_registry.py). Phase 3 rollback uses "production".

`reload()` re-resolves the registry alias, so a rollback (moving the alias) changes the
model used for the next predictions without restarting the API.
"""
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]          # phase2/app
PHASE2_SRC = APP_DIR.parent / "src"
PROJECT_ROOT = APP_DIR.parents[1]
if str(PHASE2_SRC) not in sys.path:
    sys.path.insert(0, str(PHASE2_SRC))

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import improvement_suggestions  # noqa: E402
import p2common  # noqa: E402
import safe_predict  # noqa: E402

log = logging.getLogger(__name__)

THRESHOLD = 61.0              # provisional; must equal models/selection.json (checked below)
BORDERLINE_LOW, BORDERLINE_HIGH = 56.0, 66.0
MAX_CHARS = safe_predict.MAX_CHARS
REGISTRY_NAMES = ("readme-quality-classifier", "readme-quality-regressor")
REGISTRY_ALIAS = "candidate"

DISCLAIMER = (
    "The score predicts this dataset's rule-based README quality score, which mostly "
    "follows README length and structure. It has not been validated against human "
    "judgement of documentation quality. Padding can raise it; short but clear READMEs "
    "and non-English READMEs can score low. Treat it as a hint, not a verdict. "
    "The 61 threshold is provisional.")

WARNING_MESSAGES = {
    **safe_predict.WARNINGS,
    "borderline": "Score is between 56 and 66 (borderline band around the provisional "
                  "threshold of 61); treat the Good/Bad label as uncertain",
}


class InputRejected(Exception):
    """safe_predict rejected the input. `too_large` maps to HTTP 413."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason
        self.too_large = reason.startswith("README too long")


class ModelService:
    def __init__(self, source=None, alias=None):
        self.source = (source or os.environ.get("MODEL_SOURCE", "files")).lower()
        if self.source not in ("files", "registry"):
            raise ValueError(f"MODEL_SOURCE must be 'files' or 'registry', not {self.source!r}")
        self.alias = alias or os.environ.get("MODEL_REGISTRY_ALIAS") or REGISTRY_ALIAS
        self.info = {}
        self.loaded_at = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ loading
    def load(self):
        thr = p2common.threshold()
        if thr != THRESHOLD:
            raise RuntimeError(f"selection.json threshold {thr} != expected {THRESHOLD}")
        if self.source == "files":
            expected = json.loads((APP_DIR.parent / "model_checksums.json").read_text())
            actual = p2common.model_checksums()
            if actual != expected:
                raise RuntimeError("Model files do not match phase2/model_checksums.json")
            p2common.load_models()                      # cached by lru_cache
            self.info = {"source": "files",
                         "classifier": "models/classifier.joblib",
                         "regressor": "models/regressor.joblib",
                         "md5": actual}
        else:
            self._use_registry()
        safe_predict.train_length_bounds()              # warm the cache
        self.loaded = True
        self.loaded_at = time.time()
        return self

    def reload(self):
        """Load the models again (registry: re-resolve the alias). Used after a rollback."""
        with self._lock:
            return self.load()

    def _use_registry(self):
        os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
        import mlflow
        import mlflow.sklearn
        from mlflow import MlflowClient
        # MLFLOW_TRACKING_URI lets Docker point at its own registry copy
        # (see phase2/deploy/build_bundle.py); the default is the project's mlflow.db.
        mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI")
                                or f"sqlite:///{PROJECT_ROOT / 'mlflow.db'}")
        client = MlflowClient()
        models, versions = [], {}
        for name in REGISTRY_NAMES:
            mv = client.get_model_version_by_alias(name, self.alias)
            # load the exact version the alias resolved to (no race with a moving alias)
            models.append(mlflow.sklearn.load_model(f"models:/{name}/{mv.version}"))
            versions[name] = {"version": mv.version,
                              "deployment_status": mv.tags.get("deployment_status"),
                              "production_approved": mv.tags.get("production_approved")}
        pair = tuple(models)
        # safe_predict -> p2common.predict_frame -> p2common.load_models(): point that
        # loader at the registry models. No other code path changes.
        p2common.load_models = lambda: pair
        self.info = {"source": "registry", "alias": self.alias, "models": versions}

    # ------------------------------------------------------------------ predict
    def predict(self, text):
        # validate() also decodes UTF-8 bytes (file uploads); predict_readme validates again
        clean, reason = safe_predict.validate(text)
        if reason:
            raise InputRejected(reason)
        res = safe_predict.predict_readme(clean)
        if res["status"] != "ok":
            raise InputRejected(res["reason"])

        score = res["score"]
        cls_label = res["label"]
        reg_label = "good" if score >= THRESHOLD else "bad"
        agree = cls_label == reg_label
        borderline = BORDERLINE_LOW <= score <= BORDERLINE_HIGH

        codes = list(res["warnings"])
        if borderline:
            codes.append("borderline")
        warnings = [{"code": c, "message": WARNING_MESSAGES.get(c, c)} for c in codes]

        if borderline:
            status = "borderline"
        else:
            status = cls_label          # Good/Bad comes from the classifier (Phase 1 design)

        disagreement = None
        if not agree:
            disagreement = (
                f"The classifier says '{cls_label}' (P(good) = {res['prob_good']:.2f}) but the "
                f"regressor score {score:.1f} is {'at or above' if reg_label == 'good' else 'below'} "
                f"the threshold of {THRESHOLD:g}, which means '{reg_label}'. "
                "Both results are shown; neither has been checked against human judgement.")

        return {
            "status": status,
            "score": score,
            "threshold": THRESHOLD,
            "borderline_band": [BORDERLINE_LOW, BORDERLINE_HIGH],
            "classifier": {"label": cls_label, "probability_good": res["prob_good"]},
            "regressor": {"score": score, "label_at_threshold": reg_label},
            "models_agree": agree,
            "disagreement": disagreement,
            "warnings": warnings,
            "input_stats": {"characters": len(clean), "words": len(clean.split())},
            "disclaimer": DISCLAIMER,
            "model": self.info,
            # extra, optional field: added after the prediction, never used by the models
            "improvement_suggestions": suggestions_for(clean),
        }


def suggestions_for(text):
    """Rule-based README suggestions. A bug here must never break a prediction, so any
    error is logged and the field is returned as null."""
    try:
        return improvement_suggestions.analyse_readme(text)
    except Exception:                                   # pragma: no cover - defensive
        log.exception("improvement_suggestions failed")
        return None
