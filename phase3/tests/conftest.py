"""Phase 3 tests.

Two environments:
  main venv          pytest phase3/tests            (everything except test_monitoring_env.py)
  .venv-monitoring   .venv-monitoring/bin/python -m pytest phase3/tests/test_monitoring_env.py

Every test uses its own temporary database (PHASE3_DB_URL), so the real store
(phase3/outputs/phase3.db) is never touched, and MLflow writes go to temporary
registries. Tests that need Model A files are skipped when they are missing (no dvc pull).
"""
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "src", ROOT / "phase2" / "src", ROOT / "phase2" / "app" / "backend"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
os.environ.setdefault("NML_DISABLE_USAGE_LOGGING", "1")
os.environ["PHASE3_DB_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp(prefix="phase3_tests_"))
                                                 / "session.db")
os.environ["PHASE3_TRAFFIC_TYPE"] = "test"

MONITORING_ENV = importlib.util.find_spec("nannyml") is not None
HAS_MODELS = (ROOT / "models" / "classifier.joblib").exists() and \
    (ROOT / "data" / "processed" / "val.csv").exists()

if MONITORING_ENV:   # .venv-monitoring cannot load Model A (different LightGBM build)
    collect_ignore = [f.name for f in Path(__file__).parent.glob("test_*.py")
                      if f.name != "test_monitoring_env.py"]
else:
    collect_ignore = ["test_monitoring_env.py"]

needs_models = pytest.mark.skipif(not HAS_MODELS, reason="Model A files/data missing (dvc pull)")


@pytest.fixture
def store(tmp_path):
    from phase3.core.storage import Store
    return Store(f"sqlite:///{tmp_path / 'p3.db'}")
