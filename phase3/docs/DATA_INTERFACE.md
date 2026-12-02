# Data interface for the production / drift dataset

**Status: not connected.** A teammate is preparing the dataset. Nothing in Phase 3 generates,
fabricates or integrates data in its place. `phase3/config/production_dataset.yaml` has
`path: null`, and every component that needs the dataset stops with a clear
"not connected" message.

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
