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

| | **Render (free)** | **Google Cloud Run** | **Azure Container Apps** | **Hugging Face Spaces (Docker)** |
|---|---|---|---|---|
| Free tier | 512 MB RAM, 0.1 CPU, 750 h/month | 180k vCPU-s, 360k GiB-s, 2M requests per month | monthly free grant (similar size to Cloud Run); Azure for Students gives credit without a card | **No longer free**: Docker Spaces need PRO ($9/month) since mid-2026 |
| Fits this app? | Yes: ~295 MB of 512 MB; slow start (0.1 CPU) | Yes (set 1 GiB memory) | Yes (0.5 vCPU / 1 GiB) | Yes (16 GB) |
| Sleeps when idle | After 15 min (wakes in ~1 min) | Scales to zero; cold start ~10–20 s | Scales to zero; cold start ~10–20 s | After ~48 h |
| Needs a credit card | **No** | **Yes** | Yes, except Azure for Students | Yes (PRO) |
| Public URL | `https://<service>.onrender.com` | `https://<service>-<hash>.<region>.run.app` | `https://<app>.<hash>.<region>.azurecontainerapps.io` | `https://<user>-<space>.hf.space` |
| How the image gets there | Push to a registry (e.g. GHCR), Render pulls it | Push to Google Artifact Registry (private) | Push to a registry (GHCR or Azure) | Upload the Space folder |
| Model files public? | No if the image is private (needs a registry credential in Render) | No | No | Yes if the Space is public |

Also looked at: **Koyeb** (has a small free instance with no card at the time of writing;
check its current limits), **Oracle Cloud Always Free** (an ARM VM, 2 OCPU / 12 GB since
June 2026; card needed and you run Docker yourself), **Railway** (only a one-off trial
credit), **Fly.io** (no free allowance for new accounts).

Notes: Render's own Docker build cannot be used directly from GitHub, because the models,
data and registry copy are not in git (they live in DVC and the git-ignored `mlflow.db`). Every
option therefore uses the bundle made on the Mac. Prices and limits are from the providers'
pages in November 2026 and can change.

## 3. Recommendation

**Render, free plan**: free, no credit card, the app fits in 512 MB (~295 MB measured in
Docker), the existing image runs unchanged and it gives a public HTTPS URL. Downsides: it
sleeps after 15 minutes (first visit then takes ~1 minute) and 0.1 CPU is slow. For a demo or
course submission that is acceptable; Render Starter ($7/month) removes both.

If a credit card is available, **Google Cloud Run** is faster and still free for light use.
Hugging Face Spaces was the first recommendation (2026-11-09) but Docker Spaces now need a
paid PRO account, so it is no longer a free option; `huggingface/` is kept in case PRO is used.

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

### Option A: Hugging Face Spaces (needs PRO, $9/month)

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

### Option C: Render (recommended, free plan)

```bash
docker build --platform linux/amd64 -t ghcr.io/<github-user>/readme-quality-analyzer:1.0.0 .
echo <github-token-with-write:packages> | docker login ghcr.io -u <github-user> --password-stdin
docker push ghcr.io/<github-user>/readme-quality-analyzer:1.0.0
```

Then in Render: *New → Web Service → Existing image* → the image URL above, plan
Free (or Starter for no sleeping), health check path `/health`. The same
settings are in `phase2/deploy/render/render.yaml` as a Blueprint.

## 7. After deploying

- Check `https://<url>/health` shows `"models_loaded": true` and `"source": "registry"`.
- Open `/ui/` and analyse one README.
- The API's CORS setting only allows `localhost`. That is fine, because the frontend is served
  from the same address as the API. Only another website calling the API would need a change.
- The app is still `candidate` / `production_approved=false`; the disclaimer is shown on every
  result.
