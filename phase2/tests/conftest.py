import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2common import MODELS_DIR, load_models  # noqa: E402


def pytest_collection_modifyitems(items):
    if not (MODELS_DIR / "classifier.joblib").exists():
        skip = pytest.mark.skip(reason="Model A files missing (run `dvc pull`)")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def models():
    return load_models()
