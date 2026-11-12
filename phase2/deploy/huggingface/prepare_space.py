"""Assemble the files for a Hugging Face Docker Space in phase2/deploy/huggingface/space/.

It copies exactly the Docker build context (the files the Dockerfile and .dockerignore
allow), the bundle (run build_bundle.py first) and the Space README with its metadata.
Nothing is uploaded: uploading is a separate, manual step that needs the owner's approval
(see phase2/deploy/DEPLOYMENT.md, Option A).

Usage (project root, venv active):
    python phase2/deploy/build_bundle.py
    python phase2/deploy/huggingface/prepare_space.py
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "space"

# keep this list in sync with the COPY lines in the Dockerfile
FILES = [
    "Dockerfile",
    "src/features.py",
    "phase2/model_checksums.json",
    "phase2/src/p2common.py", "phase2/src/safe_predict.py", "phase2/src/samples.py",
    "phase2/app/backend/main.py", "phase2/app/backend/service.py",
    "phase2/app/improvement_suggestions.py",
    "phase2/app/frontend/index.html", "phase2/app/frontend/app.js",
    "phase2/app/frontend/styles.css",
    "phase2/deploy/requirements-docker.txt", "phase2/deploy/check_container.py",
]
BUNDLE = ROOT / "phase2" / "deploy" / "bundle"


def main():
    if not (BUNDLE / "bundle_manifest.json").exists():
        sys.exit("Bundle missing: run python phase2/deploy/build_bundle.py first.")
    if OUT.exists():
        shutil.rmtree(OUT)
    for rel in FILES:
        (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, OUT / rel)
    shutil.copytree(BUNDLE, OUT / "phase2" / "deploy" / "bundle",
                    ignore=shutil.ignore_patterns(".gitignore"))
    shutil.copy2(HERE / "README.md", OUT / "README.md")      # Space metadata (sdk: docker)
    n = sum(1 for p in OUT.rglob("*") if p.is_file())
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e6
    print(f"Space folder ready: {OUT.relative_to(ROOT)} ({n} files, {size:.1f} MB). Not uploaded.")


if __name__ == "__main__":
    main()
