# Phase 3: monitoring, explanations, feedback and retraining

Phase 3 adds an MLOps layer **around** the finished Model A. It does not change the models,
the threshold (61), the borderline band (56-66), the MLflow registry, the API responses or
the web page. The full write-up is [`docs/PHASE3_REPORT.md`](docs/PHASE3_REPORT.md).

**Model rollback and ALCOA+ data integrity** (added later): controlled rollback to an earlier
approved registry version, an append-only hash-chained audit trail, and a "Model
administration" page in the web app (`/ui/#admin`). Report and demo steps:
[`docs/ROLLBACK_AND_ALCOA_REPORT.md`](docs/ROLLBACK_AND_ALCOA_REPORT.md). Quick demo: double-click
`phase3/scripts/rollback_demo.command` in Finder.

| Folder | What is in it |
|---|---|
| `config/` | `phase3.yaml` (all settings and thresholds), `production_dataset.yaml` (dataset mapping, not connected yet) |
| `core/` | prediction logging, storage, audit trail, Prometheus metrics, the hook into the FastAPI app |
| `monitoring/` | NannyML job, reference data, Prometheus + Grafana config, `docker-compose.monitoring.yml` |
| `dashboard/` | Streamlit monitoring dashboard |
| `explain/` | SHAP explanations |
| `pipeline/` | feedback, dataset interface, drift experiment, retraining, comparison, triggers, governance |
| `governance/` | `MODEL_CARD.md`, `GOVERNANCE.md` |
| `docs/` | NannyML compatibility, data interface, cloud costs, screenshots, final report |
| `tests/` | Phase 3 tests (rollback + ALCOA+: `test_rollback_alcoa.py`) |
| `outputs/` | everything Phase 3 writes (database, runs, candidates); not in Git |

---

## Step by step, for someone new to Terminal

Every command below is typed in the **Terminal** app and run with the **Return** key.

**Open Terminal in the project folder (do this once each time):**
1. Press **Cmd + Space**, type `Terminal`, press **Return**.
2. Copy this line, paste it into Terminal (**Cmd + V**), press **Return**:
   ```bash
   cd ~/Documents/mlops && source .venv/bin/activate
   ```
   The line now starts with `(.venv)`. That means the project's Python is active.

To stop anything that keeps running (the API, the dashboard), click in that Terminal window
and press **Control + C**.

### 1. One-time setup

Main environment (adds `prometheus-client` and `shap`):
```bash
uv pip install -r phase2/app/requirements.txt -r phase3/requirements.txt
```

Monitoring environment (NannyML and Streamlit live here, because NannyML would downgrade
LightGBM in the main environment):
```bash
uv venv .venv-monitoring --python 3.12
```
```bash
uv pip install --python .venv-monitoring -r phase3/requirements-monitoring.txt
```
On a Mac, run this once afterwards (fixes a missing system library, same as Phase 1):
```bash
sh phase3/scripts/fix_openmp_monitoring_macos.sh
```

Build the monitoring reference (scores the val + test splits with Model A, ~10 seconds):
```bash
python -m phase3.monitoring.reference
```

### 2. Run the API with logging and metrics
```bash
uvicorn main:app --app-dir phase2/app/backend --port 8000
```
Open http://127.0.0.1:8000/ui as before. New: every prediction is recorded in
`phase3/outputs/phase3.db` (no README text, only a hash), each response has an
`X-Prediction-ID` header, and http://127.0.0.1:8000/metrics shows Prometheus metrics.

Optional settings (put them before `uvicorn` on the same line, e.g.
`PHASE3_FEEDBACK_TOKEN=choose-a-secret uvicorn ...`):

| Setting | Effect |
|---|---|
| `PHASE3_FEEDBACK_TOKEN` | turns on `POST /feedback` |
| `PHASE3_METRICS_TOKEN` | `/metrics` then needs `Authorization: Bearer <token>` |
| `PHASE3_DB_URL` | use another database (e.g. Postgres) |
| `PHASE3_HASH_SALT` | secret salt for the README hash |
| `PHASE3_ENABLED=0` | turn prediction logging off |
| `PHASE3_TRAFFIC_TYPE` | `production` (default), or `test` / `staging` |

### 3. Grafana dashboard (needs Docker Desktop running)
Leave the API running, open a **second** Terminal window (Cmd + N), do the "open Terminal in
the project folder" step again, then:
```bash
docker compose -f phase3/monitoring/docker-compose.monitoring.yml up -d
```
Open http://127.0.0.1:3000, log in with `admin` / `admin` (Grafana asks for a new password),
go to **Dashboards → README Quality API**. Prometheus itself is at http://127.0.0.1:9090.
Stop it with:
```bash
docker compose -f phase3/monitoring/docker-compose.monitoring.yml down
```

### 4. NannyML monitoring run
```bash
.venv-monitoring/bin/python -m phase3.monitoring.nannyml_job production
```
With fewer than 80 logged predictions it records `insufficient_data` and stops; that is
expected today. To see what a real run looks like on real data (val → test, not production):
```bash
.venv-monitoring/bin/python -m phase3.monitoring.nannyml_job baseline-validation
```

### 5. Streamlit dashboard
```bash
.venv-monitoring/bin/streamlit run phase3/dashboard/app.py
```
It opens in the browser (http://localhost:8501). Every number is tagged **MEASURED**,
**ESTIMATED** or **UNAVAILABLE**.

### 6. SHAP explanations
Global importance (writes `phase3/outputs/shap/`, shown in the dashboard):
```bash
python -m phase3.explain.shap_explainer global --split val
```
One README:
```bash
python -m phase3.explain.shap_explainer explain --file README.md
```
When `shap` is installed, the API also has `POST /explain` (`{"text": "...", "top_k": 10}`).
The Docker image does not install `shap`, so there `/explain` does not exist.

### 7. Feedback
Through the API (needs `PHASE3_FEEDBACK_TOKEN`): `POST /feedback` with header
`X-Feedback-Token` and body
`{"prediction_id": "...", "actual_label": "good", "label_source": "human_validated", "feedback_source": "reviewer name"}`.
From Terminal:
```bash
python -m phase3.pipeline.feedback add --prediction-id <id> --label good --source "your name" --label-source human_validated
```
```bash
python -m phase3.pipeline.feedback validate --feedback-id <id> --by "reviewer name"
```
```bash
python -m phase3.pipeline.feedback list
```
Feedback starts as `pending`. Only validated, human-validated feedback counts as a real label.

### 8. Synthetic production dataset and drift experiment (SIMULATED)
The team generates the production dataset themselves. It is synthetic, and its labels are
simulated, so every result from it is marked SIMULATED.

- How it is made: [`docs/synthetic/DATASET_SUMMARY.md`](docs/synthetic/DATASET_SUMMARY.md)
- How the labels are given: [`docs/synthetic/LABELING_RUBRIC.md`](docs/synthetic/LABELING_RUBRIC.md)
- The results: [`docs/SYNTHETIC_EXPERIMENT_REPORT.md`](docs/SYNTHETIC_EXPERIMENT_REPORT.md)

The finished file is already in `data/synthetic/` (DVC-tracked). To get it on another
computer, type `dvc pull data/synthetic.dvc` and press Return.

To rebuild and rerun everything, open Terminal in the project folder. Type each line and
press Return, waiting for the prompt to come back each time:
```bash
source .venv/bin/activate
python -m phase3.synthetic.build_dataset generate
python -m phase3.synthetic.build_dataset label
python -m phase3.synthetic.build_dataset validate
python -m phase3.pipeline.drift_experiment score --name synthetic_v1
python -m phase3.pipeline.triggers --experiment synthetic_v1
python -m phase3.pipeline.drift_experiment shap --name synthetic_v1
```
- The first three lines regenerate the same file byte for byte (fixed seed 20261202).
  `validate` stops with an error if a check fails.
- The NannyML steps use the monitoring environment instead of the main one:
```bash
source .venv-monitoring/bin/activate
python -m phase3.pipeline.drift_experiment monitor --name synthetic_v1 --reference-source phase1 --by drift_type --timeline
python -m phase3.pipeline.drift_experiment monitor --name synthetic_v1 --reference-source normal --by drift_type
python -m phase3.pipeline.drift_experiment monitor --name synthetic_v1 --reference-source normal_half
python -m phase3.pipeline.drift_experiment analyse --name synthetic_v1 --references phase1,normal,normal_half --by drift_type --timeline
```
  Run these after `score` and before `triggers`.

In the Streamlit dashboard, open the page **Drift experiment (SIMULATED)**.

**Synthetic API traffic for Grafana.** This uses a separate API on port 8011 with its own
database, so it never mixes with production. Open two Terminal tabs.

In the first tab, start the separate API:
```bash
source .venv/bin/activate
PHASE3_TRAFFIC_TYPE=synthetic_experiment PHASE3_DB_URL=sqlite:///phase3/outputs/experiments/synthetic_v1/api_traffic.db uvicorn main:app --app-dir phase2/app/backend --port 8011
```

In the second tab, send the READMEs (this takes about 4 minutes):
```bash
source .venv/bin/activate
python -m phase3.synthetic.send_traffic --base-url http://127.0.0.1:8011 --rate 4
```

Then, in Grafana, set **Traffic source** at the top to `readme-quality-api-synthetic`.

### 9. Retraining triggers, retraining and governance
Check whether retraining is recommended (only reports; it never retrains by itself):
```bash
python -m phase3.pipeline.triggers
```
Retrain a candidate (never replaces Model A, never promotes):
```bash
python -m phase3.pipeline.retrain --purpose retraining
```
See the registry and approve/promote/roll back: [`governance/GOVERNANCE.md`](governance/GOVERNANCE.md).
```bash
python -m phase3.pipeline.governance status
```

### 10. Tests
```bash
python -m pytest phase3/tests
```
```bash
.venv-monitoring/bin/python -m pytest phase3/tests/test_monitoring_env.py
```
The Phase 1 and Phase 2 tests run as before (`python -m pytest tests phase2/tests phase2/app/backend/tests`).
