"""Model governance: review, approval, promotion and rollback - always human-driven.

Nothing here runs automatically. Every command records an audit event.

    status    read-only: registered versions, aliases and approval tags
    review    a named person approves or rejects a candidate (writes approval.json)
    promote   ONLY for an approved candidate: registers it as a new version of the two
              registered models and moves an alias to it. Dry run unless --execute.
    rollback  moves an alias back to an earlier version. Dry run unless --execute.

Important: the API currently serves the alias `candidate` (Phase 2 naming,
production_approved=false). Promotion uses the alias `production` by default, so the
running API is NOT affected until someone deliberately points the API at that alias.

    python -m phase3.pipeline.governance status
    python -m phase3.pipeline.governance review --candidate ID --decision approve --by NAME --reason "..."
    python -m phase3.pipeline.governance promote --candidate ID --by NAME [--execute]
    python -m phase3.pipeline.governance rollback --to-version N --by NAME --reason "..." [--execute]
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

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
                 details=rec)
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
                 model_version=json.dumps(new_versions), details=plan)
    return plan


def rollback(to_version, by, reason, alias=DEFAULT_ALIAS, execute=False, uri=None,
             store=None, models=MODEL_NAMES):
    if not by or not reason:
        raise GovernanceError("--by and --reason are required")
    from mlflow import MlflowClient
    client = MlflowClient(tracking_uri=_tracking_uri(uri))
    plan = {"alias": alias, "to_version": str(to_version), "by": by, "reason": reason,
            "execute": execute, "from_versions": {}}
    for name in models:
        client.get_model_version(name, str(to_version))      # raises if it does not exist
        try:
            plan["from_versions"][name] = client.get_model_version_by_alias(name, alias).version
        except Exception:
            plan["from_versions"][name] = None
    if not execute:
        plan["dry_run"] = "nothing changed; add --execute to move the alias"
        return plan
    for name in models:
        client.set_registered_model_alias(name, alias, str(to_version))
    record_event("rollback", by, store=store, model_name=",".join(models),
                 model_version=str(to_version), details=plan)
    return plan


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
    a = ap.parse_args(argv)
    if a.cmd == "status":
        res = registry_status()
    elif a.cmd == "review":
        res = review(a.candidate, a.decision, a.by, a.reason, a.override_criteria)
    elif a.cmd == "promote":
        res = promote(a.candidate, a.by, a.alias, a.execute)
    else:
        res = rollback(a.to_version, a.by, a.reason, a.alias, a.execute)
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
