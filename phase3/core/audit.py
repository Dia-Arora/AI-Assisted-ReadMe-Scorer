"""Audit trail: append-only, hash-chained records of model lifecycle and data events.

Every event records (ALCOA+ fields, checked here before anything is written):
    event_id      unique id (UUID4)                       - Consistent
    seq           gap-free sequence number                - Complete
    created_at    server UTC time at the moment of writing - Contemporaneous
    event_type    one of EVENT_TYPES                      - Consistent
    actor         person or system process                - Attributable
    actor_type    "user" or "system"                      - Attributable
    action        one readable sentence                   - Legible
    outcome       success / rejected / denied / failed / dry_run   - Accurate
    reason        why (required for approvals, rejections, promotions, rollbacks)
    model_name / model_version   related model, when there is one
    record_ref    related prediction / feedback / monitoring run / candidate id
    details       structured JSON (README text, tokens and secrets are redacted)
    prev_hash / record_hash      SHA-256 hash chain       - Original

Records are never updated or deleted (SQLite triggers refuse it, see storage.py), and
phase3/core/integrity.py re-checks the chain.
"""
import logging
import re

from .storage import Store
from .versioning import code_version

log = logging.getLogger("phase3.audit")

EVENT_TYPES = ("training_run", "candidate_created", "evaluation", "approval", "rejection",
               "promotion", "rollback", "deployment", "retrain_trigger_evaluated",
               "retrain_trigger_simulated", "feedback_added", "feedback_validated",
               "monitoring_run", "admin_access_denied", "data_export",
               "reproducibility_check")
OUTCOMES = ("success", "rejected", "denied", "failed", "dry_run")
ACTOR_TYPES = ("user", "system")
# A person must say why. Only for actions that went ahead (or were checked as a dry run).
REASON_REQUIRED = ("approval", "rejection", "promotion", "rollback")
# Events about a specific model version must say which one.
MODEL_VERSION_REQUIRED = ("approval", "rejection", "promotion", "rollback", "deployment",
                          "training_run", "candidate_created", "evaluation")
# Processes, not people (used when actor_type is not given).
SYSTEM_ACTORS = ("api", "api-startup", "nannyml_job", "trigger_job", "retrain_pipeline",
                 "trigger_job (experiment store)")

DEFAULT_ACTIONS = {
    "training_run": "Retraining run completed",
    "candidate_created": "Candidate model created (pending review)",
    "evaluation": "Candidate evaluated against production on the frozen test split",
    "approval": "Model approved",
    "rejection": "Model rejected",
    "promotion": "Model promoted (registry alias moved)",
    "rollback": "Model rolled back to an earlier approved version",
    "deployment": "API started serving a model",
    "retrain_trigger_evaluated": "Retraining trigger evaluated (recommendation only)",
    "retrain_trigger_simulated": "Retraining trigger evaluated on SIMULATED data",
    "feedback_added": "Feedback label added (pending review)",
    "feedback_validated": "Feedback review status changed",
    "monitoring_run": "NannyML monitoring run recorded",
    "admin_access_denied": "Administrative request refused",
    "data_export": "Audit or prediction records exported",
    "reproducibility_check": "Reproducibility check: model loaded twice, same README, results compared",
}

# Never stored in audit details: README content and credentials.
_SECRET_KEYS = {"text", "readme_text", "readme", "content", "token", "password", "secret",
                "api_key", "apikey", "authorization", "admin_token", "x_admin_token",
                "x_feedback_token", "credentials"}
_SECRET_SUFFIXES = ("_token", "_secret", "_password", "_api_key")
_URI_USERINFO = re.compile(r"(\w+://)[^/@\s]+@")
MAX_DETAIL_CHARS = 2000
REDACTED = "[redacted]"


class AuditError(ValueError):
    """An audit event is missing a required field; nothing was written."""


def redact_uri(uri):
    """Drop user:password@ from a URI before it is stored or shown."""
    return _URI_USERINFO.sub(r"\1***@", uri) if isinstance(uri, str) else uri


def sanitize(value, key=None):
    """Copy of `value` with README text, tokens and secrets removed and long text cut."""
    if key is not None:
        k = str(key).lower()
        if k in _SECRET_KEYS or k.endswith(_SECRET_SUFFIXES):
            return REDACTED
    if isinstance(value, dict):
        return {k: sanitize(v, k) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        value = redact_uri(value)
        if len(value) > MAX_DETAIL_CHARS:
            return value[:MAX_DETAIL_CHARS] + f"... [{len(value) - MAX_DETAIL_CHARS} chars cut]"
    return value


def _blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def record_event(event_type, actor, details=None, model_name=None, model_version=None,
                 run_id=None, store=None, *, action=None, outcome="success", reason=None,
                 record_ref=None, actor_type=None):
    """Validate and write one audit event. Returns the event_id.

    Raises AuditError (and writes nothing) when a required field is missing."""
    if event_type not in EVENT_TYPES:
        raise AuditError(f"unknown event_type {event_type!r}; use one of {EVENT_TYPES}")
    if _blank(actor):
        raise AuditError("actor is required (who or what performed the action)")
    if outcome not in OUTCOMES:
        raise AuditError(f"outcome must be one of {OUTCOMES}")
    actor_type = actor_type or ("system" if actor in SYSTEM_ACTORS else "user")
    if actor_type not in ACTOR_TYPES:
        raise AuditError(f"actor_type must be one of {ACTOR_TYPES}")
    if outcome in ("success", "dry_run"):
        if event_type in REASON_REQUIRED and _blank(reason):
            raise AuditError(f"a reason is required for {event_type}")
        if event_type in MODEL_VERSION_REQUIRED and _blank(model_version):
            raise AuditError(f"model_version is required for {event_type}")
    store = store or Store()
    row = {
        "event_type": event_type, "actor": str(actor)[:128], "actor_type": actor_type,
        "action": action or DEFAULT_ACTIONS[event_type], "outcome": outcome,
        "reason": None if _blank(reason) else sanitize(str(reason)),
        "model_name": model_name,
        "model_version": None if model_version is None else str(model_version),
        "run_id": run_id, "record_ref": None if record_ref is None else str(record_ref)[:128],
        "code_version": code_version(), "details": sanitize(details or {})}
    event_id = store.insert_audit(row)
    log.info("audit event=%s outcome=%s id=%s actor=%s model=%s version=%s ref=%s",
             event_type, outcome, event_id, actor, model_name, model_version, record_ref)
    return event_id


def audit_rows_for_display(rows):
    """Audit rows as plain JSON-able dicts with the one timestamp format."""
    from .storage import iso_utc
    out = []
    for r in rows:
        d = dict(r)
        d["created_at"] = iso_utc(d.get("created_at"))
        d.pop("id", None)
        d["legacy"] = d.get("record_hash") is None
        out.append(d)
    return out


def export_csv(path, store=None):
    """Write the full audit trail to a CSV file (for inspection outside the app)."""
    import csv
    import json
    rows = audit_rows_for_display((store or Store()).query_audit())
    cols = ["seq", "event_id", "created_at", "event_type", "actor", "actor_type", "action",
            "outcome", "reason", "model_name", "model_version", "run_id", "record_ref",
            "code_version", "details", "prev_hash", "record_hash", "legacy"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            r["details"] = json.dumps(r.get("details"), sort_keys=True, default=str)
            w.writerow(r)
    return len(rows)


def main(argv=None):
    """python -m phase3.core.audit export --out audit.csv  |  list [--limit N]"""
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Read or export the audit trail (read-only).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--out", required=True)
    li = sub.add_parser("list")
    li.add_argument("--limit", type=int, default=20)
    li.add_argument("--type")
    a = ap.parse_args(argv)
    if a.cmd == "export":
        print(f"{export_csv(a.out)} audit events written to {a.out}")
    else:
        rows = Store().query_audit(event_type=a.type, limit=a.limit, newest_first=True)
        for r in audit_rows_for_display(rows):
            print(json.dumps({k: r.get(k) for k in ("seq", "created_at", "event_type", "actor",
                                                     "outcome", "model_version", "action",
                                                     "reason")}, default=str))


if __name__ == "__main__":
    main()
