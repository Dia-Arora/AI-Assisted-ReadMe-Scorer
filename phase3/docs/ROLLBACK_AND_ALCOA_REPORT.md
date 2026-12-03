# Model rollback, audit trail and ALCOA+ data integrity

Branch `phase3/mlops-pipeline`, local commit (not pushed, not merged, not deployed).
Model A, its classifier and regressor, the threshold (61) and the borderline band (56–66)
are unchanged. Nothing was retrained. The project's `mlflow.db` and `models/*.joblib` were
not modified (MD5 of `mlflow.db` checked before and after; a test checks the model files and
the registry). This is a practical implementation of ALCOA+ ideas for an academic project.
**It is not a claim of compliance with any regulation or certification.**

---

## 1. What was already implemented (before this work)

| Area | Existing implementation |
|---|---|
| Registry | MLflow registry `readme-quality-classifier` / `readme-quality-regressor`, v1 with alias `candidate`, tag `production_approved=false` |
| Governance CLI | `phase3/pipeline/governance.py`: `status`, `review` (approve/reject a retraining candidate, writes `approval.json`), `promote` (registers a new version, moves alias `production`), `rollback` (moved an alias) |
| Audit trail | `audit_events` table (`event_id`, `created_at`, `event_type`, `actor`, model name/version, run id, code version, JSON details), written by retraining, review, promotion, rollback, feedback, triggers and NannyML runs |
| Predictions | one record per request: UUID, UTC time, model version, code/app version, SHA-256 of the input (never the README text), outcome; "append-only" by convention |
| Feedback | separate table linked to a prediction, `pending → validated/rejected` review with reviewer name |
| Monitoring | NannyML runs table + audit events, triggers only *recommend* retraining |
| Frontend | React 18 via CDN + `htm` (no build step) in `phase2/app/frontend/`; Streamlit dashboard with a "History & audit" page |

## 2. What was missing

1. **Rollback did not check anything** except that the version number existed: it could
   "roll back" to an unapproved or rejected version, no reason length or eligibility check,
   no load/prediction check.
2. **Rollback did not change what the API serves.** The API always loaded the hard-coded
   alias `candidate` at start-up and never reloaded.
3. No way to see **which version is active**, which versions are **approved**, or the
   **rollback history**, apart from raw CLI output.
4. **No access control** for administrative actions; refused attempts were not recorded.
5. Audit records lacked `outcome`, `reason`, `action` (readable text), `record_ref`,
   `actor_type`; refused/failed actions were not recorded at all.
6. "Append-only" was only a convention: rows could be updated or deleted without trace,
   and feedback review **overwrote** the previous status.
7. No integrity verification (hash chain, sequence numbers, required-field checks).
8. Approvals/rejections existed only for retraining candidates, not for registered versions.
9. API start-ups (which model is being served) were not recorded as deployment events.
10. No ALCOA+ evidence anywhere in the interface.

## 3. What changed

| File | Change |
|---|---|
| `phase3/core/model_registry.py` (new) | Version pairs, approval status, eligibility, smoke test, approve/reject a version, the controlled `rollback()`, rollback and lifecycle history |
| `phase3/core/admin_api.py` (new) | `GET /model/active`, token-protected `/admin/*` endpoints, `POST /admin/rollback` |
| `phase3/core/integrity.py` (new) | ALCOA+ evidence report: re-computes the hash chain, required fields, timestamps, guards, prediction/feedback checks |
| `phase3/core/storage.py` | New audit columns + automatic upgrade of old databases; hash chain with gap-free `seq`; server-only timestamps; SQLite append-only triggers; `feedback_reviews` history table |
| `phase3/core/audit.py` | `record_event()` validates required fields, fixed vocabularies, redacts README text/tokens/URI passwords; CSV export CLI |
| `phase3/core/integration.py` | `deployment` event at start-up and after reload; `reload_models()`, `verify_serving()`; installs the admin routes |
| `phase2/app/backend/service.py` | Alias configurable with `MODEL_REGISTRY_ALIAS` (default stays `candidate`); `reload()`; loads the exact version the alias resolved to |
| `phase2/src/p2common.py` | `predict_frame(texts, models=None)`: optional models argument (default behaviour unchanged) |
| `phase3/pipeline/governance.py` | `rollback` delegates to `model_registry`; new `versions`, `active`, `history`, `approve-version`, `reject-version`, `--registry-uri`; promotion records approval tags + reason |
| `phase3/pipeline/feedback.py`, `retrain.py`, `triggers.py`, `monitoring/nannyml_job.py` | Audit calls now give `action`, `record_ref`, `reason`, previous status |
| `phase2/app/frontend/app.js`, `styles.css` | "Model administration" page (`/ui/#admin`) |
| `phase3/dashboard/data.py` | Streamlit audit table shows the new columns |
| `phase3/scripts/rollback_demo.py`, `rollback_demo.command` (new) | Demo registry (a copy) and a double-click launcher |
| `phase3/tests/test_rollback_alcoa.py` (new) | 30 tests |
| `phase3/governance/GOVERNANCE.md`, `phase3/README.md` | Updated rollback procedure and pointers |

No new dependencies (SQLAlchemy, MLflow, FastAPI, scikit-learn were already installed).

## 4. How rollback works, step by step

"Version N" means the pair classifier vN + regressor vN; both always move together.
The version approved for production is the one the registry alias **`production`** points to.

1. **Request** – an administrator sends `POST /admin/rollback {target_version, reason}`
   with an `X-Admin-Token` header (web page or API), or runs the CLI.
   The API checks the token (`admin_api.py:58 identify`); the identity stored in the audit
   trail is the token's owner, not typed text. No/invalid token → 401, auditor token → 403;
   both are recorded as `admin_access_denied` (`admin_api.py:180`).
2. **Serving check** – the API must serve `MODEL_SOURCE=registry` with
   `MODEL_REGISTRY_ALIAS=production`, otherwise 409 (a rollback would not change what is
   served). Recorded as a rejected rollback.
3. **Request check** (`model_registry.py:306`) – identity present, reason ≥ 10 characters,
   version is a number, the `production` alias points to one consistent pair.
4. **Target eligibility** (`model_registry.py:121 eligibility`, called at line 322) – the
   version exists for both models, `production_approved=true`, not `rejected`,
   `good_threshold=61.0` and `borderline_band=56-66` tags unchanged, not already active.
   A refused target → 404/422 and a `rollback` event with outcome `rejected` and the reasons.
5. **Load-and-predict check** (`model_registry.py:221 smoke_test`, line 328) – the target is
   loaded from the registry and predicts three fixed made-up READMEs; outputs must be valid
   (probability 0–1, class 0/1, finite score 0–100).
6. **Dry run** stops here (`dry_run: true` / CLI without `--execute`), recorded as `dry_run`.
7. **Switch** (`model_registry.py:346`) – the `production` alias of both models moves to N.
8. **Reload + verify** (`model_registry.py:355`, `integration.py:115 reload_models`,
   `integration.py:132 verify_serving`) – the API reloads the model (and clears the cached
   TF-IDF for monitoring features and the SHAP explainer), predicts a README through the
   served model, and checks that the served versions equal N. If not, the alias is moved
   back, the model reloaded again, and the event is recorded with outcome `failed` and
   `reverted_to`.
9. **Audit** (`model_registry.py:380`) – one `rollback` event: actor, `actor_type=user`,
   reason, `previous_version`, `selected_version`, per-model from/to, smoke test, post-switch
   verification, authentication method, UTC timestamp, sequence number and hash. The reload
   also writes a `deployment` event ("API reloaded and now serves …").
10. **Verify any time** – `GET /model/active` shows the served version, the registry alias,
    whether they match, and whether the served version is approved for production. Each
    prediction record stores the version that produced it.

Monitoring and triggers never call any of this (`model_registry.py` docstring;
`triggers.py` only recommends).

## 5. ALCOA+ principles: how each is supported

"Implemented" = enforced by code and checked by tests and the live report.
"Partial" = supported, with limits stated plainly.

| Principle | Status | Controls in the code | Limits |
|---|---|---|---|
| **Attributable** | Partial | Every audit event has `actor` + `actor_type` (`audit.py:101 record_event`; `SYSTEM_ACTORS` at `audit.py:41`). API admins identified by token owner (`admin_api.py:58`). CLI rollbacks also store the OS user (`model_registry.py:270`, only for `auth_method=cli`). Predictions store model, app and code version (`prediction_logger.py:101`). | Tokens are shared secrets in environment variables, not personal accounts; CLI `--by` names are typed; predictions are anonymous by design. |
| **Legible** | Implemented | One readable `action` sentence per event (`audit.py` `DEFAULT_ACTIONS` + explicit texts at each call site); JSON details; admin page; Streamlit table; CSV export (`audit.py:149 export_csv`). | Long values are cut at 2,000 characters. |
| **Contemporaneous** | Implemented | Audit timestamps are set by the server inside the insert transaction, in UTC; supplying one is refused (`storage.py:418`). Predictions are written in the request that produced them. | Trusts the server clock. |
| **Original** | Partial | SQLite triggers refuse UPDATE/DELETE on `predictions`, `audit_events`, `monitoring_runs`, `feedback_reviews`, and any change to a feedback row except its review fields (`storage.py:173 _guard_sql`). Feedback review changes are kept in `feedback_reviews` (`storage.py:362`). SHA-256 hash chain over audit events (`storage.py:222 audit_record_hash`, `storage.py:411 insert_audit`). Old databases are upgraded by adding columns only; legacy rows are never rewritten (`storage.py:256 _migrate`). New registry versions never overwrite old ones. README text is never stored with predictions. | Someone with write access to the database file can drop the triggers or replace the file; the chain is not anchored outside the database. MLflow tags (approval status) are mutable; their history is in the audit trail. Triggers are SQLite-only (PostgreSQL would rely on the hash chain). |
| **Accurate** | Implemented | Prediction records take the version from the model actually loaded; rollback targets must be approved, keep 61 / 56–66, pass the smoke test, and the served version is verified after the switch with automatic undo (`model_registry.py:278 rollback`). Feedback rules unchanged (label/score consistency, README hash match). | Smoke predictions check validity, not quality. |
| **Complete** | Implemented | Required fields checked before writing; incomplete events raise `AuditError` and nothing is written (`audit.py:101`). Gap-free `seq` + chain head detect missing events (`integrity.py:28`). Refused, denied, failed and dry-run actions are recorded. | Legacy events lack the new fields (reported as legacy). |
| **Consistent** | Implemented | One timestamp format (`storage.py:210 iso_utc`, UTC, microseconds), UUID4 ids, fixed vocabularies for `event_type`, `outcome`, `actor_type`; the same `record_event()` for API, CLI and pipelines. | – |
| **Enduring** | Partial | SQLite file (WAL) or a database server via `PHASE3_DB_URL`; registry in MLflow. | No automatic backups. On Render the disk is temporary: the SQLite store is lost on each redeploy unless `PHASE3_DB_URL` points to a managed database. |
| **Available** | Implemented | Token-protected read endpoints `/admin/audit`, `/admin/rollbacks`, `/admin/lifecycle`, `/admin/integrity` (`admin_api.py:132-172`), the admin page, Streamlit, CSV export, `python -m phase3.core.integrity`. | Only as available as the database (see Enduring). |

The admin page's ALCOA+ table is filled from `GET /admin/integrity`
(`integrity.py:202 integrity_report`), which re-checks the stored records each time; it does
not show hard-coded "passed" badges.

Coverage of the requested record types:

| Record | Where | ALCOA+ notes |
|---|---|---|
| Predictions | `predictions` table | append-only trigger; version, time, input hash, outcome |
| Model version changes | `promotion`, `rollback`, `deployment` events | from/to versions, verification |
| Approvals / rejections | `approval`, `rejection` events + version tags | reason required; previous status in details |
| Rollbacks | `rollback` events (all outcomes) | see section 4 |
| Feedback + review status | `feedback`, `feedback_reviews`, `feedback_added` / `feedback_validated` events | old → new status kept |
| Retraining experiments | `training_run`, `candidate_created`, `evaluation` events + candidate folder + MLflow run | candidate id as `record_ref` |
| Monitoring / drift | `monitoring_runs` (append-only) + `monitoring_run`, `retrain_trigger_*` events | run id as `record_ref` |
| Deployment | `deployment` events at API start-up and reload | model version served |
| Audit log | `audit_events` | hash chain, `seq`, guards |

## 6. The audit trail

Each event (`storage.py` `audit_events`, written only through `audit.py:101 record_event`):

| Field | Meaning |
|---|---|
| `event_id` | UUID4 |
| `seq` | gap-free sequence number |
| `created_at` | server UTC time at insert |
| `event_type` | fixed list (`audit.py` `EVENT_TYPES`) |
| `actor`, `actor_type` | who (person or system process), `user`/`system` |
| `action` | one readable sentence |
| `outcome` | `success`, `rejected`, `denied`, `failed`, `dry_run` |
| `reason` | required for approval, rejection, promotion, rollback |
| `model_name`, `model_version` | related model (required for model events) |
| `record_ref` | related prediction / feedback / run / candidate / registry alias |
| `run_id`, `code_version` | MLflow run, git commit |
| `details` | JSON, with README text, tokens and URI passwords redacted |
| `prev_hash`, `record_hash` | SHA-256 chain |

Writing an event (`storage.py:411`): in one transaction the chain head row (`audit_chain`) is
updated first (this takes the write lock, so concurrent writers cannot fork the chain), the
next `seq` and previous hash are read, the timestamp is taken, the hash computed, the event
inserted and the head updated. `integrity.py:28 verify_audit_chain` re-computes every hash
and link, checks the sequence and the head, and reports legacy rows separately. The project
database (`phase3/outputs/phase3.db`) holds 21 events from before this change. The first time
it is opened by the new code, columns and guards are added and those 21 rows stay exactly as
they are, reported as "legacy (not hash-protected)" (checked on a copy of the database).

## 7. Frontend changes

The existing React page got a second view, **Model administration**, reached by the new tab
at the top or `/ui/#admin` (`app.js:485 Root`). Same styles and components; no new library.

* **Active model** (public): served version, source/alias, load time, the version under
  `production` and whether it is approved, and a match check (`app.js:243`).
* **Sign-in** with an administrator or auditor token (kept in memory only).
* **Model versions**: aliases, approval status, approver and time, rollback eligibility with
  reasons (`app.js:274`).
* **Roll back the production model** (administrators only, and only when the API serves
  `production`): choose an eligible version, enter a reason, "Check only (dry run)" or
  "Roll back" with a confirmation dialog (`app.js:294`).
* **Rollback history** with all outcomes (`app.js:344`), **recent lifecycle events**
  (`app.js:409`), **ALCOA+ evidence** from the live checks (`app.js:389`), and the **audit
  trail** with a type filter and the full record on click (`app.js:362`).

The Streamlit "History & audit" page now shows the new audit columns. No new dashboard.

## 8. Tests executed and results

Run on DA's Mac, main `.venv` (Python 3.12), 2026-12-03:

| Suite | Result |
|---|---|
| `phase3/tests/test_rollback_alcoa.py` (new) | **30 passed** |
| `phase3/tests` (all Phase 3, incl. the new file) | **132 passed** (102 existing + 30 new) |
| `phase2/app/backend/tests` (Phase 2 API) | **115 passed** |
| `phase2/tests` (Phase 2) | **110 passed, 6 xfailed** (the 6 are existing expected-failure markers, unchanged) |
| `tests` (Phase 1) | **204 passed** |

The new tests cover:

* successful rollback through the API to a previously approved version; the alias, the
  served model and `/model/active` change; a prediction afterwards uses the restored model
  (version 2 in the test registry is a deliberately different constant-42 regressor, so the
  scores prove which version predicted) and its record stores v1;
* refusal of unapproved (v3), rejected (v4), changed-threshold (v5), missing (v99) and
  already-active targets and of a too-short reason – alias and served model unchanged,
  each refusal audited;
* failed post-switch verification moves the alias back (outcome `failed`);
* dry runs change nothing; CLI rollback records the OS user;
* no token / wrong token → 401, auditor → 403, admin disabled without tokens → 503;
  denied attempts audited; auditors can read;
* audit, prediction, monitoring and review tables refuse UPDATE/DELETE; feedback can change
  only its review fields; review history kept;
* every event type carries all required ALCOA+ fields; incomplete events are refused and
  nothing is written; callers cannot set audit timestamps; secrets and README text redacted;
* the hash chain detects an edited row and a deleted last row (after dropping the guards);
* an old-schema database is upgraded without rewriting legacy rows;
* the integrity report passes on a clean store and fails on a tampered one;
* files mode (the current Render setup) refuses registry rollback and keeps the Phase 2
  responses (threshold 61, band 56–66); the project's registry and model files are unchanged.

## 9. Remaining limitations

* Identity is token-based (shared secrets), not user accounts with passwords or SSO.
* The guards protect against accidental and casual changes, not against someone who controls
  the database file; the hash chain is not anchored externally (e.g. a signed daily digest).
* Render's disk is temporary, so hosted audit records do not endure without a managed
  database (`PHASE3_DB_URL`). Render currently serves `@candidate` (not production-approved);
  rollback through the API applies only to an API started with `MODEL_REGISTRY_ALIAS=production`.
* The real registry still has only v1 (`candidate`, not approved): there is **no
  production-approved version yet**, so a real rollback is not possible until the team
  approves and promotes versions. The demo uses a copy of the registry where v2 is the same
  Model A as v1, so demo predictions are identical; the tests prove the behaviour with
  different models.
* In a multi-worker deployment each worker would need to reload; one process is used today.
  A prediction that is already running during the reload finishes with the old model.
* MLflow approval tags can be edited outside this code (history is in the audit trail).
* Triggers are installed on SQLite only.
* The 21 pre-existing audit events are not hash-protected (kept as they were).

## 10. Commands to demonstrate

### Easiest: double-click (no typing)
1. In **Finder**, open `Documents › mlops › phase3 › scripts`.
2. Double-click **`rollback_demo.command`**. (First time: if macOS blocks it, right-click →
   **Open** → **Open**.) A Terminal window opens, prepares the demo registry copy, prints an
   **Administrator token** and an **Auditor token**, and the browser opens
   `http://127.0.0.1:8012/ui/#admin`.
3. The **Active model** card shows `registry@production:clf-v2+reg-v2`, approved.
4. Copy the **Administrator token** from the Terminal window, paste it into the sign-in box,
   click **Sign in**.
5. **Model versions**: v1 approved (eligible), v2 active, v3 *not approved*.
6. **Roll back the production model**: version 1 is selected. Type a reason, e.g.
   `Demo: restore the previously approved version 1`. Click **Check only (dry run)** – a green
   message says the checks passed and nothing changed. Click **Roll back** → **OK**.
7. The green message shows "Rolled back from version 2 to version 1 … verified"; the Active
   model card (click **refresh**) shows `clf-v1+reg-v1`.
8. Scroll down: **Rollback history**, **Recent model lifecycle events** (deployment, rollback),
   **ALCOA+ evidence** (live checks), **Audit trail** (click a row for the full record).
9. Try a refused action: **sign out**, sign in with the **Auditor** token – no rollback form
   appears (read-only). Analyse a README on the first tab, come back: the prediction is
   stored with `clf-v1+reg-v1`.
10. Close the Terminal window to stop. To start the demo again from scratch, delete the folder
    `phase3/outputs/rollback_demo` in Finder, then double-click the file again.

### Terminal commands (project root, `source .venv/bin/activate`)
```bash
python phase3/scripts/rollback_demo.py --reset
```
```bash
python -m phase3.pipeline.governance --registry-uri sqlite:///phase3/outputs/rollback_demo/mlflow.db versions
```
```bash
PHASE3_DB_URL=sqlite:///phase3/outputs/rollback_demo/phase3_demo.db python -m phase3.pipeline.governance --registry-uri sqlite:///phase3/outputs/rollback_demo/mlflow.db rollback --to-version 1 --by "DA" --reason "Demo rollback from the command line"
```
```bash
PHASE3_DB_URL=sqlite:///phase3/outputs/rollback_demo/phase3_demo.db python -m phase3.pipeline.governance --registry-uri sqlite:///phase3/outputs/rollback_demo/mlflow.db rollback --to-version 1 --by "DA" --reason "Demo rollback from the command line" --execute
```
```bash
PHASE3_DB_URL=sqlite:///phase3/outputs/rollback_demo/phase3_demo.db python -m phase3.core.integrity
```
```bash
PHASE3_DB_URL=sqlite:///phase3/outputs/rollback_demo/phase3_demo.db python -m phase3.core.audit export --out phase3/outputs/rollback_demo/audit.csv
```
API (with the demo running, tokens from `phase3/outputs/rollback_demo/tokens.txt`):
```bash
curl -s http://127.0.0.1:8012/model/active
```
```bash
curl -s -X POST http://127.0.0.1:8012/admin/rollback -H "X-Admin-Token: <admin token>" -H "Content-Type: application/json" -d '{"target_version": 2, "reason": "Demo: return to version 2"}'
```
Tests:
```bash
python -m pytest phase3/tests/test_rollback_alcoa.py -q
```
```bash
python -m pytest phase3/tests phase2/app/backend/tests -q
```

Applying this to the real registry later (team decision, not done): approve versions with
`approve-version`, promote with `promote --execute`, then start the API with
`MODEL_SOURCE=registry MODEL_REGISTRY_ALIAS=production` and `PHASE3_ADMIN_TOKENS` set.
