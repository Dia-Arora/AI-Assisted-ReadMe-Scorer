"""Phase 3 settings: phase3/config/phase3.yaml plus environment-variable overrides.

Environment variables (all optional):
    PHASE3_DB_URL            SQLAlchemy URL of the prediction/audit store
    PHASE3_LOG_LEVEL         level of the "phase3" logger (default INFO)
    PHASE3_LOG_FILE          optional rotating log file
    PHASE3_ENABLED           "0" turns off prediction logging (metrics stay on)
    PHASE3_FEEDBACK_TOKEN    enables POST /feedback (callers send it in X-Feedback-Token)
    PHASE3_METRICS_TOKEN     if set, GET /metrics requires "Authorization: Bearer <token>"
    PHASE3_HASH_SALT         optional secret salt for the README input hash
    PHASE3_TRAFFIC_TYPE      label stored with each prediction (default "production")
"""
import os
from functools import lru_cache
from pathlib import Path

import yaml

PHASE3_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = PHASE3_ROOT.parent
CONFIG_PATH = PHASE3_ROOT / "config" / "phase3.yaml"
OUTPUTS_DIR = PHASE3_ROOT / "outputs"


@lru_cache(maxsize=1)
def load_config(path=None):
    with open(path or CONFIG_PATH) as f:
        return yaml.safe_load(f)


def resolve_db_url(url):
    """Make a relative sqlite path absolute (relative to the project root)."""
    prefix = "sqlite:///"
    if url.startswith(prefix) and not url.startswith(prefix + "/") and url != "sqlite:///:memory:":
        return prefix + str(PROJECT_ROOT / url[len(prefix):])
    return url


def db_url():
    return resolve_db_url(os.environ.get("PHASE3_DB_URL") or load_config()["storage"]["db_url"])


def logging_enabled():
    return os.environ.get("PHASE3_ENABLED", "1") != "0"


def traffic_type():
    return os.environ.get("PHASE3_TRAFFIC_TYPE", "production")


def project_path(rel):
    p = Path(rel)
    return p if p.is_absolute() else PROJECT_ROOT / p
