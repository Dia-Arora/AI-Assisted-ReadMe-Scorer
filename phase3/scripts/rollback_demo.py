"""Set up a SEPARATE demo registry to show a model rollback, without touching mlflow.db.

What it does (only inside phase3/outputs/rollback_demo/):
  1. copies the project's MLflow registry (mlflow.db) to rollback_demo/mlflow.db
     (the model artifacts are shared read-only; nothing is retrained or re-saved)
  2. in the COPY: approves version 1 (the existing Model A registration), registers
     version 2 and version 3 that point to the SAME Model A artifacts, approves version 2,
     leaves version 3 unapproved, and points the alias `production` at version 2
  3. records these demo steps in its own audit database rollback_demo/phase3_demo.db

Versions 1 and 2 are the same Model A, so their predictions are identical: the demo
shows the version change (registry alias, served version, prediction records, audit
trail). The automated tests (phase3/tests/test_rollback_alcoa.py) use two DIFFERENT
models to prove that predictions really come from the restored version.

    python -m phase3.scripts.rollback_demo            # create (or keep) the demo registry
    python -m phase3.scripts.rollback_demo --reset    # start again from a fresh copy
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "phase2" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

DEMO_DIR = ROOT / "phase3" / "outputs" / "rollback_demo"
DEMO_REGISTRY = DEMO_DIR / "mlflow.db"
DEMO_STORE = DEMO_DIR / "phase3_demo.db"
REAL_REGISTRY = ROOT / "mlflow.db"
ACTOR = "DEMO setup script"


def setup(reset=False):
    from mlflow import MlflowClient

    from phase3.core import model_registry as mr
    from phase3.core.audit import record_event
    from phase3.core.storage import Store

    if DEMO_REGISTRY.resolve() == REAL_REGISTRY.resolve():     # never the real registry
        raise SystemExit("refusing: demo registry path equals the project registry")
    if reset and DEMO_DIR.exists():
        shutil.rmtree(DEMO_DIR)
    if DEMO_REGISTRY.exists():
        print(f"Demo registry already exists: {DEMO_REGISTRY} (use --reset to rebuild)")
        return
    if not REAL_REGISTRY.exists():
        raise SystemExit("mlflow.db not found: run `dvc repro` / the Phase 2 registry first")
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REAL_REGISTRY, DEMO_REGISTRY)
    uri = f"sqlite:///{DEMO_REGISTRY}"
    store = Store(f"sqlite:///{DEMO_STORE}")
    client = MlflowClient(tracking_uri=uri)

    v1 = {n: client.get_model_version(n, "1") for n in mr.MODEL_NAMES}
    mr.set_approval(1, "approve", ACTOR, "DEMO: approve the existing Model A registration "
                    "(version 1) so it can be a rollback target", uri=uri, store=store)
    for new in (2, 3):
        for name, mv in v1.items():
            tags = {k: v for k, v in mv.tags.items()
                    if k not in ("approval_status", "approved_by", "approved_at",
                                 "approval_reason")}
            tags.update(production_approved="false", deployment_status="demo",
                        demo_note="DEMO copy of Model A v1 (same artifacts)")
            created = client.create_model_version(name, mv.source, run_id=mv.run_id,
                                                  tags=tags)
            assert int(created.version) == new, (name, created.version)
    mr.set_approval(2, "approve", ACTOR, "DEMO: version 2 (same Model A artifacts) "
                    "approved to act as the current production version", uri=uri,
                    store=store)
    for name in mr.MODEL_NAMES:
        client.set_registered_model_alias(name, mr.PRODUCTION_ALIAS, "2")
    record_event("promotion", ACTOR, store=store, actor_type="user",
                 model_name=",".join(mr.MODEL_NAMES), model_version="2",
                 reason="DEMO: make version 2 the production version so that a rollback "
                        "to version 1 can be shown",
                 record_ref="registry:production",
                 action="DEMO: alias 'production' set to version 2",
                 details={"registry": uri, "demo": True,
                          "versions": {"1": "approved", "2": "approved",
                                       "3": "not approved"}})
    print(f"Demo registry ready: {DEMO_REGISTRY}")
    print("  v1 approved · v2 approved and @production · v3 NOT approved")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="delete and rebuild the demo copy")
    a = ap.parse_args(argv)
    setup(reset=a.reset)


if __name__ == "__main__":
    main()
