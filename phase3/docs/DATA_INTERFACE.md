# Data interface for the production / drift dataset

**Status (2026-12-02): connected to the SYNTHETIC production dataset v1.** The team decided to
generate the dataset themselves (`phase3/synthetic/`). It is 1,000 READMEs: 500 normal and
500 drifted, in 5 drift types. Labels are simulated (`synthetic_simulated`, rubric
`original-pattern-v1`). The file is `data/synthetic/production_synthetic_v1.csv` (tracked
with DVC).

- Summary: `phase3/docs/synthetic/DATASET_SUMMARY.md`
- Rubric: `phase3/docs/synthetic/LABELING_RUBRIC.md`
- Experiment results: `phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md`

With `path: null` every component that needs a dataset stops with a clear "not connected"
message, as before.

## Canonical schema (what Phase 3 uses after loading)

| Field | Type | Required | Notes |
|---|---|---|---|
| `sample_id` | string | yes | unique |
| `readme_text` | string | yes | non-empty README content |
| `scenario` | string | yes | mapped to `reference` / `normal` / `drifted`; other values are kept and warned about |
| `timestamp` | datetime (UTC) | no | used to order rows into chunks |
| `ground_truth_label` | `good` / `bad` | no | must agree with the score at threshold 61 when both exist |
| `ground_truth_score` | float 0-100 | no | |
| `label_source` | `human_validated` / `original_dataset` / `synthetic_simulated` | yes if a label exists | decides how the label may be used |
| `is_simulated_label` | bool | derived | true for `synthetic_simulated` |

The final column names and file path are **not assumed**: they are mapped in the YAML file
after the delivery is reviewed.

**Optional pass-through columns** (added with the synthetic dataset): columns listed under
`extra_columns` in the YAML are kept unchanged next to the canonical schema. The synthetic
dataset passes these through:
- `drift_type`, `drift_variant`
- `project_type`, `quality_tier`
- `rubric_version`, `generation_seed`, `generator_version`

The experiment uses `drift_type` to compare drift types separately. A listed column that is
missing only produces a warning.

## How labels may be used

| label_source | Measure an experiment | Production "actual performance" | Retraining |
|---|---|---|---|
| human_validated | yes ("actual") | yes (via validated feedback) | yes |
| original_dataset | yes ("actual", rule-based score) | no | only the approved Phase 1 train split |
| synthetic_simulated | yes, reported as **"actual (simulated labels)"** | no | **never** |
| model prediction | never accepted | never | never |

## Connecting the dataset (after review)

1. Put the file in the project (and track it with DVC, like the other data).
2. Edit `phase3/config/production_dataset.yaml`: `path`, `version`, the column mapping, and how
   the file spells scenarios, labels and label sources.
3. Validate (main venv): `python -m phase3.pipeline.dataset_interface validate`
   It reports duplicates, empty texts, unknown values, out-of-range scores, label/score
   contradictions and labels without a source. It does not repair anything.
4. Run the experiment (see `phase3/pipeline/drift_experiment.py`):
   * `python -m phase3.pipeline.drift_experiment score --name exp1` (main venv)
   * `.venv-monitoring/bin/python -m phase3.pipeline.drift_experiment monitor --name exp1`
   * `python -m phase3.pipeline.drift_experiment analyse --name exp1`

Experiment predictions are written to `phase3/outputs/experiments/<name>/` only, never into the
production prediction log.
