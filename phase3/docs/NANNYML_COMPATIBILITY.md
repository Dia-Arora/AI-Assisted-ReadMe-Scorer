# NannyML compatibility with Model A

Checked on 2026-12-02 with NannyML 0.13.1 in `.venv-monitoring` (Python 3.12, pandas 2.3.3,
numpy 2.5.4, scikit-learn 1.7.2).

## 1. Installation findings

| Finding | Consequence |
|---|---|
| `pip install nannyml` in the main venv would **downgrade LightGBM 4.7.0 → 4.5.0** | NannyML lives in its own venv (`.venv-monitoring`). It never loads Model A; it reads exported tables. Model A's runtime stays exactly as in Phase 1/2. |
| NannyML imports `statsmodels` but does not declare it | Added to `phase3/requirements-monitoring.txt`. |
| NannyML → FLAML → XGBoost, and NannyML's DLE uses LightGBM; both wheels need `libomp` on macOS (no Homebrew on this Mac) | Same fix as the Phase 1 LightGBM workaround: `sh phase3/scripts/fix_openmp_monitoring_macos.sh`. Not needed on Linux/Docker. |
| NannyML sends usage telemetry by default | Disabled in code (`NML_DISABLE_USAGE_LOGGING=1`). |

## 2. Which NannyML methods fit which model

| Model A part | What it exposes | NannyML method | Status |
|---|---|---|---|
| Classifier: Logistic Regression, binary (good = score ≥ 61) | `predict_proba`, and `predict` = `proba ≥ 0.5` (checked at run time) | **CBPE** (confidence-based performance estimation): estimated ROC AUC, F1 (class "good"), accuracy | Supported. Macro-F1 (the Phase 1 headline metric) is **not** a CBPE metric; CBPE's `f1` is the F1 of the "good" class. |
| Regressor: LightGBM on 20,014 columns | point prediction only | **DLE** (direct loss estimation): estimated MAE, RMSE | Supported with a limitation: DLE trains its own model on the monitored features + prediction. It cannot use the 20,000 TF-IDF columns, so it sees only the 14 structure features + `vocab_coverage` + `tfidf_nonzero`. |
| Inputs | 14 structure features (Phase 1 `src/features.py`), 20,000 TF-IDF columns | **Univariate drift** (KS for counts/ratios, chi2 for 0/1 features) and **multivariate drift** (PCA data-reconstruction error) on the 14 structure features + 2 text summaries | TF-IDF columns are not monitored one by one (too many, too sparse). `vocab_coverage` (share of tokens in Model A's vocabulary) and `tfidf_nonzero` summarise them. |
| Outputs | `prob_good`, `score`, `y_pred` | Univariate drift on the predictions | Supported. |
| Actual performance | labels | `PerformanceCalculator` | Only where labels exist. In production only **human-validated feedback** counts. |

Not used: NannyML's domain-classifier drift (adds a FLAML/LightGBM model per run; slow and
heavy for ~300-row references) and SHAP-based NannyML features (SHAP is handled separately).

## 3. Reference data

`python -m phase3.monitoring.reference` (main venv) scores the Phase 1 **val + test** splits
(280 READMEs) with Model A. These are the only labelled data Model A was not fitted on, which
CBPE and DLE need for calibration. Train data is not used as reference because the model's
probabilities and errors on its own training data are optimistic.

## 4. Threshold choice (measured, not assumed)

On **same-source data** (reference = val, analysis = test) NannyML's default thresholds
(mean ± 3 std over reference chunks) raised univariate alerts on **24 % to 78 %** of
feature-chunk checks, more as chunks grew, because a 139-row reference gives only 3-7
reference chunks to estimate the spread from.

Changed to: KS alert when the statistic exceeds the **two-sample KS critical value at
α = 0.01** for the real chunk and reference sizes (`monitoring.ks_alpha`), chi2 with
NannyML's built-in p < 0.05, Jensen-Shannon off by default. Remainder chunks are merged
into the previous chunk (`incomplete="append"`), so a 1-row last chunk can no longer alert.

## 5. Baseline validation run (real data, not production)

`.venv-monitoring/bin/python -m phase3.monitoring.nannyml_job baseline-validation`
(reference = val 139, analysis = test 141, chunk size 20, labels = dataset's rule-based score).

| Metric | NannyML **estimate** | **Actual** on the same rows |
|---|---|---|
| Classifier accuracy (CBPE) | 0.901 | 0.901 |
| Classifier F1, class "good" (CBPE) | 0.900 | 0.894 |
| Classifier ROC AUC (CBPE) | 0.960 | 0.965 |
| Regressor MAE (DLE) | 3.34 | 4.18 |
| Regressor RMSE (DLE) | 4.60 | 5.55 |
| Overall test macro-F1 / MAE (sklearn) | – | 0.9003 / 4.1762 (= Phase 1) |

Reading: CBPE tracks the classifier closely. DLE **underestimates** the regressor's error by
about 0.8 points here: the validation-set MAE it learned from (3.3) is lower than the test
MAE (4.2), and it cannot see the TF-IDF features. Treat DLE as a trend signal, not a number
to quote.

Drift in that run: 10 of 112 feature checks alerted, all in the **first and last** test
chunks. That is real: `test.csv` is in collection order, and the last-collected repositories
have much shorter READMEs (median 298 words vs 655 in val). The prediction distribution
(`prob_good`, `score`, `y_pred`) alerted in the same last chunk. So NannyML does detect a
genuine shift in real data, but it also shows that row order matters when chunking.

## 6. Limitations

* Thresholds for the retraining triggers are provisional until the drift dataset arrives.
* With fewer than `monitoring.min_analysis_rows` (80) logged predictions a run is recorded as
  `insufficient_data` and produces no numbers. A single README is never "drift".
* Estimated performance is never shown or stored as actual performance.
* `test.csv` has now been used for this monitoring validation as well as Phase 1 evaluation;
  it was not used to choose any model, threshold or hyperparameter here.
