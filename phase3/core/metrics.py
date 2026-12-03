"""Prometheus application metrics for the FastAPI service.

Application-level only (traffic, latency, errors, health, prediction counts). Model-level
monitoring (drift, estimated performance) is NannyML's job (phase3/monitoring/), not this.

Labels are low-cardinality on purpose: route TEMPLATES (e.g. "/predict"), HTTP method,
status code, endpoint and result. Never README content, hashes or prediction IDs.
"""
from prometheus_client import (CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge,
                               Histogram, Info, generate_latest)
from prometheus_client import REGISTRY as DEFAULT_REGISTRY

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
SCORE_BUCKETS = (10, 20, 30, 40, 50, 56, 61, 66, 70, 80, 90, 100)


class Metrics:
    def __init__(self, registry=None):
        r = registry if registry is not None else DEFAULT_REGISTRY
        self.registry = r
        self.http_requests = Counter(
            "readme_api_http_requests_total", "HTTP requests by route, method and status code",
            ["method", "route", "status_code"], registry=r)
        self.http_latency = Histogram(
            "readme_api_http_request_duration_seconds", "HTTP request latency in seconds",
            ["method", "route"], buckets=LATENCY_BUCKETS, registry=r)
        self.in_progress = Gauge(
            "readme_api_http_requests_in_progress", "HTTP requests being processed",
            registry=r)
        self.predictions = Counter(
            "readme_api_predictions_total",
            "Prediction requests by endpoint and result (good/bad/borderline/rejected/error)",
            ["endpoint", "result"], registry=r)
        self.prediction_latency = Histogram(
            "readme_api_prediction_duration_seconds",
            "Time spent inside the model service (validation + both models + suggestions)",
            ["endpoint"], buckets=LATENCY_BUCKETS, registry=r)
        self.prediction_score = Histogram(
            "readme_api_prediction_score", "Distribution of predicted quality scores (0-100)",
            buckets=SCORE_BUCKETS, registry=r)
        self.models_disagree = Counter(
            "readme_api_models_disagree_total",
            "Successful predictions where classifier and regressor@61 disagree", registry=r)
        self.log_failures = Counter(
            "readme_api_prediction_log_failures_total",
            "Prediction records that could not be written to the store", registry=r)
        self.feedback = Counter(
            "readme_api_feedback_total", "Feedback records received via the API",
            ["result"], registry=r)
        self.models_loaded = Gauge(
            "readme_api_models_loaded", "1 when Model A is loaded and the API can predict",
            registry=r)
        self.store_available = Gauge(
            "readme_api_prediction_store_available",
            "1 when the prediction/audit store accepted the last write", registry=r)
        self.build = Info("readme_api_build", "Application, model and code version", registry=r)

    def render(self):
        return generate_latest(self.registry), CONTENT_TYPE_LATEST


def new_isolated_metrics():
    """Metrics on their own registry (tests, or several apps in one process)."""
    return Metrics(CollectorRegistry())
