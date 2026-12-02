# Phase 3 in the cloud: requirements and costs

**Nothing has been deployed** and no paid service has been added. This is a plan for the team
to decide on. Prices are typical list prices at the time of writing; check before buying.

## What runs where

| Component | Runs | Needs | Can it live on the current free Render web service? |
|---|---|---|---|
| FastAPI app + Phase 3 logging + `/metrics` + `/feedback` | always on | ~300 MB RAM (measured in Docker after start-up), a writable DB | **Partly.** It runs (the image was built and tested), but Render free has **no persistent disk**: the default SQLite file is wiped on every deploy/restart/sleep. Set `PHASE3_DB_URL` to a hosted database. |
| Prediction/audit store | always on | PostgreSQL (any SQLAlchemy DB) | Use a managed Postgres (see options). Needs the `psycopg` driver added to `requirements-docker.txt` when chosen. |
| Prometheus | always on, scrapes `/metrics` every 15 s | ~200-400 MB RAM + disk for 15 days | **No.** Free Render web services sleep after 15 min idle and have no disk. |
| Grafana | always on | ~150-250 MB RAM, small disk | **No** (same reasons). |
| NannyML job | batch (e.g. daily) | own Python env (LightGBM 4.5 conflict), ~1 GB RAM peak, the reference CSV, DB read access | **No.** Run as a scheduled job (Render Cron Job, GitHub Actions schedule, or a laptop). |
| Streamlit dashboard | on demand | ~300-500 MB RAM, DB + monitoring outputs | Separate service; not on the API container. |
| SHAP | on demand / batch | main env + `shap` (~30 MB) | Global SHAP is offline. `/explain` is only enabled when `shap` is installed; the image does not install it, to keep the 512 MB free instance safe. |
| Retraining | manual / triggered batch | main env, ~1.5 GB RAM, DVC data, MLflow | Offline job, never on the API instance. |

## Environment variables

| Variable | Where | Purpose |
|---|---|---|
| `PHASE3_DB_URL` | API, NannyML job, dashboard | shared store, e.g. `postgresql+psycopg://user:pass@host/db` (secret) |
| `PHASE3_FEEDBACK_TOKEN` | API | enables `POST /feedback` (secret) |
| `PHASE3_METRICS_TOKEN` | API + Prometheus | protects `/metrics` on a public URL (secret) |
| `PHASE3_HASH_SALT` | API | salts the README hash so hashes cannot be matched to public READMEs (secret) |
| `PHASE3_ENABLED` | API | `0` turns prediction logging off (metrics stay) |
| `PHASE3_TRAFFIC_TYPE` | API | `production` (default); `test`/`staging` for non-production instances |
| `PHASE3_LOG_LEVEL`, `PHASE3_LOG_FILE` | any | Python logging |
| `GIT_COMMIT` | API | code version in records (Render sets `RENDER_GIT_COMMIT` itself) |
| existing: `MODEL_SOURCE`, `MLFLOW_TRACKING_URI`, `PORT`, `DAGSHUB_USER` + `dagshub_token` | API | unchanged from Phase 2 |

## Options and rough monthly cost

| Option | What | Cost |
|---|---|---|
| A. Minimal (recommended first step) | Keep the API on Render free. Add a free managed Postgres (e.g. Neon free tier, ~0.5 GB) via `PHASE3_DB_URL`. Use **Grafana Cloud free** (hosted Prometheus + Grafana, 10k metric series, 14-day retention) with a scrape agent, or run Prometheus/Grafana locally with `docker compose` when needed. Run NannyML + Streamlit on a laptop or as a GitHub Actions schedule. | $0, with limits: Render free sleeps (cold starts, metrics gaps while asleep); Render's own free Postgres expires after 30 days, so it is not suitable. |
| B. Small always-on | API on Render Starter (no sleep, 512 MB) + managed Postgres (Render Basic or Neon Launch) + Grafana Cloud free + Streamlit on a Render Starter service + a Render Cron Job for NannyML. | about $7 + $7-19 + $0 + $7 + cron usage ≈ **$25-40 / month** |
| C. One small VM | One 2 GB VM (Hetzner/DigitalOcean/Lightsail) running the API, Postgres, Prometheus, Grafana and Streamlit with Docker Compose. | about **$5-12 / month**, but the team maintains OS updates, backups and TLS. |

None of these is set up. Choosing one is a team decision (and B/C cost money).

## Shared, not tied to one laptop

* Code: GitHub. Data and models: DVC on DagsHub (already shared).
* Prediction/feedback/audit records: the shared Postgres in `PHASE3_DB_URL` (not the local SQLite file).
* MLflow: the registry is still the local `mlflow.db` on one Mac (Phase 2 bundles a copy for Docker). For shared retraining/governance the team would need a shared MLflow tracking server (DagsHub offers a hosted MLflow endpoint per repository) - another decision for the team.
* Grafana dashboard: `phase3/monitoring/grafana/dashboards/readme_quality_api.json` imports into any Grafana (local, Grafana Cloud) through the UI (Dashboards → Import) or provisioning.
* NannyML/Streamlit read only the DB and `phase3/outputs/`, so any machine with `PHASE3_DB_URL` can run them.

## Deploy checklist (when approved)

1. Choose the DB, create it, store `PHASE3_DB_URL` as a Render secret env var, add `psycopg[binary]` to `phase2/deploy/requirements-docker.txt`.
2. Set `PHASE3_HASH_SALT`, `PHASE3_FEEDBACK_TOKEN`, `PHASE3_METRICS_TOKEN` as secrets.
3. Merge the Phase 3 branch to `main` (Render auto-deploys `main`).
4. Point Prometheus/Grafana Cloud at `https://<app>/metrics` with the bearer token.
5. Schedule `nannyml_job production` (needs the reference CSV and the DB URL).
