"""Read-only endpoints behind the web app's MLOps Control Centre.

All of them need an auditor or administrator token (header X-Admin-Token), exactly like
the existing /admin/* endpoints in admin_api.py, and all of them only READ. The one
write-like action, rollback, stays in admin_api.py (POST /admin/rollback, admin only).

  GET /admin/context                 which registry/store this server shows (project or DEMO)
  GET /admin/overview                01 project overview: serving model, counts, metrics
  GET /admin/data                    02 dataset, cleaning, EDA, DVC
  GET /admin/development             03 experiments, Model A selection, comparisons
  GET /admin/mlflow                  04 MLflow experiments, runs, registry, aliases
  GET /admin/delivery                05 endpoints, CI workflow, Docker, Render, tests
  GET /admin/monitoring              06 production monitoring + SIMULATED experiment
  GET /admin/explainability          07 SHAP
  GET /admin/feedback                08 feedback, triggers, candidates
  GET /admin/predictions             09 prediction records (no README text)
  GET /admin/reproducibility         09 checksums, data versions, recipe
  GET /admin/export/{kind}           09 audit or prediction records as CSV/JSON (recorded
                                        in the audit trail as a data_export event)
  GET /admin/governance-docs         10 model card, governance procedure, risk register
  GET /admin/lifecycle/stages        model lifecycle: what really happened at each stage
  GET /admin/figures/{group}/{name}  allow-listed report figures (PNG/JPG)
"""
import csv
import io
import json
import logging
from typing import Optional

from fastapi import Header, Query
from fastapi.responses import FileResponse, JSONResponse, Response

from . import control_centre as cc
from . import model_registry as mr

log = logging.getLogger("phase3.control_centre")


def install_control_centre_routes(app, integration, check, model_active, identify):
    service = integration.service

    def store():
        return integration.logger.store

    def guarded(fn):
        """Run fn(); a failure becomes a clear 503 'unavailable' instead of a 500."""
        try:
            return fn()
        except Exception as e:                                  # pragma: no cover - logged
            log.exception("control centre data unavailable")
            return JSONResponse(status_code=503, content={"error": {
                "code": "unavailable", "message": f"{type(e).__name__}: {e}"[:300]}})

    def shap_available():
        return any(getattr(r, "path", None) == "/explain" for r in app.routes)

    @app.get("/admin/context", summary="Control Centre: environment of this server")
    def cc_context(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.environment(service.info))

    @app.get("/admin/overview", summary="Control Centre 01: project overview")
    def cc_overview(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.overview(store(), model_active()))

    @app.get("/admin/data", summary="Control Centre 02: data management")
    def cc_data(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(cc.data_management)

    @app.get("/admin/development", summary="Control Centre 03: model development")
    def cc_development(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(cc.model_development)

    @app.get("/admin/mlflow", summary="Control Centre 04: MLflow tracking and registry")
    def cc_mlflow(x_admin_token: Optional[str] = Header(None),
                  max_runs: int = Query(60, ge=1, le=500)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.mlflow_overview(max_runs))

    @app.get("/admin/delivery", summary="Control Centre 05: production and CI/CD")
    def cc_delivery(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.delivery(app))

    @app.get("/admin/monitoring", summary="Control Centre 06: model monitoring")
    def cc_monitoring(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.monitoring(store(), integration.metrics))

    @app.get("/admin/explainability", summary="Control Centre 07: SHAP explanations")
    def cc_explainability(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.explainability(shap_available()))

    @app.get("/admin/feedback", summary="Control Centre 08: feedback and retraining")
    def cc_feedback(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.feedback_and_retraining(store()))

    @app.get("/admin/predictions", summary="Control Centre 09: prediction records")
    def cc_predictions(x_admin_token: Optional[str] = Header(None),
                       limit: int = Query(100, ge=1, le=1000),
                       traffic_type: Optional[str] = None,
                       request_status: Optional[str] = None):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(lambda: cc.prediction_rows(store(), limit, traffic_type or None,
                                                  request_status or None))

    @app.get("/admin/reproducibility", summary="Control Centre 09: reproducibility")
    def cc_reproducibility(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(cc.reproducibility)

    @app.get("/admin/export/{kind}", summary="Control Centre 09: export audit or prediction "
                                             "records (CSV or JSON, no README text)")
    def cc_export(kind: str, x_admin_token: Optional[str] = Header(None),
                  format: str = Query("csv", pattern="^(csv|json)$")):
        if (e := check(x_admin_token)) is not None:
            return e
        if kind not in ("audit", "predictions"):
            return JSONResponse(status_code=404, content={"error": {
                "code": "not_found", "message": "kind must be 'audit' or 'predictions'"}})
        if kind == "audit":
            from .audit import audit_rows_for_display
            rows = audit_rows_for_display(store().query_audit())
            cols = ["seq", "event_id", "created_at", "event_type", "actor", "actor_type",
                    "action", "outcome", "reason", "model_name", "model_version", "run_id",
                    "record_ref", "code_version", "details", "prev_hash", "record_hash",
                    "legacy"]
        else:
            rows = cc.prediction_rows(store(), limit=1_000_000)["predictions"]
            cols = list(cc.PREDICTION_FIELDS)
        name, _ = identify(x_admin_token)
        from .audit import record_event
        try:
            record_event("data_export", name, store=store(), actor_type="user",
                         record_ref=f"GET /admin/export/{kind}",
                         action=f"Exported {len(rows)} {kind} record(s) as {format.upper()}",
                         details={"kind": kind, "format": format, "rows": len(rows)})
        except Exception:                                         # never block the export
            log.exception("could not record the export audit event")
        fname = f"readme_quality_{kind}.{format}"
        headers = {"Content-Disposition": f'attachment; filename="{fname}"'}
        if format == "json":
            return Response(json.dumps(rows, default=str, indent=1),
                            media_type="application/json", headers=headers)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            r = dict(r)
            if "details" in r:
                r["details"] = json.dumps(r.get("details"), sort_keys=True, default=str)
            w.writerow(r)
        return Response(buf.getvalue(), media_type="text/csv", headers=headers)

    @app.get("/admin/governance-docs", summary="Control Centre 10: model card, governance, "
                                               "risk register")
    def cc_governance_docs(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        return guarded(cc.governance_documents)

    @app.get("/admin/lifecycle/stages", summary="Model lifecycle stages and their real state")
    def cc_lifecycle(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e

        def build():
            try:
                reg = mr.list_versions(mr.PRODUCTION_ALIAS)
            except Exception:
                reg = None
            return cc.lifecycle_stages(store(), reg, cc.environment(service.info))
        return guarded(build)

    @app.get("/admin/figures/{group}/{name}", include_in_schema=False)
    def cc_figure(group: str, name: str, x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        p = cc.figure_path(f"{group}/{name}")
        if p is None:
            return JSONResponse(status_code=404, content={"error": {
                "code": "not_found", "message": "unknown figure"}})
        return FileResponse(p, headers={"Cache-Control": "private, max-age=300"})

    return app
