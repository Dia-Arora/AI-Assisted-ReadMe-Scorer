"""Model governance: review, approval, promotion and rollback - always human-driven.

Nothing here runs automatically. Every command records an audit event.

    status          read-only: registered versions, aliases and approval tags
    versions        read-only: version pairs, approval status, rollback eligibility
    active          read-only: which version the `production` alias points to
    history         read-only: approvals, promotions, rollbacks and deployments (audit)
    review          a named person approves or rejects a candidate (writes approval.json)
    approve-version / reject-version
                    a named person approves or rejects an already registered version
    promote         ONLY for an approved candidate: registers it as a new version of the
                    two registered models and moves an alias to it. Dry run unless --execute.
    rollback        moves an alias back to an earlier APPROVED version after checking it
                    loads and predicts (phase3/core/model_registry.py). Dry run unless
                    --execute. The audit event records the OS user as well as --by.

Important: the API currently serves the alias `candidate` (Phase 2 naming,
production_approved=false). Promotion uses the alias `production` by default, so the
running API is NOT affected until someone deliberately points the API at that alias.

    python -m phase3.pipeline.governance status
    python -m phase3.pipeline.governance review --candidate ID --decision approve --by NAME --reason "..."
    python -m phase3.pipeline.governance promote --candidate ID --by NAME [--execute]
    python -m phase3.pipeline.governance rollback --to-version N --by NAME --reason "..." [--execute]
    python -m phase3.pipeline.governance approve-version --version N --by NAME --reason "..."

Any registry: add --registry-uri sqlite:////path/to/mlflow.db (default: MLFLOW_TRACKING_URI
or the project's mlflow.db).
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

from phase3.core import model_registry as mr  # noqa: E402
from phase3.core.audit import record_event  # noqa: E402
from phase3.core.settings import PROJECT_ROOT, load_config, project_path  # noqa: E402
from phase3.core.storage import Store  # noqa: E402

MODEL_NAMES = ("readme-quality-classifier", "readme-quality-regressor")
DEFAULT_ALIAS = "production"


class GovernanceError(RuntimeError):
    pass


def candidate_dir(candidate_id):
    d = project_path(load_config()["retraining"]["candidates_dir"]) / candidate_id
    if not d.exists():
        raise GovernanceError(f"unknown candidate {candidate_id}")
    return d


def _tracking_uri(uri=None):
    if uri:
        return uri
    return os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{PROJECT_ROOT / 'mlflow.db'}"


def registry_status(uri=None):
    from mlflow import MlflowClient
    client = MlflowClient(tracking_uri=_tracking_uri(uri))
    out = {}
    for name in MODEL_NAMES:
        try:
            rm = client.get_registered_model(name)
        except Exception as e:
            out[name] = {"error": str(e).splitlines()[0]}
            continue
        versions = client.search_model_versions(f"name='{name}'")
        out[name] = {"aliases": dict(rm.aliases), "versions": [
            {"version": v.version, "deployment_status": v.tags.get("deployment_status"),
             "production_approved": v.tags.get("production_approved"),
             "approved_by": v.tags.get("approved_by")} for v in
            sorted(versions, key=lambda v: int(v.version))]}
    return out


# ---------------------------------------------------------------- review
def review(candidate_id, decision, by, reason, override_criteria=False, store=None):
    if decision not in ("approve", "reject"):
        raise GovernanceError("decision must be 'approve' or 'reject'")
    if not by or not reason:
        raise GovernanceError("--by and --reason are required")
    d = candidate_dir(candidate_id)
    comp = json.loads((d / "comparison.json").read_text())
    if decision == "approve" and not comp["eligible_for_review"] and not override_criteria:
        raise GovernanceError("candidate failed the promotion criteria "
                              f"({comp['decision']}); pass --override-criteria with a reason "
                              "to approve anyway")
    rec = {"candidate_id": candidate_id, "decision": decision, "by": by, "reason": reason,
           "criteria_passed": comp["eligible_for_review"],
           "override_criteria": bool(override_criteria),
           "at": datetime.now(timezone.utc).isoformat()}
    (d / "approval.json").write_text(json.dumps(rec, indent=2))
    status = "approved" if decision == "approve" else "rejected"
    (d / "status.json").write_text(json.dumps({"status": status, "promoted": False}))
    record_event("approval" if decision == "approve" else "rejection", by, store=store,
                 model_name="Model A recipe (candidate)", model_version=candidate_id,
                 reason=reason, record_ref=candidate_id, actor_type="user",
                 action=f"Candidate {candidate_id} {status} by {by}", details=rec)
    return rec


# ---------------------------------------------------------------- promote / rollback
def promote(candidate_id, by, alias=DEFAULT_ALIAS, execute=False, uri=None, store=None):
    d = candidate_dir(candidate_id)
    appr = d / "approval.json"
    if not appr.exists() or json.loads(appr.read_text())["decision"] != "approve":
        raise GovernanceError("candidate has no approval; run `review --decision approve` first")
    approval = json.loads(appr.read_text())
    manifest = json.loads((d / "manifest.json").read_text())
    plan = {"candidate_id": candidate_id, "alias": alias, "models": list(MODEL_NAMES),
            "approved_by": approval["by"], "promoted_by": by, "execute": execute,
            "previous_aliases": {}}
    import mlflow
    from mlflow import MlflowClient
    client = MlflowClient(tracking_uri=_tracking_uri(uri))
    for name in MODEL_NAMES:
        try:
            plan["previous_aliases"][name] = client.get_model_version_by_alias(name, alias).version
        except Exception:
            plan["previous_aliases"][name] = None
    if not execute:
        plan["dry_run"] = "nothing changed; add --execute to register and move the alias"
        return plan

    import joblib
    for p in (PROJECT_ROOT / "src",):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from train import log_model                          # Phase 1 MLflow model logging

    from phase3.core.mlflow_utils import use_tracking_uri
    tags = {"deployment_status": alias, "production_approved": "true",
            "approval_status": "approved", "approved_at": approval["at"],
            "approval_reason": str(approval["reason"])[:500],
            "approved_by": approval["by"], "promoted_by": by, "candidate_id": candidate_id,
            "good_threshold": "61.0", "borderline_band": "56-66",
            "code_version": manifest["code"]["version"],
            "train_md5": manifest["data"]["training_split"]["md5"]}
    new_versions = {}
    with use_tracking_uri(_tracking_uri(uri)):
        mlflow.set_experiment(load_config()["retraining"]["mlflow_experiment"])
        for name, fname in zip(MODEL_NAMES, ("classifier.joblib", "regressor.joblib")):
            with mlflow.start_run(run_name=f"promote-{candidate_id}-{name}") as run:
                log_model(joblib.load(d / fname))
            mv = mlflow.register_model(f"runs:/{run.info.run_id}/model", name, tags=tags)
            client.set_registered_model_alias(name, alias, mv.version)
            new_versions[name] = mv.version
    plan["new_versions"] = new_versions
    (d / "status.json").write_text(json.dumps({"status": "promoted", "alias": alias,
                                               "versions": new_versions, "promoted": True}))
    record_event("promotion", by, store=store, model_name=",".join(MODEL_NAMES),
                 model_version=json.dumps(new_versions), actor_type="user",
                 reason=f"approved by {approval['by']}: {approval['reason']}",
                 record_ref=candidate_id,
                 action=f"Candidate {candidate_id} promoted to '{alias}' as {new_versions}",
                 details=plan)
    return plan


def rollback(to_version, by, reason, alias=DEFAULT_ALIAS, execute=False, uri=None,
             store=None):
    """Roll `alias` back to an earlier approved version (checks + audit: model_registry)."""
    return mr.rollback(to_version, by, reason, alias=alias, uri=_tracking_uri(uri),
                       store=store, execute=execute, auth_method="cli")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    r = sub.add_parser("review")
    r.add_argument("--candidate", required=True)
    r.add_argument("--decision", required=True, choices=["approve", "reject"])
    r.add_argument("--by", required=True)
    r.add_argument("--reason", required=True)
    r.add_argument("--override-criteria", action="store_true")
    p = sub.add_parser("promote")
    p.add_argument("--candidate", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--alias", default=DEFAULT_ALIAS)
    p.add_argument("--execute", action="store_true")
    b = sub.add_parser("rollback")
    b.add_argument("--to-version", required=True)
    b.add_argument("--by", required=True)
    b.add_argument("--reason", required=True)
    b.add_argument("--alias", default=DEFAULT_ALIAS)
    b.add_argument("--execute", action="store_true")
    for cmd in ("approve-version", "reject-version"):
        v = sub.add_parser(cmd)
        v.add_argument("--version", required=True, type=int)
        v.add_argument("--by", required=True)
        v.add_argument("--reason", required=True)
    sub.add_parser("versions").add_argument("--alias", default=DEFAULT_ALIAS)
    sub.add_parser("active").add_argument("--alias", default=DEFAULT_ALIAS)
    sub.add_parser("history").add_argument("--limit", type=int, default=20)
    ap.add_argument("--registry-uri", help="MLflow registry (default: MLFLOW_TRACKING_URI "
                                           "or the project's mlflow.db)")
    a = ap.parse_args(argv)
    uri = _tracking_uri(a.registry_uri)
    try:
        if a.cmd == "status":
            res = registry_status(uri)
        elif a.cmd == "review":
            res = review(a.candidate, a.decision, a.by, a.reason, a.override_criteria)
        elif a.cmd == "promote":
            res = promote(a.candidate, a.by, a.alias, a.execute, uri=uri)
        elif a.cmd == "rollback":
            res = rollback(a.to_version, a.by, a.reason, a.alias, a.execute, uri=uri)
        elif a.cmd in ("approve-version", "reject-version"):
            res = mr.set_approval(a.version, a.cmd.split("-")[0], a.by, a.reason, uri=uri)
        elif a.cmd == "versions":
            res = mr.list_versions(a.alias, uri=uri)
        elif a.cmd == "active":
            res = mr.active_version(a.alias, uri=uri)
        else:
            res = mr.lifecycle_history(Store(), limit=a.limit)
    except (GovernanceError, mr.RollbackError) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
