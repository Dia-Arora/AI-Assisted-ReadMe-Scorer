# Model card: Model A, README Quality Analyzer (Phase 3 edition)

This card extends the Phase 2 card (`phase2/app/registry/MODEL_CARD.md`, unchanged) with
what Phase 3 adds: monitoring, explanations, feedback, retraining and governance.

**Approval status: deployment CANDIDATE, NOT production-approved.** Registry: versions 1 of
`readme-quality-classifier` and `readme-quality-regressor`, alias `candidate`, tag
`production_approved=false` (checked 2026-12-02 by `python -m phase3.pipeline.governance status`).
Phase 3 changed none of this.

## Purpose
Give a quick, explainable estimate of how a README scores on this dataset's rule-based
README quality score, plus improvement suggestions. A hint for documentation review, not a
verdict on documentation quality.

## Model
| | Classifier | Regressor |
|---|---|---|
| Task | good (score ≥ 61) / bad | score 0-100 |
| Features | TF-IDF (1-2 grams, min_df 2, 20,000 features, sublinear tf) + 14 README structure features (log1p + standard scaling) | same |
| Algorithm | Logistic Regression, C = 1, class_weight = balanced, max_iter 2000 | LightGBM, 7 leaves, learning rate 0.05, 300 trees, seed 42, deterministic |
| Files | `models/classifier.joblib` (MD5 0ff78e3e…) | `models/regressor.joblib` (MD5 ef8e8df8…) |
| Threshold / band | 61 (train median, provisional); 56-66 shown as "borderline" | |

## Training data
933 cleaned READMEs from public GitHub repositories (`data/processed/`, DVC-tracked on DagsHub),
split by repository and near-duplicate group: train 653 / val 139 / test 141, seed 42.
Model A is fitted on **train only**. Labels come from the dataset's `readme_quality_score`,
which appears rule-generated and follows README length and structure.

## Evaluation (Phase 1, unchanged)
| Split | Classifier macro-F1 | Accuracy | Regressor MAE | RMSE | R² |
|---|---|---|---|---|---|
| Validation (139) | 0.8964 | 0.8993 | 3.2959 | – | – |
| Test (141) | **0.9003** | 0.9007 | **4.1762** | 5.8087 | 0.9399 |

Phase 3 re-checks: the test metrics reproduce exactly from the saved files, and retraining
with the same recipe and data reproduces the models **prediction for prediction**
(`python -m phase3.pipeline.retrain --purpose reproducibility_check`, candidate
`20261202T121906Z_reproducibility_check`, MLflow experiment `readme-quality-phase3-retraining`).

## What drives predictions (SHAP, validation split)
* Classifier: structure features carry **85 %** of the mean |SHAP| (top: number of code blocks,
  length in words, number of lines, number of headings, badges, installation section).
* Regressor: structure **59 %**, words/phrases **41 %** (top: code blocks, headings, links,
  length; words "usage", "license", "install"). Only 432 of 20,014 columns are ever used by
  the trees.
This confirms risk R1: the model mostly measures length and structure.

## Known limitations and risks
From the Phase 2 risk assessment (R1-R10), still open:
* **R1** the target is a rule-based score, never validated against human judgement (High).
* **R2** padding/filler raises the score by 7-10 points (High).
* **R5** classifier and regressor@61 disagree on ~10 % of READMEs (Medium).
* **R6** short well-written and non-English READMEs score low (Medium).
* **R7** 18 % of READMEs sit in the 56-66 band where labels flip (Medium).

Phase 3 additions:
* **M1** Monitoring inputs are the 14 structure features + 2 text summaries; individual TF-IDF
  words are not drift-monitored.
* **M2** The regressor's estimated MAE (NannyML DLE) underestimated the actual test MAE by
  ~0.8 points in the baseline check; treat it as a trend, not a measurement.
* **M3** Retraining-trigger thresholds are provisional; they have not been validated on drifted
  data (dataset not delivered yet).
* **M4** No human-validated labels exist yet, so actual production performance is unknown.

## Failure cases to expect
Very short but clear READMEs (low score), non-English READMEs (low score), long padded READMEs
(high score), README files that are mostly code or badges, and anything far from 2026-era
GitHub READMEs (vocabulary coverage drops).

## Monitoring in place (Phase 3)
* Application: Prometheus metrics at `/metrics`, Grafana dashboard "README Quality API", alert
  rules (API down, models not loaded, 5xx rate, slow predictions, logging failures).
* Model: NannyML drift (univariate + multivariate), CBPE/DLE estimated performance, actual
  performance only from human-validated feedback; Streamlit dashboard.
* Every prediction is recorded (no README text) with model version and code version.

## Promotion and rollback
See `phase3/governance/GOVERNANCE.md`. In short: a candidate must pass the comparison criteria
on the frozen test split, keep threshold 61 and band 56-66, be approved by a named person,
and only then can be registered under the `production` alias. Rollback moves the alias back
to the previous version; both actions are audited.
