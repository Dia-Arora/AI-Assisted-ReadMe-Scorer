import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

import service as service_module  # noqa: E402  (sets up phase2/src on sys.path)
from main import app  # noqa: E402
from p2common import MODELS_DIR  # noqa: E402


def pytest_collection_modifyitems(items):
    if not (MODELS_DIR / "classifier.joblib").exists():
        skip = pytest.mark.skip(reason="Model A files missing (run `dvc pull`)")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def val_texts():
    import p2common
    return list(p2common.load_split("val")["content"])


@pytest.fixture(scope="session")
def svc():
    return service_module
