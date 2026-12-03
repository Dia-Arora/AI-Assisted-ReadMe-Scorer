"""ALCOA+ evidence: live checks of the stored records (read-only).

`integrity_report(store)` re-checks what is actually in the database. It does not claim
compliance with any regulation; each principle lists the controls in the code, a status
("implemented" or "partial", decided by the authors and explained in `limits`), and the
result of the live checks right now.

    python -m phase3.core.integrity            # report for phase3/outputs/phase3.db
    python -m phase3.core.integrity --db sqlite:////path/to/other.db
"""
import json
from datetime import datetime, timezone

from .audit import (ACTOR_TYPES, EVENT_TYPES, MODEL_VERSION_REQUIRED, OUTCOMES,
                    REASON_REQUIRED)
from .storage import (GENESIS_HASH, GUARD_TRIGGERS, _as_utc, audit_record_hash, iso_utc,
                      now)

REQUIRED_AUDIT_FIELDS = ("event_id", "seq", "created_at", "event_type", "actor", "actor_type",
                         "action", "outcome", "code_version", "record_hash")


def _check(name, passed, detail):
    return {"name": name, "passed": bool(passed), "detail": detail}


# ---------------------------------------------------------------- audit trail
def verify_audit_chain(store):
    """Re-compute every hash and link. Legacy rows (before the upgrade) are counted only."""
    rows = store.query_audit()
    legacy, chained, problems = 0, 0, []
    prev_hash, expected_seq, chain_started = GENESIS_HASH, 1, False
    for r in rows:
        if r.get("record_hash") is None:
            if chain_started:
                problems.append(f"row id {r['id']} has no hash but was written after the "
                                "chain started (inserted outside the application?)")
            legacy += 1
            continue
        chain_started = True
        chained += 1
        if r.get("seq") != expected_seq:
            problems.append(f"sequence gap: expected {expected_seq}, found {r.get('seq')} "
                            f"(event {r['event_id']})")
            expected_seq = (r.get("seq") or expected_seq)
        if r.get("prev_hash") != prev_hash:
            problems.append(f"seq {r.get('seq')}: link to previous event broken")
        if audit_record_hash(r) != r["record_hash"]:
            problems.append(f"seq {r.get('seq')}: content does not match its hash (edited?)")
        prev_hash = r["record_hash"]
        expected_seq += 1
    head = store.audit_head() or {}
    if head and head.get("last_seq") != expected_seq - 1:
        problems.append(f"chain head says {head.get('last_seq')} events, found "
                        f"{expected_seq - 1} (events deleted from the end?)")
    if head and chained and head.get("last_hash") != prev_hash:
        problems.append("chain head hash does not match the last event")
    return {"ok": not problems, "chained_events": chained, "legacy_events": legacy,
            "head_seq": head.get("last_seq"), "problems": problems[:20]}


def missing_audit_fields(store):
    """Chained events that lack a required ALCOA+ field."""
    bad = []
    for r in store.query_audit():
        if r.get("record_hash") is None:
            continue
        missing = [f for f in REQUIRED_AUDIT_FIELDS
                   if r.get(f) is None or (isinstance(r.get(f), str) and not r[f].strip())]
        if r.get("event_type") not in EVENT_TYPES:
            missing.append("event_type (unknown value)")
        if r.get("outcome") not in OUTCOMES:
            missing.append("outcome (unknown value)")
        if r.get("actor_type") not in ACTOR_TYPES:
            missing.append("actor_type (unknown value)")
        if r.get("outcome") in ("success", "dry_run"):
            if r.get("event_type") in REASON_REQUIRED and not r.get("reason"):
                missing.append("reason")
            if r.get("event_type") in MODEL_VERSION_REQUIRED and not r.get("model_version"):
                missing.append("model_version")
        if missing:
            bad.append({"seq": r.get("seq"), "event_type": r.get("event_type"),
                        "missing": missing})
    return bad


def timestamp_problems(store):
    """Chained events must be in time order (server clock, UTC)."""
    last, out = None, []
    for r in store.query_audit():
        if r.get("record_hash") is None:
            continue
        t = _as_utc(r["created_at"])
        if last is not None and t < last:
            out.append(f"seq {r.get('seq')} is earlier than the event before it")
        if t > now():
            out.append(f"seq {r.get('seq')} is in the future")
        last = t
    return out


# ---------------------------------------------------------------- predictions / feedback
def prediction_checks(store):
    from sqlalchemy import func, select
    from .storage import feedback, feedback_reviews, predictions
    with store.engine.connect() as c:
        n = c.execute(select(func.count()).select_from(predictions)).scalar()
        no_version = c.execute(select(func.count()).select_from(predictions).where(
            predictions.c.request_status == "success",
            (predictions.c.model_version.is_(None)) | (predictions.c.score.is_(None)))).scalar()
        n_fb = c.execute(select(func.count()).select_from(feedback)).scalar()
        orphan = c.execute(select(func.count()).select_from(feedback).where(
            ~feedback.c.prediction_id.in_(select(predictions.c.prediction_id)))).scalar()
        reviewed = c.execute(select(func.count()).select_from(feedback).where(
            feedback.c.validation_status != "pending")).scalar()
        reviewed_with_history = c.execute(select(func.count(func.distinct(
            feedback_reviews.c.feedback_id)))).scalar()
        unsourced = c.execute(select(func.count()).select_from(feedback).where(
            (feedback.c.label_source.is_(None)) | (feedback.c.feedback_source.is_(None)))).scalar()
    return {"predictions": n, "successful_without_model_version_or_score": no_version,
            "feedback": n_fb, "feedback_without_prediction": orphan,
            "reviewed_feedback": reviewed,
            "reviewed_feedback_with_history": reviewed_with_history,
            "feedback_without_source": unsourced}


def storage_info(store):
    url = store.url
    info = {"backend": store.engine.dialect.name, "persistent": url != "sqlite:///:memory:"}
    if url.startswith("sqlite:///") and info["persistent"]:
        from pathlib import Path
        p = Path(url[len("sqlite:///"):])
        info.update(path=str(p), exists=p.exists(),
                    size_bytes=p.stat().st_size if p.exists() else None)
        with store.engine.connect() as c:
            from sqlalchemy import text
            info["journal_mode"] = c.execute(text("PRAGMA journal_mode")).scalar()
    return info


# ---------------------------------------------------------------- the report
PRINCIPLES = [
    ("Attributable", "partial",
     ["every audit event has actor + actor_type (core/audit.py record_event)",
      "API administrators are identified by their token, not by typed text "
      "(core/admin_api.py identify)",
      "CLI actions also record the operating-system user (core/model_registry.py _os_user)",
      "predictions record the model version, app and code version that produced them"],
     "Tokens are shared secrets in environment variables, not personal accounts with "
     "passwords/SSO. CLI names (--by) are typed by the user. Predictions are anonymous "
     "by design (public tool, no user accounts)."),
    ("Legible", "implemented",
     ["one readable `action` sentence per event plus structured JSON details",
      "admin page in the web app, Streamlit 'History & audit' page, CSV export "
      "(python -m phase3.core.audit export)"],
     "Details are JSON; very long values are cut at 2,000 characters."),
    ("Contemporaneous", "implemented",
     ["audit timestamps are set by the server at insert time, in UTC; passing a timestamp "
      "is refused (core/storage.py insert_audit)",
      "prediction records are written in the same request that produced the prediction"],
     "Relies on the server clock being correct (no trusted time source)."),
    ("Original", "partial",
     ["SQLite triggers refuse UPDATE/DELETE on predictions, audit_events, monitoring_runs "
      "and feedback_reviews, and any change to a feedback row except its review fields",
      "every feedback review change is kept in feedback_reviews (old -> new status)",
      "SHA-256 hash chain over audit events detects edits, deletions and insertions",
      "new model versions are registered; existing versions are never overwritten",
      "README text is never stored with predictions (SHA-256 hash only)"],
     "Anyone with write access to the database file can drop the triggers or replace the "
     "file; the hash chain is not anchored outside the database. MLflow version tags "
     "(approval status) are mutable - their history is kept in the audit trail. On "
     "PostgreSQL the triggers are not installed (hash chain only)."),
    ("Accurate", "implemented",
     ["the model version stored with a prediction comes from the model actually loaded",
      "rollback targets must be approved, keep threshold 61 / band 56-66, and pass a "
      "load-and-predict check; after the switch a prediction through the API must report "
      "the new version, otherwise the alias is moved back",
      "feedback rules: valid labels, label/score consistency, the README hash must match"],
     "Smoke predictions check that outputs are valid, not that the model is good."),
    ("Complete", "implemented",
     ["required fields are checked before an event is written (AuditError otherwise)",
      "gap-free sequence numbers + chain head detect missing events",
      "refused and failed actions are recorded too (outcome rejected / denied / failed)"],
     "Events written before this upgrade (legacy) lack the new fields."),
    ("Consistent", "implemented",
     ["one timestamp format (UTC, ISO-8601, microseconds)", "UUID4 ids for all records",
      "fixed vocabularies for event_type, outcome and actor_type",
      "the same record_event() is used by the API, CLI and pipelines"],
     ""),
    ("Enduring", "partial",
     ["records are stored in a database file (SQLite, WAL journal) or in a database server "
      "set with PHASE3_DB_URL; model versions in the MLflow registry"],
     "No automatic backup. On Render the container disk is temporary: the SQLite store is "
     "lost on every redeploy unless PHASE3_DB_URL points to a managed database."),
    ("Available", "implemented",
     ["token-protected read endpoints (/admin/audit, /admin/rollbacks, /admin/lifecycle, "
      "/admin/integrity), the admin page, the Streamlit dashboard and CSV export"],
     "Only as available as the database itself (see Enduring)."),
]


def integrity_report(store, serving=None):
    chain = verify_audit_chain(store)
    missing = missing_audit_fields(store)
    times = timestamp_problems(store)
    guards = store.installed_guards()
    preds = prediction_checks(store)
    storage = storage_info(store)
    all_guards = sorted(GUARD_TRIGGERS)
    checks = {
        "Attributable": [
            _check("audit events with actor and actor type",
                   not any(set(m["missing"]) & {"actor", "actor_type",
                                                "actor_type (unknown value)"}
                           for m in missing),
                   f"{chain['chained_events']} hash-chained events checked")],
        "Legible": [
            _check("every event has a readable action", not any("action" in m["missing"]
                                                                for m in missing),
                   "action sentence present on all chained events")],
        "Contemporaneous": [
            _check("audit timestamps in order and not in the future", not times,
                   "; ".join(times[:3]) or "all chained events in time order")],
        "Original": [
            _check("append-only guards installed", set(guards) == set(all_guards),
                   f"{len(guards)}/{len(all_guards)} triggers: "
                   + (", ".join(sorted(set(all_guards) - set(guards))) or "all present")
                   if store.is_sqlite else "not SQLite: guards not installed"),
            _check("audit hash chain intact", chain["ok"],
                   "; ".join(chain["problems"][:3])
                   or f"{chain['chained_events']} events verified, "
                      f"{chain['legacy_events']} legacy (pre-upgrade, not hash-protected)"),
            _check("every reviewed feedback has a review history row",
                   preds["reviewed_feedback_with_history"] >= preds["reviewed_feedback"],
                   f"{preds['reviewed_feedback']} reviewed, "
                   f"{preds['reviewed_feedback_with_history']} with history")],
        "Accurate": [
            _check("successful predictions record model version and score",
                   preds["successful_without_model_version_or_score"] == 0,
                   f"{preds['predictions']} prediction records")],
        "Complete": [
            _check("required audit fields present", not missing,
                   f"{len(missing)} events with missing fields"
                   + (f" (first: seq {missing[0]['seq']} {missing[0]['missing']})"
                      if missing else "")),
            _check("no sequence gaps", not any("gap" in p or "deleted" in p
                                               for p in chain["problems"]),
                   f"chain head at seq {chain['head_seq']}"),
            _check("feedback linked to an existing prediction",
                   preds["feedback_without_prediction"] == 0,
                   f"{preds['feedback']} feedback rows, "
                   f"{preds['feedback_without_prediction']} orphaned")],
        "Consistent": [
            _check("known event types, outcomes and actor types",
                   not any(any("unknown value" in x for x in m["missing"]) for m in missing),
                   "fixed vocabularies")],
        "Enduring": [
            _check("records stored persistently", storage["persistent"]
                   and storage.get("exists", True),
                   f"{storage['backend']}: {storage.get('path', 'server database')}")],
        "Available": [
            _check("audit trail readable", True,
                   f"{chain['chained_events'] + chain['legacy_events']} events readable")],
    }
    if serving is not None:
        consistent = serving.get("consistent_with_registry")
        checks["Accurate"].append(_check(
            "served model matches the registry alias",
            consistent is not False,
            "not applicable (API serves model files)" if consistent is None else
            f"serving {serving['serving']['model_version']}"))
    principles = []
    for name, status, controls, limits in PRINCIPLES:
        principles.append({"principle": name, "status": status, "controls": controls,
                           "limits": limits, "checks": checks[name],
                           "checks_passed": all(c["passed"] for c in checks[name])})
    return {"generated_at": iso_utc(datetime.now(timezone.utc)),
            "disclaimer": "Practical ALCOA+ controls for an academic project. This is not a "
                          "claim of compliance with any regulation or certification.",
            "all_checks_passed": all(p["checks_passed"] for p in principles),
            "principles": principles, "audit_chain": chain, "records": preds,
            "storage": storage}


def main(argv=None):
    import argparse
    from .storage import Store
    ap = argparse.ArgumentParser(description="ALCOA+ integrity checks (read-only)")
    ap.add_argument("--db", help="SQLAlchemy URL (default: PHASE3_DB_URL or phase3.db)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rep = integrity_report(Store(a.db) if a.db else Store())
    if a.json:
        print(json.dumps(rep, indent=2, default=str))
        return
    print(rep["disclaimer"])
    for p in rep["principles"]:
        mark = "PASS" if p["checks_passed"] else "FAIL"
        print(f"\n[{mark}] {p['principle']} ({p['status']})")
        for c in p["checks"]:
            print(f"   {'ok ' if c['passed'] else 'BAD'} {c['name']}: {c['detail']}")
        if p["limits"]:
            print(f"   limits: {p['limits']}")
    print(f"\nAll checks passed: {rep['all_checks_passed']}")


if __name__ == "__main__":
    main()
