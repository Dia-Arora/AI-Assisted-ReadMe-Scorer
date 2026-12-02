"""Prometheus metric definitions and the Grafana/Prometheus configuration files."""
import json
import re
from pathlib import Path

import yaml

from phase3.core.metrics import new_isolated_metrics

MON = Path(__file__).resolve().parents[1] / "monitoring"


def test_metric_types_and_labels():
    m = new_isolated_metrics()
    m.http_requests.labels("POST", "/predict", "200").inc()
    m.http_latency.labels("POST", "/predict").observe(0.02)
    m.predictions.labels("/predict", "good").inc()
    m.prediction_score.observe(64)
    body, ctype = m.render()
    text = body.decode()
    assert "text/plain" in ctype
    assert "# TYPE readme_api_http_requests_total counter" in text
    assert "# TYPE readme_api_http_request_duration_seconds histogram" in text
    assert "# TYPE readme_api_models_loaded gauge" in text
    assert m.http_requests._labelnames == ("method", "route", "status_code")
    assert m.predictions._labelnames == ("endpoint", "result")


def test_dashboard_uses_only_defined_metrics():
    dash = json.loads((MON / "grafana" / "dashboards" / "readme_quality_api.json").read_text())
    exprs = [t["expr"] for p in dash["panels"] for t in p.get("targets", [])]
    assert len(exprs) >= 15
    text = new_isolated_metrics().render()[0].decode()
    defined = set(re.findall(r"^# TYPE (\S+)", text, flags=re.M))
    used = set(re.findall(r"readme_api_[a-z_]+", " ".join(exprs)))
    known = {u for u in used if any(u == d or u.startswith(d + "_") for d in defined)}
    assert used == known, used - known
    ds = yaml.safe_load((MON / "grafana" / "provisioning" / "datasources" / "prometheus.yml")
                        .read_text())["datasources"][0]
    assert all(p.get("datasource", {}).get("uid", ds["uid"]) == ds["uid"]
               for p in dash["panels"] if p["type"] != "row")
    titles = " ".join(p["title"].lower() for p in dash["panels"])
    for word in ("request rate", "latency", "success", "error", "model a loaded",
                 "prediction requests"):
        assert word in titles


def test_prometheus_config_and_rules_parse():
    cfg = yaml.safe_load((MON / "prometheus" / "prometheus.yml").read_text())
    job = cfg["scrape_configs"][0]
    assert job["metrics_path"] == "/metrics"
    rules = yaml.safe_load((MON / "prometheus" / "alert_rules.yml").read_text())
    names = [r["alert"] for g in rules["groups"] for r in g["rules"]]
    assert {"ApiDown", "ModelsNotLoaded", "High5xxRate"} <= set(names)
    compose = yaml.safe_load((MON / "docker-compose.monitoring.yml").read_text())
    for svc in compose["services"].values():
        assert ":" in svc["image"] and not svc["image"].endswith(":latest")
        assert all(p.startswith("127.0.0.1:") for p in svc["ports"])
