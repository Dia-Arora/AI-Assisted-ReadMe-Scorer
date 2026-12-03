"""Data for the MLOps Control Centre (the admin workspace of the web app).

Read-only. Every function here gathers facts that ALREADY exist in the project and returns
them as plain JSON-able dicts; nothing is computed to fill a gap and nothing is invented:
a missing file, table or registry is reported as unavailable.

Each payload says where its numbers come from, so the frontend can label them:
  "live"           read now from the running API, its database or the MLflow registry
  "project_record" read now from files committed to (or generated in) the repository:
                   Phase 1 reports, DVC files, experiment outputs, documentation
  "simulated"      from the Phase 3 synthetic dataset (generated READMEs, simulated labels)

Privacy: README text is never returned (predictions only store a SHA-256 hash; feedback
rows may hold consented text, which is dropped here). Tokens and credentials in URIs are
never returned.
"""
import csv
import json
import logging
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

from .settings import OUTPUTS_DIR, PHASE3_ROOT, PROJECT_ROOT, load_config, traffic_type
from .storage import audit_events, feedback, feedback_reviews, iso_utc, monitoring_runs, \
    predictions

log = logging.getLogger("phase3.control_centre")

REPORTS = PROJECT_ROOT / "reports"
FIGURES = REPORTS / "figures"
GITHUB_REPO = "https://github.com/Dia-Arora/AI-Assisted-ReadMe-Scorer"
KAGGLE_URL = "https://www.kaggle.com/datasets/vanshkumar007/github-documentation-dataset"
RENDER_URL = "https://readme-quality-analyzer.onrender.com"
DAGSHUB_URL = "https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer"
# The README Accuracy Checker was dropped from the project: its MLflow experiment is not
# shown as part of the model work.
EXCLUDED_EXPERIMENTS = {"readme-quality-accuracy-checker": "README Accuracy Checker "
                                                           "(dropped from the project)"}

# Images the Control Centre may show (served by GET /admin/figures/{name}).
FIGURE_DIRS = {
    "eda": FIGURES,
    "shap": OUTPUTS_DIR / "shap",
    "screens": PHASE3_ROOT / "docs" / "screenshots",
    "risk": PROJECT_ROOT / "phase2" / "reports" / "figures",
}
_FIGURE_NAME = re.compile(r"^[A-Za-z0-9_.-]+\.(png|jpg|jpeg)$")
_USERINFO = re.compile(r"(\w+://)[^/@\s]+@")


# ====================================================================== small helpers
def _rel(path):
    try:
        return str(Path(path).resolve().relative_to(PROJECT_ROOT))
    except Exception:
        return Path(path).name


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None


def _num(v):
    if v is None or v == "":
        return None
    if v in ("True", "False"):
        return v == "True"
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in v else f
    except ValueError:
        return v


def read_csv(path, limit=None):
    """List of dicts with numbers converted; None if the file does not exist."""
    p = Path(path)
    if not p.exists():
        return None
    with p.open(newline="") as f:
        rows = [{k: _num(v) for k, v in r.items()} for r in csv.DictReader(f)]
    return rows[:limit] if limit else rows


def file_info(path):
    p = Path(path)
    if not p.exists():
        return {"path": _rel(p), "exists": False}
    st = p.stat()
    return {"path": _rel(p), "exists": True, "bytes": st.st_size,
            "modified_at": iso_utc(datetime.fromtimestamp(st.st_mtime, tz=timezone.utc))}


def markdown_sections(path, wanted=None):
    """{heading: body} for the '## ' sections of a markdown file (all, or `wanted`)."""
    p = Path(path)
    if not p.exists():
        return None
    out, current, buf = {}, None, []
    for line in p.read_text().splitlines():
        if line.startswith("## "):
            if current is not None:
                out[current] = "\n".join(buf).strip()
            current, buf = line[3:].strip(), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        out[current] = "\n".join(buf).strip()
    if wanted:
        return {k: out[k] for k in wanted if k in out}
    return out


_SECRET_PARAM = re.compile(r"(?i)([?&](?:[a-z_]*token|[a-z_]*key|secret|password|pwd|sig)=)[^&#\s]*")


def redact(uri):
    """Drop user:password@ and secret-looking query values from a URI."""
    if not uri:
        return uri
    return _SECRET_PARAM.sub(r"\1***", _USERINFO.sub(r"\1", str(uri)))


def _git(*args):
    try:
        r = subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True, text=True,
                           timeout=5)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def figure_path(name):
    """Path of an allow-listed figure ("eda/score_distribution.png"), or None."""
    group, _, fname = str(name).partition("/")
    base = FIGURE_DIRS.get(group)
    if base is None or not _FIGURE_NAME.match(fname):
        return None
    p = (base / fname).resolve()
    if p.parent != base.resolve() or not p.exists():
        return None
    return p


def _figures(group):
    base = FIGURE_DIRS[group]
    if not base.exists():
        return []
    return sorted(f"{group}/{p.name}" for p in base.iterdir() if _FIGURE_NAME.match(p.name))


# ====================================================================== environment
def environment(service_info=None):
    """Which data this server shows: the project's own records or the rollback DEMO."""
    from .model_registry import tracking_uri
    from .settings import db_url
    uri = tracking_uri()
    store = db_url()
    explicit = os.environ.get("PHASE3_ENVIRONMENT", "").strip().lower()
    demo = explicit == "demo" or "rollback_demo" in uri or "rollback_demo" in store
    info = service_info or {}
    return {
        "mode": "demo" if demo else "project",
        "label": ("DEMO registry and audit store (phase3/outputs/rollback_demo): a copy "
                  "made to demonstrate rollback. Not the project's real registry."
                  if demo else "Project registry (mlflow.db) and Phase 3 store"),
        "registry": Path(uri.replace("sqlite:///", "")).name if uri.startswith("sqlite")
        else redact(uri),
        "store": Path(store.replace("sqlite:///", "")).name if store.startswith("sqlite")
        else "server database",
        "traffic_type": traffic_type(),
        "model_source": info.get("source"),
        "model_alias": info.get("alias"),
        "links": {
            "github": GITHUB_REPO, "github_actions": GITHUB_REPO + "/actions",
            "ci_workflow": GITHUB_REPO + "/blob/main/.github/workflows/ci.yml",
            "render": RENDER_URL, "dagshub": DAGSHUB_URL, "kaggle": KAGGLE_URL,
            "swagger": "/docs",
            # local tools: only reachable when started on this computer
            "mlflow_local": "http://127.0.0.1:5000", "grafana_local": "http://127.0.0.1:3000",
            "prometheus_local": "http://127.0.0.1:9090",
            "streamlit_local": "http://127.0.0.1:8501",
        },
    }


# ====================================================================== 01 overview
def overview(store, serving):
    tm = read_json(REPORTS / "test_metrics.json") or {}
    split = read_json(REPORTS / "split_summary.json") or {}
    with store.engine.connect() as c:
        by_traffic = {r[0]: r[1] for r in c.execute(
            select(predictions.c.traffic_type, func.count()).group_by(
                predictions.c.traffic_type))}
        n_audit = c.execute(select(func.count()).select_from(audit_events)).scalar()
        n_feedback = c.execute(select(func.count()).select_from(feedback)).scalar()
        n_mon = c.execute(select(func.count()).select_from(monitoring_runs)).scalar()
    return {
        "source": {"metrics": "project_record", "counts": "live", "serving": "live"},
        "test_metrics": tm,
        "split_rows": split.get("rows"),
        "threshold": 61.0, "borderline_band": [56.0, 66.0],
        "serving": serving,
        "counts": {"predictions_by_traffic_type": by_traffic, "audit_events": n_audit,
                   "feedback": n_feedback, "monitoring_runs": n_mon},
        "phases": _phase_evidence(),
    }


def _phase_evidence():
    """Which phase deliverables exist on disk (checked now, not asserted)."""
    def have(*paths):
        return [{"path": p, "exists": (PROJECT_ROOT / p).exists()} for p in paths]
    return [
        {"phase": "Phase 1", "title": "Data, experiments and Model A",
         "items": have("dvc.yaml", "reports/eda_report.md", "reports/model_comparison.csv",
                       "models/selection.json", "reports/test_metrics.json")},
        {"phase": "Phase 2", "title": "Risk assessment, registry, API, frontend, Docker, CI",
         "items": have("phase2/reports/model_risk_assessment.md",
                       "phase2/app/backend/main.py", "Dockerfile", ".github/workflows/ci.yml",
                       "render.yaml")},
        {"phase": "Phase 3", "title": "Monitoring, explainability, feedback, retraining, "
                                      "governance, rollback and ALCOA+",
         "items": have("phase3/core/integration.py", "phase3/monitoring/nannyml_job.py",
                       "phase3/explain/shap_explainer.py", "phase3/pipeline/retrain.py",
                       "phase3/core/admin_api.py", "phase3/core/integrity.py")},
    ]


# ====================================================================== 02 data
def data_management():
    eda = markdown_sections(REPORTS / "eda_report.md", [
        "Dataset size", "Missing values (raw)", "Duplicates", "Score distribution (cleaned)",
        "Class balance", "Structure features vs score"])
    return {
        "source": "project_record",
        "dataset": {"name": "GitHub Documentation Dataset (Kaggle, vanshkumar007)",
                    "url": KAGGLE_URL,
                    "files": ["documentation.csv", "repositories.csv", "summary_stats.csv"]},
        "cleaning_log": read_json(REPORTS / "cleaning_log.json"),
        "split_summary": read_json(REPORTS / "split_summary.json"),
        "pipeline_checks": _pipeline_checks(),
        "eda": eda,
        "figures": _figures("eda"),
        "dvc": dvc_info(),
        "synthetic": _synthetic_manifest(),
    }


def _pipeline_checks():
    pc = read_json(REPORTS / "pipeline_checks.json")
    if pc is None:
        return None
    return [{"check": k, "passed": bool(v.get("passed"))} for k, v in pc.items()]


def _synthetic_manifest():
    m = read_json(PROJECT_ROOT / "data" / "synthetic" / "generation_manifest.json")
    if not m:
        return None
    keep = ("dataset", "file", "md5", "n_rows", "scenarios", "drift_types",
            "generation_seed", "generator_version", "rubric_version", "label_source",
            "created_at")
    return {k: m.get(k) for k in keep}


def dvc_info():
    import yaml
    out = {"stages": [], "tracked": [], "remotes": [], "history": []}
    lock = PROJECT_ROOT / "dvc.lock"
    if lock.exists():
        d = yaml.safe_load(lock.read_text()) or {}
        for name, st in (d.get("stages") or {}).items():
            out["stages"].append({
                "stage": name, "cmd": st.get("cmd"),
                "outs": [{"path": o.get("path"), "md5": o.get("md5"), "size": o.get("size"),
                          "nfiles": o.get("nfiles")} for o in st.get("outs") or []],
                "n_deps": len(st.get("deps") or [])})
    for f in sorted((PROJECT_ROOT / "data").glob("*.dvc")):
        d = yaml.safe_load(f.read_text()) or {}
        for o in d.get("outs") or []:
            out["tracked"].append({"file": _rel(f), "path": o.get("path"),
                                   "md5": o.get("md5"), "size": o.get("size"),
                                   "nfiles": o.get("nfiles")})
    cfg = PROJECT_ROOT / ".dvc" / "config"
    if cfg.exists():
        name, default = None, None
        for line in cfg.read_text().splitlines():
            s = line.strip()
            m = re.match(r"""\['remote "(.+)"'\]""", s)
            if m:
                name = m.group(1)
            elif s.startswith("remote =") and name is None:
                default = s.split("=", 1)[1].strip()
            elif s.startswith("url =") and name:
                url = redact(s.split("=", 1)[1].strip())
                if url.startswith("/"):             # a local folder: show only that
                    url = "local folder (" + Path(url).name + ")"
                out["remotes"].append({"name": name, "url": url})
        for r in out["remotes"]:
            r["default"] = r["name"] == default
    log_ = _git("log", "--date=short", "--format=%h|%ad|%s", "-n", "25", "--",
                "dvc.lock", "data/raw.dvc", "data/synthetic.dvc")
    for line in (log_ or "").splitlines():
        h, d, s = (line.split("|", 2) + ["", ""])[:3]
        out["history"].append({"commit": h, "date": d, "subject": s})
    out["git_available"] = log_ is not None
    return out


# ====================================================================== 03 models
def model_development():
    def comparison(path, label):
        rows = read_csv(path)
        return {"experiment": label, "file": _rel(path), "rows": rows} if rows else None
    return {
        "source": "project_record",
        "selection": read_json(PROJECT_ROOT / "models" / "selection.json"),
        "final_results": read_csv(REPORTS / "final_test_results.csv"),
        "test_metrics": read_json(REPORTS / "test_metrics.json"),
        "classification_candidates": read_csv(REPORTS / "classification_comparison.csv"),
        "regression_candidates": read_csv(REPORTS / "regression_comparison.csv"),
        "other_experiments": [c for c in (
            comparison(REPORTS / "model_a_vs_b.csv", "Model B: Model A + repository metadata"),
            comparison(REPORTS / "readme_features_vs_model_a.csv",
                       "Model A + extra README-level features"),
            comparison(REPORTS / "repo_metadata_vs_model_a.csv",
                       "Model A + fuller repository metadata"),
            _file_reference_experiment()) if c],
        "importance": {
            "classification": read_csv(REPORTS / "feature_importance_classification.csv", 15),
            "regression": read_csv(REPORTS / "feature_importance_regression.csv", 15),
            "structure_permutation": read_csv(REPORTS / "structure_permutation_importance.csv"),
        },
        "threshold": {"value": 61.0, "borderline_band": [56.0, 66.0],
                      "decision": read_json(PROJECT_ROOT / "phase2" / "reports"
                                            / "threshold_val.json")},
        "figures": [f for f in _figures("eda") if any(k in f for k in (
            "confusion", "importance", "regression_test"))],
    }


def _file_reference_experiment():
    rows = read_csv(PROJECT_ROOT / "experiments" / "file_references" / "outputs" / "results.csv")
    if not rows:
        return None
    keep = ("task", "experiment", "test_accuracy", "test_precision_macro", "test_recall_macro",
            "test_f1_macro", "test_mae", "test_rmse", "test_r2")
    out = []
    for r in rows:
        x = {"task": r["task"], "model": "Model A" if r["experiment"] == "model_a"
             else r["experiment"].replace("model_a", "Model A")}
        x.update({k: r.get(k) for k in keep[2:]})
        out.append(x)
    return {"experiment": "Model A + README file-reference match rate",
            "file": "experiments/file_references/outputs/results.csv", "rows": out}


# ====================================================================== 04 MLflow
def mlflow_overview(max_runs=60):
    """Experiments, runs, registered models, versions and aliases from the registry."""
    from .model_registry import _client, tracking_uri
    client = _client()
    out = {"source": "live", "tracking_uri": redact(tracking_uri()).split("/")[-1],
           "experiments": [], "excluded_experiments": [], "registered_models": []}
    for e in client.search_experiments():
        if e.name in EXCLUDED_EXPERIMENTS:
            out["excluded_experiments"].append({"name": e.name,
                                                "why": EXCLUDED_EXPERIMENTS[e.name]})
            continue
        runs = client.search_runs([e.experiment_id], max_results=max_runs,
                                  order_by=["attributes.start_time DESC"])
        if not runs and e.name == "Default":
            continue
        out["experiments"].append({
            "experiment_id": e.experiment_id, "name": e.name,
            "n_runs_shown": len(runs),
            "runs": [{
                "run_id": r.info.run_id, "name": r.data.tags.get("mlflow.runName"),
                "status": r.info.status,
                "start_time": _ms(r.info.start_time),
                "params": dict(r.data.params),
                "metrics": {k: round(v, 4) for k, v in r.data.metrics.items()},
            } for r in runs]})
    for rm in client.search_registered_models():
        versions = []
        for mv in client.search_model_versions(f"name='{rm.name}'"):
            versions.append({"version": int(mv.version), "run_id": mv.run_id,
                             "created_at": _ms(mv.creation_timestamp),
                             "tags": dict(mv.tags), "status": mv.status})
        out["registered_models"].append({
            "name": rm.name, "description": rm.description,
            "aliases": {a: int(v) for a, v in dict(rm.aliases).items()},
            "tags": dict(rm.tags),
            "versions": sorted(versions, key=lambda v: v["version"])})
    return out


def _ms(ms):
    return None if ms is None else iso_utc(datetime.fromtimestamp(ms / 1000, tz=timezone.utc))


# ====================================================================== 05 delivery
def delivery(app=None):
    import yaml
    endpoints = []
    if app is not None:
        for r in app.routes:
            methods = sorted(m for m in (getattr(r, "methods", None) or [])
                             if m not in ("HEAD", "OPTIONS"))
            path = getattr(r, "path", "")
            if not methods or path.startswith("/openapi") or path.startswith("/docs") \
                    or path.startswith("/redoc"):
                continue
            auth = ("admin token" if path == "/admin/rollback" else
                    "auditor or admin token" if path.startswith("/admin") else
                    "feedback token" if path == "/feedback" else "public")
            endpoints.append({"methods": methods, "path": path, "auth": auth,
                              "summary": getattr(r, "summary", None)
                              or (getattr(r, "name", "") or "").replace("_", " ")})
    wf = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"
    workflow = None
    if wf.exists():
        d = yaml.safe_load(wf.read_text()) or {}
        triggers = d.get(True) or d.get("on") or {}
        workflow = {"file": _rel(wf), "name": d.get("name"),
                    "triggers": sorted(triggers) if isinstance(triggers, dict) else triggers,
                    "jobs": [{"id": jid, "name": j.get("name", jid),
                              "steps": [s.get("name") or s.get("uses") for s in
                                        j.get("steps") or []]}
                             for jid, j in (d.get("jobs") or {}).items()]}
    render = None
    rp = PROJECT_ROOT / "render.yaml"
    if rp.exists():
        svc = ((yaml.safe_load(rp.read_text()) or {}).get("services") or [{}])[0]
        render = {k: svc.get(k) for k in ("name", "runtime", "plan", "region", "branch",
                                          "dockerfilePath", "healthCheckPath", "autoDeploy")}
        render["env_keys"] = [e.get("key") for e in svc.get("envVars") or []]
    return {
        "source": {"endpoints": "live", "workflow": "project_record",
                   "tests": "project_record"},
        "endpoints": endpoints, "workflow": workflow, "render": render,
        "docker": [file_info(PROJECT_ROOT / p) for p in (
            "Dockerfile", "docker-compose.yml", "phase2/deploy/render/Dockerfile",
            "phase3/monitoring/docker-compose.monitoring.yml")],
        "latest_test_run": read_json(REPORTS / "latest_test_run.json"),
        "recorded_results": [_last_line(PROJECT_ROOT / p) for p in (
            "phase2/app/results/api_test_results.txt",
            "phase2/app/results/regression_check.txt",
            "phase2/app/results/registry_verification.txt")],
        "frontend": {"stack": "React 18 + htm from a CDN, no build step",
                     "path": "phase2/app/frontend/"},
    }


def _last_line(path):
    p = Path(path)
    if not p.exists():
        return {"path": _rel(p), "exists": False}
    lines = [x for x in p.read_text().splitlines() if x.strip()]
    return {"path": _rel(p), "exists": True, "summary": lines[-3:] if lines else []}


# ====================================================================== 06 monitoring
def monitoring(store, metrics=None):
    prod = _prediction_summary(store, "production")
    with store.engine.connect() as c:
        runs = [dict(r) for r in c.execute(select(monitoring_runs).order_by(
            monitoring_runs.c.id.desc())).mappings()]
        others = {r[0]: r[1] for r in c.execute(
            select(predictions.c.traffic_type, func.count()).where(
                predictions.c.traffic_type != "production").group_by(
                predictions.c.traffic_type))}
    for r in runs:
        r["created_at"] = iso_utc(r["created_at"])
        label = r["run_label"]
        r["kind"] = ("simulated" if label.startswith("experiment:") else
                     "production" if label == "production" else "baseline")
        r.pop("output_dir", None)
    return {
        "source": {"production": "live", "runs": "live", "experiment": "simulated",
                   "prometheus": "live", "config": "project_record"},
        "production_predictions": prod,
        "non_production_predictions": others,
        "monitoring_runs": runs,
        "baseline_run": _baseline_run(),
        "experiment": synthetic_experiment(),
        "prometheus": prometheus_snapshot(metrics),
        "alert_rules": _alert_rules(),
        "grafana": _grafana_panels(),
        "config": {k: load_config().get(k) for k in ("monitoring", "triggers")},
        "screenshots": _figures("screens"),
    }


def _prediction_summary(store, traffic):
    with store.engine.connect() as c:
        q = select(predictions.c.request_status, predictions.c.status_label,
                   predictions.c.model_version, predictions.c.score,
                   predictions.c.created_at).where(predictions.c.traffic_type == traffic)
        rows = c.execute(q).all()
    if not rows:
        return {"n": 0}
    by = lambda i: _count(r[i] for r in rows)                       # noqa: E731
    scores = [r[3] for r in rows if r[0] == "success" and r[3] is not None]
    return {"n": len(rows), "by_status": by(0), "by_label": by(1),
            "by_model_version": by(2),
            "score_histogram": _hist(scores, [0, 20, 40, 56, 61, 66, 80, 101]),
            "first": iso_utc(min(r[4] for r in rows)),
            "last": iso_utc(max(r[4] for r in rows))}


def _count(values):
    out = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return out


def _hist(values, edges):
    out = []
    for lo, hi in zip(edges, edges[1:]):
        out.append({"from": lo, "to": min(hi, 100), "n": sum(lo <= v < hi for v in values)})
    return out


def _baseline_run():
    from .settings import OUTPUTS_DIR as OUT
    for p in sorted((OUT / "monitoring").glob("*/run.json"), reverse=True):
        m = read_json(p)
        if m and m.get("run_label") == "baseline_validation":
            keep = ("run_id", "run_label", "label_source", "chunk_size", "n_reference",
                    "n_analysis", "model_version", "created_at", "notes", "status",
                    "components", "actual_overall")
            return {k: m.get(k) for k in keep}
    return None


def synthetic_experiment(name="synthetic_v1"):
    """The Phase 3 drift experiment on the synthetic dataset. SIMULATED throughout."""
    d = OUTPUTS_DIR / "experiments" / name
    analysis = read_json(d / "analysis.json")
    if analysis is None:
        return {"available": False, "name": name,
                "why": f"{_rel(d)}/analysis.json not found (run the drift experiment, see "
                       "phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md)"}
    groups = []
    for ref, o in (analysis.get("references") or {}).items():
        for g, e in (o.get("groups") or {}).items():
            ap = e.get("actual_performance") or {}
            c, r = ap.get("classification") or {}, ap.get("regression") or {}
            s = e.get("nannyml_summary") or {}
            est = {(x.get("component", "").endswith("classifier"), x.get("metric")):
                   x.get("estimated") for x in e.get("estimated_vs_actual") or []}
            shares = (e.get("prediction_shares") or {}).get("other") or {}
            groups.append({
                "reference": ref, "group": g, "n": e.get("n"),
                "features_shifted": e.get("n_features_shifted_p_lt_alpha"),
                "univariate_alerts": (s.get("univariate_drift") or {}).get("n_alerts"),
                "multivariate_alerts": (s.get("multivariate_drift") or {}).get("n_alerts"),
                "prediction_columns_alerting":
                    (s.get("univariate_drift") or {}).get("predictions_alerting_any_chunk"),
                "predicted_good_share": shares.get("share_good_classifier"),
                "mean_predicted_score": shares.get("mean_score"),
                "simulated": {"accuracy": c.get("accuracy"), "macro_f1": c.get("macro_f1"),
                              "f1_good": c.get("f1_good"), "recall_good": c.get("recall_good"),
                              "true_good_share": c.get("true_good_share"),
                              "mae": r.get("mae"), "rmse": r.get("rmse")},
                "estimated": {"f1_good_cbpe": est.get((True, "f1")),
                              "accuracy_cbpe": est.get((True, "accuracy")),
                              "mae_dle": est.get((False, "mae"))},
            })
    refs = {k: {"rows": v.get("reference_rows"), "label_source": v.get("reference_label_source"),
                "performance": v.get("reference_actual_performance")}
            for k, v in (analysis.get("references") or {}).items()}
    trig = read_json(d / "trigger_results.json") or {}
    meta = read_json(d / "experiment.json") or {}
    return {
        "available": True, "name": name, "label": "SIMULATED",
        "dataset": meta.get("dataset"), "created_at": meta.get("created_at"),
        "references": refs, "groups": groups,
        "triggers": {"evaluated_at": trig.get("evaluated_at"),
                     "labels": trig.get("labels"),
                     "validated_thresholds": trig.get("validated_thresholds"),
                     "runs": [{"run": k, "triggered": v.get("triggered"),
                               "retrain_recommended": v.get("retrain_recommended"),
                               "reasons": v.get("reasons"), "blocked_by": v.get("blocked_by")}
                              for k, v in (trig.get("runs") or {}).items()],
                     "cooldown_check": trig.get("cooldown_check")},
        "findings": [  # from phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md, sections 6-8
            "Only vocabulary drift clearly degrades classification (simulated macro-F1 "
            "0.957 to 0.570). Every classification error is a false 'Good' (recall 1.0).",
            "Formatting and length drift degrade the regressor (simulated MAE 3.68 to "
            "5.53 / 5.34).",
            "CBPE saw the vocabulary drop but greatly underestimated it (estimated F1 0.72 "
            "vs simulated 0.34). DLE missed the regression degradation (estimated MAE ~3.1 "
            "vs simulated 5.4-5.6).",
            "Estimated performance is an alarm, not a substitute for real labels: it was "
            "most wrong exactly where drift was most harmful.",
            "Triggers fired on drift, but retraining was never recommended: 0 new eligible "
            "human-validated samples (< 50). Simulated labels are never retraining data.",
            "The no-drift control (normal first half to second half) raised no univariate "
            "alert.",
        ],
        "report": "phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md",
    }


def prometheus_snapshot(metrics):
    """Current values of this API process's own Prometheus metrics (since start-up)."""
    if metrics is None:
        return {"available": False, "why": "metrics not enabled"}
    from prometheus_client.parser import text_string_to_metric_families
    body, _ = metrics.render()
    wanted = {"readme_api_http_requests_total": "requests",
              "readme_api_predictions_total": "predictions",
              "readme_api_models_loaded": "models_loaded",
              "readme_api_prediction_store_available": "store_available",
              "readme_api_models_disagree_total": "models_disagree",
              "readme_api_prediction_log_failures_total": "log_failures",
              "readme_api_feedback_total": "feedback"}
    out = {"available": True, "endpoint": "/metrics", "series": {}}
    for fam in text_string_to_metric_families(body.decode()):
        for s in fam.samples:
            key = wanted.get(s.name) or wanted.get(fam.name)
            if key is None or s.name.endswith("_created"):
                continue
            out["series"].setdefault(key, []).append({"labels": s.labels, "value": s.value})
    return out


def _alert_rules():
    import yaml
    p = PHASE3_ROOT / "monitoring" / "prometheus" / "alert_rules.yml"
    if not p.exists():
        return None
    d = yaml.safe_load(p.read_text()) or {}
    return [{"alert": r.get("alert"), "severity": (r.get("labels") or {}).get("severity"),
             "for": r.get("for"), "summary": (r.get("annotations") or {}).get("summary"),
             "expr": r.get("expr")}
            for g in d.get("groups") or [] for r in g.get("rules") or [] if r.get("alert")]


def _grafana_panels():
    p = PHASE3_ROOT / "monitoring" / "grafana" / "dashboards" / "readme_quality_api.json"
    d = read_json(p)
    if not d:
        return None
    return {"title": d.get("title"), "file": _rel(p),
            "panels": [x.get("title") for x in d.get("panels") or []]}


# ====================================================================== 07 explainability
def explainability(shap_available):
    s = read_json(OUTPUTS_DIR / "shap" / "global_importance_summary.json")
    exp = read_json(OUTPUTS_DIR / "experiments" / "synthetic_v1" / "shap_results.json")
    return {
        "source": {"global": "project_record", "experiment": "simulated",
                   "explain_endpoint": "live"},
        "explain_endpoint_available": shap_available,
        "global": None if s is None else {
            "split": s.get("split"), "n_rows": s.get("n_rows"),
            "code_version": s.get("code_version"), "models_md5": s.get("models_md5"),
            "tasks": s.get("tasks"),
            "tables": {t: read_csv(OUTPUTS_DIR / "shap" / f"global_importance_{t}.csv", 15)
                       for t in ("classifier", "regressor")}},
        "figures": _figures("shap"),
        "experiment": _shap_experiment_summary(exp),
        "model_card_limits": (markdown_sections(PHASE3_ROOT / "governance" / "MODEL_CARD.md",
                                                ["Known limitations and risks",
                                                 "Failure cases to expect"]) or {}),
    }


def _shap_experiment_summary(exp):
    if not exp:
        return None
    examples = []
    for group, rows in (exp.get("examples") or {}).items():
        for r in (rows or [])[:2]:
            x = {k: v for k, v in r.items() if k not in ("readme_text", "text")}
            x["group"] = group
            examples.append(x)
    return {"label": "SIMULATED", "note": exp.get("note"), "examples": examples,
            "global_by_group": exp.get("global_by_group")}


# ====================================================================== 08 feedback & retraining
def feedback_and_retraining(store):
    with store.engine.connect() as c:
        rows = [dict(r) for r in c.execute(select(feedback).order_by(
            feedback.c.id.desc()).limit(200)).mappings()]
        counts = [{"validation_status": r[0], "label_source": r[1], "n": r[2]} for r in
                  c.execute(select(feedback.c.validation_status, feedback.c.label_source,
                                   func.count()).group_by(feedback.c.validation_status,
                                                          feedback.c.label_source))]
        reviews = [dict(r) for r in c.execute(select(feedback_reviews).order_by(
            feedback_reviews.c.id.desc()).limit(200)).mappings()]
    items = []
    for r in rows:
        has_text = bool(r.pop("readme_text", None))
        r["created_at"], r["validated_at"] = iso_utc(r["created_at"]), iso_utc(r["validated_at"])
        r["has_consented_text"] = has_text
        r.pop("id", None)
        items.append(r)
    for r in reviews:
        r["created_at"] = iso_utc(r["created_at"])
        r.pop("id", None)
    cfg = load_config()
    eligible = cfg["retraining"]["eligible_label_sources"]
    n_eligible = sum(x["n"] for x in counts if x["validation_status"] == "validated"
                     and x["label_source"] in eligible)
    return {
        "source": {"feedback": "live", "candidates": "project_record", "config":
                   "project_record"},
        "feedback_enabled": bool(os.environ.get("PHASE3_FEEDBACK_TOKEN")),
        "feedback": items, "counts": counts, "reviews": reviews,
        "eligible_validated_samples": n_eligible,
        "triggers": cfg.get("triggers"), "retraining": cfg.get("retraining"),
        "governance": cfg.get("governance"),
        "candidates": candidates(),
    }


def candidates():
    base = OUTPUTS_DIR / "candidates"
    out = []
    for d in sorted(base.glob("*"), reverse=True) if base.exists() else []:
        if not d.is_dir():
            continue
        man = read_json(d / "manifest.json") or {}
        out.append({"candidate_id": d.name, "purpose": man.get("purpose"),
                    "created_at": man.get("created_at"),
                    "trigger_event_id": man.get("trigger_event_id"),
                    "data": man.get("data"), "recipe": man.get("recipe"),
                    "status": read_json(d / "status.json"),
                    "comparison": read_json(d / "comparison.json")})
    return out


# ====================================================================== 09 audit & reproducibility
PREDICTION_FIELDS = ("prediction_id", "created_at", "endpoint", "traffic_type",
                     "request_status", "http_status", "error_type", "input_sha256",
                     "input_chars", "input_words", "status_label", "classifier_label",
                     "prob_good", "score", "regressor_label", "models_agree", "model_source",
                     "model_version", "classifier_version", "regressor_version",
                     "app_version", "code_version", "latency_ms")


def prediction_rows(store, limit=100, traffic=None, request_status=None):
    """Prediction records, newest first. Never README text (it is not stored)."""
    cols = [predictions.c[f] for f in PREDICTION_FIELDS]
    q = select(*cols)
    if traffic:
        q = q.where(predictions.c.traffic_type == traffic)
    if request_status:
        q = q.where(predictions.c.request_status == request_status)
    q = q.order_by(predictions.c.id.desc()).limit(limit)
    with store.engine.connect() as c:
        rows = [dict(r) for r in c.execute(q).mappings()]
        total = c.execute(select(func.count()).select_from(predictions)).scalar()
    for r in rows:
        r["created_at"] = iso_utc(r["created_at"])
    return {"source": "live", "total": total, "predictions": rows}


def reproducibility():
    from .versioning import code_version
    sel = PROJECT_ROOT / "models" / "selection.json"
    checks = read_json(PROJECT_ROOT / "phase2" / "model_checksums.json")
    return {
        "source": "project_record",
        "code_version": code_version(),
        "model_checksums": checks,
        "selection_file": file_info(sel),
        "pipeline_checks": _pipeline_checks(),
        "dvc_tracked": dvc_info()["tracked"],
        "params": _params(),
        "candidate_manifests": [{"candidate_id": c["candidate_id"], "data": c["data"],
                                 "recipe": c["recipe"]} for c in candidates()],
        "how_to_reproduce": ["git checkout <commit>", "dvc pull", "dvc repro",
                             "python -m phase3.pipeline.retrain --purpose "
                             "reproducibility_check"],
    }


def _params():
    import yaml
    p = PROJECT_ROOT / "params.yaml"
    if not p.exists():
        return None
    d = yaml.safe_load(p.read_text()) or {}
    return {k: d.get(k) for k in ("split", "classification", "tfidf", "lightgbm",
                                  "selection")}


# ====================================================================== 10 governance documents
def governance_documents():
    risk = []
    p = PROJECT_ROOT / "phase2" / "reports" / "model_risk_assessment.md"
    if p.exists():
        for line in p.read_text().splitlines():
            m = re.match(r"^\|\s*(R\d+)\s*\|(.+)\|(.+)\|(.+)\|\s*$", line)
            if m:
                risk.append({"id": m.group(1), "risk": m.group(2).strip(),
                             "evidence": m.group(3).strip(),
                             "severity": m.group(4).strip().strip("*")})
    return {
        "source": "project_record",
        "model_card": markdown_sections(PHASE3_ROOT / "governance" / "MODEL_CARD.md"),
        "governance": markdown_sections(PHASE3_ROOT / "governance" / "GOVERNANCE.md"),
        "risk_register": risk, "risk_file": _rel(p),
    }


# ====================================================================== lifecycle
LIFECYCLE = [
    ("baseline", "Baseline model in place"),
    ("monitoring", "Production monitoring"),
    ("issue", "Drift or performance issue detected"),
    ("recommendation", "Retraining recommendation"),
    ("candidate", "Candidate model created"),
    ("evaluation", "Candidate evaluation"),
    ("decision", "Human approval or rejection"),
    ("promotion", "Model promotion"),
    ("continues", "Monitoring continues"),
    ("rollback", "Rollback if necessary"),
]


def lifecycle_stages(store, registry=None, env=None):
    """The ten lifecycle stages with what has REALLY happened at each.

    state: "done" (happened with real data/records), "partial" (set up, incomplete),
    "simulated" (only shown on the synthetic dataset), "demo" (only in the rollback demo
    registry), "not_yet" (has not happened)."""
    from .audit import audit_rows_for_display
    demo = (env or {}).get("mode") == "demo"

    def events(*types, limit=8):
        return audit_rows_for_display(store.query_audit(event_type=types, limit=limit,
                                                        newest_first=True))

    def ev_brief(rows):
        return [{k: r.get(k) for k in ("event_id", "seq", "created_at", "event_type",
                                       "actor", "actor_type", "outcome", "action", "reason",
                                       "model_version", "record_ref")} for r in rows]

    runs = store.query_monitoring_runs()
    prod_runs = [r for r in runs if r["run_label"] == "production"]
    prod_done = [r for r in prod_runs if r["status"] == "completed"]
    exp = synthetic_experiment()
    cands = candidates()
    versions = (registry or {}).get("versions") or []
    approved = [v for v in versions if v.get("production_approved")]
    prod_alias = ((registry or {}).get("active") or {}).get("version")
    tag = "demo" if demo else "done"
    out = []

    def add(key, state, summary, evidence_events=(), facts=None):
        title = dict(LIFECYCLE)[key]
        out.append({"key": key, "step": len(out) + 1, "title": title, "state": state,
                    "summary": summary, "events": ev_brief(evidence_events),
                    "facts": facts or {}})

    v_text = ", ".join(f"v{v['version']} ({v['approval_status'].replace('_', ' ')}"
                       + (", @" + ", @".join(v["aliases"]) if v["aliases"] else "") + ")"
                       for v in versions) or "registry unavailable"
    add("baseline", "done",
        "Model A (TF-IDF + structure features; Logistic Regression + LightGBM) is the "
        f"baseline. Registry versions: {v_text}.",
        events("deployment", limit=3), {"versions": len(versions)})

    if prod_done:
        add("monitoring", "done", f"{len(prod_done)} production monitoring run(s) completed.",
            events("monitoring_run", limit=5))
    else:
        add("monitoring", "partial",
            "Monitoring is built (NannyML job, Prometheus metrics, Grafana, Streamlit) but no "
            "production run has had enough real traffic yet"
            + (f" ({len(prod_runs)} run(s) stopped with status "
               + ", ".join(sorted({r['status'] for r in prod_runs})) + ")." if prod_runs
               else "."),
            events("monitoring_run", limit=5),
            {"production_runs": len(prod_runs), "all_runs": len(runs)})

    prod_alerts = [r for r in prod_done if (r.get("n_alerts") or 0) > 0]
    if prod_alerts:
        add("issue", "done", f"{len(prod_alerts)} production run(s) raised drift alerts.")
    else:
        sim = [g for g in exp.get("groups", []) if g.get("group") == "drifted.vocabulary"]
        add("issue", "simulated" if exp.get("available") else "not_yet",
            "Not observed in production. Demonstrated on the SIMULATED synthetic dataset: "
            "vocabulary drift, formatting drift and length drift were detected"
            + (f" (vocabulary: {sim[0]['features_shifted']} features shifted)" if sim else "")
            + "." if exp.get("available") else "No production drift alert has been raised.")

    trig = events("retrain_trigger_evaluated", limit=5)
    sim_trig = (exp.get("triggers") or {}).get("runs") or []
    recommended = [e for e in trig if (e.get("details") or {}).get("retrain_recommended")]
    if recommended:
        add("recommendation", "done", "Retraining was recommended by the trigger job.", trig)
    else:
        add("recommendation", "simulated" if sim_trig else "not_yet",
            "Never recommended. Triggers fired on SIMULATED drift "
            f"({sum(1 for r in sim_trig if r['triggered'])}/{len(sim_trig)} runs), but every "
            "recommendation was blocked: 0 new eligible human-validated samples (< 50)."
            if sim_trig else "The trigger job has not recommended retraining.", trig)

    retrain_cands = [c for c in cands if c.get("purpose") not in (None,
                                                                  "reproducibility_check")]
    if retrain_cands:
        add("candidate", "done", f"{len(retrain_cands)} retraining candidate(s) created.",
            events("candidate_created", "training_run", limit=5))
    else:
        add("candidate", "partial" if cands else "not_yet",
            ("Only a reproducibility-check candidate exists ("
             + ", ".join(c["candidate_id"] for c in cands) + "): Model A retrained with the "
             "same recipe and data to prove the pipeline works. No drift-driven candidate.")
            if cands else "No candidate has been created.",
            events("candidate_created", "training_run", limit=5))

    evals = [c for c in cands if c.get("comparison")]
    add("evaluation", ("done" if evals else "not_yet"),
        ("Candidate compared with production on the frozen Phase 1 test set: "
         + "; ".join(f"{c['candidate_id']}: {c['comparison'].get('decision')}" for c in evals))
        if evals else "No candidate evaluation recorded.", events("evaluation", limit=5))

    decisions = events("approval", "rejection", limit=8)
    if decisions:
        add("decision", tag, f"{len(decisions)} approval/rejection decision(s) recorded"
            + (" in the DEMO registry." if demo else "."), decisions)
    else:
        add("decision", "not_yet", "No human has approved or rejected a version. "
            + ("Registry v1 is NOT approved for production." if versions else ""))

    promos = events("promotion", limit=5)
    if promos or prod_alias:
        add("promotion", tag, (f"Alias @production points to v{prod_alias}" if prod_alias
                               else "Promotion recorded")
            + (" (DEMO registry)." if demo else "."), promos)
    else:
        add("promotion", "not_yet", "Nothing has been promoted: no version carries the "
            "@production alias. The live API serves the @candidate registration / model "
            "files.")

    add("continues", out[1]["state"], "Same monitoring as step 2; the cycle continues with "
        "every new batch of predictions.", ())

    rbs = events("rollback", limit=8)
    eligible = [v for v in versions if v.get("eligible_for_rollback")]
    if rbs:
        ok = [r for r in rbs if r.get("outcome") == "success"]
        add("rollback", tag if ok else "partial",
            f"{len(rbs)} rollback attempt(s) recorded, {len(ok)} executed"
            + (" in the DEMO registry." if demo else "."), rbs)
    else:
        add("rollback", "not_yet",
            "No rollback has happened. "
            + (f"{len(eligible)} approved version(s) eligible." if eligible else
               "None is possible yet: there is no approved earlier version."))
    return {"source": "live", "environment": env, "approved_versions": len(approved),
            "stages": out}
