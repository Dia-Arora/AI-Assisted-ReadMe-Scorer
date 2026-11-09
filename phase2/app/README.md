# Phase 2 application: README Quality Analyzer

MLflow Model Registry entries, a FastAPI backend and a small React frontend for the
**final Model A**. Nothing here retrains, changes or overwrites Phase 1 models, data or
reports. Every prediction goes through `phase2/src/safe_predict.py`, and all
preprocessing stays inside the saved scikit-learn pipelines.

```
phase2/app/
├── registry/   register_models.py, verify_registry.py, MODEL_CARD.md, registry_summary.json, registry_verification.json
├── backend/    main.py (FastAPI), service.py (wraps safe_predict), tests/, examples/
├── frontend/   index.html, app.js, styles.css (React 18, no build step), screenshots/
└── results/    api_test_results.txt, registry_verification.txt, regression_check.txt
```

## Setup (once)

```bash
source .venv/bin/activate
uv pip install -r phase2/app/requirements.txt     # fastapi, uvicorn, python-multipart, httpx
sh scripts/fix_lightgbm_macos.sh                  # macOS only, if LightGBM fails to load
dvc pull                                          # if models/ or data/processed/ are missing
```

The API also needs `data/processed/train.csv`, because `safe_predict` reads the training
README lengths for its length warnings.

## A. Model Registry

```bash
python phase2/app/registry/register_models.py     # registers both models (skips if already registered)
python phase2/app/registry/verify_registry.py     # loads them, compares with the saved files
mlflow ui --backend-store-uri sqlite:///mlflow.db # browse: Models tab
```

| registered model | version | alias | load with |
|---|---|---|---|
| `readme-quality-classifier` (TF-IDF + structure + Logistic Regression) | 1 | `candidate` | `mlflow.sklearn.load_model("models:/readme-quality-classifier@candidate")` |
| `readme-quality-regressor` (TF-IDF + structure + LightGBM) | 1 | `candidate` | `mlflow.sklearn.load_model("models:/readme-quality-regressor@candidate")` |

**Which version is final?** The version with the alias `candidate` and the tag
`final_model=true`. Both are tagged `deployment_status=candidate` and
`production_approved=false`. Phase 1 metrics are copied from `reports/final_test_results.csv`
into run metrics and version tags (test macro-F1 0.9003; test MAE 4.1762). The
`register-model-a` run in experiment `readme-quality-registry` holds the Phase 1 reports and
figures, all Phase 2 risk-assessment files, the checksums and `MODEL_CARD.md` (risks R1–R10).
The models were logged from `models/*.joblib` after an MD5 check. `verify_registry.py`
confirms that their predictions are identical to the files on 145 READMEs.

Note: `mlflow.db` and `mlartifacts/` are git-ignored. A teammate gets the registry by running
`register_models.py` on their machine.

## B. Backend (FastAPI)

```bash
uvicorn main:app --app-dir phase2/app/backend --port 8000
# MODEL_SOURCE=registry uvicorn ...   to load models:/...@candidate instead of the files
```

- Swagger UI: http://127.0.0.1:8000/docs
- `GET /` shows app info, `GET /health` is the health check, `POST /predict` takes `{"text": "..."}`, and `POST /predict/file` takes a multipart `file` (.md/.markdown/.txt/.rst).
- The response contains `score` (0–100, regressor), `classifier.label` + `classifier.probability_good`,
  `regressor.label_at_threshold`, `status`, `models_agree`, `disagreement`, `warnings`, and `disclaimer`.
- `status` is `borderline` when 56 ≤ score ≤ 66. Otherwise it is the classifier's
  good/bad label. If the classifier and "score ≥ 61" disagree, `models_agree=false`, a
  `models_disagree` warning and a `disagreement` sentence are returned. Nothing is hidden.
- Errors always look like `{"error": {"code", "message"}}`. The status codes are:
  - 422: empty input, not a string, or not UTF-8.
  - 413: more than 1,000,000 characters, a file over 4 MB, or a body over 6 MB.
  - 415: the uploaded file is not a README type.

Tests and examples:

```bash
pytest phase2/app/backend/tests                           # 49 tests
python phase2/app/backend/examples/generate_examples.py   # real request/response JSON in examples/
```

## C. Frontend

With the backend running, open **http://127.0.0.1:8000/ui/**. FastAPI serves the page.
You can also serve it separately with `python -m http.server 5500 -d phase2/app/frontend`
and open http://127.0.0.1:5500 (it calls the API at http://127.0.0.1:8000, or the address
given in `?api=`). It uses React 18 and htm from a CDN, so you need internet access and no
Node.js.

Screenshots come from the real page calling the real API (backend must be running):

```bash
uv run --no-project --with websocket-client python phase2/app/frontend/screenshots/capture_screenshots.py
```

## Verification (2026-11-09)

| check | result |
|---|---|
| Both registered models load from `@candidate` | yes (`results/registry_verification.txt`) |
| Registry predictions = saved files (145 READMEs) | identical |
| API predictions = `safe_predict` = saved models | yes (tests) |
| Classifier/regressor disagreements on validation | 14/139, all flagged (same as the risk report) |
| API tests | 49 passed (`results/api_test_results.txt`) |
| Existing suites | Phase 2: 110 passed, 6 xfailed. Phase 1: 204 passed |
| Model files | unchanged (MD5 = `phase2/model_checksums.json` = `dvc.lock`) |

## Limitations (shown in the API and UI)

The score predicts the dataset's **rule-based** `readme_quality_score`, which mostly
follows README length and structure. It has **not** been validated against human judgement.
Padding raises it, and short but clear READMEs and non-English READMEs score low. The
threshold of 61 is provisional. See `phase2/reports/model_risk_assessment.md`.
