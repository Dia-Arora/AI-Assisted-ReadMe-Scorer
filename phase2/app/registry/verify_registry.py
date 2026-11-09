"""Check the MLflow Model Registry entries for Model A.

1. Both registered models load from `models:/<name>@candidate` with mlflow.sklearn.
   (Use the sklearn flavor: the pipelines take a plain list of README strings. The generic
   pyfunc wrapper passes a DataFrame, which the TF-IDF step does not accept.)
2. Their predictions are IDENTICAL to the saved Phase 1 files on the whole validation
   set (139 READMEs) plus a few hand-written READMEs.
3. Print, for a teammate, which version is final and that it is not production-approved.

Writes phase2/app/registry/registry_verification.json.
Usage (project root, venv active):  python phase2/app/registry/verify_registry.py
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow  # noqa: E402
import mlflow.sklearn  # noqa: E402
import numpy as np  # noqa: E402
from mlflow import MlflowClient  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "phase2" / "src"))
import p2common  # noqa: E402
from samples import NEW_READMES  # noqa: E402

NAMES = {"classifier": "readme-quality-classifier", "regressor": "readme-quality-regressor"}
ALIAS = "candidate"


def main():
    mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
    client = MlflowClient()
    texts = list(p2common.load_split("val")["content"])
    texts += [r["text"] for r in NEW_READMES.values()]
    file_clf, file_reg = p2common.load_models()
    result = {"n_texts": len(texts), "models": {}}
    ok = True
    for role, name in NAMES.items():
        mv = client.get_model_version_by_alias(name, ALIAS)
        uri = f"models:/{name}@{ALIAS}"
        sk = mlflow.sklearn.load_model(uri)
        if role == "classifier":
            same = np.array_equal(sk.predict(texts), file_clf.predict(texts)) and np.allclose(
                sk.predict_proba(texts), file_clf.predict_proba(texts), rtol=0, atol=0)
        else:
            same = np.array_equal(sk.predict(texts), file_reg.predict(texts))
        ok &= bool(same)
        result["models"][name] = {
            "load_uri": uri, "version": mv.version, "loaded": True,
            "identical_to_saved_file": bool(same),
            "final_model": mv.tags.get("final_model"),
            "deployment_status": mv.tags.get("deployment_status"),
            "production_approved": mv.tags.get("production_approved"),
            "model_file_md5": mv.tags.get("model_file_md5"),
            "all_versions": sorted(int(v.version) for v in
                                   client.search_model_versions(f"name='{name}'")),
        }
    result["all_checks_passed"] = bool(ok)
    (HERE / "registry_verification.json").write_text(json.dumps(result, indent=2))

    print("\nWhich Model A version is final?")
    for name, r in result["models"].items():
        print(f"  {name}: version {r['version']} (alias '{ALIAS}', final_model={r['final_model']}, "
              f"status={r['deployment_status']}, production_approved={r['production_approved']})")
        print(f"     loads: {r['loaded']}, identical to saved file on {len(texts)} READMEs: "
              f"{r['identical_to_saved_file']}")
    print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
