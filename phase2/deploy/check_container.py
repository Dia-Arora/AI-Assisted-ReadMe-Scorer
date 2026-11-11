"""Self-check that runs INSIDE the Docker container (or locally against the bundle).

1. Loads both registered models from the MLflow registry given by MLFLOW_TRACKING_URI
   (models:/readme-quality-classifier@candidate, models:/readme-quality-regressor@candidate).
2. Loads the Model A files (models/*.joblib) after the MD5 check.
3. Confirms their predictions are identical on the hand-written READMEs in
   phase2/src/samples.py plus a few edge cases.
4. Runs one prediction through the real service (safe_predict wrapper).

Prints a JSON report and exits 1 if any check fails. Read-only: writes nothing.

    docker compose exec app python phase2/deploy/check_container.py
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "phase2" / "app" / "backend"))

import numpy as np  # noqa: E402

import service  # noqa: E402  (puts phase2/src and src on sys.path)
import p2common  # noqa: E402
from samples import NEW_READMES  # noqa: E402


def main():
    texts = [r["text"] for r in NEW_READMES.values()]
    texts += ["# x\n", "Plain text without headings. " * 50, "# T\n\n## Install\n\npip install t\n"]
    report = {"tracking_uri": os.environ.get("MLFLOW_TRACKING_URI"), "n_texts": len(texts)}
    ok = True

    # files
    expected = json.loads((ROOT / "phase2" / "model_checksums.json").read_text())
    files_ok = p2common.model_checksums() == expected
    file_clf, file_reg = p2common.load_models()
    report["model_files_md5_ok"] = files_ok
    ok &= files_ok

    # registry
    import mlflow
    import mlflow.sklearn
    from mlflow import MlflowClient
    db = report["tracking_uri"] or ""
    if db.startswith("sqlite:///") and not Path(db[len("sqlite:///"):]).exists():
        report["tracking_uri"] = None                   # files-only bundle (e.g. CI)
        report["registry"] = f"skipped (no registry database at {db})"
    if report["tracking_uri"]:
        mlflow.set_tracking_uri(report["tracking_uri"])
        client = MlflowClient()
        report["registry"] = {}
        for name, ref in ((service.REGISTRY_NAMES[0], file_clf), (service.REGISTRY_NAMES[1], file_reg)):
            mv = client.get_model_version_by_alias(name, service.REGISTRY_ALIAS)
            model = mlflow.sklearn.load_model(f"models:/{name}@{service.REGISTRY_ALIAS}")
            same = np.array_equal(model.predict(texts), ref.predict(texts))
            if hasattr(ref, "predict_proba"):
                same = same and np.array_equal(model.predict_proba(texts), ref.predict_proba(texts))
            report["registry"][name] = {
                "version": int(mv.version), "loaded": True, "identical_to_file": bool(same),
                "artifact_uri": client.get_model_version_download_uri(name, mv.version),
                "deployment_status": mv.tags.get("deployment_status"),
                "production_approved": mv.tags.get("production_approved")}
            ok &= bool(same)
    elif "registry" not in report:
        report["registry"] = "skipped (MLFLOW_TRACKING_URI not set)"

    # one prediction through the service exactly as the API does it
    svc = service.ModelService().load()
    res = svc.predict(NEW_READMES[next(iter(NEW_READMES))]["text"])
    report["service"] = {"source": svc.info.get("source"), "status": res["status"],
                         "score": round(res["score"], 2),
                         "classifier_label": res["classifier"]["label"],
                         "threshold": res["threshold"]}
    ok &= res["threshold"] == 61.0

    report["all_checks_passed"] = bool(ok)
    print(json.dumps(report, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
