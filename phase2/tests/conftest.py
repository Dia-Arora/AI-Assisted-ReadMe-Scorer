import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2common import DATA_DIR, MODELS_DIR, load_models  # noqa: E402

# A clean checkout (for example CI without `dvc pull`) has no models or data.
# test_input_validation.py reads data/processed/val.csv while it is being imported, which
# would be a collection ERROR; leave it out instead and say so in the report header.
NO_DVC_FILES = not ((MODELS_DIR / "classifier.joblib").exists()
                    and (DATA_DIR / "val.csv").exists())
collect_ignore = ["test_input_validation.py"] if NO_DVC_FILES else []


def pytest_report_header(config):
    if NO_DVC_FILES:
        return ("Model A files / data/processed missing (run `dvc pull`): "
                "test_input_validation.py not collected, all other Phase 2 tests skipped")


def pytest_collection_modifyitems(items):
    if not (MODELS_DIR / "classifier.joblib").exists():
        skip = pytest.mark.skip(reason="Model A files missing (run `dvc pull`)")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def models():
    return load_models()
