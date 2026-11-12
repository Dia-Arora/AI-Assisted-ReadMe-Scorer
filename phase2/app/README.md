# Phase 2 application: README Quality Analyzer

MLflow Model Registry entries, a FastAPI backend and a small React frontend for the
**final Model A**. Nothing here retrains, changes or overwrites Phase 1 models, data or
reports. Every prediction goes through `phase2/src/safe_predict.py`, and all
preprocessing stays inside the saved scikit-learn pipelines.

```
phase2/app/
├── registry/   register_models.py, verify_registry.py, MODEL_CARD.md, registry_summary.json, registry_verification.json
├── improvement_suggestions.py   rule-based README suggestions (no ML), see section E
├── backend/    main.py (FastAPI), service.py (wraps safe_predict), tests/, examples/
├── frontend/   index.html, app.js, styles.css (React 18, no build step), screenshots/
└── results/    api_test_results.txt, registry_verification.txt, regression_check.txt
```

Docker, CI/CD and deployment files live in `phase2/deploy/` (plus `Dockerfile`,
`.dockerignore`, `docker-compose.yml` and `.github/workflows/ci.yml` at the project root).
See section D below.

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
pytest phase2/app/backend/tests                           # 49 original + 66 suggestion tests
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

## D. Docker, CI/CD and deployment

Docker (details: `phase2/deploy/DOCKER.md`). Install Docker Desktop first, then:

```bash
python phase2/deploy/build_bundle.py        # models + portable copy of the MLflow registry
docker compose up --build -d                # http://localhost:8000/ui/
docker compose down                         # stop
sh phase2/deploy/docker_smoke_test.sh       # full build + test -> phase2/deploy/results/docker_build_test.txt
```

The registry in `mlflow.db` stores Mac paths, so the image gets a *copy* of the registry
with container paths (`build_bundle.py`); the originals are never changed. In the container
`MODEL_SOURCE=registry` loads `models:/readme-quality-{classifier,regressor}@candidate`.
`MLFLOW_TRACKING_URI` (new, optional) chooses the registry; without it the app uses the
project's `mlflow.db` as before.

CI (`.github/workflows/ci.yml`) runs on every push and pull request: installs dependencies,
runs the Phase 1, Phase 2 and API tests, builds the Docker image and smoke-tests it, and
writes a summary table. It never retrains, changes models, pushes images or deploys. Without
a shared DVC remote, CI has no models or data, so the tests that need them are skipped (the
summary says so); add the `DVC_REMOTE_URL` secret (plus `DVC_REMOTE_USER` /
`DVC_REMOTE_PASSWORD` for DagsHub) to run them. Local runs: `phase2/deploy/results/ci_local_run.txt`.

Deployment (not done; needs approval): `phase2/deploy/DEPLOYMENT.md` compares Hugging Face
Spaces, Google Cloud Run and Render, and has ready-to-use configs in
`phase2/deploy/huggingface/` and `phase2/deploy/render/`.

## E. README improvement suggestions (rule-based, not a model)

`improvement_suggestions.py` checks the README's structure and the API returns the result
as an extra, optional field `improvement_suggestions` in `POST /predict` and
`POST /predict/file`. All other response fields are unchanged. The frontend shows it as
**"How can you improve your README?"** below the score.

- Eight checks: title, description, installation/setup, usage, features, technologies,
  screenshots/images, license. Priorities: HIGH = installation, usage; MEDIUM = title,
  description, features, technologies; LOW = screenshots, license.
- Fenced code blocks are removed before headings are read, so `# comment` lines in code
  are not headings. Headings are matched with flexible names (Installation / Setup /
  Getting Started, Usage / How to Run / Examples, Tech Stack / Built With, ...), Markdown,
  underlined, HTML (`<h2>`) and bold-line headings are all recognised.
- A heading only counts if its section has content (code, list, link or a sentence);
  a heading with nothing or "TODO" is reported as `empty`. Outside headings only strong
  evidence counts (e.g. `pip install` in a code block, "licensed under the MIT License"),
  never a lone keyword such as "installation" in a paragraph.
- When nothing high/medium is missing, `comprehensive=true` and a positive message is shown.
- It runs after the prediction on the same validated text and is never passed to the
  models; if it ever fails, the field is `null` and the prediction is still returned.
  The README text is not stored, and the result contains no README text.
- Limitations: English headings only; reStructuredText code blocks (`::`) are not detected.

Tests: `pytest phase2/app/backend/tests/test_improvement_suggestions.py`.
Screenshots: `frontend/screenshots/08_*`, `09_*`, `10_*` (made with `capture_suggestions.py`).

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
