# Running the app in Docker

One container runs everything: the FastAPI backend, the React frontend (served by FastAPI at
`/ui/`, so it talks to the API on the same address) and both registered Model A models.

## What is inside the image

| in the image | comes from |
|---|---|
| Python 3.12.14 + exact library versions (scikit-learn 1.7.2, LightGBM 4.7.0, MLflow 3.17.1, FastAPI) | `phase2/deploy/requirements-docker.txt` |
| `main.py`, `service.py`, frontend files, `safe_predict.py`, `p2common.py`, `src/features.py` | the repository (unchanged) |
| `/app/models/classifier.joblib`, `regressor.joblib`, `selection.json` | bundle (MD5-checked) |
| `/app/data/processed/train.csv` | bundle (safe_predict's length warnings need it) |
| `/app/mlflow_registry/mlflow.db` + the 2 registered model folders | bundle (portable registry copy) |

**Why a bundle?** `mlflow.db` stores model locations as full paths on the Mac
(`/Users/.../mlartifacts/...`). They do not exist in a container. `build_bundle.py` makes a
*copy* of the registry, rewrites those paths to `/app/mlflow_registry/...`, and copies only
the two model versions behind the `candidate` alias (58 MB instead of 2.6 GB). Your
`mlflow.db`, `mlartifacts/`, `models/` and `data/` are only read, never changed. Model names,
version numbers (1), alias, tags and run ids stay the same.

No secrets are in the image. `.dockerignore` is an allow-list, so `.env`, `kaggle.json`,
`.venv`, `data/` and `mlartifacts/` can never be copied in.

## Commands

Docker Desktop 4.99 is installed (2026-11-11) and must be running (whale icon in the menu
bar). It put the `docker` command in `~/.docker/bin` and added that to `~/.zprofile`, so open
a **new** terminal window the first time. Then, from the project root:

```bash
source .venv/bin/activate
python phase2/deploy/build_bundle.py        # 1. prepare models + registry copy (re-run if models change)
docker compose up --build -d                # 2. build the image and start the container
```

Open http://localhost:8000/ui/ (frontend) or http://localhost:8000/docs (API).

```bash
docker compose ps                            # status (shows "healthy" when models are loaded)
docker compose logs -f app                   # logs (Ctrl+C to stop following)
docker compose exec app python phase2/deploy/check_container.py   # registry models load + match files
docker compose down                          # stop and remove the container
```

Options:

```bash
MODEL_SOURCE=files docker compose up -d      # load /app/models/*.joblib instead of the registry
HOST_PORT=8001 docker compose up -d          # if port 8000 is already used
```

Without compose:

```bash
docker build -t readme-quality-analyzer:local .
docker run --rm -p 127.0.0.1:8000:8000 readme-quality-analyzer:local
```

## Full automatic test

```bash
sh phase2/deploy/docker_smoke_test.sh
```

Builds the bundle and image, starts the container with `MODEL_SOURCE=registry` and then
`files`, calls every endpoint, runs `check_container.py`, records memory use, stops the
container and writes `phase2/deploy/results/docker_build_test.txt`.

## Environment variables

| variable | default in the image | meaning |
|---|---|---|
| `MODEL_SOURCE` | `registry` | `registry` = `models:/readme-quality-*@candidate`; `files` = `models/*.joblib` |
| `MLFLOW_TRACKING_URI` | `sqlite:////app/mlflow_registry/mlflow.db` | registry to load from (a remote MLflow server also works) |
| `PORT` | `8000` | port uvicorn listens on (hosting platforms may set it) |
