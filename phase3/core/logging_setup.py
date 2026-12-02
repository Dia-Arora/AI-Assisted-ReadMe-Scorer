"""Python logging for Phase 3 (the "phase3" logger tree).

Only the "phase3" logger is configured, so uvicorn's and the app's own logging are left
as they are. Log lines never contain README text.
"""
import logging
import logging.handlers
import os

from .settings import load_config, project_path

FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_configured = False


def configure():
    global _configured
    if _configured:
        return logging.getLogger("phase3")
    cfg = load_config().get("logging", {})
    logger = logging.getLogger("phase3")
    logger.setLevel(os.environ.get("PHASE3_LOG_LEVEL", cfg.get("level", "INFO")).upper())
    if not logger.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter(FORMAT))
        logger.addHandler(h)
        path = os.environ.get("PHASE3_LOG_FILE", cfg.get("file") or "")
        if path:
            p = project_path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            fh = logging.handlers.RotatingFileHandler(p, maxBytes=5_000_000, backupCount=3)
            fh.setFormatter(logging.Formatter(FORMAT))
            logger.addHandler(fh)
    logger.propagate = False
    _configured = True
    return logger
