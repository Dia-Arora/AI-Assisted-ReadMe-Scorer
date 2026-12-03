"""Code, data and dependency versions for traceability.

Code version: GIT_COMMIT / RENDER_GIT_COMMIT (set by the platform) or `git rev-parse`.
"""
import hashlib
import importlib.metadata
import os
import platform
import subprocess
from functools import lru_cache
from pathlib import Path

from .settings import PROJECT_ROOT

TRACKED_PACKAGES = ("scikit-learn", "lightgbm", "numpy", "pandas", "scipy", "mlflow",
                    "fastapi", "prometheus-client", "shap", "nannyml", "streamlit",
                    "sqlalchemy", "skops", "joblib")


def _git(*args):
    try:
        out = subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True,
                             text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:
        return None


@lru_cache(maxsize=1)
def code_version():
    """Short description of the running code: commit (+ '-dirty' if uncommitted changes)."""
    env = os.environ.get("GIT_COMMIT") or os.environ.get("RENDER_GIT_COMMIT")
    if env:
        return env[:12]
    commit = _git("rev-parse", "--short=12", "HEAD")
    if not commit:
        return "unknown"
    dirty = _git("status", "--porcelain", "--untracked-files=no")
    return commit + ("-dirty" if dirty else "")


def git_details():
    return {"commit": _git("rev-parse", "HEAD") or os.environ.get("GIT_COMMIT") or "unknown",
            "branch": _git("rev-parse", "--abbrev-ref", "HEAD") or "unknown",
            "dirty": bool(_git("status", "--porcelain", "--untracked-files=no"))}


def dependency_versions(packages=TRACKED_PACKAGES):
    out = {"python": platform.python_version()}
    for p in packages:
        try:
            out[p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            pass
    return out


def file_md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def dvc_lock_hashes(paths):
    """MD5s that dvc.lock records for the given output paths (the DVC data version)."""
    import yaml
    lock = PROJECT_ROOT / "dvc.lock"
    if not lock.exists():
        return {}
    data = yaml.safe_load(lock.read_text())
    found = {}
    for stage in (data.get("stages") or {}).values():
        for out in stage.get("outs", []) or []:
            if out.get("path") in paths:
                found[out["path"]] = out.get("md5")
    return found


def describe_file(rel_path):
    p = Path(rel_path)
    full = p if p.is_absolute() else PROJECT_ROOT / p
    return {"path": str(rel_path), "md5": file_md5(full) if full.exists() else None,
            "dvc_lock_md5": dvc_lock_hashes([str(rel_path)]).get(str(rel_path))}
