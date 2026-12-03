# Frontend redesign: README Quality Analyzer and MLOps Control Centre

Branch `feature/frontend-redesign` (from `main` at 37a4e89). **Local only: nothing was pushed, merged or deployed**, and Render was not touched. The prediction API, Model A, the threshold of 61 and the borderline band 56–66 are unchanged; nothing was retrained.

Screenshots of every page are in [`docs/screenshots/frontend_redesign/`](screenshots/frontend_redesign/). They were taken from the running app with real data.

| Public result | Control Centre (rollback demo) |
|---|---|
| ![Result](screenshots/frontend_redesign/02_public_result.jpg) | ![Rollback](screenshots/frontend_redesign/20_demo_rollback_done.jpg) |

---

## 1. How to run it (no Terminal needed)

### The public analyzer and the Control Centre
1. In Finder, open the project folder (`Documents/mlops`).
2. Double-click **`start_control_centre.command`**. A Terminal window opens and starts the app. (The first time, macOS may ask whether to open it: right-click → Open → Open.)
3. After a few seconds your browser opens **http://127.0.0.1:8020/ui/**. That is the public analyzer.
4. To enter the Control Centre, click **MLOps Control Centre** at the top right. It asks for a token.
5. The Terminal window shows two tokens, and they are also saved in `phase3/outputs/control_centre_tokens.txt`:
   - **Administrator (DA)**: can read everything and can roll back.
   - **Auditor**: can read everything, cannot change anything.
   Copy one, paste it in the box, click **Sign in**.
6. To stop, close the Terminal window. Tokens are new every time and are never stored in the browser or in git.

This launcher serves the project's real registry (`mlflow.db`, version 1 at `@candidate`) and the project's Phase 3 store. Predictions you make here are recorded as `local` traffic, not production.

### The rollback demo
1. Double-click **`phase3/scripts/rollback_demo.command`** (to start the demo fresh, it can be reset as described in that file).
2. The browser opens **http://127.0.0.1:8012/ui/#/admin/governance**. The Terminal shows an administrator and an auditor token (also in `phase3/outputs/rollback_demo/tokens.txt`).
3. Sign in with the **administrator** token. A gold **DEMO REGISTRY** banner shows on every page, because this is a copy of the registry made for the demo (v1 approved, v2 approved and `@production`, v3 not approved). The project's real `mlflow.db` is never changed.

## 2. How to demonstrate rollback and ALCOA+

In the demo, go to **10 Model Governance**:

1. **Roll back the production model** panel: choose *Version 1*, type a reason of at least 10 characters (for example "Version 2 gives unexpected scores; restore version 1").
2. Click **Dry run (check only)**. It reports *Dry run passed* and changes nothing ([screenshot](screenshots/frontend_redesign/19_demo_rollback_dry_run.jpg)).
3. Click **Roll back** and confirm. The API moves `@production` to v1, reloads, and proves it with a test prediction. The message shows the new serving version and the audit event id ([screenshot](screenshots/frontend_redesign/20_demo_rollback_done.jpg)). If verification failed, the alias would be moved back automatically.
4. **Rollback history** and **Approval and lifecycle history** now show the attempt; the header reads *Serving: registry @production* with version 1.
5. Sign out and sign in with the **auditor** token: the rollback form is replaced by a read-only note ([screenshot](screenshots/frontend_redesign/18_demo_governance_auditor.jpg)). The server refuses an auditor rollback with 403 and records the denied attempt.
6. **ALCOA+ integrity** (same page) runs the real `/admin/integrity` checks: the hash chain of the append-only audit trail, required fields per event, timestamps, and so on. It shows each of the nine principles with its real status. On the project store today: **6 implemented, 3 partial** (Attributable, Original and Enduring are partial), with every automated check passing. It is labelled as evidence, not a compliance claim.
7. **09 Audit & Reproducibility** shows the audit trail itself and lets you export audit or prediction records as CSV/JSON. Each export is itself recorded as a `data_export` audit event.

## 3. What was built

### Public site (`/ui/`)
- **Overview** (`#/`): why README quality matters, what the system does, how it was built, and live facts from `GET /` (threshold, band, model names).
- **Analyse a README** (`#/analyze`): paste text or upload/drag a `.md`/`.txt` file. Uses the existing `/predict` and `/predict/file` (same validation and error messages). The result shows score/100, Good/Bad, a scale with the threshold and borderline band, a plain-language explanation, classifier/regressor detail, **strengths and areas to improve** (from the existing SHAP `/explain` endpoint; if it is unavailable the section is simply omitted), sections found/missing, actionable suggestions, and the model's limitations.
- **How it works** (`#/method`): data, features, models, the 61 threshold, limitations.
- A discreet link to the Control Centre, which needs a token. No accounts, history or saved reports were added.

### MLOps Control Centre (`/ui/#/admin/...`)
Persistent left sidebar with the ten sections plus the lifecycle view; signed-in user, role and environment at the bottom; works on phones (collapsible "Sections" menu). Every panel carries a tag saying where its data comes from:

| Tag | Meaning |
|---|---|
| **LIVE DATA** | read from the running API, registry or store at request time |
| **PROJECT RECORD** | read from files the project produced (reports, JSON results, `dvc.lock`, `ci.yml`) |
| **DOCUMENTATION** | written description |
| **SIMULATED** | the Phase 3 synthetic dataset; never real users |
| **DEMO** | the rollback demo registry copy |
| **ESTIMATED** | NannyML estimates (no labels) |

| # | Section | Live | Project record / documentation | Simulated |
|---|---|---|---|---|
| 01 | Project Overview | serving model, prediction & feedback counts, registry state, audit chain | problem, architecture, phases | – |
| 02 | Data Management | DVC status | Kaggle link, dataset stats (933 READMEs, splits, score distribution), EDA figures, `dvc.lock` hashes, DagsHub remote | – |
| 03 | Model Development | – | baselines, TF-IDF + structure features, LR, LightGBM, Model A selection, Model B and other experiments, metrics, threshold/band, figures | – |
| 04 | Experiment Tracking | MLflow runs, registered models, versions, aliases, tags (Accuracy Checker experiment excluded) | – | – |
| 05 | Production & CI/CD | `/health`, `/model/active`, list of API routes with auth level | FastAPI, React, Docker, `ci.yml` jobs, `render.yaml`, Render link, recorded test runs | – |
| 06 | Model Monitoring | production monitoring runs (none completed yet; shown honestly), Prometheus snapshot | alert rules, Grafana panels, Streamlit, NannyML config | full synthetic drift experiment incl. vocabulary drift, estimated performance (CBPE/DLE) and its limitations |
| 07 | Explainability | "try it" SHAP on any text | global SHAP figures and examples | SHAP on synthetic examples |
| 08 | Feedback & Retraining | feedback records (no README text), validation status, triggers, candidates | retraining policy: never auto-promote | trigger runs on synthetic drift |
| 09 | Audit & Reproducibility | audit trail, prediction records (no text), CSV/JSON export | code/data/model versions, checksums | – |
| 10 | Model Governance | versions, approvals, aliases, eligibility, rollback (admins), rollback & approval history, ALCOA+ report | model card, `GOVERNANCE.md`, risk register R1–R10 | – |
| – | Model Lifecycle | 10 stages with their real state and inspectable audit events | – | stages 3–4 |

**The lifecycle view, on the project's real data today:** 1 baseline *done* · 2 monitoring *partial* · 3 issue detected *simulated* · 4 retraining recommended *simulated* · 5 candidate *partial* (reproducibility check only) · 6 evaluation *done* · 7 human decision *not yet* · 8 promotion *not yet* · 9 monitoring continues *partial* · 10 rollback *not yet*. In the demo, stages 7, 8 and 10 show **DEMO**, never "done".

## 4. Files changed

**New**
- `phase2/app/frontend/js/` — `core.js` (API client, routing, auth in memory only), `components.js` (panels, tables, tags, charts, loading/empty/error states), `public.js`, `admin-shell.js`, `admin-a.js` (sections 01–05), `admin-b.js` (06–10, lifecycle), `main.js`
- `phase3/core/control_centre.py` — read-only data builders for each section (README text and credentials removed)
- `phase3/core/control_centre_api.py` — the new read-only endpoints (below)
- `phase3/tests/test_control_centre.py` — 25 tests
- `scripts/run_all_tests.py` — runs all four suites, writes `reports/latest_test_run.json` (shown in section 05)
- `start_control_centre.command` — double-click launcher
- `phase2/app/frontend/screenshots/capture_redesign.py` — reproduces the screenshots
- `docs/screenshots/frontend_redesign/` (22 images), this report

**Changed**
- `phase2/app/frontend/index.html`, `styles.css` — rewritten (new design system)
- `phase2/app/frontend/app.js` — removed (split into `js/`)
- `phase3/core/admin_api.py` — registers the new routes (2 lines)
- `phase3/core/audit.py` — new event type `data_export`
- `phase3/scripts/rollback_demo.command` — marks the server as DEMO, opens the new governance URL

**Not changed:** prediction code, models, thresholds, `/predict`, `/explain`, `/feedback`, `/admin/rollback`, `/admin/integrity`, Dockerfiles, CI, `render.yaml`.

### New endpoints (all `GET`, need an auditor or admin token, read only)
`/admin/context`, `/admin/overview`, `/admin/data`, `/admin/development`, `/admin/mlflow`, `/admin/delivery`, `/admin/monitoring`, `/admin/explainability`, `/admin/feedback`, `/admin/predictions`, `/admin/reproducibility`, `/admin/export/{audit|predictions}`, `/admin/governance-docs`, `/admin/lifecycle/stages`, `/admin/figures/{group}/{name}` (allow-listed folders only).
No token → 401, wrong token → 401, no tokens configured → 503 (admin disabled). If a data source is missing, the endpoint returns 503 "unavailable" and the page shows a clear error state instead of breaking.

### Existing endpoints the UI uses
`GET /`, `/health`, `/model/active`, `POST /predict`, `/predict/file`, `/explain`, `GET /admin/whoami`, `/admin/models`, `/admin/audit`, `/admin/rollbacks`, `/admin/integrity`, `POST /admin/rollback`.

## 5. Tests

| Suite | Result |
|---|---|
| Phase 1 (`tests/`) | 204 passed |
| Phase 2 (`phase2/tests`) | 110 passed, 6 expected failures (xfail, unchanged) |
| Phase 2 API (`phase2/app/backend/tests`) | 115 passed |
| Phase 3 (`phase3/tests`, includes the 25 new tests) | 157 passed (132 before + 25 new) |

The run is recorded in `reports/latest_test_run.json` and appears in section 05. The NannyML tests run in `.venv-monitoring` and were not re-run (no monitoring code changed).

New tests cover: every new endpoint needs a token (401) and allows auditors; no endpoint echoes a token; admin disabled without tokens (503); feedback and prediction views never return README text, even when consented text is stored; exports contain no README text and are recorded as `data_export` audit events; figure paths cannot escape their folders; credentials and secret query values are redacted from URIs; the lifecycle view does not claim approval, promotion or rollback for a registry without `@production`, and marks the demo registry as DEMO; auditors still cannot roll back; `/ui/` and the 61/56–66 prediction contract are unchanged.

Browser checks: all 11 Control Centre pages and 3 public pages rendered with no console errors at desktop width, and the screenshots include a 390 px phone layout; the analyzer was checked end to end (paste, score, SHAP strengths and areas, suggestions); rollback dry run + execution + verification ran in the browser on a copy of the demo registry; auditor rollback was refused with 403.

## 6. What is not integrated (and why)

- **Approving or promoting a model is not a web button.** By design (`GOVERNANCE.md`), approval and promotion stay a deliberate CLI step by a named person; the page shows the exact commands. Only rollback, which restores an already-approved version, is available in the UI.
- **MLflow UI, Grafana, Prometheus and Streamlit** run only locally (ports 5000, 3000, 9090, 8501). The Control Centre shows their data and links, but does not embed them.
- **No real production traffic** yet, so production monitoring has no completed run. All drift, alerts and retraining triggers shown are from the SIMULATED synthetic dataset.
- **The real registry has only version 1, not approved for production** and with no `@production` alias. The pages say so; rollback can only be shown in the demo.
- **On Render** (if this branch is ever deployed) the Phase 3 store and `phase3/outputs/` are not present (they are local, git-ignored files), so sections 06–10 would show "unavailable" states, and admin is disabled unless tokens are set there. This was not deployed.
- The README Accuracy Checker experiment was left out, as requested.

## 7. Design notes
Warm ivory/beige background, deep burgundy primary, Tiffany blue used sparingly for live data and positive states, muted brown/charcoal text, thin beige borders, small corner radius. Headings in a Times New Roman–style serif, body in a clean sans, italics only for a few decorative phrases. No dark mode, gradients, glass effects or decorative animation. React 18 + htm from a CDN as before: no build step, no new dependencies.
