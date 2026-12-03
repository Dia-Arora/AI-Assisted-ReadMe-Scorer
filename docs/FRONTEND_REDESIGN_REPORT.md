# MLOps Control Centre: 14 sections (third revision)

Branch `feature/frontend-redesign`, local only. Nothing was pushed, merged or deployed. Model A, the pass mark 61, the borderline band 56–66 and every prediction endpoint are unchanged. Nothing was retrained.

Screenshots: [`docs/screenshots/frontend_redesign/`](screenshots/frontend_redesign/), taken from the running app with real data.

| 11. Reproducibility (Run A vs Run B) | 14. Rollback in the DEMO registry |
|---|---|
| ![Run A vs Run B](screenshots/frontend_redesign/15_cc_reproducibility.jpg) | ![Rollback](screenshots/frontend_redesign/25_demo_verified_audit_entry.jpg) |

## How to open it

- **Control Centre:** double-click `start_control_centre.command`. Sign in with a code from the Terminal window (also in `phase3/outputs/control_centre_tokens.txt`).
- **Rollback demo:** double-click `phase3/scripts/rollback_demo.command`. It now starts a **fresh** DEMO registry every time (version 2 in use, ready to roll back to version 1) and opens **14. Rollback**. Use `KEEP=1` to keep the previous demo copy.

## Labels

| Label | Meaning |
|---|---|
| **LIVE** | Runs online now: the public Render app (main branch) or GitHub Actions |
| **LOCAL** | Runs only on this computer (this Control Centre, MLflow, the records) |
| **SIMULATED** | Made-up READMEs or traffic, never real users |
| **DEMO** | The separate demo copy of the model registry |

Each section heading shows its labels. Single numbers can also say *Read now* (asked from this server just now), *Saved results* (project files) or *Estimate*.

**Correction about Render.** Phase 3 is not only local. `main` (live on Render) already runs the Phase 3 code: it records each score and answers `/metrics` and `/model/active`. Checked again today from **8. Deployment → Check it now**: `/metrics` answers with the Phase 3 metrics, and the model served is `registry@candidate` v1, not approved. Its admin pages are switched off (no access codes are set there), and its records are wiped on every update. What is LOCAL is this Control Centre, the audit and prediction records you see here, MLflow, Grafana and the rollback demo.

## The 14 sections

| # | Heading | What you can do or see |
|---|---|---|
| 1 | Problem Statement | The problem, five headline numbers, the four labels, the model in use |
| 2 | Data Collection, Cleaning, Processing and EDA | Cleaning funnel (files → READMEs), split, EDA charts, DVC history |
| 3 | Feature Engineering | **Paste a README and see its 14 layout features and strongest word features**; layout vs words share; feature importance (SHAP) |
| 4 | Model Comparisons, Selection and Evaluation | Every algorithm tried (bar charts), the winner, **Model A vs Model B**, other experiments, final results; **MLflow registry**: classifier and regressor, versions, aliases, approval, version history, for both the real registry and the DEMO registry; MLflow runs |
| 5 | Risk Mitigation | Borderline band; **four buttons that send real bad inputs** and show how the app refuses or warns; risks R1–R10 with what was done |
| 6 | CI/CD Pipeline | GitHub Actions steps, latest full test run, link to Actions |
| 7 | Dockerization | Key lines of each Dockerfile and compose file |
| 8 | Deployment | **Check the Render app now** (health, model served, `/metrics`); this server's health; Render settings and API list |
| 9 | Drift Detection, Calculations and Explainability | The 5 drift scenarios, NannyML real vs estimated performance, how it is calculated, **explain a README's score (SHAP)**, retraining status. SIMULATED is marked everywhere |
| 10 | Application Metrics and Logging using Python | This server's Prometheus numbers (refreshable), the **1,000 SIMULATED requests**, Grafana screenshot and alert rules, **recent Python log lines** |
| 11 | Reproducibility | **Run A vs Run B**: the server loads the models twice, separately, scores the same README and shows **MATCH / MISMATCH** field by field. The historical **145 of 145** result is shown separately as a saved result |
| 12 | Auditing | Every recorded action (what, who, when, result, model version), model changes only, search, details, "Check the records are untouched", downloads, the nine ALCOA+ record checks |
| 13 | Traceability | **Score a README and its record is highlighted**: prediction ID, input fingerprint (SHA-256, computed again in the browser to prove it matches), time, model and code version |
| 14 | Rollback | DEMO registry versions 1, 2, 3 (read-only on the project server). On the demo server: choose a version → reason → **dry run + smoke test** → **roll back** → **verification** → **audit entry**, then rollback history and the model lifecycle |

## What changed

- **Frontend:** the sidebar is exactly the 14 headings above. Existing pages were reused and regrouped; old addresses still open the right section. New file `js/admin-c.js` (sections 5–8). Same theme.
- **New backend endpoints** (auditor or administrator code, all read-only except that two record an audit event):
  `POST /admin/reproducibility/run` (records a `reproducibility_check` event with the input fingerprint only), `GET /admin/features`, `POST /admin/features/try`, `GET /admin/registries` (reads both MLflow databases read-only, never through MLflow), `GET /admin/app-metrics`, `GET /admin/deployment/check`.
- **Dockerfiles fixed:** `Dockerfile`, `phase2/deploy/render/Dockerfile` and both `.dockerignore` files copied the removed `app.js`; they now copy `js/`.
- `rollback_demo.command` starts fresh by default and opens 14. Rollback.
- 8 new tests (33 in `phase3/tests/test_control_centre.py`).

## What works (checked)

- Tests: 594 passed, 0 failed (table below).
- Docker: the root image now builds; inside it `/ui/` and `/ui/js/admin-c.js` answer 200 and `/health` says the models are loaded.
- All 14 sections load with no errors in the browser (project server and demo server).
- Run A vs Run B: **MATCH**, separate copies in memory, audit event recorded.
- Traceability: the browser's SHA-256 of the README equals the stored fingerprint; the new record is highlighted.
- Rollback demo: dry run (smoke test scored 3 READMEs), rollback v2 → v1, verification (`registry@production:clf-v1+reg-v1`), audit entry #7 shown on the page.
- Render check: Running. `/health` answered after 93 s (the free plan was asleep), the model served is `registry@candidate` v1, not approved, and `/metrics` has the Phase 3 metrics.

| Suite | Result |
|---|---|
| Phase 1 (`tests/`) | 204 passed |
| Phase 2 (`phase2/tests`) | 110 passed, 6 expected failures (unchanged) |
| Phase 2 API (`phase2/app/backend/tests`) | 115 passed |
| Phase 3 (`phase3/tests`) | 165 passed (33 Control Centre tests, 8 new) |

## What is still incomplete

- **No real users yet**, so all drift results are SIMULATED. You asked for "four confirmed drift scenarios": the experiment has **five** drift types. Four of them (vocabulary, formatting, length, content) raised a NannyML multivariate alert against the normal READMEs and are marked *Drift confirmed*; structure is marked *Weak signal*. All five are shown.
- **The real registry has only version 1, not approved.** Rollback can only be done in the DEMO registry. Approving a version stays a command-line step on purpose.
- **GitHub Actions runs are linked, not shown live:** the repository is private, so the page cannot read run results without a GitHub token.
- **Grafana, Prometheus and MLflow screens** run only on this computer, so they are linked or shown as screenshots.
- The simulated-traffic times on page 10 are measured inside the app (mean 8.9 ms). The report's Grafana numbers (about 14 ms mean, 24 ms p95) include the whole request; both are labelled.
- The "model fingerprint" in Run A vs Run B is a hash of the loaded objects. It is equal for A and B, but can change after a server restart, so it is not a file checksum.
- This branch is not deployed. If it were, Render would show the new public pages, and the Control Centre would stay switched off there.
