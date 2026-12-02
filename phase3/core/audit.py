"""Audit trail: append-only records of model lifecycle events.

Event types (free text is allowed, these are the ones Phase 3 writes):
    training_run, candidate_created, evaluation, approval, rejection, promotion,
    rollback, retrain_trigger_evaluated, feedback_added, feedback_validated,
    monitoring_run
"""
import logging

from .storage import Store
from .versioning import code_version

log = logging.getLogger("phase3.audit")

EVENT_TYPES = ("training_run", "candidate_created", "evaluation", "approval", "rejection",
               "promotion", "rollback", "retrain_trigger_evaluated", "feedback_added",
               "feedback_validated", "monitoring_run")


def record_event(event_type, actor, details=None, model_name=None, model_version=None,
                 run_id=None, store=None):
    """Write one audit event and log it. Returns the event_id."""
    store = store or Store()
    event_id = store.insert_audit({
        "event_type": event_type, "actor": actor, "model_name": model_name,
        "model_version": None if model_version is None else str(model_version),
        "run_id": run_id, "code_version": code_version(), "details": details or {}})
    log.info("audit event=%s id=%s actor=%s model=%s version=%s", event_type, event_id,
             actor, model_name, model_version)
    return event_id
