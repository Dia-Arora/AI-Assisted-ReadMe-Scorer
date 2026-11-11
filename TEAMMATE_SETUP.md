# Teammate setup guide

This guide takes you from "I got the GitHub link" to "the app runs on my computer".
It is written for a fresh Mac or Windows computer. Follow the steps in order.

What was actually tested (2026-11-11): every step below was run on a Mac (Apple Silicon,
Python 3.12) in a brand-new folder cloned from GitHub. The DagsHub step used the project
owner's account, because no teammate account was available. **Windows was not tested.**
The Windows commands are the standard ones, but tell the team if one fails.

---

## 0. What you need first

| Software | Version | Where to get it |
|---|---|---|
| Git | any recent | Mac: comes with macOS (type `git --version` once; macOS offers to install it). Windows: https://git-scm.com/download/win |
| Python | **3.12** (3.12.x) | https://www.python.org/downloads/ (Windows: tick **"Add python.exe to PATH"** in the installer) |
| Docker Desktop | any recent (only for the Docker part) | https://www.docker.com/products/docker-desktop/ |
| A GitHub account | | You must be invited to the private repo `Dia-Arora/AI-Assisted-ReadMe-Scorer` |
| A DagsHub account | | https://dagshub.com (you can sign up with your GitHub account). You must be invited to the DagsHub repo too |

Accounts: ask Dia to invite you on **both GitHub and DagsHub** before you start. Without
the DagsHub invite, step 4 (`dvc pull`) fails, and you get no data and no models.

You type the commands below in a terminal:
- **Mac:** open the **Terminal** app (press Cmd + Space, type "Terminal", press Enter).
- **Windows:** open **PowerShell** (Start menu, type "PowerShell", press Enter).

---

## 1. Get the code

```bash
cd ~/Documents
git clone https://github.com/Dia-Arora/AI-Assisted-ReadMe-Scorer.git mlops
cd mlops
```

Git may ask you to sign in to GitHub. Use your GitHub account (a browser window opens).

## 2. Create a Python environment

A "virtual environment" (venv) is a private folder of Python packages just for this
project, so it does not clash with anything else on your computer.

Mac:
```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):
```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```
If Windows says "running scripts is disabled", run this once and try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

You know it worked when your prompt starts with `(.venv)`. **Activate the venv again every
time you open a new terminal** (the `source` / `Activate.ps1` line).

## 3. Install the packages

Use this exact command. The extra `==` versions are the versions that trained and saved the
final models; other versions may fail to load them or break the Docker registry step.

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt -r phase2/app/requirements.txt scikit-learn==1.7.2 lightgbm==4.7.0 mlflow==3.17.1
```

This takes a few minutes. It also installs DVC.

**Mac only: LightGBM fix.** Check that LightGBM loads:
```bash
python -c "import lightgbm; print('LightGBM OK')"
```
If you see `Library not loaded: @rpath/libomp.dylib`, either install Homebrew and run
`brew install libomp`, or run the project's fix script:
```bash
sh scripts/fix_lightgbm_macos.sh
```
(Re-run the script if you ever reinstall LightGBM.) Windows does not need this.

## 4. Connect to DagsHub and download the data and models

The dataset and the trained models are **not** in GitHub. They are stored on DagsHub with
DVC (Data Version Control). Git only holds small "pointer" files (`data/raw.dvc`,
`dvc.lock`) that say which exact files belong to this version of the code.

1. Sign in at https://dagshub.com and open
   https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer (if you see "not found", you
   have not been invited yet).
2. Get your token: click your profile picture (top right) → **Your Settings** →
   **Tokens**. Copy the default token. Treat it like a password.
3. Tell DVC who you are. Replace the two `<...>` parts (no `<` `>`):

```bash
dvc remote modify dagshub --local user <your-dagshub-username>
dvc remote modify dagshub --local password <your-dagshub-token>
```

`--local` saves this in `.dvc/config.local`, which Git ignores, so your token is never
committed. Never paste your token into `.dvc/config`, a chat, or a commit.

4. Download everything (about 72 MB, took ~2 minutes in our test):

```bash
dvc pull
```

You should see `18 files fetched`. You now have `data/raw/`, `data/processed/` and
`models/*.joblib`.

Ignore the second remote called `localremote` in `.dvc/config`. It is a backup folder on
Dia's Mac and does not exist on your computer.

## 5. Run the tests

There are three test groups. Run all three (plain `pytest` runs only the first):

```bash
python -m pytest tests                      # Phase 1: expect 204 passed
python -m pytest phase2/tests               # Phase 2: expect 110 passed, 6 xfailed
python -m pytest phase2/app/backend/tests   # API: expect 48 passed, 1 skipped
```

"xfailed" means "expected to fail": those 6 tests document known model weaknesses on
purpose. The 1 skipped API test needs the MLflow registry; it passes after step 7.

## 6. Run the app (backend + frontend)

```bash
uvicorn main:app --app-dir phase2/app/backend --port 8000
```

Leave this terminal open, then open these in your browser:

| What | Address |
|---|---|
| Frontend (the web page) | http://127.0.0.1:8000/ui/ |
| Swagger (interactive API docs) | http://127.0.0.1:8000/docs |
| Health check | http://127.0.0.1:8000/health (should show `"models_loaded":true`) |

On the frontend, paste a README into the box and click **Analyse**. You get a score out of
100 and a Good / Bad / Borderline label. In Swagger, open `POST /predict`, click
**Try it out**, put `{"text": "# My project\n\n## Install\n\npip install x"}` in the
body and click **Execute**.

Stop the server with Ctrl + C. If port 8000 is busy, use `--port 8001` (and 8001 in the
addresses).

The frontend loads React from the internet, so you need an internet connection.

## 7. (Optional) Create the MLflow Model Registry on your computer

The MLflow database (`mlflow.db`, `mlartifacts/`) is **not** shared through GitHub or
DagsHub. You can create your own copy of the registry. This **does not retrain** anything;
it only registers the downloaded model files:

```bash
python phase2/app/registry/register_models.py
python phase2/app/registry/verify_registry.py      # should end with ALL CHECKS PASSED
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000   # open http://127.0.0.1:5000, Models tab
```

Note: `register_models.py` rewrites `phase2/app/registry/registry_summary.json` with your
own run IDs. Do not commit that change (`git checkout phase2/app/registry/registry_summary.json`
undoes it).

You will **not** see Dia's 64 Phase 1 experiment runs in your MLflow; those exist only on
Dia's Mac. Screenshots of them are in `docs/screenshots/` and `docs/DEMO.md`.

## 8. Docker

Docker packs the app, Python and the models into one "image" that runs the same way on any
computer. Start **Docker Desktop** first and wait until it says it is running.

**Option A: you did step 7 (registry), same as Dia's setup:**
```bash
python phase2/deploy/build_bundle.py
docker compose up --build -d
```

**Option B: you skipped step 7 (simplest):**
```bash
python phase2/deploy/build_bundle.py --no-registry
MODEL_SOURCE=files docker compose up --build -d
```
On Windows PowerShell, use `$env:MODEL_SOURCE="files"; docker compose up --build -d`.

Without `--no-registry` and `MODEL_SOURCE=files`, Option B fails (the default build looks
for `mlflow.db`, which you do not have).

Then open http://localhost:8000/ui/ and http://localhost:8000/docs.
The first build downloads about 1.5 GB and takes several minutes.

```bash
docker compose logs -f app     # see the logs (Ctrl + C to stop watching)
docker compose down            # stop the app
```
If port 8000 is busy, start it with `HOST_PORT=8001 docker compose up --build -d`.

---

## Common problems

| Problem | Fix |
|---|---|
| `python3.12: command not found` / `py: not found` | Install Python 3.12 from python.org. On Windows, re-run the installer and tick "Add to PATH". |
| `dvc: command not found` | The venv is not active. Run the `source .venv/bin/activate` (Mac) or `.venv\Scripts\Activate.ps1` (Windows) line. |
| `HTTP 'basic' authentication require both 'user' and 'password'` | You skipped step 4.3. Run the two `dvc remote modify ... --local` lines. |
| `dvc pull` says 401 / 403 / access denied | Wrong token, or you were not invited to the DagsHub repo. Check the DagsHub repo page opens for you. |
| `Library not loaded: @rpath/libomp.dylib` (Mac) | Run `sh scripts/fix_lightgbm_macos.sh` (step 3). |
| Tests are "skipped" because models are missing | Run `dvc pull` first. |
| `/health` shows `models_loaded: false`, or the app will not start | Check that `models/classifier.joblib`, `models/regressor.joblib` and `data/processed/train.csv` exist (`dvc pull`). |
| `address already in use` | Another program uses the port. Use `--port 8001` or `HOST_PORT=8001`. |
| Docker: `No 'candidate' alias` | You have no registry. Use Option B, or do step 7 first. |
| Docker: `Detected out-of-date database schema` | Your local MLflow is newer than the one in the image. Run `pip install mlflow==3.17.1`, delete `mlflow.db` and `mlartifacts/` in **your own clone only**, redo step 7, then Option A. Or use Option B. |
| Docker: `Cannot connect to the Docker daemon` | Open Docker Desktop and wait until it is running. |
| Frontend is blank | It needs internet (React comes from a CDN). Refresh the page. |

**Do not run `dvc repro`** unless the team agrees. It retrains models when anything has
changed, and the final models must stay exactly as they are.

More detail: `TEAMMATE_HANDOVER.md` (how the project works) and
`TEAMMATE_READINESS_REPORT.md` (what was checked).
