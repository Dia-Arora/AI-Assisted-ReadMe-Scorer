# Round 2 summary

## 1. Files created or changed (commit a8025c0)
**New:** `src/lgbm.py` (optional LightGBM import), `src/analyze.py` (feature importance + error analysis),
`src/check_pipeline.py` (leakage/reproducibility checks), `scripts/fix_lightgbm_macos.sh`,
`tests/test_round2.py` (10 tests), and reports: `classification_comparison.csv`, `regression_comparison.csv`,
`final_test_results.csv`, `feature_importance_classification.csv`, `feature_importance_regression.csv`,
`structure_permutation_importance.csv`, `error_analysis_classification.csv`, `error_analysis_regression.csv`,
`error_analysis.md`, `pipeline_checks.json`, `figures/importance_classification.png`,
`figures/importance_regression.png`, `figures/importance_structure_permutation.png`.

**Changed:** `src/train.py` (LightGBM candidates, training time, simpler-model selection rule, richer MLflow
tags, per-task CSVs), `src/evaluate.py` (validation-vs-test CSV), `params.yaml` (lightgbm grid, selection
tolerances, `mlflow.round: 2`), `dvc.yaml` (new `analyze` and `check` stages, new deps/outs), `dvc.lock`,
`requirements.txt` (+ lightgbm), `README.md`, regenerated `models/selection.json`, `reports/model_comparison.csv`,
`reports/test_metrics.json`, `reports/figures/regression_test.png`.
Nothing was deleted; all Phase 1 tests and model comparisons are still there. The train/val/test split is unchanged.

## 2. Classification comparison (validation set, 139 READMEs; ✅ = selected)

| model                         | hyperparameters                   |   val accuracy |   val macro precision |   val macro recall |   val macro-F1 |   train time (s) |
|:------------------------------|:----------------------------------|---------------:|----------------------:|-------------------:|---------------:|-----------------:|
| majority_baseline             | strategy=most_frequent            |          0.576 |                 0.288 |              0.500 |          0.365 |            0.001 |
| tfidf_logreg                  | C=0.1                             |          0.777 |                 0.774 |              0.766 |          0.769 |            0.956 |
| tfidf_linear_svm              | C=0.1                             |          0.799 |                 0.797 |              0.787 |          0.791 |            0.965 |
| tfidf_structure_logreg        | C=0.1                             |          0.885 |                 0.882 |              0.882 |          0.882 |            1.175 |
| tfidf_logreg                  | C=1.0                             |          0.799 |                 0.797 |              0.787 |          0.791 |            0.971 |
| tfidf_linear_svm              | C=1.0                             |          0.784 |                 0.784 |              0.770 |          0.774 |            0.981 |
| **tfidf_structure_logreg** ✅ | C=1.0                             |          0.899 |                 0.899 |              0.895 |          0.896 |            1.194 |
| tfidf_logreg                  | C=10.0                            |          0.777 |                 0.778 |              0.762 |          0.766 |            0.985 |
| tfidf_linear_svm              | C=10.0                            |          0.813 |                 0.818 |              0.797 |          0.803 |            0.997 |
| tfidf_structure_logreg        | C=10.0                            |          0.892 |                 0.890 |              0.888 |          0.889 |            1.367 |
| tfidf_multinomial_nb          | alpha=0.1                         |          0.748 |                 0.764 |              0.721 |          0.726 |            0.953 |
| tfidf_multinomial_nb          | alpha=1.0                         |          0.662 |                 0.755 |              0.606 |          0.571 |            0.957 |
| structure_hist_gb             | learning_rate=0.05, max_iter=200  |          0.899 |                 0.899 |              0.895 |          0.896 |            0.661 |
| structure_hist_gb             | learning_rate=0.1, max_iter=200   |          0.899 |                 0.901 |              0.892 |          0.896 |            0.617 |
| structure_lightgbm            | num_leaves=7, learning_rate=0.05  |          0.892 |                 0.889 |              0.891 |          0.890 |            0.253 |
| structure_lightgbm            | num_leaves=7, learning_rate=0.1   |          0.878 |                 0.875 |              0.874 |          0.875 |            0.207 |
| structure_lightgbm            | num_leaves=15, learning_rate=0.05 |          0.885 |                 0.884 |              0.880 |          0.882 |            0.214 |
| structure_lightgbm            | num_leaves=15, learning_rate=0.1  |          0.885 |                 0.884 |              0.880 |          0.882 |            0.213 |
| tfidf_structure_lightgbm      | num_leaves=7, learning_rate=0.05  |          0.892 |                 0.890 |              0.888 |          0.889 |            2.421 |
| tfidf_structure_lightgbm      | num_leaves=7, learning_rate=0.1   |          0.892 |                 0.895 |              0.884 |          0.888 |            2.437 |


## 3. Regression comparison (validation set; ✅ = selected)

| model                           | hyperparameters                   |   val MAE |   val RMSE |   val R² |   train time (s) |
|:--------------------------------|:----------------------------------|----------:|-----------:|---------:|-----------------:|
| mean_baseline                   | strategy=mean                     |    17.114 |     21.020 |   -0.014 |            0.000 |
| tfidf_ridge                     | alpha=0.1                         |     8.933 |     11.635 |    0.689 |            0.993 |
| structure_ridge                 | alpha=0.1                         |     5.934 |      7.412 |    0.874 |            0.186 |
| tfidf_structure_ridge           | alpha=0.1                         |     5.446 |      6.903 |    0.891 |            1.259 |
| tfidf_ridge                     | alpha=1.0                         |     9.799 |     12.534 |    0.639 |            0.991 |
| structure_ridge                 | alpha=1.0                         |     5.942 |      7.416 |    0.874 |            0.184 |
| tfidf_structure_ridge           | alpha=1.0                         |     5.487 |      6.923 |    0.890 |            1.196 |
| tfidf_ridge                     | alpha=10.0                        |    13.568 |     16.784 |    0.354 |            0.996 |
| structure_ridge                 | alpha=10.0                        |     6.014 |      7.456 |    0.873 |            0.182 |
| tfidf_structure_ridge           | alpha=10.0                        |     5.859 |      7.298 |    0.878 |            1.188 |
| structure_hist_gb               | learning_rate=0.05, max_iter=200  |     4.379 |      5.525 |    0.930 |            0.573 |
| structure_hist_gb               | learning_rate=0.1, max_iter=200   |     4.464 |      5.682 |    0.926 |            0.613 |
| structure_lightgbm              | num_leaves=7, learning_rate=0.05  |     4.276 |      5.340 |    0.935 |            0.228 |
| structure_lightgbm              | num_leaves=7, learning_rate=0.1   |     4.675 |      5.831 |    0.922 |            0.207 |
| structure_lightgbm              | num_leaves=15, learning_rate=0.05 |     4.478 |      5.697 |    0.925 |            0.209 |
| structure_lightgbm              | num_leaves=15, learning_rate=0.1  |     4.790 |      6.078 |    0.915 |            0.212 |
| **tfidf_structure_lightgbm** ✅ | num_leaves=7, learning_rate=0.05  |     3.296 |      4.317 |    0.957 |            2.475 |
| tfidf_structure_lightgbm        | num_leaves=7, learning_rate=0.1   |     3.460 |      4.528 |    0.953 |            2.449 |

## 4. Selected models and why
Rule: best validation score (macro-F1 / MAE); any model within 0.01 macro-F1 or 0.1 MAE counts as a near-tie, and
the simplest family among near-ties wins.
- **Classification: TF-IDF + structure + Logistic Regression (C=1)**, val macro-F1 0.896. It tied exactly with
  structure HistGradientBoosting, and 5 other models (including 3 LightGBM at 0.888–0.890) were within 0.01.
  Logistic Regression is the simplest of these and fully interpretable. Same model as Phase 1.
- **Regression: TF-IDF + structure + LightGBM (num_leaves=7, lr=0.05, 300 trees)**, val MAE 3.30, clearly best
  (next 3.46; best structure-only 4.28), so no near-tie.

## 5. Final test metrics (141 READMEs)
| task | model | accuracy | macro P | macro R | macro-F1 | MAE | RMSE | R² |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| classification | TF-IDF + structure + LogReg | 0.901 | 0.901 | 0.900 | 0.900 | | | |
| regression | TF-IDF + structure + LightGBM | | | | | 4.18 | 5.81 | 0.940 |

Test confusion matrix (classifier): bad→bad 59, bad→good 8, good→bad 6, good→good 68.
Phase 1 regressor scored test MAE 4.92, so round 2 improved it by 0.74.

## 6. PyTest
`pytest` → **23 passed** (13 Phase 1 + 10 new), run after the final code changes.

## 7. dvc repro
**Succeeded.** `train` and `evaluate` ran under `dvc repro evaluate`; the full `dvc repro` then ran `analyze` and
`check` (10/10 checks passed) and skipped unchanged stages; `dvc status` = up to date; `dvc push` to the local
remote done (cache and remote in sync).

## 8. Remaining problems / manual steps
- LightGBM needs `libomp`. There is no Homebrew here and the Command Line Tools linker is broken
  (`unknown architecture arm64e.x1-macos`), so I used `scripts/fix_lightgbm_macos.sh`. Re-run it after any
  LightGBM reinstall. A cleaner long-term fix is to reinstall the Command Line Tools
  (`sudo rm -rf /Library/Developer/CommandLineTools && xcode-select --install`) and/or install Homebrew and run
  `brew install libomp`; both need your password.
- The test set has now been viewed in both rounds (never used for selection). Treat it as slightly less independent.
- `mlartifacts/` is now about 719 MB (64 MLflow runs, each saving its model). It is git-ignored; delete old runs in
  the MLflow UI if disk space matters.
- `reports/feature_importance_classification.csv` is about 2.2 MB (all 20,014 features) and is committed to Git.
- Nothing is pushed to GitHub yet (same steps as before).
