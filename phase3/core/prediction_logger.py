"""Build and store one prediction record per prediction request.

Privacy: the README itself is never stored here. A record keeps a SHA-256 hash of the
input (optionally salted with PHASE3_HASH_SALT), its length, and the numeric monitoring
features (structure counts, vocabulary coverage), which are enough for NannyML.

Reliability: `PredictionLogger.log()` never raises. If the store is unavailable the
prediction is still returned to the user; the failure is logged and counted in the
Prometheus metric readme_api_prediction_log_failures_total.
"""
import hashlib
import json
import logging
import os
from functools import lru_cache

from .settings import PROJECT_ROOT, load_config, traffic_type
from .storage import Store, new_id
from .versioning import code_version

log = logging.getLogger("phase3.predictions")

REGISTRY_SUMMARY = PROJECT_ROOT / "phase2" / "app" / "registry" / "registry_summary.json"
CLASSIFIER_NAME, REGRESSOR_NAME = "readme-quality-classifier", "readme-quality-regressor"


def input_hash(data):
    if data is None:
        return None
    if isinstance(data, str):
        data = data.encode("utf-8", errors="surrogatepass")
    if not isinstance(data, (bytes, bytearray)):
        return None
    salt = os.environ.get("PHASE3_HASH_SALT", "").encode()
    return hashlib.sha256(salt + bytes(data)).hexdigest()


@lru_cache(maxsize=1)
def _registry_md5_to_version():
    """Model file MD5 -> registry version, from the Phase 2 registry summary (if present)."""
    try:
        summary = json.loads(REGISTRY_SUMMARY.read_text())
    except Exception:
        return {}
    out = {}
    for name, m in summary.get("models", {}).items():
        md5 = m.get("version_tags", {}).get("model_file_md5")
        if md5:
            out[md5] = (name, str(m.get("final_version")))
    return out


def describe_models(service_info):
    """(model_source, classifier_version, regressor_version, model_version) from service.info."""
    info = service_info or {}
    source = info.get("source", "unknown")
    if source == "registry":
        models = info.get("models", {})
        cv = str(models.get(CLASSIFIER_NAME, {}).get("version", "?"))
        rv = str(models.get(REGRESSOR_NAME, {}).get("version", "?"))
        alias = info.get("alias", "?")
        return source, cv, rv, f"registry@{alias}:clf-v{cv}+reg-v{rv}"
    if source == "files":
        md5 = info.get("md5", {})
        lookup = _registry_md5_to_version()

        def ver(fname):
            m = md5.get(fname, "")
            hit = lookup.get(m)
            return hit[1] if hit else f"md5-{m[:8]}"
        cv, rv = ver("classifier.joblib"), ver("regressor.joblib")
        return source, cv, rv, f"files:clf-v{cv}+reg-v{rv}"
    return source, "?", "?", "unknown"


class PredictionLogger:
    def __init__(self, store=None, metrics=None, enabled=True):
        self._store = store
        self.metrics = metrics
        self.enabled = enabled
        self.max_error_chars = load_config()["storage"].get("max_error_chars", 500)
        self._classifier = None

    @property
    def store(self):
        if self._store is None:
            self._store = Store()
        return self._store

    def _features(self, text):
        from .features import monitoring_features
        if self._classifier is None:
            import p2common                          # Phase 2 loader (registry-aware)
            self._classifier = p2common.load_models()[0]
        return monitoring_features(text, self._classifier)

    def build_record(self, *, endpoint, raw_input, clean_text, response, request_status,
                     http_status, latency_ms, service_info, app_version, error=None,
                     prediction_id=None):
        source, cv, rv, mv = describe_models(service_info)
        rec = {
            "prediction_id": prediction_id or new_id(),
            "endpoint": endpoint,
            "traffic_type": traffic_type(),
            "request_status": request_status,
            "http_status": http_status,
            "input_sha256": input_hash(clean_text if clean_text is not None else raw_input),
            "model_source": source, "model_version": mv,
            "classifier_version": cv, "regressor_version": rv,
            "app_version": app_version, "code_version": code_version(),
            "latency_ms": round(float(latency_ms), 3),
        }
        if clean_text is not None:
            rec["input_chars"] = len(clean_text)
            rec["input_words"] = len(clean_text.split())
        if error is not None:
            rec["error_type"] = type(error).__name__ if isinstance(error, BaseException) else "error"
            rec["error_message"] = str(getattr(error, "reason", error))[: self.max_error_chars]
        if response is not None:
            rec.update({
                "status_label": response["status"],
                "classifier_label": response["classifier"]["label"],
                "prob_good": response["classifier"]["probability_good"],
                "score": response["score"],
                "regressor_label": response["regressor"]["label_at_threshold"],
                "models_agree": bool(response["models_agree"]),
                "warnings": [w["code"] for w in response.get("warnings", [])],
            })
            try:
                rec["features"] = self._features(clean_text)
            except Exception:                         # features are optional, never fatal
                log.warning("could not compute monitoring features", exc_info=True)
        return rec

    def log(self, **kwargs):
        """Write a record. Returns the prediction_id, or None if logging failed/disabled."""
        if not self.enabled:
            return None
        try:
            rec = self.build_record(**kwargs)
            self.store.insert_prediction(rec)
            if self.metrics:
                self.metrics.store_available.set(1)
            log.info("prediction id=%s endpoint=%s status=%s label=%s score=%s latency_ms=%.1f "
                     "model=%s", rec["prediction_id"], rec["endpoint"], rec["request_status"],
                     rec.get("status_label"), rec.get("score"), rec["latency_ms"],
                     rec["model_version"])
            return rec["prediction_id"]
        except Exception:
            log.exception("failed to store prediction record (prediction still returned)")
            if self.metrics:
                self.metrics.log_failures.inc()
                self.metrics.store_available.set(0)
            return None
