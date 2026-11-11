# Deployment preparation

Nothing has been deployed or published. Every step below that creates an account, pushes an
image or creates a service needs the project owner's approval first.

## 1. What the app needs from a host

Measured in the real Docker container on 2026-11-11 (`results/docker_build_test.txt`);
the earlier macOS run without Docker used more (`results/container_simulation_test.txt`):

| need | value |
|---|---|
| memory | ~295 MB with `MODEL_SOURCE=registry` (MLflow is imported), ~187 MB with `files` (on macOS without Docker: 466 / 292 MB) |
| CPU | light; one prediction takes well under a second; start-up 6–12 s on a laptop |
| disk | image 1.45 GB (Python libraries + 58 MB bundle) |
| storage that survives restarts | **none** (the app only reads its files) |
| secrets | **none** today (no API keys, no database password) |
| public URL | HTTPS, any port mapping |

## 2. Platform comparison

| | **Hugging Face Spaces (Docker)** | **Google Cloud Run** | **Render** |
|---|---|---|---|
| Free tier | Yes: CPU Basic, 2 vCPU, 16 GB RAM | Yes: 180k vCPU-s, 360k GiB-s, 2M requests per month | Free plan: 512 MB RAM, 0.1 CPU |
| Fits this app for free? | **Yes, easily** | Yes (set 1 GiB memory) | **Barely**: ~295 MB fits in 512 MB, but 0.1 CPU makes start-up and first requests slow; little headroom for large READMEs |
| Sleeps when idle | After ~48 h without visits (wakes on next visit, ~1 min) | Scales to zero after each request burst; cold start ~10–20 s | After 15 min (wakes in ~1 min) |
| Paid option | Upgraded hardware from about $0.03/h | Pay per use beyond free tier | Starter $7/month (512 MB, 0.5 CPU: enough), Standard $25/month (2 GB) |
| Needs a credit card | No | **Yes** (billing account, even for free use) | No for free, yes for paid |
| Public URL | `https://<user>-<space>.hf.space` | `https://<service>-<hash>.<region>.run.app` | `https://<service>.onrender.com` |
| How the image gets there | Upload the Space folder; HF builds the Dockerfile | Push image to Google Artifact Registry (private) | Push image to a registry (e.g. GHCR), Render pulls it |
| Are the model files public? | **Yes if the Space is public**: anyone can download its files (models, `train.csv`, registry copy) | No (image stays private) | No if the image is private |

Notes: Render's own Docker build cannot be used directly from GitHub, because the models,
data and registry copy are not in git (they live in DVC and the git-ignored `mlflow.db`). Every
option therefore uses the bundle made on the Mac. Prices and limits are from the providers'
pages in November 2026 and can change.

## 3. Recommendation

**Hugging Face Spaces (Docker, free CPU Basic)** for the course project: free, no credit card,
16 GB RAM (no memory risk), the existing `Dockerfile` works unchanged (the Space runs it as
user 1000, which the image already uses), and it gives a public HTTPS URL.

The one thing to decide: a **public Space also publishes its files**, including the Model A
files, `train.csv` (README texts from the Kaggle dataset) and the registry copy (it contains
Phase 1 run metadata such as the MLflow user name and file paths). If that is not acceptable,
use **Google Cloud Run** instead (image stays private; free tier covers light use; needs a
billing account).

Render works on the free plan only with slow start-ups (0.1 CPU); its Starter plan
($7/month, 512 MB) is enough for this app.

## 4. MLflow registry after deployment

The deployed app uses the **registry copy inside the image** (`/app/mlflow_registry`). It is a
read-only snapshot of the two `candidate` versions: it loads exactly the registered models,
but it is not shared with your Mac's `mlflow.db`. If a new version is registered later, rebuild
the bundle and the image. The hosts' file systems are temporary, so nothing should be written
there (the app does not write anything).

If you later want one live registry for the team and the deployed app, use a hosted MLflow
server (for example DagsHub's free MLflow, or a Cloud Run MLflow server with a bucket). The
app then only needs `MLFLOW_TRACKING_URI` plus the credentials as secrets
(`MLFLOW_TRACKING_USERNAME`, `MLFLOW_TRACKING_PASSWORD`). This would mean registering the
models again on that server, so it needs your approval.

## 5. Environment variables and secrets

| variable | value for deployment | secret? |
|---|---|---|
| `MODEL_SOURCE` | `registry` (`files` uses ~100 MB less memory) | no |
| `PORT` | `8000` (Cloud Run and Render can set it themselves) | no |
| `MLFLOW_TRACKING_URI` | keep the image default, unless a remote MLflow server is used | no |
| `MLFLOW_TRACKING_USERNAME` / `MLFLOW_TRACKING_PASSWORD` | only for a remote MLflow server | **yes** |

Where secrets go: Hugging Face → Space *Settings → Variables and secrets*; Cloud Run →
Secret Manager, attached with `--set-secrets`; Render → service *Environment* tab; GitHub
Actions → *Settings → Secrets and variables → Actions*. Never put them in the Dockerfile,
`docker-compose.yml` or git.

## 6. Steps for each option (run only after approval)

First, on the Mac (always):

```bash
source .venv/bin/activate
python phase2/deploy/build_bundle.py
sh phase2/deploy/docker_smoke_test.sh        # must print ALL DOCKER CHECKS PASSED
```

### Option A: Hugging Face Spaces (recommended)

1. Create a free account at https://huggingface.co and an access token with *write*
   permission (Settings → Access Tokens). Keep the token private.
2. Create a Space: *New Space* → SDK **Docker** → *Blank* → hardware **CPU Basic (free)** →
   choose public or private (see section 3).
3. On the Mac:

   ```bash
   python phase2/deploy/huggingface/prepare_space.py      # builds phase2/deploy/huggingface/space/
   uv pip install huggingface_hub
   hf auth login                                          # paste the token
   hf upload <hf-user>/<space-name> phase2/deploy/huggingface/space . --repo-type space
   ```

4. The Space builds the image (5–10 min). The public URL is
   `https://<hf-user>-<space-name>.hf.space/ui/`.

### Option B: Google Cloud Run

```bash
gcloud auth login
gcloud config set project <project-id>
gcloud artifacts repositories create rqa --repository-format=docker --location=europe-west1
gcloud auth configure-docker europe-west1-docker.pkg.dev
docker build --platform linux/amd64 -t europe-west1-docker.pkg.dev/<project-id>/rqa/readme-quality-analyzer:1.0.0 .
docker push europe-west1-docker.pkg.dev/<project-id>/rqa/readme-quality-analyzer:1.0.0
gcloud run deploy readme-quality-analyzer \
  --image europe-west1-docker.pkg.dev/<project-id>/rqa/readme-quality-analyzer:1.0.0 \
  --region europe-west1 --port 8000 --memory 1Gi --cpu 1 \
  --min-instances 0 --max-instances 2 --allow-unauthenticated
```

The command prints the public URL. `--max-instances 2` caps the cost.
`--platform linux/amd64` matters because the Mac builds ARM images by default.

### Option C: Render

```bash
docker build --platform linux/amd64 -t ghcr.io/<github-user>/readme-quality-analyzer:1.0.0 .
echo <github-token-with-write:packages> | docker login ghcr.io -u <github-user> --password-stdin
docker push ghcr.io/<github-user>/readme-quality-analyzer:1.0.0
```

Then in Render: *New → Web Service → Existing image* → the image URL above, plan
Starter (or Free, with slow start-ups), health check path `/health`. The same
settings are in `phase2/deploy/render/render.yaml` as a Blueprint.

## 7. After deploying

- Check `https://<url>/health` shows `"models_loaded": true` and `"source": "registry"`.
- Open `/ui/` and analyse one README.
- The API's CORS setting only allows `localhost`. That is fine, because the frontend is served
  from the same address as the API. Only another website calling the API would need a change.
- The app is still `candidate` / `production_approved=false`; the disclaimer is shown on every
  result.
