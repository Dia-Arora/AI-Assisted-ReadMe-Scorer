"""Model administration and audit endpoints (Phase 3, added to the existing FastAPI app).

Public (no token)
  GET  /model/active          which model version the API serves right now, and whether
                              it matches the registry alias and is approved
Auditor or admin token (header X-Admin-Token)
  GET  /admin/whoami          who the token belongs to and their role
  GET  /admin/models          registered version pairs, approval status, aliases,
                              rollback eligibility
  GET  /admin/rollbacks       rollback history (every attempt, incl. refused ones)
  GET  /admin/lifecycle       approvals, rejections, promotions, rollbacks, deployments
  GET  /admin/audit           audit trail (filter by event type, newest first)
  GET  /admin/integrity       ALCOA+ evidence: live checks of the stored records
Admin token only
  POST /admin/rollback        controlled rollback to an earlier approved version
More read-only endpoints for the web app's MLOps Control Centre (auditor or admin token):
see phase3/core/control_centre_api.py.

Tokens (environment variables; nothing is enabled when neither is set):
  PHASE3_ADMIN_TOKENS    "Name=token,Other Name=token2"   may roll back and read
  PHASE3_AUDITOR_TOKENS  same format                      may only read
The administrator identity stored in the audit trail comes from the token, not from
anything the caller types. Tokens are never logged or stored. Refused rollback attempts
(no token, wrong token, auditor token) are recorded as `admin_access_denied` events.
"""
import hmac
import logging
import os
from pathlib import Path
from typing import Optional

from fastapi import Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import model_registry as mr
from .audit import audit_rows_for_display, record_event
from .prediction_logger import describe_models
from .storage import iso_utc

log = logging.getLogger("phase3.admin")
TOKEN_HEADER = "X-Admin-Token"


class RollbackRequest(BaseModel):
    target_version: int = Field(..., ge=1, description="Registry version to restore")
    reason: str = Field(..., description=f"Why (at least {mr.MIN_REASON_CHARS} characters)")
    dry_run: bool = Field(False, description="Only run the checks; change nothing")


def _parse_tokens(value):
    out = []
    for part in (value or "").split(","):
        if "=" in part:
            name, token = part.split("=", 1)
            if name.strip() and token.strip():
                out.append((name.strip(), token.strip()))
    return out


def identify(token):
    """(name, role) for a token, or (None, None). Constant-time comparison."""
    found = (None, None)
    for role, var in (("admin", "PHASE3_ADMIN_TOKENS"), ("auditor", "PHASE3_AUDITOR_TOKENS")):
        for name, secret in _parse_tokens(os.environ.get(var)):
            if hmac.compare_digest((token or "").encode(), secret.encode()) and found[0] is None:
                found = (name, role)
    return found


def admin_enabled():
    return bool(_parse_tokens(os.environ.get("PHASE3_ADMIN_TOKENS"))
                or _parse_tokens(os.environ.get("PHASE3_AUDITOR_TOKENS")))


def _sqlite_missing(uri):
    return bool(uri and uri.startswith("sqlite:///")
                and not Path(uri.replace("sqlite:///", "")).exists())


def _err(status, code, message, **extra):
    return JSONResponse(status_code=status, content={"error": {"code": code,
                                                               "message": message, **extra}})


def install_admin_routes(app, integration):
    service = integration.service

    def store():
        return integration.logger.store

    def served():
        source, cv, rv, mv = describe_models(service.info)
        return {"source": source, "alias": service.info.get("alias"),
                "model_version": mv, "classifier_version": cv, "regressor_version": rv,
                "loaded_at": iso_utc(_ts(service.loaded_at)),
                "models": service.info.get("models")}

    def check(token, need="auditor"):
        """None if allowed, else an error response."""
        if not admin_enabled():
            return _err(503, "admin_disabled", "Administration is disabled on this server "
                        "(PHASE3_ADMIN_TOKENS / PHASE3_AUDITOR_TOKENS are not set).")
        name, role = identify(token)
        if name is None:
            return _err(401, "unauthorized", f"missing or invalid {TOKEN_HEADER}")
        if need == "admin" and role != "admin":
            return _err(403, "forbidden", f"{name} has the '{role}' role; only administrators "
                        "can do this")
        return None

    # ---------------------------------------------------------------- public
    @app.get("/model/active", summary="Model version served right now (Phase 3)")
    def model_active():
        out = {"serving": served(), "registry": None, "consistent_with_registry": None,
               "production_alias": None}
        try:
            uri = mr.tracking_uri()
            if _sqlite_missing(uri):
                raise FileNotFoundError(f"MLflow registry not found at {uri}")
            prod = mr.active_version(mr.PRODUCTION_ALIAS, uri=uri)
            out["production_alias"] = prod
            if service.info.get("source") == "registry":
                alias = service.info.get("alias")
                reg = prod if alias == mr.PRODUCTION_ALIAS else mr.active_version(alias, uri=uri)
                out["registry"] = reg
                sv = {n: int(m["version"]) for n, m in (service.info.get("models") or {}).items()}
                out["consistent_with_registry"] = sv == reg["per_model"]
                out["serving_approved_for_production"] = (alias == mr.PRODUCTION_ALIAS
                                                          and reg["approved"])
            else:
                out["serving_approved_for_production"] = False
                out["note"] = ("This server serves the model FILES (MODEL_SOURCE=files); "
                               "registry rollback does not apply to it.")
        except Exception as e:                           # registry not reachable
            out["registry_error"] = f"{type(e).__name__}: {e}"[:200]
        out["rollback_available"] = (service.info.get("source") == "registry"
                                     and service.info.get("alias") == mr.PRODUCTION_ALIAS)
        return out

    # ---------------------------------------------------------------- read (auditor+)
    @app.get("/admin/whoami", include_in_schema=True, summary="Role of an admin token")
    def whoami(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        name, role = identify(x_admin_token)
        return {"name": name, "role": role, "can_rollback": role == "admin"}

    @app.get("/admin/models", summary="Registered versions, approval status, eligibility")
    def admin_models(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        try:
            uri = mr.tracking_uri()
            if _sqlite_missing(uri):
                raise FileNotFoundError(f"MLflow registry not found at {uri}")
            return mr.list_versions(mr.PRODUCTION_ALIAS)
        except Exception as ex:
            return _err(503, "registry_unavailable", f"{type(ex).__name__}: {ex}"[:200])

    @app.get("/admin/rollbacks", summary="Rollback history (all attempts)")
    def admin_rollbacks(x_admin_token: Optional[str] = Header(None),
                        limit: int = Query(50, ge=1, le=500)):
        if (e := check(x_admin_token)) is not None:
            return e
        return {"rollbacks": mr.rollback_history(store(), limit)}

    @app.get("/admin/lifecycle", summary="Recent model lifecycle events")
    def admin_lifecycle(x_admin_token: Optional[str] = Header(None),
                        limit: int = Query(50, ge=1, le=500)):
        if (e := check(x_admin_token)) is not None:
            return e
        return {"events": mr.lifecycle_history(store(), limit)}

    @app.get("/admin/audit", summary="Audit trail, newest first")
    def admin_audit(x_admin_token: Optional[str] = Header(None),
                    event_type: Optional[str] = None,
                    limit: int = Query(100, ge=1, le=1000)):
        if (e := check(x_admin_token)) is not None:
            return e
        rows = store().query_audit(event_type=event_type or None, limit=limit,
                                   newest_first=True)
        return {"events": audit_rows_for_display(rows), "head": _head(store())}

    @app.get("/admin/integrity", summary="ALCOA+ evidence from live checks")
    def admin_integrity(x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token)) is not None:
            return e
        from .integrity import integrity_report
        return integrity_report(store(), serving=model_active())

    # ---------------------------------------------------------------- rollback (admin)
    @app.post("/admin/rollback", summary="Roll the production model back to an earlier "
                                         "approved version (admin token)")
    def admin_rollback(req: RollbackRequest, x_admin_token: Optional[str] = Header(None)):
        if (e := check(x_admin_token, need="admin")) is not None:
            if e.status_code in (401, 403):
                name, role = identify(x_admin_token)
                record_event("admin_access_denied", name or "unknown (no valid token)",
                             store=store(), outcome="denied", actor_type="user",
                             model_version=str(req.target_version),
                             record_ref="POST /admin/rollback",
                             action=f"Rollback to version {req.target_version} refused: "
                                    + ("auditor role cannot roll back" if name
                                       else "missing or invalid admin token"),
                             details={"endpoint": "/admin/rollback", "role": role,
                                      "http_status": e.status_code,
                                      "requested_version": req.target_version})
            return e
        name, role = identify(x_admin_token)
        if service.info.get("source") != "registry" or \
                service.info.get("alias") != mr.PRODUCTION_ALIAS:
            msg = ("This API serves "
                   + (f"the registry alias '{service.info.get('alias')}'"
                      if service.info.get("source") == "registry" else "the model files")
                   + f"; rollback moves '{mr.PRODUCTION_ALIAS}'. Start the API with "
                     "MODEL_SOURCE=registry MODEL_REGISTRY_ALIAS=production.")
            record_event("rollback", name, store=store(), outcome="rejected",
                         model_version=str(req.target_version), reason=req.reason or None,
                         record_ref="POST /admin/rollback",
                         action=f"Rollback to version {req.target_version} rejected: API "
                                "does not serve the production alias",
                         details={"refused_because": msg, "auth_method": "api_token",
                                  "serving": served()})
            return _err(409, "not_serving_production", msg)
        try:
            res = mr.rollback(req.target_version, name, req.reason, alias=mr.PRODUCTION_ALIAS,
                              store=store(), execute=not req.dry_run,
                              auth_method="api_token", actor_role=role,
                              reload_fn=integration.reload_models,
                              verify_fn=integration.verify_serving)
        except mr.RollbackError as ex:
            return _err(ex.status, f"rollback_{ex.outcome}", str(ex),
                        details=_jsonable(ex.details))
        res["serving_now"] = served()
        return _jsonable(res)

    # read-only data for the web app's MLOps Control Centre (same token check)
    from .control_centre_api import install_control_centre_routes
    install_control_centre_routes(app, integration, check, model_active, identify)
    return app


def _ts(epoch):
    from datetime import datetime, timezone
    return None if epoch is None else datetime.fromtimestamp(epoch, tz=timezone.utc)


def _head(store):
    h = store.audit_head() or {}
    return {"last_seq": h.get("last_seq"), "last_hash": h.get("last_hash")}


def _jsonable(obj):
    import json
    return json.loads(json.dumps(obj, default=str))
