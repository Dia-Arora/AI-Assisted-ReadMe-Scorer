# Phase 3 report: MLOps pipeline for the README Quality Analyzer

Date: 2026-12-02. Branch `phase3/mlops-pipeline` (local commit, **not pushed, not deployed**).

**Summary.** Phase 3 wraps the finished Model A (TF-IDF + structure features; Logistic
Regression classifier, LightGBM regressor) in logging, storage, metrics, dashboards, drift
monitoring, explanations, feedback, retraining and governance. Model A, threshold 61, band
56-66, the MLflow registry (version 1, alias `candidate`, `production_approved=false`), the
API responses and the web page are unchanged, and every Phase 1/2 test still passes. The
production/drift dataset has not arrived, so the parts that need it are built and tested but
not run on that data, and no synthetic data was created in its place.

---

## 1. Architecture

```
                         ┌──────────────── FastAPI app (Phase 2, unchanged responses) ────────────────┐
 browser /ui, clients ──►│ /predict  /predict/file  /health  ...   + Phase 3: /metrics /feedback /explain │
                         │        │ Phase3Integration (phase3/core/integration.py)                        │
                         │        ├─ metrics middleware ──► prometheus_client ──► /metrics ◄── Prometheus ─► Grafana
                         │        └─ PredictionLogger (never raises) ──┐                                 │
                         └─────────────────────────────────────────────┼─────────────────────────────────┘
                                                                       ▼
                       SQL store (SQLite default / Postgres via PHASE3_DB_URL)
                       predictions · feedback · audit_events · monitoring_runs
                                │                  ▲                  ▲
       export ──► NannyML job (.venv-monitoring) ──┘ results           │ audit events
                  drift + CBPE/DLE + actual (validated labels)         │
                                │                                      │
                  Streamlit dashboard  ◄── SHAP global importance       │
                                │                                      │
       triggers (recommend) ──► retrain (candidate) ──► compare ──► human review ──► promote / rollback
                                         └────────── MLflow experiment + registry (alias moves only) ┘
```

Design rules: Phase 3 is additive; logging failures never change an API response; NannyML
runs in its own virtual environment and reads exported tables (it never loads Model A);
estimated numbers are never stored or shown as actual; nothing is promoted automatically.

## 2. Files created and modified

**Created (all under `phase3/`):**
* `config/phase3.yaml`, `config/production_dataset.yaml`
* `core/`: `settings.py`, `versioning.py`, `storage.py`, `audit.py`, `logging_setup.py`,
  `features.py`, `metrics.py`, `prediction_logger.py`, `integration.py`, `mlflow_utils.py`
* `monitoring/`: `reference.py`, `export.py`, `nannyml_job.py`, `prometheus/prometheus.yml`,
  `prometheus/alert_rules.yml`, `grafana/provisioning/...`, `grafana/dashboards/readme_quality_api.json`,
  `docker-compose.monitoring.yml`
* `dashboard/`: `data.py`, `app.py`
* `explain/shap_explainer.py`
* `pipeline/`: `feedback.py`, `dataset_interface.py`, `drift_experiment.py`, `retrain.py`,
  `compare.py`, `triggers.py`, `governance.py`
* `governance/MODEL_CARD.md`, `governance/GOVERNANCE.md`
* `docs/`: `NANNYML_COMPATIBILITY.md`, `DATA_INTERFACE.md`, `CLOUD_DEPLOYMENT.md`, this report, 2 screenshots
* `scripts/fix_openmp_monitoring_macos.sh`, `requirements.txt`, `requirements-monitoring.txt`, `README.md`
* `tests/`: 11 test files + `conftest.py`, `helpers.py`

**Modified (additive only):**
| File | Change |
|---|---|
| `phase2/app/backend/main.py` | creates `Phase3Integration` in a try/except (the app works without it); `/predict` and `/predict/file` pass through it so they are logged and get an `X-Prediction-ID` header; rejected uploads are logged; Phase 3 routes installed before the `/ui` mount. Response bodies unchanged. |
| `phase2/app/backend/tests/conftest.py` | tests use a temporary Phase 3 database and `traffic_type=test` |
| `phase2/app/requirements.txt`, `phase2/deploy/requirements-docker.txt` | `prometheus-client` |
| `Dockerfile`, `phase2/deploy/render/Dockerfile`, both `.dockerignore` files | copy the small Phase 3 runtime (`core/`, config, feedback); writable `phase3/outputs` |
| `.github/workflows/ci.yml` | installs `phase3/requirements.txt`, runs the Phase 3 tests, smoke test checks `/metrics` and `/feedback` |
| `.gitignore` | `.venv-monitoring/`, `phase3/outputs/` |

Not touched: `models/`, `data/`, `src/`, `phase2/src`, the registry bundle, the frontend,
Phase 1/2 reports and tests.

## 3. How each of the five tools is used

| Tool | Role | Where |
|---|---|---|
| **Prometheus** | Scrapes `/metrics` every 15 s: request count/latency by route and status, in-flight requests, predictions by label, prediction latency, score histogram, classifier/regressor disagreement, models loaded, store available, logging failures, feedback count, build info. 5 alert rules (ApiDown, ModelsNotLoaded, High5xxRate, SlowPredictions, PredictionLogFailures). | `core/metrics.py`, `monitoring/prometheus/` |
| **Grafana** | 18-panel dashboard "README Quality API" (traffic, errors, latency percentiles, predictions by label, score distribution, disagreement, health). Provisioned automatically. | `monitoring/grafana/` |
| **NannyML 0.13.1** | Univariate drift (KS, chi2) and multivariate drift (PCA reconstruction) on 16 monitoring features and the predictions; CBPE estimated classifier performance; DLE estimated regressor MAE/RMSE; actual performance only from validated labels. | `monitoring/nannyml_job.py` |
| **Streamlit 1.68** | 6 pages: Overview, Data drift, Prediction distribution, Performance, Explainability (SHAP), History & audit. Every number tagged MEASURED / ESTIMATED / UNAVAILABLE. | `dashboard/` |
| **SHAP 0.54.1** | LinearExplainer for the classifier, TreeExplainer for the regressor; per-README explanations (CLI and optional `/explain`) and global importance. | `explain/shap_explainer.py` |

## 4. Prediction logging and storage

Every call to `/predict` and `/predict/file` (success, rejection, error) writes one row to the
append-only `predictions` table: prediction id (also returned as `X-Prediction-ID`), time,
endpoint, traffic type, status and HTTP code, error type, a SHA-256 hash of the README
(optionally salted), its length, the API's label, classifier label and probability, score,
regressor label, agreement flag, warnings, the 16 monitoring features, model source and
versions (e.g. `files:clf-v1+reg-v1` or `registry@candidate:clf-v1+reg-v1`), app and code
version (git commit, `-dirty` if uncommitted), latency.

**The README text is not stored** (privacy; only the hash). Feedback can store text only with
explicit consent, because retraining needs it.

Storage: SQLAlchemy, SQLite at `phase3/outputs/phase3.db` by default, any SQL database via
`PHASE3_DB_URL` (Postgres is the cloud option). Other tables: `feedback`, `audit_events`
(who/what/when for monitoring runs, feedback, validation, triggers, retraining, review,
promotion, rollback), `monitoring_runs`. If the store is down the API still answers;
the failure is counted in `readme_api_prediction_log_failures_total` and alerts.
Tests and test traffic are tagged `traffic_type=test` and excluded from monitoring.

## 5. Feedback collection

`POST /feedback` (only when `PHASE3_FEEDBACK_TOKEN` is set, checked in constant time) or the
CLI (`python -m phase3.pipeline.feedback add`). Feedback is stored **separately**; the
original prediction is never changed. Each label has a `label_source`
(`human_validated` / `original_dataset` / `synthetic_simulated`); a model prediction is never
accepted as a label. Label and score must agree at threshold 61. Feedback starts `pending`;
a named reviewer validates or rejects it (`feedback validate --by`). Only validated,
human-validated feedback counts as actual production performance or retraining data.
No real feedback exists yet.

## 6. Drift monitoring and its limits

* Reference: Model A's predictions on the val + test splits (280 READMEs it was not fitted on).
* Monitored: 14 structure features, `vocab_coverage` and `tfidf_nonzero` (summaries of the
  20,000 TF-IDF columns), `prob_good`, `score`, `y_pred`. Chunks of 40 predictions; under 80
  production predictions a run is recorded as `insufficient_data`.
* Thresholds: NannyML's defaults raised false alerts on 24-78 % of checks on same-source data,
  so KS uses its critical value at α = 0.01 (false alarms down to ~9-20 %, the rest are a real
  collection-order shift in `test.csv`). Details: `NANNYML_COMPATIBILITY.md`.
* Baseline validation (val → test, real data): CBPE accuracy 0.901 estimated vs 0.901 actual,
  F1 ("good") 0.900 vs 0.894, ROC AUC 0.960 vs 0.965. DLE MAE **3.34 estimated vs 4.18 actual**:
  DLE underestimates the regressor's error, so it is a trend signal only.
* Limits: individual words are not monitored; macro-F1 is not a CBPE metric; small chunks are
  noisy; row order affects chunks; the production run has 0 production predictions so far;
  thresholds are not yet checked on drifted data.

## 7. Dashboards

* **Grafana** (application health): tested live with Prometheus v3.5.0 + Grafana 12.1.1 in
  Docker against the running API; scrape target up, all 19 dashboard queries valid. Screenshot:
  `docs/screenshots/grafana_api_dashboard_test_traffic.jpg` (test traffic).
* **Streamlit** (model health): tested with Streamlit's AppTest on all 6 pages and by hand.
  Screenshot of the baseline-validation performance page:
  `docs/screenshots/streamlit_performance_baseline_validation.jpg`.

## 8. SHAP

* Classifier: exact linear SHAP on the scaled/TF-IDF inputs, background = training split.
  Regressor: TreeExplainer. Both pass SHAP's additivity check (values + base = model output).
* Global importance on the validation split: classifier **85 %** structure features (top: code
  blocks, word count, lines, headings); regressor **59 %** structure, 41 % words (top: code
  blocks, headings, links). This confirms Phase 2 risk R1: Model A mainly measures length
  and structure.
* Correction to an earlier progress note: I first reported a SHAP bug with sparse inputs.
  That was wrong, caused by my own summing of a sparse matrix. SHAP's sparse output is
  correct, and a test now checks sparse and dense inputs give the same values.
* `/explain` exists only where `shap` is installed; the Docker image leaves it out to stay
  inside Render's 512 MB.

## 9. Retraining and comparison

`python -m phase3.pipeline.retrain` rebuilds Model A's exact recipe (read from the Phase 1
selection record) on the train split plus eligible new data (validated human labels with
consented text). It removes rows that overlap val/test (leakage) and duplicates, refuses
simulated labels, evaluates on the frozen test split, compares to production
(`compare.py`: macro-F1, MAE, per-class metrics, agreement, `identical_predictions_to_production`),
saves everything under `phase3/outputs/candidates/<id>/` and logs to MLflow experiment
`readme-quality-phase3-retraining`. It never overwrites `models/` and never promotes.

**Reproducibility check (real run):** with no new data, retraining reproduced Model A
exactly: macro-F1 0.9003, MAE 4.1762, identical predictions on all 141 test rows
(candidate `20261202T121906Z_reproducibility_check`, MLflow run `bf5bb181…`).

Triggers (`triggers.py`) recommend retraining when: ≥ 3 features drift, multivariate drift
alerts, estimated F1 drops > 0.05 or estimated MAE rises > 1.0, or (with ≥ 50 validated
labels) actual macro-F1 drops > 0.05 or MAE rises > 1.0. Guards: 14-day cooldown and ≥ 50
new eligible samples. Run on the real store today: **not triggered** (no completed
production run). All thresholds are provisional.

## 10. Reproducibility and auditing

* Pinned versions: `phase3/requirements*.txt`, Docker images pinned (Prometheus v3.5.0,
  Grafana 12.1.1), seed 42, deterministic LightGBM.
* Every prediction carries model and code version; every candidate manifest records git
  commit + dirty flag, data MD5s, `dvc.lock` hashes, dependency versions, production model MD5s.
* Every monitoring run, feedback, validation, trigger decision, retraining, review,
  promotion and rollback writes an `audit_events` row (shown on the dashboard's History page).
* Model A files unchanged: classifier MD5 `0ff78e3e…`, regressor `ef8e8df8…` (checked again
  after all tests).

## 11. Governance and rollback

See `governance/GOVERNANCE.md` and `governance/MODEL_CARD.md`. A candidate must not lose more
than 0.005 macro-F1 or gain more than 0.10 MAE on the frozen test split, must keep threshold
61 and band 56-66, and needs a named person's approval (`approval.json`). `promote` is a dry
run unless `--execute`; it registers a **new** version and moves alias `production`. Rollback
moves the alias back (or `dvc checkout` for the file-based deployment). **Status today:
version 1 = `candidate`, `production_approved=false`; nothing was approved or promoted.**

## 12. Setup and dependencies

Step-by-step instructions are in `phase3/README.md`.
* Main venv: adds `prometheus-client 0.26.0` and `shap 0.54.1`; nothing existing changes version.
* `.venv-monitoring` (Python 3.12): `nannyml 0.13.1`, `statsmodels`, `streamlit 1.68.0`,
  pandas/numpy/scikit-learn/SQLAlchemy pins. Separate because NannyML would downgrade
  LightGBM 4.7.0 → 4.5.0 in the main venv. macOS needs the one-time OpenMP fix script.
* Docker image: only `prometheus-client` added (~294 MB RAM measured after start-up).
* Prometheus + Grafana: Docker Desktop and `docker-compose.monitoring.yml`.

## 13. Test results (run 2026-12-02)

| Suite | Result |
|---|---|
| Phase 1 (`tests/`) | 204 passed |
| Phase 2 (`phase2/tests`) | 110 passed, 6 xfailed (expected, unchanged) |
| Phase 2 API (`phase2/app/backend/tests`) | 115 passed |
| Phase 3, main venv (`phase3/tests`) | 80 passed |
| Phase 3, monitoring venv (`test_monitoring_env.py`) | 9 passed |

No existing test was changed in substance, weakened or deleted. Phase 3 tests cover storage,
logging never breaking the API, metrics and the Grafana JSON, feedback rules, SHAP additivity,
the dataset interface's validation, retraining reproducibility and leakage removal,
governance dry-run/approval rules, MLflow isolation (tests never touch the real registry),
triggers, dashboard data, and a guard that Model A files, metrics and registry are unchanged.
Also checked by hand: the Docker image with the registry bundle (logging and `/metrics` work,
`/explain` absent as intended) and the live Prometheus/Grafana stack.

## 14. Incomplete because the dataset has not arrived

* The production/drift dataset is **not connected** (`path: null`); its schema is defined in
  `DATA_INTERFACE.md` and the validator, but the real column names are not assumed.
* The drift experiment (`drift_experiment.py score / monitor / analyse`) is built and tested
  on code paths only; it has never run on drift data.
* Trigger thresholds and drift alert sensitivity are **not validated** on drifted data.
* No real production traffic or validated feedback exists, so production drift and actual
  production performance are unknown (the production monitoring run says `insufficient_data`).
* Retraining with new data has not happened; only the reproducibility run exists.

## 15. Cloud requirements and costs

Details in `docs/CLOUD_DEPLOYMENT.md`. Nothing deployed, no paid service added.
* The API with Phase 3 runs on the current free Render service, but Render free has no
  persistent disk, so the SQLite store would be wiped; a hosted Postgres is needed
  (`PHASE3_DB_URL`).
* Prometheus/Grafana and the NannyML job do not fit on Render free (sleeps, no disk, memory).
* Options: **A** $0 (Render free + free Postgres such as Neon + Grafana Cloud free + NannyML
  and Streamlit on a laptop or GitHub Actions schedule); **B** about $25-40/month always-on on
  Render; **C** about $5-12/month on one small VM the team maintains.
* MLflow is still a local file on one Mac; a shared tracking server is a separate team decision.

**Decisions for the team:** which hosting option (A/B/C), whether to merge this branch (Render
auto-deploys `main`), and who approves model promotions.
