# Model card: Model A (README Quality Analyzer)

**Status: final Phase 1 model, registered as a deployment CANDIDATE. Not approved for production.**

| registered model | what it predicts | pipeline | Phase 1 test result (141 READMEs) |
|---|---|---|---|
| `readme-quality-classifier` | good (score ≥ 61) / bad | TF-IDF (1–2 grams, 20k features) + README structure features + Logistic Regression (C=1, balanced) | macro-F1 0.9003, accuracy 0.9007 |
| `readme-quality-regressor` | quality score 0–100 | TF-IDF (1–2 grams, 20k features) + README structure features + LightGBM (7 leaves, lr 0.05, 300 trees) | MAE 4.1762, RMSE 5.8087, R² 0.9399 |

Validation (139 READMEs): classifier macro-F1 0.8964; regressor MAE 3.2959.
All numbers are copied from `reports/final_test_results.csv` (written by `src/evaluate.py`).
Nothing was recomputed or retrained for the registry.

**Which version is final?** The version that carries the alias **`candidate`** and the tag
`final_model=true`. Load it with `models:/readme-quality-classifier@candidate` and
`models:/readme-quality-regressor@candidate`. `phase2/app/registry/registry_summary.json`
lists the version numbers. Load with `mlflow.sklearn.load_model(...)` and pass a plain list of
README strings (the generic pyfunc wrapper passes a DataFrame, which the TF-IDF step rejects).

## Provenance
- Files: `models/classifier.joblib`, `models/regressor.joblib`, `models/selection.json`
  (MD5 in `phase2/model_checksums.json`, equal to `dvc.lock`; checked before registering).
- Data: 933 cleaned READMEs, grouped split train 653 / val 139 / test 141 (seed 42).
- Selection: validation only (`models/selection.json`); the test set was used once, in Phase 1.

## Intended use
Give a quick, explainable estimate of how a README scores on this dataset's rule-based
quality score, with warnings. Use it as a hint for documentation review, not as a verdict.

## What the score is (and is not)
The target `readme_quality_score` looks rule-generated and follows README length and
structure. Model A copies it well. **It has never been compared with human judgement of
documentation quality.**

## Known risks (from `phase2/reports/model_risk_assessment.md`)
| # | risk | severity |
|---|---|---|
| R1 | Score copies a rule-based label tied to length/structure; no human validation | High |
| R2 | Easy to game: padding or filler raises the score (+7 to +10 points) | High |
| R3 | Raw models crash on None/NaN/non-string input → always call through `phase2/src/safe_predict.py` | High without the wrapper |
| R4 | Empty or garbage text is scored silently (the wrapper rejects/warns) | Medium |
| R5 | Classifier and regressor (score ≥ 61) disagree on ~10% of validation READMEs | Medium |
| R6 | Short, well-written and non-English READMEs score low | Medium |
| R7 | 18% of validation READMEs score within 56–66, where labels flip easily | Medium |
| R8 | Very large inputs push the classifier to "good" (wrapper caps size at 1M chars) | Low |
| R9–R10 | Small group sizes; some analysis rules are our assumptions | Limitation |

## Threshold
61 (train-set median), **provisional**. Scores 56–66 are reported as "borderline".

## Before "production"
Settle the classifier/regressor disagreement (R5), collect a small human-rated set (R1/R6),
and monitor input length, borderline share, disagreement rate and rejected inputs.
