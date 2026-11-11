# Teammate readiness report

Date: 2026-11-11. Repository: `Dia-Arora/AI-Assisted-ReadMe-Scorer` (private), branch
`main` at commit `5e5dc72`.

Nothing was retrained. No model, metric, data file or project decision was changed. No
secret was printed or committed. Nothing was pushed to GitHub.

## How this was checked

1. Read every file list in Git, `.gitignore`, `.dvc/config`, `data/raw.dvc`, `dvc.yaml`,
   the Dockerfile, `docker-compose.yml`, the CI workflow and all README/setup documents.
2. Searched the current files and the full Git history for tokens, keys and passwords.
3. **Fresh setup test**: cloned the repo from GitHub into a separate temporary folder on
   Dia's Mac (not the project folder), made a new Python 3.12 environment, installed the
   requirements, ran `dvc pull` from DagsHub, ran all tests, started the API, used the
   frontend in a browser, and built and ran the Docker image on separate ports (8010–8012)
   with separate container names. Dia's own project folder, venv and running container
   (port 8000) were not touched. The temporary containers and image were removed afterwards.

Limits of the test (honest list):
- It ran on Dia's Mac, not a brand-new computer. Python 3.12 and Docker were already installed.
- `dvc pull` used **Dia's** DagsHub credentials (copied into the temporary folder only),
  because no teammate account was available. Teammate access is therefore **not tested**.
- Packages were installed with `uv` (a faster pip); the teammate guide uses plain `pip`.
- **Windows was not tested at all.**
- `docker compose up` was not run from the fresh folder (it would replace Dia's running
  container, which has the same name). The same image was tested with `docker build` +
  `docker run` instead.
- The result of the latest GitHub Actions run (after commit `5e5dc72`) could not be seen,
  because the repo is private and I have no signed-in GitHub access here.

## Test results (fresh clone, 2026-11-11)

| Check | Result |
|---|---|
| `git clone` from GitHub | OK, commit 5e5dc72 |
| Install `requirements.txt` + `phase2/app/requirements.txt` | OK (scikit-learn 1.7.2, LightGBM 4.7.0, MLflow **3.18.0**, DVC 3.67.1) |
| LightGBM import on this Mac | Failed at first (`libomp.dylib` missing, expected without Homebrew); OK after `sh scripts/fix_lightgbm_macos.sh` |
| `dvc pull` with **no** credentials | Fails with a clear message: needs `user` and `password` |
| `dvc pull` with credentials | OK: 18 files fetched in ~1 min 50 s (data/raw, data/processed, models) |
| Model files vs `phase2/model_checksums.json` | classifier, regressor, selection.json: all MD5 match |
| Phase 1 tests (`pytest tests`) | **204 passed** |
| Phase 2 tests (`pytest phase2/tests`) | **110 passed, 6 xfailed** (expected) |
| API tests (`pytest phase2/app/backend/tests`) | **48 passed, 1 skipped** (registry not created); **49 passed** after `register_models.py` |
| Backend start (`uvicorn ... --port 8010`) | OK |
| `GET /health` | OK, `models_loaded: true`, source `files` |
| `GET /docs` (Swagger) | HTTP 200 |
| `GET /ui/` (frontend) | HTTP 200; in the browser, a sample README was typed and **Analyse** returned score 33.9, Bad, no warnings |
| `POST /predict` (curl) | OK, full JSON response |
| `register_models.py` + `verify_registry.py` | OK, "ALL CHECKS PASSED" (no retraining) |
| Docker, files-only bundle (`build_bundle.py --no-registry`, `MODEL_SOURCE=files`) | Build OK; `/health`, `/ui/`, `/docs`, `/predict` OK; `check_container.py` all checks passed |
| Docker, default bundle **without** `mlflow.db` | `build_bundle.py` stops: "No 'candidate' alias" |
| Docker, registry made with MLflow 3.18.0 | Container **fails to start**: "out-of-date database schema" (image has MLflow 3.17.1) |
| Docker, registry made with MLflow **3.17.1** | `/health` OK (source registry), `check_container.py` all checks passed |

---

## ✅ Ready

- [x] All source code is in Git: Phase 1 (`src/`, `tests/`), Phase 2 (`phase2/src`, `phase2/tests`, `phase2/app/*`, `phase2/deploy/*`).
- [x] Phase 1 and Phase 2 folders present.
- [x] Reports, evaluation results and model card present: `reports/` (incl. `final_test_results.csv`, `phase1_summary.md`, `model_b_report.md`), `phase2/reports/model_risk_assessment.md`, `phase2/app/registry/MODEL_CARD.md`, `models/selection.json`.
- [x] `Dockerfile`, `docker-compose.yml`, `.dockerignore` present.
- [x] GitHub Actions workflow present: `.github/workflows/ci.yml`.
- [x] API (`phase2/app/backend/`) and frontend (`phase2/app/frontend/`) present, with tests and example requests.
- [x] DVC files present: `.dvc/config`, `.dvcignore`, `data/raw.dvc`, `dvc.yaml`, `dvc.lock`, `params.yaml`.
- [x] DVC default remote is DagsHub (`https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer.dvc`); local cache and DagsHub are in sync (`dvc status -c -r dagshub`).
- [x] No secrets committed: no tokens/keys/passwords found in current files or Git history. `.dvc/config.local` (holds Dia's token) is git-ignored via `.dvc/.gitignore`. `.env`, `*.key`, `kaggle.json` are git-ignored.
- [x] No large files in Git: biggest is a 6 MB CSV (`data/github_inventory/readme_reference_checks.csv`); whole `.git` is 8.6 MB. Data, models and MLflow files are outside Git.
- [x] A fresh clone installs, pulls data, passes all tests, serves the API, Swagger and frontend, and runs in Docker (see table above).
- [x] Model files unchanged (MD5 checks).

## ⚠️ Needs attention

1. **Top of `README.md` was out of date** (said the API was "planned", said the DVC remote
   was a local Mac folder). → **Fixed**: added a "New teammate? Start here" note and
   updated the Git + DVC section. The rest of the README (Phase 1 details, and the README
   Accuracy Checker section, which the project dropped) was left as it was.
2. **No beginner setup guide existed** (no Windows steps, no DagsHub token steps, `pytest`
   alone runs only Phase 1). → **Fixed**: `TEAMMATE_SETUP.md`.
3. **MLflow history is not shared.** `mlflow.db` and `mlartifacts/` (2.6 GB) are
   git-ignored and not in DVC, so teammates cannot see the 64 Phase 1 runs or the Model B /
   feature experiment runs. They can re-create the **registry** with `register_models.py`
   (tested, no retraining), and see screenshots in `docs/DEMO.md`. If the team needs the
   full history, a decision is needed (for example, DagsHub's built-in MLflow server).
4. **Package versions are not pinned in `requirements.txt`** (`mlflow>=2.16,<4`,
   `scikit-learn<1.8`, `lightgbm<5`). Today a fresh install gets MLflow 3.18.0, which makes a
   registry the Docker image (MLflow 3.17.1) cannot read. → Documented: the setup guide
   installs `scikit-learn==1.7.2 lightgbm==4.7.0 mlflow==3.17.1` (the CI already pins the
   first two). Recommended, not done: add these pins to `requirements.txt`.
5. **Docker docs assume `mlflow.db` exists.** `phase2/app/README.md` and `DOCKER.md` say
   `python phase2/deploy/build_bundle.py` then `docker compose up`, which fails for a
   teammate without a registry. → Documented both working options in `TEAMMATE_SETUP.md`.
6. `register_models.py` rewrites the tracked file `phase2/app/registry/registry_summary.json`
   with the teammate's own run IDs. Teammates should not commit that change (noted in the guide).
7. CI comment at the top of `ci.yml` still says the DVC remote is a folder on the Mac
   (comment only; the workflow logic is correct). Not changed.
8. Two untracked files in Dia's folder are not in Git: `reports/README_Quality_MLOps_Full.pptx`
   (138 KB) and `reports/github_inventory_results.xlsx` (2.8 MB). If teammates need them
   for the presentation, commit them; otherwise share them separately.
9. `presentation/make_deck.py` has Dia's Mac path hard-coded (`/Users/diaa/...`), so it only
   runs on Dia's Mac. The `.pptx` itself is in Git. `.dvc/config` also names Dia's backup
   folder (`localremote`); harmless, teammates just ignore it.
10. Open project decisions, not touched: Good/Bad from score ≥ 61 vs the classifier;
    hosting (Render free or Cloud Run); monitoring not started; no human validation.

## ⛔ Blocked / requires action

| Who | Action |
|---|---|
| **Dia** | Invite each teammate to the **GitHub** repo: GitHub repo page → **Settings** → **Collaborators** → **Add people**. |
| **Dia** | Invite each teammate to the **DagsHub** repo: https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer → **Settings** → **Collaborators** → add their DagsHub username (Read access is enough to `dvc pull`; Write only if they must `dvc push`). |
| **Dia** | Check the latest CI run: https://github.com/Dia-Arora/AI-Assisted-ReadMe-Scorer/actions → top run for commit `5e5dc72` should show two green ticks. Not verified here. |
| **Dia** | Decide whether to push this commit (the new docs) to GitHub. Teammates only see these guides after it is pushed. |
| **Each teammate** | Create a DagsHub account, accept the invite, copy their token, run the two `dvc remote modify dagshub --local ...` lines, then `dvc pull` (`TEAMMATE_SETUP.md`, step 4). |
| **Each teammate** | Install Python 3.12 (and Docker Desktop for the Docker part). Mac users without Homebrew run `sh scripts/fix_lightgbm_macos.sh`. |
| **Windows teammates** | Windows is untested; report any step that fails. |

## Exact actions before sharing the repository

1. Push the local commit with the new docs (`TEAMMATE_SETUP.md`, `TEAMMATE_HANDOVER.md`,
   `TEAMMATE_READINESS_REPORT.md`, README update) to GitHub.
2. Confirm the latest GitHub Actions run is green.
3. Invite teammates on GitHub **and** DagsHub.
4. (Optional) Commit or share the two untracked presentation/inventory files.
5. (Optional) Pin `mlflow==3.17.1`, `scikit-learn==1.7.2`, `lightgbm==4.7.0` in `requirements.txt`.
6. Send teammates the GitHub link and tell them to open `TEAMMATE_SETUP.md`.
