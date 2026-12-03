# Model governance: from candidate to production and back

Every step below is run by a person and writes an audit event (`audit_events` table).
Nothing is promoted automatically, and nothing in Phase 3 has been promoted.

## Lifecycle

```
monitoring (NannyML) ──► trigger evaluation ──► retraining ──► candidate (pending_review)
                         (recommends only)      (never        │
                                                 promotes)     ▼
                                     comparison vs production on the frozen test split
                                                               │
                                          human review: approve / reject (named person)
                                                               │ approve
                                                               ▼
                                     promote (dry run first) ──► alias "production"
                                                               │
                                                rollback ◄─────┘ (alias back to previous version)
```

## Promotion criteria (`phase3/config/phase3.yaml` → `governance`)
All must hold, and then a person must still approve:
1. Candidate test macro-F1 ≥ production macro-F1 − 0.005.
2. Candidate test MAE ≤ production MAE + 0.10.
3. Threshold is exactly 61 and the borderline band exactly 56-66.
4. Both models were evaluated on the same rows.
5. Training data contains no simulated labels (enforced in the pipeline).
6. Recommended before approving: re-run the Phase 2 tests against the candidate and read its
   SHAP global importance for surprises.

## Records kept for every candidate (`phase3/outputs/candidates/<id>/`)
`manifest.json` (seed, recipe, data MD5s + `dvc.lock` MD5s, rows by source, git commit and
dirty flag, dependency versions, production model MD5s, MLflow run id), `evaluation.json`,
`comparison.json` / `comparison.md`, `status.json`, and after review `approval.json`. The same
manifest, metrics and artifacts are logged to MLflow (experiment
`readme-quality-phase3-retraining`) with tags `promoted=false`, `production_approved=false`.

## Commands (project root, main venv)
```
python -m phase3.pipeline.governance status
python -m phase3.pipeline.governance review  --candidate <id> --decision approve --by "<name>" --reason "<why>"
python -m phase3.pipeline.governance promote --candidate <id> --by "<name>"            # dry run
python -m phase3.pipeline.governance promote --candidate <id> --by "<name>" --execute  # registers + alias
python -m phase3.pipeline.governance rollback --to-version <n> --by "<name>" --reason "<why>" [--execute]
```

`promote --execute` registers the candidate as a NEW version of both registered models (the
existing version 1 is never overwritten), tags it `production_approved=true`,
`approved_by`, `candidate_id`, and moves the alias **`production`**. The running API serves
the alias `candidate`, so switching the API to the promoted model is a separate, deliberate
change (`REGISTRY_ALIAS` in `phase2/app/backend/service.py`), followed by the Phase 2 tests.

## Rollback procedure
Full description, ALCOA+ controls and demo steps: `phase3/docs/ROLLBACK_AND_ALCOA_REPORT.md`.

A rollback moves the registry alias **`production`** back to an earlier **approved** version
(both registered models together). It is never triggered by monitoring. Before the alias
moves, the target must exist for both models, be approved (`production_approved=true`, not
rejected), keep `good_threshold=61.0` and `borderline_band=56-66`, not be the active
version, and load and predict valid outputs. Through the API, the served model is then
reloaded and a prediction must report the new version, otherwise the alias is moved back.
Every attempt (also refused or unauthorised ones) is an audit event.

From the web app: `/ui/#admin` → sign in with an **administrator** token → "Roll back the
production model" (the API must run with `MODEL_SOURCE=registry MODEL_REGISTRY_ALIAS=production`
and `PHASE3_ADMIN_TOKENS` set). From Terminal:
1. `python -m phase3.pipeline.governance versions` to see versions, approval and eligibility.
2. `rollback --to-version <n> --by ... --reason ...` (dry run), then with `--execute`.
3. A running API picks up the change only through `POST /admin/rollback` (it reloads) or a
   restart; check `GET /model/active` and the audit trail.
For the file-based deployment (`MODEL_SOURCE=files`), rollback is `dvc checkout` of the previous
`models/*.joblib` (MD5s in `phase2/model_checksums.json`); the API refuses registry rollback then.

Approving or rejecting an already registered version:
`python -m phase3.pipeline.governance approve-version --version <n> --by "<name>" --reason "<why>"`
(or `reject-version`). Tags show the current status; the audit trail keeps every decision.

## Responsibilities
| Step | Who |
|---|---|
| Validating feedback labels | a reviewer named in `validated_by` |
| Approving a candidate | a team member other than the one who trained it (recommended) |
| Promoting / rolling back | a team member with registry access, after approval; through the API only holders of an administrator token (`PHASE3_ADMIN_TOKENS`) |
| Inspecting the audit trail | administrators and auditors (`PHASE3_AUDITOR_TOKENS`, read-only) |
