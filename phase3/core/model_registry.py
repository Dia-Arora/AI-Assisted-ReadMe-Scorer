"""Model versions, approval status and controlled rollback (MLflow Model Registry).

Concepts
  * A "model version" N is the PAIR readme-quality-classifier vN + readme-quality-regressor vN
    (they are always registered and moved together).
  * The version approved for production is the one the registry alias `production` points
    to. Approval itself is recorded as version tags (`production_approved`,
    `approval_status`, `approved_by`, `approved_at`, `approval_reason`) and, permanently,
    as `approval` / `rejection` events in the audit trail (tags show the current status;
    the audit trail keeps every decision).
  * The API serves whatever alias it was started with (MODEL_REGISTRY_ALIAS, default
    `candidate` = unchanged Phase 2 behaviour). Rollback through the API is only allowed
    when the API serves `production`, so a rollback always changes what is served.

Rollback = move `production` back to an earlier APPROVED version. Steps (rollback()):
  1. check the request: who (identity), why (reason), which version
  2. check the target: exists for both models, approved (not rejected), threshold 61 and
     band 56-66 tags unchanged, not already active
  3. load the target from the registry and run smoke predictions (valid outputs)
  4. move the alias for both models
  5. (API) reload the served model and run a prediction through it; confirm it reports
     the target version. If this fails, the alias is moved back and the event says so.
  6. write one audit event with previous/selected version, who, when, why, all checks
Every refused or failed attempt is recorded too (outcome rejected / denied / failed).
Nothing here is ever called by monitoring or triggers: rollback is always a person's
decision.
"""
import getpass
import logging
import math
import os
import time

from .audit import record_event, redact_uri
from .settings import PROJECT_ROOT

log = logging.getLogger("phase3.registry")

MODEL_NAMES = ("readme-quality-classifier", "readme-quality-regressor")
PRODUCTION_ALIAS = "production"
REQUIRED_TAGS = {"good_threshold": "61.0", "borderline_band": "56-66"}
MIN_REASON_CHARS = 10

# Fixed, made-up READMEs used only to check that a model version loads and predicts.
SMOKE_READMES = (
    "# demo-cli\n\nA small command line tool that converts CSV files to JSON.\n\n"
    "## Installation\n\n```\npip install demo-cli\n```\n\n## Usage\n\n```\ndemo-cli in.csv "
    "out.json\n```\n\n## Contributing\n\nPull requests are welcome.\n\n## License\n\nMIT\n",
    "# tool\n\nwork in progress\n",
    "# Data loader\n\nLoads and validates sensor data.\n\n## Install\n\nRun `make install`."
    "\n\n## Example\n\n```python\nfrom loader import load\nload('x.csv')\n```\n",
)


class RollbackError(RuntimeError):
    """A rollback request was refused or failed. `status` is the matching HTTP status."""

    def __init__(self, message, status=422, outcome="rejected", details=None):
        super().__init__(message)
        self.status = status
        self.outcome = outcome
        self.details = details or {}


def tracking_uri(uri=None):
    return uri or os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{PROJECT_ROOT / 'mlflow.db'}"


def _client(uri=None):
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    from mlflow import MlflowClient
    return MlflowClient(tracking_uri=tracking_uri(uri))


# ---------------------------------------------------------------- reading the registry
def alias_versions(alias, uri=None, client=None):
    """{model_name: version or None} for an alias."""
    client = client or _client(uri)
    out = {}
    for name in MODEL_NAMES:
        try:
            out[name] = int(client.get_model_version_by_alias(name, alias).version)
        except Exception:
            out[name] = None
    return out


def _pair_version(versions):
    vals = set(versions.values())
    return vals.pop() if len(vals) == 1 else None


def active_version(alias=PRODUCTION_ALIAS, uri=None, client=None):
    """Which version the alias points to, and whether it is approved."""
    client = client or _client(uri)
    per_model = alias_versions(alias, client=client)
    v = _pair_version(per_model)
    approved = False
    if v is not None:
        approved = all(_tags(client, n, v).get("production_approved") == "true"
                       for n in MODEL_NAMES)
    return {"alias": alias, "version": v, "per_model": per_model,
            "consistent_pair": v is not None, "approved": approved}


def _tags(client, name, version):
    try:
        return dict(client.get_model_version(name, str(version)).tags)
    except Exception:
        return None


def approval_status(tags):
    if tags is None:
        return "missing"
    if tags.get("approval_status"):
        return tags["approval_status"]
    return "approved" if tags.get("production_approved") == "true" else "not_approved"


def eligibility(version, alias=PRODUCTION_ALIAS, uri=None, client=None, current=None):
    """(eligible, [reasons it is not]) for rolling `alias` back to `version`."""
    client = client or _client(uri)
    reasons = []
    for name in MODEL_NAMES:
        tags = _tags(client, name, version)
        if tags is None:
            reasons.append(f"{name} has no version {version}")
            continue
        status = approval_status(tags)
        if status == "rejected":
            reasons.append(f"{name} v{version} was rejected")
        elif tags.get("production_approved") != "true":
            reasons.append(f"{name} v{version} is not approved for production")
        for k, want in REQUIRED_TAGS.items():
            if tags.get(k) != want:
                reasons.append(f"{name} v{version} tag {k}={tags.get(k)!r}, expected {want!r}")
    if current is None:
        current = active_version(alias, client=client)["version"]
    if current is not None and int(version) == int(current):
        reasons.append(f"version {version} is already active under '{alias}'")
    return not reasons, reasons


def list_versions(alias=PRODUCTION_ALIAS, uri=None, client=None):
    """All registered version pairs with approval status, aliases and rollback eligibility."""
    client = client or _client(uri)
    active = active_version(alias, client=client)
    by_version = {}
    for name in MODEL_NAMES:
        try:
            rm = client.get_registered_model(name)
        except Exception:
            continue
        aliases_of = {}
        for a, v in dict(rm.aliases).items():
            aliases_of.setdefault(int(v), []).append(a)
        for mv in client.search_model_versions(f"name='{name}'"):
            v = int(mv.version)
            e = by_version.setdefault(v, {"version": v, "models": {}, "aliases": set()})
            e["models"][name] = {"tags": dict(mv.tags), "run_id": mv.run_id,
                                 "created_at": mv.creation_timestamp}
            e["aliases"].update(aliases_of.get(v, []))
    out = []
    for v in sorted(by_version):
        e = by_version[v]
        tags = [e["models"].get(n, {}).get("tags") for n in MODEL_NAMES]
        statuses = {approval_status(t) for t in tags}
        ok, reasons = eligibility(v, alias, client=client, current=active["version"])
        first = next((t for t in tags if t), {}) or {}
        out.append({
            "version": v,
            "aliases": sorted(e["aliases"]),
            "is_active": v == active["version"],
            "approval_status": statuses.pop() if len(statuses) == 1 else "inconsistent",
            "production_approved": all(t and t.get("production_approved") == "true"
                                       for t in tags),
            "approved_by": first.get("approved_by"),
            "approved_at": first.get("approved_at"),
            "approval_reason": first.get("approval_reason"),
            "deployment_status": first.get("deployment_status"),
            "model_family": first.get("model_family"),
            "threshold": first.get("good_threshold"),
            "borderline_band": first.get("borderline_band"),
            "registered_at_ms": min((m["created_at"] for m in e["models"].values()),
                                    default=None),
            "complete_pair": all(n in e["models"] for n in MODEL_NAMES),
            "eligible_for_rollback": ok,
            "not_eligible_because": reasons,
        })
    return {"alias": alias, "active": active, "versions": out}


# ---------------------------------------------------------------- checks
def load_version(version, uri=None):
    """(classifier, regressor) for registry version N."""
    import mlflow
    import mlflow.sklearn
    from .mlflow_utils import use_tracking_uri
    with use_tracking_uri(tracking_uri(uri)):
        return tuple(mlflow.sklearn.load_model(f"models:/{n}/{int(version)}")
                     for n in MODEL_NAMES)


def validate_predictions(frame):
    """Problems with raw Model A outputs ([] = valid)."""
    problems = []
    for i, row in frame.reset_index(drop=True).iterrows():
        p, c, raw, s = row["prob_good"], row["cls"], row["score_raw"], row["score"]
        if not (math.isfinite(p) and 0.0 <= p <= 1.0):
            problems.append(f"README {i}: probability {p} outside 0-1")
        if int(c) not in (0, 1):
            problems.append(f"README {i}: class {c} is not 0/1")
        if not math.isfinite(raw):
            problems.append(f"README {i}: regressor output {raw} is not a number")
        if not (0.0 <= s <= 100.0):
            problems.append(f"README {i}: score {s} outside 0-100")
    return problems


def smoke_test(version, uri=None, models=None):
    """Load version N and predict the fixed smoke READMEs. Never raises."""
    import p2common
    start = time.perf_counter()
    try:
        models = models or load_version(version, uri)
        frame = p2common.predict_frame(list(SMOKE_READMES), models=models)
    except Exception as e:                       # load or predict failed
        return {"passed": False, "version": int(version), "error": f"{type(e).__name__}: {e}"[:300]}
    problems = validate_predictions(frame)
    return {"passed": not problems, "version": int(version), "n_readmes": len(SMOKE_READMES),
            "scores": [round(float(x), 2) for x in frame["score"]],
            "classes": [int(x) for x in frame["cls"]], "problems": problems,
            "seconds": round(time.perf_counter() - start, 2)}


# ---------------------------------------------------------------- approval
def set_approval(version, decision, by, reason, uri=None, store=None, client=None):
    """Approve or reject registry version N (both models). Records an audit event."""
    from .storage import iso_utc, now
    if decision not in ("approve", "reject"):
        raise RollbackError("decision must be 'approve' or 'reject'")
    if not by or not str(by).strip() or not reason or len(str(reason).strip()) < MIN_REASON_CHARS:
        raise RollbackError(f"an approver and a reason of at least {MIN_REASON_CHARS} "
                            "characters are required")
    client = client or _client(uri)
    for name in MODEL_NAMES:
        if _tags(client, name, version) is None:
            raise RollbackError(f"{name} has no version {version}", status=404)
    at = iso_utc(now())
    previous = {n: approval_status(_tags(client, n, version)) for n in MODEL_NAMES}
    tags = ({"production_approved": "true", "approval_status": "approved", "approved_by": by,
             "approved_at": at, "approval_reason": str(reason)[:500]}
            if decision == "approve" else
            {"production_approved": "false", "approval_status": "rejected",
             "rejected_by": by, "rejected_at": at, "approval_reason": str(reason)[:500]})
    for name in MODEL_NAMES:
        for k, v in tags.items():
            client.set_model_version_tag(name, str(version), k, v)
    event = "approval" if decision == "approve" else "rejection"
    record_event(event, by, store=store, actor_type="user", model_name=",".join(MODEL_NAMES),
                 model_version=str(version), reason=reason, record_ref=f"registry:v{version}",
                 action=f"Registry version {version} {tags['approval_status']} by {by}",
                 details={"version": int(version), "previous_status": previous,
                          "tags_set": tags, "registry": redact_uri(tracking_uri(uri)),
                          "os_user": _os_user()})
    return {"version": int(version), "previous_status": previous, **tags}


def _os_user():
    try:
        return getpass.getuser()
    except Exception:                            # pragma: no cover
        return None


# ---------------------------------------------------------------- rollback
def rollback(to_version, by, reason, *, alias=PRODUCTION_ALIAS, uri=None, store=None,
             execute=False, auth_method="cli", actor_role=None, reload_fn=None,
             verify_fn=None, client=None):
    """Roll `alias` back to an earlier approved version. See the module docstring.

    reload_fn()          (API only) reload the served model after the alias moved
    verify_fn() -> dict  (API only) predict through the served model; must return
                         {"versions": {model_name: version}, "ok": bool, ...}
    Returns a result dict; raises RollbackError (after recording it) when refused/failed.
    """
    client = client or _client(uri)
    by = (by or "").strip()
    reason = (reason or "").strip()
    context = {"requested_version": str(to_version), "alias": alias,
               "auth_method": auth_method, "actor_role": actor_role,
               "registry": redact_uri(tracking_uri(uri)), "execute": bool(execute)}
    if auth_method == "cli":                 # the person at the keyboard, besides --by
        context["os_user"] = _os_user()

    def refuse(message, status=422, outcome="rejected", **extra):
        details = {**context, **extra, "refused_because": message}
        record_event("rollback", by or "unknown", store=store, outcome=outcome,
                     model_name=",".join(MODEL_NAMES), model_version=str(to_version),
                     reason=reason or None, record_ref=f"registry:{alias}",
                     action=f"Rollback of '{alias}' to version {to_version} {outcome}: {message}",
                     details=details)
        raise RollbackError(message, status=status, outcome=outcome, details=details)

    # 1. the request
    if not by:
        refuse("the administrator's identity is missing")
    if len(reason) < MIN_REASON_CHARS:
        refuse(f"a reason of at least {MIN_REASON_CHARS} characters is required")
    try:
        target = int(str(to_version).strip().lstrip("v"))
    except ValueError:
        refuse(f"'{to_version}' is not a version number")
    current = active_version(alias, client=client)
    context["previous_version"] = current["version"]
    context["previous_per_model"] = current["per_model"]
    if current["version"] is None:
        refuse(f"alias '{alias}' does not point to one consistent version pair "
               f"({current['per_model']}); nothing to roll back from", status=409)

    # 2. the target
    ok, reasons = eligibility(target, alias, client=client, current=current["version"])
    if not ok:
        refuse("; ".join(reasons), status=404 if any("has no version" in r for r in reasons)
               else 422, eligibility=reasons)

    # 3. the target loads and predicts
    smoke = smoke_test(target, uri=tracking_uri(uri))
    context["smoke_test"] = smoke
    if not smoke["passed"]:
        refuse(f"version {target} failed the load/prediction check", status=422)

    plan = {**context, "previous_version": current["version"], "selected_version": target,
            "from_versions": current["per_model"],
            "to_versions": {n: target for n in MODEL_NAMES}}
    if not execute:
        plan["dry_run"] = "all checks passed; nothing changed (execute to move the alias)"
        record_event("rollback", by, store=store, outcome="dry_run", reason=reason,
                     model_name=",".join(MODEL_NAMES), model_version=str(target),
                     record_ref=f"registry:{alias}",
                     action=f"Rollback of '{alias}' from version {current['version']} to "
                            f"{target} checked (dry run, nothing changed)", details=plan)
        return plan

    # 4. move the alias (both models)
    def move(version):
        for name in MODEL_NAMES:
            client.set_registered_model_alias(name, alias, str(version))

    move(target)
    after = active_version(alias, client=client)
    plan["registry_after"] = after["per_model"]

    # 5. the served model really changed (API) - otherwise undo
    if reload_fn is not None:
        try:
            reload_fn()
            verification = verify_fn() if verify_fn else {"ok": True}
            served = verification.get("versions", {})
            verification["ok"] = bool(verification.get("ok")) and all(
                int(served.get(n, -1)) == target for n in MODEL_NAMES)
        except Exception as e:
            verification = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        plan["post_switch_verification"] = verification
        if not verification["ok"]:
            move(current["version"])
            try:
                reload_fn()
            except Exception:                    # pragma: no cover - logged below
                log.exception("reload after reverting the alias failed")
            plan["reverted_to"] = current["version"]
            refuse(f"the API did not serve version {target} correctly after the switch; "
                   f"alias moved back to version {current['version']}", status=500,
                   outcome="failed", **{k: plan[k] for k in ("post_switch_verification",
                                                              "reverted_to", "registry_after")})
    elif after["version"] != target:
        refuse("the registry alias did not move", status=500, outcome="failed")

    # 6. the audit event
    plan["completed"] = True
    event_id = record_event(
        "rollback", by, store=store, outcome="success", reason=reason,
        model_name=",".join(MODEL_NAMES), model_version=str(target),
        record_ref=f"registry:{alias}",
        action=f"Rolled back '{alias}' from version {current['version']} to {target}",
        details=plan)
    plan["audit_event_id"] = event_id
    log.info("rollback %s: v%s -> v%s by %s", alias, current["version"], target, by)
    return plan


# ---------------------------------------------------------------- history (from the audit trail)
def lifecycle_history(store, limit=100):
    """Approvals, rejections, promotions, rollbacks and deployments, newest first."""
    from .audit import audit_rows_for_display
    return audit_rows_for_display(store.query_audit(
        event_type=("approval", "rejection", "promotion", "rollback", "deployment"),
        limit=limit, newest_first=True))


def rollback_history(store, limit=100):
    from .audit import audit_rows_for_display
    rows = audit_rows_for_display(store.query_audit(event_type="rollback", limit=limit,
                                                    newest_first=True))
    out = []
    for r in rows:
        d = r.get("details") or {}
        out.append({"event_id": r["event_id"], "seq": r.get("seq"),
                    "created_at": r["created_at"], "actor": r["actor"],
                    "outcome": r.get("outcome"), "reason": r.get("reason"),
                    "previous_version": d.get("previous_version"),
                    "selected_version": d.get("selected_version", d.get("requested_version")),
                    "auth_method": d.get("auth_method"),
                    "refused_because": d.get("refused_because"),
                    "verified": (d.get("post_switch_verification") or {}).get("ok"),
                    "action": r.get("action")})
    return out
