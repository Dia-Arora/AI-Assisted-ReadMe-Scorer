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
1. `python -m phase3.pipeline.governance status` to see versions and aliases.
2. `rollback --to-version <previous> --by ... --reason ...` (dry run), then with `--execute`.
3. If the API was switched to the new alias, restart it (Render: "Manual Deploy → Restart").
4. Check `/health` (model versions) and the Grafana dashboard; the audit trail shows who did what.
For the file-based deployment (`MODEL_SOURCE=files`), rollback is `dvc checkout` of the previous
`models/*.joblib` (MD5s in `phase2/model_checksums.json`).

## Responsibilities
| Step | Who |
|---|---|
| Validating feedback labels | a reviewer named in `validated_by` |
| Approving a candidate | a team member other than the one who trained it (recommended) |
| Promoting / rolling back | a team member with registry access, after approval |
