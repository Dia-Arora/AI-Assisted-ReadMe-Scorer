# Frontend redesign: README Quality Analyzer and MLOps Control Centre

Branch `feature/frontend-redesign` (from `main` at 37a4e89). **Local only: nothing was pushed, merged or deployed**, and Render was not touched. The prediction API, Model A, the pass mark of 61 and the borderline band 56–66 are unchanged. Nothing was retrained.

The Control Centre is written in **plain, everyday English** (second revision). Anyone, including someone with no machine learning background, should be able to click around and follow the project. Technical detail is still there, one click away behind **"More details"** links.

All screenshots are in [`docs/screenshots/frontend_redesign/`](screenshots/frontend_redesign/). They were taken from the running app with real data.

| Our model's journey (demo) | Are our records correct? |
|---|---|
| ![Journey](screenshots/frontend_redesign/25_demo_journey.jpg) | ![Records](screenshots/frontend_redesign/17_cc_governance_records.jpg) |

---

## 1. How to run it (no Terminal needed)

### The analyzer and the Control Centre
1. In Finder, open the project folder (`Documents/mlops`).
2. Double-click **`start_control_centre.command`**. A Terminal window opens and starts the app. The first time, macOS may ask whether to open it: right-click → Open → Open.
3. After a few seconds your browser opens **http://127.0.0.1:8020/ui/**. This is the public README Analyzer.
4. Click **MLOps Control Centre** at the top right. It asks for an access code.
5. The Terminal window shows two codes. They are also saved in `phase3/outputs/control_centre_tokens.txt`.
   - **Administrator (DA)** can look at everything and can go back to an earlier model version.
   - **Auditor** can look at everything and download records, but cannot change anything.
6. To stop, close the Terminal window. New codes are made every time. They are never stored in the browser or in git.

This uses the project's real model store (`mlflow.db`, version 1, not approved yet) and the project's real records. Scores you make here are recorded as `local` use, not real users.

### The demo for going back to an earlier version
1. Double-click **`phase3/scripts/rollback_demo.command`**.
2. The browser opens **Looking after the model → Our model versions** at http://127.0.0.1:8012. The Terminal shows an administrator code and an auditor code (also in `phase3/outputs/rollback_demo/tokens.txt`).
3. Every page shows a gold **Demo copy** label and banner. The demo uses a copy of the model store (version 1 approved, version 2 approved and in use, version 3 not approved). The real `mlflow.db` is never changed.

## 2. How to show "going back" (rollback) and "are our records correct?" (ALCOA+)

In the demo, sign in with the **administrator** code and open **10 · Looking after the model → Our model versions**. The panel **Go back to an earlier version** has six numbered steps:

1. **Choose a version:** version 1.
2. **Say why:** at least 10 characters, for example "Version 2 gives strange scores".
3. **Check it is safe:** this is a dry run. It answers *Safe to restore* and changes nothing ([screenshot](screenshots/frontend_redesign/22_demo_safety_check.jpg)).
4. **Restore it:** this only becomes possible after a passing safety check for the same version and reason. Confirm the pop-up.
5. **Did it work?** shows *Yes, it worked*. The backend moved the `@production` label, reloaded, and scored a test README to prove the app really uses version 1. If that proof failed, the label would be moved back automatically ([screenshot](screenshots/frontend_redesign/23_demo_restored.jpg)).
6. **The version now in use** shows version 1. **Times we went back** lists the attempt.

Then sign in with the **auditor** code. The restore steps are replaced by "You can look, but not change" ([screenshot](screenshots/frontend_redesign/21_demo_versions_auditor.jpg)). The server refuses an auditor with HTTP 403 and records the attempt.

**Are our records correct?** shows the nine ALCOA+ principles as nine plain questions, each with a status, one sentence and a **See proof** button. The proof is the live result of `/admin/integrity`. On the project's records today the answers are **6 Yes and 3 Partly**: *Can we tell who did something?*, *Are old records protected?* and *Are records saved safely?* are partly, and each says why. A footnote says it is a self-check, not a certificate or compliance claim.

**What happened?** lists every recorded event (what, who, when, successful?). You can search, filter, open any line for details, press **Check the records are untouched** (verifies the fingerprint chain), and download as CSV or JSON. Each download is itself recorded.

## 3. What is on each page

### Public site (`/ui/`)
Unchanged from the first revision: an overview of why README quality matters, **Analyse a README** (paste or upload; score/100, Good/Bad, explanation, strengths and areas to improve from SHAP, suggestions, limitations), and **How it works**. It uses the existing `/predict`, `/predict/file` and `/explain` with the same validation. No accounts, history or saved reports.

### MLOps Control Centre

| # | Sidebar name | What you see | Data |
|---|---|---|---|
| 01 | About the project | What we built in two sentences, five headline numbers, a 5-step flow, the 3 phases, the model in use | live + saved results |
| 02 | The data | Kaggle source, a cleaning funnel (2,900 files → 933 READMEs), the split, 3 charts, DVC history | saved results |
| 03 | Models we tried | The winner (Model A, 127/141 test READMEs right), bar charts of every model tried, the pass mark scale, ideas that did not beat Model A | saved results |
| 04 | Experiment results | Real MLflow runs per experiment, with their results | live |
| 05 | Is the app running? | A big yes/no from `/health`, online and GitHub links, the latest test run, how a request travels | live + saved results |
| 06 | Is our model working properly? | Real-user checks (none yet, said plainly), then the **practice test** (labelled Practice data): which changes the checks noticed, real vs guessed accuracy, and what we learned (the guess was wrong on unfamiliar words) | live + practice data |
| 07 | Why this score? | Paste a README and see what raised or lowered its score; what matters overall (layout vs words); a warning about long READMEs | live + saved results |
| 08 | Feedback and teaching again | Feedback counts, the 5-step process, a progress bar (0 of 50 checked answers), the practice rebuild, "never used automatically" | live + saved results |
| 09 | Same result again? | **Two side-by-side windows**: paste or upload the same README in both, score both, see *Same result*. Plus rebuild checks | live |
| 10 | Looking after the model | Four tiles: **What happened?**, **Our model versions**, **Are our records correct?**, **Our model's journey** | live |

**Our model's journey** has eight steps, each with its true status and a "See what happened" button:
built (Done) · tested (Done) · checked for problems (Tested on practice data) · prepared another version (Tested: a practice rebuild) · compared (Tested) · approved (Not yet, Demo available) · put into use (Not yet, Demo available) · go back (Not yet, Demo available).
In the demo, steps 6–8 say **Done in the demo**, never plain "Done".

Labels used everywhere: **Live** (read just now), **Saved results** (project files), **Practice data** (made-up READMEs, never real users), **Demo copy** (the demo model store), **Estimate** (a guess without answers).

## 4. Files changed

**New:** `phase2/app/frontend/js/` (`core.js`, `components.js`, `public.js`, `admin-shell.js`, `admin-a.js` for 01–05, `admin-b.js` for 06–09, `admin-gov.js` for section 10, `main.js`), `phase3/core/control_centre.py` and `control_centre_api.py` (read-only data for the pages), `phase3/tests/test_control_centre.py`, `scripts/run_all_tests.py`, `start_control_centre.command`, `phase2/app/frontend/screenshots/capture_redesign.py`, the screenshots and this report.

**Changed:** `phase2/app/frontend/index.html`, `styles.css`; `phase2/app/frontend/app.js` removed (split into `js/`); `phase3/core/admin_api.py` (registers the new read-only routes); `phase3/core/audit.py` (new record type `data_export`); `phase3/scripts/rollback_demo.command` (marks the demo, opens the versions page).

**Not changed:** prediction code, models, pass mark, `/predict`, `/explain`, `/feedback`, `/admin/rollback`, `/admin/integrity`, Docker, CI, `render.yaml`.

**New read-only endpoints** (need an auditor or administrator code): `/admin/context`, `/admin/overview`, `/admin/data`, `/admin/development`, `/admin/mlflow`, `/admin/delivery`, `/admin/monitoring`, `/admin/explainability`, `/admin/feedback`, `/admin/predictions`, `/admin/reproducibility`, `/admin/export/{audit|predictions}`, `/admin/governance-docs`, `/admin/lifecycle/stages`, `/admin/figures/{group}/{name}`. Without a code they return 401, and with no codes configured they return 503. If a data source is missing they return 503 and the page shows a clear "unavailable" message.

## 5. Tests

| Suite | Result |
|---|---|
| Phase 1 (`tests/`) | 204 passed |
| Phase 2 (`phase2/tests`) | 110 passed, 6 expected failures (xfail, unchanged) |
| Phase 2 API (`phase2/app/backend/tests`) | 115 passed |
| Phase 3 (`phase3/tests`, includes 25 new tests) | 157 passed |

The run is recorded in `reports/latest_test_run.json` and shown on page 05. The NannyML tests run in `.venv-monitoring` and were not re-run, because no monitoring code changed.

The new tests check that:
- every new endpoint needs a code and allows auditors, and never echoes a code;
- README text never appears in feedback, scores or downloads;
- downloads are recorded;
- figure paths cannot escape their folders;
- secrets are hidden from addresses;
- the journey never claims approval, putting into use or going back for a store without an approved version, and marks the demo as demo;
- auditors still cannot go back;
- the 61 and 56–66 contract is unchanged.

Browser checks: all 14 Control Centre pages loaded with no errors. The side-by-side check gave *Same result*, and *Check the records are untouched* answered *Untouched*. In the demo, the full six-step restore worked: safety check, restore, proof, new version shown.

## 6. What is not included (and why)

- **Approving or putting a new version into use is not a web button.** By design, a named person does it on the command line with a written reason. The versions page shows the commands under "More details". Only going back to an already-approved version is in the website.
- **MLflow, Grafana, Prometheus and Streamlit screens** run only on this computer, so they are linked, not embedded.
- **No real users yet**, so the real-user health checks have not run. All drift results are practice data and labelled as such.
- **The real model store has only version 1, not approved.** The pages say so. Going back can only be shown in the demo.
- **On Render** (if this branch is ever deployed), the Phase 3 records are not there (they are local files), so pages 06–10 would show "unavailable". This was not deployed.
- The README Accuracy Checker experiment is left out, as requested.

## 7. Design
Warm ivory and beige, deep burgundy, Tiffany blue only for live and positive states, muted brown text, thin beige borders. Serif headings, a clean sans body, and italics only for a few decorative touches. There is no dark mode, gradients or glass effects. The layout is less crowded: one idea per block, short sentences, and technical tables hidden behind "More details". It still uses React 18 + htm from a CDN, with no build step and no new dependencies.
