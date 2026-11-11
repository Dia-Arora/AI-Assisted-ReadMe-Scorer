# Teammate handover: AI Assistant for Technical Documentation

Read this to understand the project before you work on it or present it.
For the installation steps, see `TEAMMATE_SETUP.md`. Numbers below are copied from the
project's reports (file names are given), not recalculated.

---

## 1. Project overview (in simple English)

You give the app the text of a software project's `README.md`. It returns:

- a **quality score from 0 to 100** (from a regression model), and
- a **Good / Bad label** (from a classification model), plus a **Borderline** flag when
  the score is close to the cut-off.

The models learned from a public Kaggle dataset of GitHub READMEs
("GitHub Documentation Dataset", vanshkumar007). Each README has a `readme_quality_score`.

**Important:** that score looks rule-generated. It mostly follows README length and
structure (headings, code blocks, sections). So our models learn to **copy that score**.
They have **not** been checked against what humans think is good documentation. Always say
this when presenting.

## 2. Overall workflow

```
Kaggle CSVs ──► clean ──► split (train/val/test) ──► EDA
                                    │
                                    ▼
             train many models (MLflow logs every run) ──► pick best on validation
                                    │
                                    ▼
              test once on the held-out test set ──► final Model A
                                    │                          (Phase 1 ends here)
                                    ▼
   risk assessment ──► MLflow Model Registry ──► FastAPI backend + web frontend
                                    │
                                    ▼
                     Docker image ──► GitHub Actions CI ──► (deployment: not done yet)
```

- **Git / GitHub** holds the code, settings and small reports.
- **DVC + DagsHub** holds the big files: the dataset and the trained models.
- **MLflow** records every training run (settings, scores, model files).

## 3. Folder structure

| Folder / file | What it contains |
|---|---|
| `src/` | Phase 1 Python code: cleaning, splitting, features, training, evaluation, analysis |
| `tests/` | Phase 1 tests (204) |
| `data/raw/`, `data/processed/` | Original CSVs and cleaned/split data. **From DVC** (`dvc pull`), not in Git |
| `data/github_pilot/`, `data/github_inventory/` | Outputs of extra GitHub file-inventory experiments (small files in Git) |
| `models/` | `classifier.joblib`, `regressor.joblib` (final Model A) and experiment models. **From DVC**. `selection.json` (in Git) says why each was chosen |
| `reports/` | Phase 1 results: EDA, model comparison, test results, error analysis, figures |
| `params.yaml` | All settings (threshold 61, split sizes, model settings) |
| `dvc.yaml`, `dvc.lock` | The DVC pipeline steps and the exact file versions they produced |
| `experiments/` | Two later side experiments (file references, accuracy-checker features), each with a `REPORT.md` |
| `docs/` | `DEMO.md` and screenshots of DVC and MLflow working |
| `presentation/` | Phase 1 slide deck and the script that built it |
| `phase2/src/`, `phase2/tests/`, `phase2/reports/` | Model risk assessment: code, tests (110 + 6 expected failures) and the report `model_risk_assessment.md` |
| `phase2/app/registry/` | MLflow Model Registry scripts and **`MODEL_CARD.md`** |
| `phase2/app/backend/` | FastAPI app (`main.py`, `service.py`), API tests, example requests/responses |
| `phase2/app/frontend/` | The web page (`index.html`, `app.js`, `styles.css`) and screenshots |
| `phase2/deploy/` | Docker helpers, deployment notes (`DOCKER.md`, `DEPLOYMENT.md`), test results |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore` | How the Docker image is built and started |
| `.github/workflows/ci.yml` | The GitHub Actions CI pipeline |
| `.dvc/config` | Where DVC stores data (DagsHub). Your password goes in `.dvc/config.local` (never committed) |

## 4. Final model (Model A) and why it was chosen

Both models use the same inputs: **TF-IDF** (a way to turn words into numbers, giving
more weight to words that are frequent in one README but rare overall) plus **README
structure features** (counts of lines, headings, code blocks, links and similar).

| Task | Model | Validation | Test (141 READMEs) |
|---|---|---|---|
| Good/Bad (good = score ≥ 61) | TF-IDF + structure + **Logistic Regression** (C=1) | macro-F1 0.896 | macro-F1 **0.900**, accuracy 0.901 |
| Score 0–100 | TF-IDF + structure + **LightGBM** (7 leaves, lr 0.05, 300 trees) | MAE 3.30 | MAE **4.18**, R² 0.940 |

Source: `reports/final_test_results.csv`, `models/selection.json`.

How they were chosen (`src/train.py`, validation set only):
1. Take the best validation score.
2. Any model within a small tolerance (0.01 F1 or 0.1 MAE) counts as a tie.
3. From the ties, take the **simplest** model.

- Classifier: Logistic Regression tied for best (0.896) with a gradient-boosting model, and
  it is the simplest, fastest and easiest to explain, so it won.
- Regressor: LightGBM was clearly best (next best MAE 3.46), so no tie rule was needed.

**Why "Model A" and not "Model B"?** Model B = Model A plus repository facts (stars,
language, forks...). Its gains were smaller than the tolerance; the Model B classifier gave
the same test predictions and its regressor was within 0.002 MAE. So the simpler Model A
was kept (`reports/model_b_report.md`). Extra README features and fuller repository
metadata were also tried; their small gains were inside the same tolerance, so Model A
stayed (`reports/readme_features_report.md`,
`reports/repository_metadata_report.md`).

The test set was used only after the choice was made (it was looked at twice, in Phase 1
and round 2, which the README notes honestly).

## 5. How Phase 1 works

1. `inspect_data.py`: looks at the raw CSVs.
2. `clean_data.py`: keeps only `README.md` rows with a score, removes duplicates/empty ones
   → 933 READMEs.
3. `split_data.py`: train 653 / validation 139 / test 141. Near-duplicate READMEs and
   the same repository are always kept in the same split, so there is no leakage.
4. `eda.py`: plots and `reports/eda_report.md`.
5. `train.py`: trains many models (baselines, Naive Bayes, Ridge, Logistic Regression,
   gradient boosting, LightGBM), logs each to MLflow, and picks the winners.
6. `evaluate.py`: tests the winners once on the test set.
7. `analyze.py`, `check_pipeline.py`: feature importance, error analysis, leakage and
   reproducibility checks.

DVC runs these steps as a pipeline (`dvc.yaml`, 14 stages). MLflow experiment
`readme-quality-phase1` holds 64 runs on Dia's Mac (see section 13).

## 6. How Phase 2 works

1. **Risk assessment** (`phase2/reports/model_risk_assessment.md`): tests odd inputs,
   small edits, bias by language/length/repo type and the threshold. It added
   `phase2/src/safe_predict.py`, a safety wrapper that checks inputs before the models see
   them. The models themselves were not changed (MD5 checksums in
   `phase2/model_checksums.json`).
2. **Model Registry**: both models are registered in MLflow as
   `readme-quality-classifier` and `readme-quality-regressor`, version 1, alias
   `candidate`, `production_approved=false`. Details and risks: `phase2/app/registry/MODEL_CARD.md`.
3. **Backend**: FastAPI app. `POST /predict` takes `{"text": "..."}`; `POST /predict/file`
   takes an uploaded file. Bad input returns a clear error (422, 413 or 415).
4. **Frontend**: a single web page (React loaded from the internet, no build step), served
   by the backend at `/ui/`.
5. **Docker, CI and deployment preparation** (sections 10–11).

How the API decides the label: `status` is **borderline** when 56 ≤ score ≤ 66. Otherwise
it is the classifier's Good/Bad label. If the classifier and "score ≥ 61" disagree, the
response says so (`models_agree=false` and a warning). Nothing is hidden.

## 7. How to download data and models

You need a DagsHub account that Dia has invited. Then (details in `TEAMMATE_SETUP.md`,
step 4):

```bash
dvc remote modify dagshub --local user <your-dagshub-username>
dvc remote modify dagshub --local password <your-dagshub-token>
dvc pull
```

DVC remote: https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer.dvc (18 files, ~72 MB).

## 8. How to run the project locally

```bash
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
uvicorn main:app --app-dir phase2/app/backend --port 8000
```
Open http://127.0.0.1:8000/ui/ (app) or http://127.0.0.1:8000/docs (Swagger).

Do **not** run `dvc repro` or `src/train.py`: they can retrain models, and the final models
must not change.

## 9. How to run tests

```bash
python -m pytest tests                      # Phase 1     → 204 passed
python -m pytest phase2/tests               # Phase 2     → 110 passed, 6 xfailed
python -m pytest phase2/app/backend/tests   # API         → 48 passed, 1 skipped (49 after registering the models)
```
These counts come from a fresh clone tested on 2026-11-11. The 6 "xfailed" tests are known
model weaknesses written down on purpose; if one of them suddenly passes, the test fails so
someone looks at it.

## 10. How Docker works in our project

Docker builds an **image**: a sealed box with Linux, Python, the exact package versions,
our code and the models. A running copy of the image is a **container**. Anyone with
Docker can run it the same way.

- `phase2/deploy/build_bundle.py` first copies the models (and, by default, a copy of the
  MLflow registry with paths fixed for the container) into `phase2/deploy/bundle/`.
  This folder is git-ignored.
- `Dockerfile` copies only the files the app needs (`.dockerignore` blocks everything
  else, including secrets). It uses fixed package versions
  (`phase2/deploy/requirements-docker.txt`).
- `docker compose up --build -d` builds and starts it at http://localhost:8000/ui/.
- `MODEL_SOURCE=registry` (default) loads the registered models;
  `MODEL_SOURCE=files` loads `models/*.joblib`. Both give the same predictions.
- If you do not have `mlflow.db`, use `build_bundle.py --no-registry` and `MODEL_SOURCE=files`.

The image is about 1.45 GB and uses about 300 MB of memory when running.

## 11. How GitHub Actions CI/CD works

CI = "continuous integration": GitHub runs checks automatically on every push and pull
request (`.github/workflows/ci.yml`).

Job 1, **Tests**: installs packages, pulls data and models from DagsHub (using repository
secrets `DVC_REMOTE_URL`, `DVC_REMOTE_USER`, `DVC_REMOTE_PASSWORD`), checks the model
checksums, runs the three test groups and writes a summary table.

Job 2, **Docker**: builds the image, checks imports and routes, starts the container with
the model files and calls `/health`, `/predict` and `/ui/`.

It never retrains, never pushes images and never deploys. The "CD" part (deployment) is
prepared but manual and not done. See the Actions tab on GitHub for the latest result.

## 12. Known limitations and model risks

From `phase2/app/registry/MODEL_CARD.md` and `phase2/reports/model_risk_assessment.md`:

| Risk | Meaning |
|---|---|
| R1 (High) | The score copies a rule-based label tied to length and structure; no human validation |
| R2 (High) | Easy to game: adding filler text raises the score by about 7–10 points |
| R3 (High without wrapper) | Raw models crash on empty/non-text input, so always use `safe_predict.py` (the API does) |
| R4 | Empty or garbage text would be scored silently without the wrapper |
| R5 | Classifier and "score ≥ 61" disagree on about 10% of validation READMEs |
| R6 | Short but well-written READMEs and non-English READMEs score low |
| R7 | 18% of validation READMEs score 56–66, where labels flip easily (hence "borderline") |
| R8 | Very large inputs push the classifier to "good" (input capped at 1 million characters) |

Other limits: the threshold of 61 is just the training median; the dataset is small (933
READMEs, ±5 points of test noise); all repos have at least 199 stars; only `README.md`
files were seen in training.

Open decisions (not decided yet): whether Good/Bad should come from "score ≥ 61" or from
the classifier; collecting human ratings; which hosting to use. Monitoring has not been
started.

## 13. Important URLs and endpoints

| What | Where |
|---|---|
| GitHub repo (private) | https://github.com/Dia-Arora/AI-Assisted-ReadMe-Scorer |
| DagsHub repo (data + models, private) | https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer |
| DVC remote URL | https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer.dvc |
| CI runs | https://github.com/Dia-Arora/AI-Assisted-ReadMe-Scorer/actions |
| Dataset source | https://www.kaggle.com/datasets/vanshkumar007/github-documentation-dataset |
| Frontend (local) | http://127.0.0.1:8000/ui/ |
| Swagger docs (local) | http://127.0.0.1:8000/docs |
| `GET /` | app information |
| `GET /health` | health check (`models_loaded: true` when ready) |
| `POST /predict` | body `{"text": "<README text>"}` |
| `POST /predict/file` | upload a `.md`, `.markdown`, `.txt` or `.rst` file |
| MLflow UI (local) | `mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000` → http://127.0.0.1:5000 |
| Public deployment | none yet |

The MLflow database is **local only**. The full experiment history (64 Phase 1 runs and the
Model B / feature experiments) exists only on Dia's Mac. Teammates can re-create the
registry (not the history) with `register_models.py`. Screenshots: `docs/DEMO.md`.

## 14. Common setup errors and their solutions

See the table at the end of `TEAMMATE_SETUP.md`. The most common ones:

- `dvc pull` asks for user and password → you skipped the two `dvc remote modify --local` lines.
- `libomp.dylib` error on Mac → `sh scripts/fix_lightgbm_macos.sh`.
- `dvc: command not found` → activate the venv.
- Docker says `No 'candidate' alias` → use `--no-registry` and `MODEL_SOURCE=files`.
- Docker says `out-of-date database schema` → install `mlflow==3.17.1` and recreate the registry.

## 15. What to understand before the presentation

1. **The problem**: score README quality automatically.
2. **The honest caveat**: the label is probably rule-based (length/structure), so a high
   score means "looks like the dataset's good READMEs", not "humans would like it".
3. **Why both models**: the score keeps the full information; Good/Bad is easier to read.
   61 is just the training median.
4. **How we avoided cheating**: grouped split (no repo in two splits), selection on
   validation only, test set used once after selection.
5. **Why Model A**: best or tied-best on validation and the simplest; adding repository
   metadata (Model B) did not really help.
6. **MLOps tools**: Git (code), DVC + DagsHub (data and model versions), MLflow (runs and
   registry), pytest (quality checks), FastAPI (API), Docker (packaging), GitHub Actions (CI).
7. **Risks**: be ready to explain padding (R2), short/non-English READMEs (R6), and the
   borderline band (R7).
8. **What is not done**: public deployment, monitoring, human validation, the final
   decision on the Good/Bad rule.
9. **Demo**: open `/ui/`, paste a README, show score + label + warnings; open `/docs` and
   run `POST /predict`. Have the screenshots in `phase2/app/frontend/screenshots/` as a backup.
