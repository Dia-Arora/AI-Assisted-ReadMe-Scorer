# Phase 2, Step 2: Model Risk and Quality Assessment

This folder is separate from Phase 1. It **reads** the saved Model A
(`models/classifier.joblib`, `models/regressor.joblib`, `models/selection.json`) and the
Phase 1 splits in `data/processed/`. It never writes to them and never retrains anything.
The README Accuracy Checker is not used.

| path | what it is |
|---|---|
| `reports/model_risk_assessment.md` | **the report**: checks, results, threshold recommendation, risks, improvements, registry readiness |
| `src/run_assessment.py` | runs every check and writes `reports/` |
| `src/edge_cases.py` | area 1: unusual / invalid inputs |
| `src/safe_predict.py` | proposed input-validation wrapper (does not change the models) |
| `src/reliability.py` | area 2: small edits, classifier vs regressor, calibration, new READMEs |
| `src/bias.py` | area 3: language, length, repository type |
| `src/threshold_analysis.py` | area 4: threshold sweep (validation set only, never the test set) |
| `src/samples.py` | hand-written new READMEs (no ground truth) |
| `model_checksums.json` | MD5 of the Phase 1 model files, checked before and after each run |
| `tests/` | the quality and edge-case test suite (known problems are `xfail(strict=True)`) |

```bash
source .venv/bin/activate                # LightGBM: run scripts/fix_lightgbm_macos.sh once if it fails to load
python phase2/src/run_assessment.py      # ~25 s
pytest phase2/tests                      # 110 passed, 6 xfailed
```
