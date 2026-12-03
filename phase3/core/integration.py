"""Phase 3 wiring for the existing FastAPI app (phase2/app/backend/main.py).

What `Phase3Integration.install(app)` adds - all additive, existing endpoints unchanged:
  * HTTP metrics middleware (request counts, latency, status codes per route template)
  * GET  /metrics          Prometheus text format (optional bearer token)
  * POST /feedback         link a label to a prediction (disabled unless
                           PHASE3_FEEDBACK_TOKEN is set; callers send X-Feedback-Token)
  * POST /explain          SHAP explanation of one README (only if `shap` is installed)
  * GET  /model/active and /admin/* (phase3/core/admin_api.py): active model version,
    registry versions and approval status, controlled rollback, audit trail, ALCOA+
    evidence. Admin endpoints are disabled unless PHASE3_ADMIN_TOKENS /
    PHASE3_AUDITOR_TOKENS are set.
  * a `deployment` audit event each time the API starts serving a model (start-up and
    reload after a rollback)

`Phase3Integration.predict(...)` wraps the existing `service.predict` call: it times it,
writes the prediction record, updates prediction metrics and adds an X-Prediction-ID
response header. The JSON body is exactly what service.predict returns.
"""
import hmac
import logging
import os
import time
from typing import Optional

from fastapi import Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import Match

from .logging_setup import configure as configure_logging
from .metrics import Metrics
from .prediction_logger import PredictionLogger
from .settings import logging_enabled
from .versioning import code_version

log = logging.getLogger("phase3.api")
PREDICTION_HEADER = "X-Prediction-ID"


class FeedbackRequest(BaseModel):
    prediction_id: str = Field(..., description="X-Prediction-ID returned by /predict")
    actual_label: Optional[str] = Field(None, description="'good' or 'bad'")
    actual_score: Optional[float] = Field(None, ge=0, le=100)
    label_source: str = Field(..., description="human_validated, original_dataset or "
                                                "synthetic_simulated")
    feedback_source: str = Field(..., description="Who/what provided the label")
    notes: Optional[str] = None
    readme_text: Optional[str] = Field(None, description="Stored only with consent")
    consent_to_store_text: bool = False


class ExplainRequest(BaseModel):
    text: str
    top_k: int = Field(10, ge=1, le=50)


def _route_template(app, scope):
    for route in app.router.routes:
        match, _ = route.matches(scope)
        if match == Match.FULL:
            return getattr(route, "path", "other")
    return "unmatched"


class Phase3Integration:
    def __init__(self, service, app_version, metrics=None, store=None):
        configure_logging()
        self.service = service
        self.app_version = app_version
        self.metrics = metrics or Metrics()
        self.logger = PredictionLogger(store=store, metrics=self.metrics,
                                       enabled=logging_enabled())

    # ------------------------------------------------------------------ startup
    def on_startup(self):
        loaded = bool(getattr(self.service, "loaded", False))
        self.metrics.models_loaded.set(1 if loaded else 0)
        from .prediction_logger import describe_models
        source, cv, rv, mv = describe_models(self.service.info)
        self.metrics.build.info({"app_version": self.app_version, "model_source": source,
                                 "model_version": mv, "code_version": code_version()})
        if self.logger.enabled:
            try:
                _ = self.logger.store                 # create tables now, not on 1st request
                self.metrics.store_available.set(1)
            except Exception:
                self.metrics.store_available.set(0)
                log.exception("prediction store unavailable; predictions will still be served")
        self._record_deployment("API started serving", "api-startup")
        log.info("phase3 ready: model=%s logging=%s", mv, self.logger.enabled)

    def _record_deployment(self, what, actor, reason=None):
        """Audit event: which model this API process now serves. Never breaks the API."""
        if not self.logger.enabled:
            return None
        from .audit import record_event
        from .prediction_logger import describe_models
        source, cv, rv, mv = describe_models(self.service.info)
        try:
            return record_event(
                "deployment", actor, store=self.logger.store, actor_type="system",
                model_name="readme-quality-classifier,readme-quality-regressor",
                model_version=mv, reason=reason, record_ref=f"app:{self.app_version}",
                action=f"{what} {mv} (source={source})",
                details={"model_source": source, "classifier_version": cv,
                         "regressor_version": rv, "alias": self.service.info.get("alias"),
                         "app_version": self.app_version, "code_version": code_version()})
        except Exception:
            log.exception("could not record the deployment audit event")
            return None

    # ------------------------------------------------------------------ rollback support
    def reload_models(self):
        """Reload the served model (after the registry alias moved) and reset caches that
        hold the old model, so the next prediction uses the new version."""
        self.service.reload()
        self.logger._classifier = None                 # monitoring features use the TF-IDF
        try:
            from phase3.explain import shap_explainer
            shap_explainer._explainers.cache_clear()
        except Exception:                               # shap not installed
            pass
        from .prediction_logger import describe_models
        source, cv, rv, mv = describe_models(self.service.info)
        self.metrics.build.info({"app_version": self.app_version, "model_source": source,
                                 "model_version": mv, "code_version": code_version()})
        self._record_deployment("API reloaded and now serves", "api",
                                reason="model reload after a registry alias change")

    def verify_serving(self):
        """Predict a fixed README through the served model; report the versions it used."""
        from .model_registry import SMOKE_READMES
        res = self.service.predict(SMOKE_READMES[0])
        models = self.service.info.get("models") or {}
        ok = (0.0 <= float(res["score"]) <= 100.0
              and res["classifier"]["label"] in ("good", "bad")
              and 0.0 <= float(res["classifier"]["probability_good"]) <= 1.0)
        return {"ok": ok, "versions": {n: m.get("version") for n, m in models.items()},
                "score": res["score"], "status": res["status"],
                "alias": self.service.info.get("alias")}

    # ------------------------------------------------------------------ predictions
    def predict(self, endpoint, raw_input, predict_fn, response: Response):
        """Run predict_fn(raw_input) with timing, metrics and a stored prediction record."""
        from service import InputRejected               # phase2 backend module
        import safe_predict
        start = time.perf_counter()
        clean = None
        try:
            clean, _ = safe_predict.validate(raw_input)
            result = predict_fn(raw_input)
        except InputRejected as e:
            self._finish(endpoint, raw_input, clean, None, "rejected",
                         413 if e.too_large else 422, start, e)
            raise
        except Exception as e:
            self._finish(endpoint, raw_input, clean, None, "error", 500, start, e)
            raise
        pid = self._finish(endpoint, raw_input, clean, result, "success", 200, start, None)
        if pid:
            response.headers[PREDICTION_HEADER] = pid
        return result

    def log_rejection(self, endpoint, http_status, reason, raw_input=None):
        """For requests an endpoint rejects itself (e.g. wrong file type)."""
        self._finish(endpoint, raw_input, None, None, "rejected", http_status,
                     time.perf_counter(), ValueError(reason))

    def _finish(self, endpoint, raw_input, clean, result, status, http_status, start, error):
        elapsed = time.perf_counter() - start
        try:
            m = self.metrics
            m.prediction_latency.labels(endpoint).observe(elapsed)
            m.predictions.labels(endpoint, result["status"] if result else status).inc()
            if result:
                m.prediction_score.observe(float(result["score"]))
                if not result["models_agree"]:
                    m.models_disagree.inc()
        except Exception:                               # metrics must never break a request
            log.warning("metrics update failed", exc_info=True)
        return self.logger.log(endpoint=endpoint, raw_input=raw_input, clean_text=clean,
                               response=result, request_status=status, http_status=http_status,
                               latency_ms=elapsed * 1000, service_info=self.service.info,
                               app_version=self.app_version, error=error)

    # ------------------------------------------------------------------ app wiring
    def install(self, app):
        metrics = self.metrics

        async def http_metrics(request: Request, call_next):
            if request.url.path == "/metrics":
                return await call_next(request)
            route = _route_template(app, request.scope)
            start = time.perf_counter()
            metrics.in_progress.inc()
            status = 500
            try:
                resp = await call_next(request)
                status = resp.status_code
                return resp
            finally:
                metrics.in_progress.dec()
                metrics.http_requests.labels(request.method, route, str(status)).inc()
                metrics.http_latency.labels(request.method, route).observe(
                    time.perf_counter() - start)

        app.add_middleware(BaseHTTPMiddleware, dispatch=http_metrics)

        @app.get("/metrics", include_in_schema=False)
        def prometheus_metrics(authorization: Optional[str] = Header(None)):
            token = os.environ.get("PHASE3_METRICS_TOKEN")
            if token and not hmac.compare_digest(authorization or "", f"Bearer {token}"):
                return JSONResponse(status_code=401, content={"error": {
                    "code": "unauthorized", "message": "metrics token required"}})
            metrics.models_loaded.set(1 if getattr(self.service, "loaded", False) else 0)
            body, ctype = metrics.render()
            return Response(content=body, media_type=ctype)

        @app.post("/feedback", summary="Attach a validated label to an earlier prediction "
                                       "(Phase 3; needs X-Feedback-Token)")
        def post_feedback(req: FeedbackRequest,
                          x_feedback_token: Optional[str] = Header(None)):
            token = os.environ.get("PHASE3_FEEDBACK_TOKEN")
            if not token:
                return JSONResponse(status_code=503, content={"error": {
                    "code": "feedback_disabled",
                    "message": "Feedback is disabled on this server (PHASE3_FEEDBACK_TOKEN "
                               "is not set)."}})
            if not hmac.compare_digest(x_feedback_token or "", token):
                metrics.feedback.labels("unauthorized").inc()
                return JSONResponse(status_code=401, content={"error": {
                    "code": "unauthorized", "message": "invalid X-Feedback-Token"}})
            from phase3.pipeline.feedback import FeedbackError, submit_feedback
            try:
                fid = submit_feedback(
                    req.prediction_id, actual_label=req.actual_label,
                    actual_score=req.actual_score, label_source=req.label_source,
                    feedback_source=req.feedback_source, notes=req.notes,
                    readme_text=req.readme_text,
                    consent_to_store_text=req.consent_to_store_text,
                    store=self.logger.store, actor="api")
            except FeedbackError as e:
                metrics.feedback.labels("rejected").inc()
                return JSONResponse(status_code=422, content={"error": {
                    "code": "invalid_feedback", "message": str(e)}})
            metrics.feedback.labels("stored").inc()
            return {"feedback_id": fid, "prediction_id": req.prediction_id,
                    "validation_status": "pending",
                    "note": "Stored separately; the original prediction is unchanged. "
                            "A reviewer must validate it before it is used."}

        try:
            import shap  # noqa: F401
            shap_available = True
        except Exception:
            shap_available = False

        from .admin_api import install_admin_routes
        install_admin_routes(app, self)

        if shap_available:
            @app.post("/explain", summary="SHAP explanation of a README prediction (Phase 3)")
            def explain(req: ExplainRequest):
                import safe_predict
                clean, reason = safe_predict.validate(req.text)
                if reason:
                    return JSONResponse(status_code=422, content={"error": {
                        "code": "invalid_input", "message": reason}})
                from phase3.explain.shap_explainer import explain_text
                return explain_text(clean, top_k=req.top_k)
        return self
