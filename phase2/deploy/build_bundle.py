"""Prepare the files the Docker image needs (phase2/deploy/bundle/).

Why this exists
---------------
The MLflow registry in mlflow.db stores every artifact location as an absolute path on the
machine that registered the models (for example file:///<project>/mlartifacts/models/...).
Those paths do not exist inside a container, so copying mlflow.db into an image is not
enough. This script builds a small, portable bundle instead:

  bundle/
    models/classifier.joblib, regressor.joblib, selection.json   (Model A files, MD5-checked)
    data/processed/train.csv              (safe_predict reads training README lengths)
    mlflow_registry/mlflow.db             (a COPY of mlflow.db; artifact paths rewritten to
                                           the container path /app/mlflow_registry/...)
    mlflow_registry/mlartifacts/models/<model id>/artifacts/...
                                          (only the artifacts of the registered versions
                                           behind the "candidate" alias, ~42 MB, not 2.6 GB)
    bundle_manifest.json                  (what was copied, versions, MD5s)

Nothing in models/, data/, mlflow.db or mlartifacts/ is modified: the originals are only
read. No model is retrained or re-registered. The copied registry keeps the same names,
versions (1), alias (candidate), tags, descriptions and run ids.

Usage (project root, venv active):
    python phase2/deploy/build_bundle.py               # files + registry (default)
    python phase2/deploy/build_bundle.py --no-registry # files only (e.g. CI without mlflow.db)
"""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUNDLE = HERE / "bundle"
KEEP = {".gitignore", "README.md", "mlflow_registry.dvc"}  # tracked files inside bundle/

REGISTRY_NAMES = ("readme-quality-classifier", "readme-quality-regressor")
ALIAS = "candidate"
CONTAINER_ROOT = "/app"                       # WORKDIR in the Dockerfile
MODEL_FILES = ["classifier.joblib", "regressor.joblib", "selection.json"]


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def clean_bundle():
    BUNDLE.mkdir(exist_ok=True)
    for p in BUNDLE.iterdir():
        if p.name in KEEP:
            continue
        shutil.rmtree(p) if p.is_dir() else p.unlink()


def copy_model_files(manifest):
    expected = json.loads((ROOT / "phase2" / "model_checksums.json").read_text())
    out = BUNDLE / "models"
    out.mkdir(parents=True)
    for name in MODEL_FILES:
        src = ROOT / "models" / name
        if not src.exists():
            sys.exit(f"Missing {src}. Run `dvc pull` first.")
        if md5(src) != expected[name]:
            sys.exit(f"{src} does not match phase2/model_checksums.json; refusing to bundle it.")
        shutil.copy2(src, out / name)
    manifest["model_files"] = expected

    train = ROOT / "data" / "processed" / "train.csv"
    if not train.exists():
        sys.exit(f"Missing {train}. Run `dvc pull` first.")
    (BUNDLE / "data" / "processed").mkdir(parents=True)
    shutil.copy2(train, BUNDLE / "data" / "processed" / "train.csv")
    manifest["train_csv_md5"] = md5(train)


def copy_registry(manifest, container_root):
    container_artifacts = f"file://{container_root.rstrip('/')}/mlflow_registry/mlartifacts"
    src_db = ROOT / "mlflow.db"
    src_art = ROOT / "mlartifacts"
    if not src_db.exists():
        sys.exit(f"Missing {src_db}. Register the models first "
                 "(python phase2/app/registry/register_models.py) or use --no-registry.")
    reg_dir = BUNDLE / "mlflow_registry"
    reg_dir.mkdir()
    dst_db = reg_dir / "mlflow.db"

    # 1. consistent copy of the database (sqlite backup API; the source is opened read-only)
    src = sqlite3.connect(f"file:{src_db}?mode=ro", uri=True)
    dst = sqlite3.connect(dst_db)
    src.backup(dst)
    src.close()

    # 2. which artifact folders do the "candidate" versions use?
    rows = dst.execute(
        "SELECT mv.name, mv.version, mv.storage_location FROM model_versions mv "
        "JOIN registered_model_aliases a ON a.name = mv.name AND a.version = mv.version "
        "WHERE a.alias = ?", (ALIAS,)).fetchall()
    found = {r[0]: r for r in rows}
    missing = [n for n in REGISTRY_NAMES if n not in found]
    if missing:
        sys.exit(f"No '{ALIAS}' alias for: {missing}")

    old_uri = src_art.resolve().as_uri()            # file:///<project>/mlartifacts
    old_path = str(src_art.resolve())               # /<project>/mlartifacts
    manifest["registry"] = {"alias": ALIAS, "models": {}}
    for name in REGISTRY_NAMES:
        _, version, loc = found[name]
        if not loc.startswith(old_uri + "/"):
            sys.exit(f"{name} v{version} is stored at {loc}, outside {old_uri}")
        rel = loc[len(old_uri) + 1:]                # models/m-<id>/artifacts
        shutil.copytree(src_art / rel, reg_dir / "mlartifacts" / rel)
        manifest["registry"]["models"][name] = {
            "version": int(version), "artifacts": f"mlartifacts/{rel}",
            "container_uri": f"{container_artifacts}/{rel}"}

    # 3. rewrite the absolute host paths in every text column of the COPY
    changed = 0
    tables = [r[0] for r in dst.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for table in tables:
        cols = [c[1] for c in dst.execute(f'PRAGMA table_info("{table}")')
                if (c[2] or "").upper() in ("", "TEXT") or "CHAR" in (c[2] or "").upper()]
        for col in cols:
            for old, new in ((old_uri, container_artifacts),
                             (old_path, container_artifacts[len("file://"):])):
                cur = dst.execute(
                    f'UPDATE "{table}" SET "{col}" = REPLACE("{col}", ?, ?) '
                    f'WHERE "{col}" LIKE ?', (old, new, f"%{old}%"))
                changed += cur.rowcount
    dst.commit()
    leftover = []
    for table in tables:
        for c in dst.execute(f'PRAGMA table_info("{table}")'):
            n = dst.execute(f'SELECT COUNT(*) FROM "{table}" WHERE CAST("{c[1]}" AS TEXT) LIKE ?',
                            (f"%{old_path}%",)).fetchone()[0]
            if n:
                leftover.append(f"{table}.{c[1]}: {n}")
    dst.execute("VACUUM")
    dst.close()
    manifest["registry"]["rewritten_values"] = changed
    if leftover:
        sys.exit(f"Host paths left in the copied registry: {leftover}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-registry", action="store_true",
                    help="bundle only the model files (container must use MODEL_SOURCE=files)")
    ap.add_argument("--container-root", default=CONTAINER_ROOT,
                    help="absolute path of the app inside the container (default /app); "
                         "only change it to test the bundle outside Docker")
    args = ap.parse_args()

    clean_bundle()
    manifest = {"model_source_default": "files" if args.no_registry else "registry"}
    copy_model_files(manifest)
    if not args.no_registry:
        copy_registry(manifest, args.container_root)
    (BUNDLE / "bundle_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    size = sum(p.stat().st_size for p in BUNDLE.rglob("*") if p.is_file()) / 1e6
    print(json.dumps(manifest, indent=2))
    print(f"Bundle ready: {BUNDLE.relative_to(ROOT)} ({size:.1f} MB)")


if __name__ == "__main__":
    main()
