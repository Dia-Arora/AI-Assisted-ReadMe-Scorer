"""Finalized Phase 1/2 artefacts are unchanged by Phase 3."""
import json

import pytest

from phase3.tests.conftest import ROOT, needs_models


@needs_models
def test_model_files_match_phase2_checksums():
    import p2common
    assert p2common.model_checksums() == json.loads(
        (ROOT / "phase2" / "model_checksums.json").read_text())


def test_threshold_and_band_unchanged():
    sel = json.loads((ROOT / "models" / "selection.json").read_text())
    assert sel["good_threshold"] == 61.0
    assert sel["classification"]["algorithm"] == "tfidf_structure_logreg"
    assert sel["regression"]["algorithm"] == "tfidf_structure_lightgbm"
    import service
    assert (service.THRESHOLD, service.BORDERLINE_LOW, service.BORDERLINE_HIGH) == (61, 56, 66)


def test_phase1_reported_metrics_unchanged():
    m = json.loads((ROOT / "reports" / "test_metrics.json").read_text())
    assert m["classification"]["f1_macro"] == 0.9003 and m["regression"]["mae"] == 4.1762


@needs_models
def test_model_a_test_metrics_reproduce():
    import p2common
    from phase3.pipeline.compare import evaluate
    clf, reg = p2common.load_models()
    t = p2common.load_split("test")
    e = evaluate(clf, reg, t["content"], t["readme_quality_score"])
    assert round(e["classification"]["f1_macro"], 4) == 0.9003
    assert round(e["regression"]["mae"], 4) == 4.1762


def test_api_works_without_phase3(monkeypatch):
    """If phase3 cannot be imported, main.py must still build the Phase 2 app."""
    import builtins
    import importlib
    import sys
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name.startswith("phase3.core.integration"):
            raise ImportError("simulated missing phase3")
        return real_import(name, *a, **k)
    saved = sys.modules.pop("main", None)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    try:
        main = importlib.import_module("main")
        assert main.phase3 is None
        paths = {r.path for r in main.app.routes}
        assert {"/", "/health", "/predict", "/predict/file"} <= paths
        assert "/metrics" not in paths and "/feedback" not in paths
    finally:
        monkeypatch.setattr(builtins, "__import__", real_import)
        sys.modules.pop("main", None)
        if saved is not None:
            sys.modules["main"] = saved
