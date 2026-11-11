# AI Assistant Technical Documentation System: Phase 1

Phase 1 of an MLOps project that reads a software project's `README.md` and predicts its
documentation quality. This phase covers the data and the experiments: cleaning, EDA,
feature engineering, baseline models, Git, DVC and MLflow.
(The API, frontend, Docker and monitoring are planned for later phases.)

> **New teammate? Start here.** Phase 2 (risk assessment, MLflow registry, FastAPI API,
> frontend, Docker, CI) is now done; see [`phase2/app/README.md`](phase2/app/README.md).
> Setup steps for a fresh Mac or Windows computer: [`TEAMMATE_SETUP.md`](TEAMMATE_SETUP.md).
> How the whole project works: [`TEAMMATE_HANDOVER.md`](TEAMMATE_HANDOVER.md).
> Data and models are on DagsHub (DVC remote `dagshub`); you need your own DagsHub access.

> **Important limitation.** The target is the dataset's `readme_quality_score`. It looks
> rule-generated: it is strongly tied to README length and structure (Spearman ρ ≈ 0.77–0.80
> with lines, headings, words and code blocks). Our models learn to **reproduce this score**.
> They do **not** measure human-perceived documentation quality, and nobody has
> validated them against human judgement.

## Dataset

Source: [GitHub Documentation Dataset (Kaggle, vanshkumar007)](https://www.kaggle.com/datasets/vanshkumar007/github-documentation-dataset).
The facts below come from `reports/data_inspection.txt`:

| file | rows | used for |
|---|---|---|
| `documentation.csv` | 2,900 (986 repositories, 14 file types) | README text (`content`), file type (`file_name`), target (`readme_quality_score`), repository id (`repo_full_name`) |
| `repositories.csv` | 1,210 | repository metadata (language, stars), used in EDA only |
| `summary_stats.csv` | 27 | per-language summary of `repositories.csv`; not used for modelling |

- Only the 944 `README.md` rows carry a quality score. All 1,956 other files (LICENSE,
  CONTRIBUTING.md, package.json, …) have a score of 0, so they are removed.
- No column has missing values in `documentation.csv`. One README is whitespace-only.
- 10 READMEs are duplicates, each one the same repository collected twice. No identical
  README appears under two different repositories.

### Cleaning (`src/clean_data.py` → `reports/cleaning_log.json`)

| step | rows left | removed | reason |
|---|---:|---:|---|
| raw documentation.csv | 2900 | 0 | |
| keep README files | 944 | 1956 | other file types are not READMEs and all score 0 |
| drop missing/empty text | 943 | 1 | whitespace-only README |
| drop invalid scores | 943 | 0 | missing or outside 0–100 |
| one README per repository | 933 | 10 | repository collected twice (latest copy kept) |
| drop exact duplicate text | 933 | 0 | would leak across splits |

The raw files are never modified. The cleaned data is saved to `data/processed/readmes_clean.csv`.

## Prediction target

The score is a near-continuous 0–95 value with 87 distinct values in the cleaned data
(mean 60.1, median 62), so we train **both**:

1. **Regression**: predict the score directly. This is the most faithful use of the label.
2. **Classification (good / bad)**: *good* means score ≥ the **median of the training set**,
   which is **61**. That produces a balanced top-half vs bottom-half split. It is a
   **relative** threshold chosen for convenience. It is **not** a validated standard
   for "good documentation". You can change it in `params.yaml`
   (`classification.threshold`).

## Architecture

```
data/raw/*.csv  (DVC tracked, never edited)
      │
      ▼
inspect_data.py ──► reports/data_inspection.txt
      │
clean_data.py ────► data/processed/readmes_clean.csv + reports/cleaning_log.json
      │
split_data.py ────► train.csv / val.csv / test.csv   (grouped by repo + near-duplicates)
      │
      ├─► eda.py ──► reports/eda_report.md + reports/figures/*.png
      ▼
train.py ─────────► 38 MLflow runs, models/classifier.joblib, models/regressor.joblib,
      │             models/selection.json, reports/*_comparison.csv   (uses train + val only)
      ├─► evaluate.py ──────► reports/test_metrics.json, final_test_results.csv,
      │                       confusion matrix   (test set, used once)
      ├─► analyze.py ───────► feature importance + error analysis   (validation set)
      └─► check_pipeline.py ► reports/pipeline_checks.json   (leakage + reproducibility)
```

`dvc.yaml` defines this pipeline, so `dvc repro` runs only the steps whose inputs changed.

## Leakage prevention

- **Splits:** 70/15/15 train/validation/test (653/139/141 READMEs), made with
  `GroupShuffleSplit`. A group is a repository, and READMEs that are near-identical
  (character 5-gram TF-IDF cosine ≥ 0.8, 32 such pairs) are merged into the same group.
  `reports/split_summary.json` confirms 0 repositories and 0 groups appear in more than
  one split.
- **Preprocessing:** TF-IDF and scaling live inside scikit-learn `Pipeline`s, so they are
  fitted on the training data only. The good/bad threshold also comes from training
  scores only.
- **Model selection:** uses validation metrics only (macro-F1 for classification, MAE for
  regression). `evaluate.py` then scores the two chosen models on the test set **once**.

## Features and models

- **Text:** TF-IDF of word 1–2-grams (min_df 2, max 20,000 features, sublinear tf).
- **Structure** (`src/features.py`): character, word and line counts, headings, code
  blocks, links, images, list items, table rows, badges, and whether the README has
  install/usage/license/contributing sections (all log-scaled).

| task | candidates (each hyperparameter value is a separate MLflow run) |
|---|---|
| classification (20 runs) | majority-class baseline; TF-IDF + Logistic Regression (C = 0.1/1/10); TF-IDF + Linear SVM (C = 0.1/1/10); TF-IDF + Multinomial NB (α = 0.1/1); TF-IDF + structure + Logistic Regression (C = 0.1/1/10); structure + HistGradientBoosting (lr = 0.05/0.1); **structure + LightGBM** (num_leaves = 7/15 × lr = 0.05/0.1); **TF-IDF + structure + LightGBM** (num_leaves = 7, lr = 0.05/0.1) |
| regression (18 runs) | mean baseline; TF-IDF + Ridge; structure + Ridge; TF-IDF + structure + Ridge (α = 0.1/1/10 each); structure + HistGradientBoosting (lr = 0.05/0.1); **structure + LightGBM** (4 settings, as above); **TF-IDF + structure + LightGBM** (2 settings) |

All LightGBM models use 300 trees, `min_child_samples=10`, one thread and
`deterministic=True` with seed 42, so results repeat exactly. The grid is deliberately
small: 6 LightGBM runs per task.

## Results (actual output of `dvc repro`)

All numbers in the two tables below are on the **validation set** (139 READMEs), which
is used for model selection. Test-set results come after them and are reported only for
the two selected models. Training time is wall-clock seconds on this MacBook Air (M-series)
and includes fitting the TF-IDF step. CSV files: `reports/classification_comparison.csv`,
`reports/regression_comparison.csv` (both also include training-set metrics) and
`reports/model_comparison.csv` (both tasks combined).

### Classification (good = score ≥ 61), validation set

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

### Regression (predict the 0–100 score), validation set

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

### How the final models were selected

The rule (`select_model` in `src/train.py`, tolerances in `params.yaml`) uses
**validation results only**:

1. Find the best validation score: highest macro-F1 for classification, lowest MAE for
   regression.
2. Treat every model within a small tolerance of the best as a near-tie
   (0.01 macro-F1, about 1–2 validation READMEs; 0.1 MAE points).
3. From the near-ties, take the simplest model family. Complexity ranks run from
   baseline, through Naive Bayes and Ridge on structure features, TF-IDF linear models,
   and TF-IDF + structure linear models, up to gradient boosting and LightGBM on
   TF-IDF + structure.

- **Classification → TF-IDF + structure + Logistic Regression (C=1).** It had the best
  validation macro-F1 (0.896), tied exactly with HistGradientBoosting (0.896). Five more
  models were within 0.01: HGB lr=0.1, LogReg C=10, and three LightGBM variants scoring
  0.888–0.890. Logistic Regression is the simplest model in that group: it is linear,
  trains in about a second, and its coefficients can be read directly. LightGBM did
  **not** beat it on validation.
- **Regression → TF-IDF + structure + LightGBM (num_leaves=7, lr=0.05).** It had the
  lowest validation MAE (3.30) by a clear margin. The next best was the other
  TF-IDF + structure LightGBM at 3.46, and the best structure-only model was LightGBM at
  4.28. Nothing was within 0.1, so the simpler-model rule did not apply. Adding the TF-IDF
  words cut validation MAE by about 1 point (23%) compared with structure-only LightGBM.

### Final test results (141 READMEs, untouched until after selection)

`reports/final_test_results.csv` puts validation and test results side by side:

| task | selected model | split | accuracy | macro precision | macro recall | macro-F1 | MAE | RMSE | R² |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| classification | TF-IDF + structure + LogReg (C=1) | validation | 0.899 | 0.899 | 0.895 | 0.896 | | | |
| classification | TF-IDF + structure + LogReg (C=1) | **test** | **0.901** | **0.901** | **0.900** | **0.900** | | | |
| regression | TF-IDF + structure + LightGBM | validation | | | | | 3.30 | 4.32 | 0.957 |
| regression | TF-IDF + structure + LightGBM | **test** | | | | | **4.18** | **5.81** | **0.940** |

Per-class test results for the classifier (`reports/classification_report.txt`):

| class | precision | recall | F1 | support |
|---|---:|---:|---:|---:|
| bad | 0.908 | 0.881 | 0.894 | 67 |
| good | 0.895 | 0.919 | 0.907 | 74 |

Test confusion matrix (`reports/figures/confusion_matrix.png`; rows = true, columns =
predicted): bad→bad 59, bad→good 8, good→bad 6, good→good 68.

Regression test MAE (4.18) is higher than validation MAE (3.30). With only about 140
READMEs per split, this gap is within normal split-to-split variation. It also shows
why the test set must stay untouched. For comparison, the Phase 1 regressor
(structure + HistGradientBoosting) scored test MAE 4.92, so round 2 improved it by
0.74 MAE.

**Honesty note on the test set:** Phase 1 also evaluated its selected models on this
same test set. The round-2 classifier is the same model as in Phase 1, so its test
numbers are identical. The test set was never used to choose anything, in either round.
Still, it has now been looked at twice, so treat the test numbers as slightly less
independent than a brand-new hold-out.

## Feature importance (`src/analyze.py`, validation set)

Files: `reports/feature_importance_classification.csv`,
`reports/feature_importance_regression.csv`,
`reports/structure_permutation_importance.csv` and the plots
`reports/figures/importance_*.png`.

Two methods are used:

- **Built-in importance.** Logistic-regression coefficients for the classifier (features
  are standardised, so their sizes are comparable) and LightGBM *gain* for the regressor.
- **Permutation importance** for the 14 structure features in both models. We shuffle one
  feature across the validation READMEs (10 repeats) and measure how much macro-F1 drops
  or MAE rises.

What we found:

- **Code blocks matter most for both models.** Shuffling `n_code_blocks` drops
  classifier macro-F1 by 0.17 and raises regressor MAE by 5.4 points. Next come
  `n_headings` (MAE +3.3), `n_links` (+2.4) and length (`n_chars` +1.4, `n_lines` +0.9).
  Section flags like license, usage and tables add almost nothing on top of the counts.
- **Regressor words:** the top TF-IDF words by gain are `usage`, `license`, `install`,
  `use`, `example`, `badge` and `contributing`. These look like the keywords a rule-based
  score checks for. This explains why TF-IDF + structure beats structure-only for
  regression: our section flags only look at heading text, while these words can appear
  anywhere in the README.
- **Classifier words are mostly topic words** (towards *good*: `terraform`, `weblate`,
  `apache`; towards *bad*: `github io`, `vue`, `gem`, `python`). These describe *what*
  the project is, not how well it is documented. They probably reflect which kinds of
  projects in this small dataset happen to score high, which is a form of overfitting.
  The text adds little to the classifier: structure-only HGB reaches the same validation
  macro-F1.
- `n_lines` has a *negative* coefficient while `n_words` is positive. Both measure length
  and are highly correlated, so the model splits the effect between them. Don't read
  either sign on its own.

## Error analysis (`reports/error_analysis.md`, validation set)

Rows are listed by dataset `id` only, with numeric features and no repository names or
README text (`reports/error_analysis_classification.csv`,
`reports/error_analysis_regression.csv`).

- **Classification errors are almost all borderline cases.** 13 of the 14 misclassified
  READMEs have a true score within 10 points of the threshold (61). The error rate is 23%
  for READMEs within ±10 of the threshold and 1% for those further away. Most errors are
  therefore an artefact of cutting a continuous score at 61, not a failure to read the
  README. Errors split 8 bad→good and 6 good→bad.
- **Regression is accurate overall.** Only 5 of 139 READMEs are off by 10 or more points,
  and every one of those is *under*-predicted. Typical patterns among the large errors:
  - No code blocks but a moderate score (4 of the 5). The model leans heavily on code
    blocks.
  - A mostly non-English README (42% non-ASCII characters). English TF-IDF words like
    "install" and "usage" are missing.
  - One huge list-style README (169k characters, 3.5k links) unlike most training data.
  - One README with code blocks but no headings.
- Per score range, regression MAE is 2.5–3.9. The model slightly under-predicts the top
  range (86–100), with mean signed error −2.3: tree models rarely predict values at the
  extremes.

## Pipeline checks (`src/check_pipeline.py` → `reports/pipeline_checks.json`)

The `check` stage runs on every `dvc repro` and fails the pipeline if any check fails.
All **10/10 checks passed**, so the original split was kept unchanged:

| check | result |
|---|---|
| a repository in more than one split | 0 in every pair |
| identical README text (ignoring case and spacing) in two splits | 0 |
| near-duplicates across splits (char 5-gram cosine ≥ 0.8) | 0. Highest cross-split similarity: train–val 0.76, train–test 0.67, val–test 0.58 |
| good/bad threshold equals the training median | yes (61) |
| TF-IDF inside each saved model matches a fit on training data only | yes, and it does *not* match a fit on train+val, so the check can tell the difference |
| same feature columns for train/val/test and the model | 20,014 columns everywhere (20,000 words + 14 structure features) |
| retraining twice with seed 42 gives identical predictions, equal to the saved model | yes, for both models |

## Model B: does repository metadata help? (`src/train_metadata.py`, `src/evaluate_metadata.py`)

Full generated report: [`reports/model_b_report.md`](reports/model_b_report.md).

**Question.** Model A only reads the README. Does adding facts about the repository
(from `repositories.csv`) improve the predictions?

**Join.** `documentation.repo_full_name` = `repositories.full_name` (left join onto the
existing train/val/test rows; `file_size` comes from `documentation.csv` by document id).
All 933 READMEs matched, `full_name` has no duplicates, and every split has the same row
count before and after the join, so Model A and Model B are compared on exactly the same
READMEs (`reports/metadata_join_checks.json`). The join is checked with
`validate="many_to_one"` and fails loudly if a repository appears twice.

**Controlled experiments.** Same split, same good/bad threshold (61), and Model A's own
algorithm and hyperparameters: LogReg C=1 for good/bad, LightGBM (7 leaves, lr 0.05,
300 trees) for the score. Only the input features change, one metadata column at a time:

| feature | preprocessing | notes |
|---|---|---|
| `file_size` | log1p + standardise | almost the same as the README length (`n_chars`), so it overlaps Model A's inputs |
| `stars`, `forks` | log1p + standardise | heavy-tailed counts |
| `license`, `language` | one-hot, categories with < 5 training rows merged, unseen ones ignored | missing → `missing` |
| `archived` | skipped | False for every README, so it carries no information |

Identifiers (`id`, `repo_full_name`, `full_name`, `repo_url`, ...), dates, free text and
`readme_quality_score` are never model inputs (`metadata.check_no_forbidden`). All
preprocessing is fitted on the training split only. Combinations are tried only for
features that improved validation on their own. Only one feature per task did, so no
combinations were run.

**Validation results**

| experiment | val macro-F1 | val accuracy | | val MAE | val RMSE | val R² |
|---|---|---|---|---|---|---|
| Model A | 0.8964 | 0.8993 | | 3.2959 | 4.3166 | 0.9572 |
| + file_size | 0.8964 | 0.8993 | | 3.2959 | 4.3166 | 0.9572 |
| + stars | **0.9036** | 0.9065 | | 3.3539 | 4.3832 | 0.9559 |
| + forks | 0.8964 | 0.8993 | | 3.2959 | 4.3166 | 0.9572 |
| + license | 0.8751 | 0.8777 | | 3.2959 | 4.3166 | 0.9572 |
| + language | 0.8898 | 0.8921 | | **3.2900** | 4.3134 | 0.9573 |

**Selected Model B** (validation only, same rule as Model A: the best result, with fewer
metadata columns preferred within 0.01 F1 / 0.1 MAE):
classification = Model A + `stars`, regression = Model A + `language`. Both gains
(+0.0072 F1 and −0.0059 MAE) are **smaller than the selection tolerance**, so they are
not counted as real improvements.

**Test set (used once, after selection)**

| task | model | accuracy | macro-F1 | MAE | RMSE | R² |
|---|---|---|---|---|---|---|
| classification | Model A | 0.9007 | 0.9003 | | | |
| classification | Model B (+stars) | 0.9007 | 0.9003 | | | |
| regression | Model A | | | 4.1762 | 5.8087 | 0.9399 |
| regression | Model B (+language) | | | 4.1749 | 5.8149 | 0.9398 |

**Conclusion.** Repository metadata does **not** meaningfully improve README quality
prediction on this data. Model B's classifier makes the same test predictions as Model A.
Its regressor is within 0.002 MAE of Model A. Model A stays the recommended model. This
fits the data: the score is rule-generated from the README itself, so information about
the repository adds little.

**Feature importance.** Permutation importance on the validation set, at the input-column
level (`reports/model_b_importance.csv`, `reports/figures/model_b_importance.png`).
Shuffling the README `content` costs 0.387 macro-F1 and 19.8 MAE points. Shuffling `stars`
costs 0.007 ± 0.005 F1. Shuffling `language` *lowers* MAE by 0.0015, which means the model
does not use it. The models' own weights agree (`reports/model_b_weights.csv`): `stars` has
a standardised coefficient of −0.09, against 2.17 for `n_code_blocks`. `language_Python` has
a LightGBM gain of 14, against about 900,000 for `n_headings`. Limitations: there are only
139 validation READMEs, correlated inputs share credit, and importance shows what the model
uses, not what causes quality.

## Extra README features: do they help? (`src/train_readme_features.py`, `src/evaluate_readme_features.py`)

Full generated report: [`reports/readme_features_report.md`](reports/readme_features_report.md).

This round uses `documentation.csv` only (no repository metadata). Model A already has 14
structure features (length, headings, code blocks, links, images, lists, table rows, a badge
flag and four section flags), so only features it does **not** compute were added, in seven
small groups defined in `src/readme_features.py`: `file_size`, paragraphs, link types
(external / in-repo / anchor / empty / bare URL), sections (examples, table of contents),
badge and table counts, readability (sentence and word length, Flesch score) and formatting
(inline code, heading depth, title, code share, non-ASCII share). Broken links cannot be
checked reliably offline, so only empty or placeholder links are counted. `file_size` has a
rank correlation of 1.00 with `n_chars`, so it was expected to add nothing.

Each group was added to Model A on its own, with Model A's algorithm, hyperparameters, split
and seed. Combinations were tried only for groups that helped alone. Selection used
validation only, with the same tolerances as before (0.01 macro-F1, 0.1 MAE).

| task | Model A (validation) | best new group (validation) | gain | meaningful? |
|---|---|---|---|---|
| classification (macro-F1) | 0.8964 | +paragraphs 0.8969 | +0.0005 | no |
| regression (MAE) | 3.2959 | +readability 3.2533 | −0.043 | no (best combo, readability+formatting, 3.2416) |

Six of seven groups made classification the same or worse, and five made regression
worse or no better. **Model A stays the recommended model for both tasks.** On the test set,
used once after selection, Model A scored macro-F1 0.9003 and MAE 4.176. The best candidates
scored 0.8861 (+paragraphs) and 4.112 (+readability), which is in line with validation noise.

**Feature importance.** Permutation importance of each structure and new column on the
validation set (`reports/readme_feature_importance.csv`,
`reports/figures/readme_feature_importance.png`). The new columns are near zero: paragraph
features cost about 0.008 F1 when shuffled (± 0.008–0.009), and readability features cost
under 0.01 MAE. Model A's own `n_code_blocks` costs 0.16 F1 and 5.4 MAE points. This fits a
rule-based score built on structure counts that Model A already has.

While writing the tests, two counting bugs turned up and were fixed: one badge was counted
twice, and image URLs were counted as bare URLs. The first run is kept in MLflow with the
tag `superseded`. The selections and test numbers were the same before and after the fix.

## Repository metadata, fuller experiment (`src/train_repo_metadata.py`, `src/evaluate_repo_metadata.py`)

Full generated report: [`reports/repository_metadata_report.md`](reports/repository_metadata_report.md).

This extends Model B with the same join (`repo_full_name == full_name`, 0 unmatched and 0
duplicated README rows in every split) and the same split, seed, algorithm and
hyperparameters as Model A. Tested one at a time: `stars`, `forks`, `language`, `license`,
plus four derived features, `repo_age_days`, `days_since_update`, `n_topics` and
`has_description`. `archived` and `has_readme` have one value in training, so they were
skipped. `file_size` was left out because it duplicates README length. Combinations tried:
stars + forks, language + license, age + activity, topics + description + licence, the
features that helped alone, and all metadata together (15 classification and 14 regression
metadata experiments).

| task | Model A (validation) | best candidate (validation) | gain | passes tolerance? |
|---|---|---|---|---|
| classification (macro-F1) | 0.8964 | +stars 0.9036 | +0.0072 | no (tolerance 0.01) |
| regression (MAE) | 3.2959 | +repo_age_days 3.2829 | −0.013 | no (tolerance 0.1) |

**Model A stays the recommended model for both tasks.** On the test set, used once after
selection, +stars gives the same macro-F1 as Model A (0.9003), and +repo_age_days gives MAE
4.178 against Model A's 4.176. All metadata together is worse on validation (macro-F1
0.8756, MAE 3.329). Permutation importance by feature group shows README structure carries
almost all the signal (about 0.36–0.39 F1 and 16 MAE points when shuffled); shuffling all
metadata at once changes macro-F1 by −0.012 ± 0.014 and MAE by −0.001 ± 0.006. The
single-feature results for stars, forks, licence and language match Model B exactly. No
feature tracks the target closely (largest |Spearman ρ| on training is 0.25, for `n_topics`).

## GitHub file inventory pilot (`src/github_inventory.py`)

A data-collection feasibility test only: can we get each repository's file and folder
paths from GitHub, so README references (links, images) can later be checked against
real files? Nothing here touches Model A, the DVC pipeline or MLflow, and `data/raw/`
is only read.

How it works, per repository (two unauthenticated REST calls, no clone, no code run):

1. `GET /repos/{owner}/{repo}` to resolve the default branch (and follow renames).
2. `GET /repos/{owner}/{repo}/git/trees/{branch}?recursive=1`
   ([Git Trees API](https://docs.github.com/en/rest/git/trees)) for every path.

Selection: 20 repositories, a seeded sample (seed 42) of those whose `repo_url` is a
valid `https://github.com/<owner>/<repo>` matching `full_name` and that have a README in
`documentation.csv`. Failures are recorded, not dropped: 404 (deleted or private),
403/451 (blocked), 409 (empty repo), network errors and 5xx (one retry), truncated trees
(GitHub caps recursive trees at 100,000 entries / 7 MB; the partial rows are kept and
flagged). On a rate limit the run stops at once and the rest are marked
`skipped_rate_limited`; there is no retry loop.

Outputs (`data/github_pilot/`, tracked in Git, not DVC):

- `repository_file_inventory.csv`: one row per path (`repo_id`, `repo_full_name`,
  `repo_url`, `default_branch`, `path`, `file_type` file/directory/submodule,
  `file_extension`, `size_bytes`, `fetch_status`, `tree_truncated`, `http_status`,
  `error`, `collected_at`). Joins to the README data on `repo_full_name` / `repo_id`.
- `repository_fetch_summary.csv`, `readme_reference_matches.csv`, `fetch_run.json`.
- Report: `reports/github_inventory_pilot.md`.

Pilot result (2026-10-22, unauthenticated): 20 attempted, 20 fetched, 0 failed,
0 truncated, 40 API calls, 13,385 paths (11,343 files, 2,042 directories). Of 239
in-repo README references, 230 matched a collected path and 9 did not (e.g. a missing
`LICENSE`, a moved logo, GitHub web routes like `issues/new`). The READMEs date from
2026-06-27 and the trees from 2026-10-22, so a miss may just mean the file moved; this
is not an accuracy score. A separate live check confirmed the failure paths: a
nonexistent repo returned `not_found` (404) and `chromium/chromium` returned
`truncated` with 57,010 of its paths.

Reproduce:

```bash
python src/github_inventory.py                   # 20-repo pilot (~40 API calls)
python src/github_inventory.py --n 5             # smaller run
GITHUB_TOKEN=... python src/github_inventory.py  # optional: 5,000 calls/hour instead of 60
python src/github_inventory.py --references-only # redo the README check, no API calls
pytest tests/test_github_inventory.py            # offline tests (fake API)
```

Re-running overwrites the outputs, and the file lists will differ as the repositories change.

## Full file inventory and README file references (`src/github_inventory_full.py`, `src/readme_references.py`)

The pilot extended to every repository, plus a checker that asks whether the files a
README links to exist. Data collection and feature preparation only: no model was
retrained, Model A is unchanged, and nothing was added to DVC or MLflow. Full write-up:
`reports/github_inventory_full_report.md`.

- **Collection (2026-10-22, with a token):** 1,210 eligible repositories, 1,200 complete
  trees, 9 truncated by GitHub (e.g. `torvalds/linux`, `rust-lang/rust`; paths kept but
  incomplete), 1 failed (`GrowingGit/GitHub-Chinese-Top-Charts`, 404), 3,236,546 paths,
  about 2,400 API calls. It is resumable (one cached file per repository), never fetches a
  repository twice, sleeps until GitHub's reset when the quota runs out, and retries
  network errors a bounded number of times.
- **Checker:** 59,549 links in 944 READMEs, of which 11,808 point at files in the same
  repository (relative paths, `/rooted` paths, or github.com / raw URLs to this repo).
  External links, anchors, GitHub web pages and empty links are recorded but not checked.
  Result: 11,392 found, 303 not_found, 113 uncheckable (mostly links to another
  branch or tag). A random 60 were re-checked on github.com and all 60 agreed.
- **Features** (`data/github_inventory/readme_file_reference_features.csv`, one row per
  README `id`): `n_internal_file_refs`, `n_file_refs_found`, `n_file_refs_not_found`,
  `n_file_refs_uncheckable`, `file_reference_match_rate` = found / (found + not_found),
  missing when nothing is checkable (265 of 944 READMEs). `id` and `repo_full_name` are
  join keys, never model inputs.
- **This is not README accuracy.** It only checks that linked paths exist today. The
  README text is from 2026-06-27, so a `not_found` may just mean the file moved.

```bash
GITHUB_TOKEN=... python src/github_inventory_full.py   # resumable; without a token ~20 h
python src/github_inventory_full.py --build-only       # rebuild CSVs from the cache, no API
python src/readme_references.py --verify 30            # checker + features (+ github.com spot-check)
python src/github_inventory_report.py                  # reports/github_inventory_full_report.md
pytest tests/test_github_inventory_full.py tests/test_readme_references.py
```

The 650 MB full inventory CSV and the per-repository cache (`data/github_inventory/trees/`)
are git-ignored; everything else in `data/github_inventory/` is committed.

## README Accuracy Checker (`src/readme_accuracy.py`)

A rule-based check of whether a README's **verifiable** statements match the files in its
repository. It is separate from the Quality Score: Model A is only loaded to show its
score next to the accuracy result. It is never retrained or changed, and the two scores are
never combined. No new model is trained, because there is no labelled accuracy dataset.

```bash
python src/readme_accuracy.py https://github.com/OWNER/REPO
python src/readme_accuracy.py path/to/repo.zip --json result.json   # --no-quality skips Model A
```

From Python: `check_repository(source)` returns a dict with `quality`, `accuracy`, every
claim, and the limitations.

- **Checks:** file references (reusing `readme_references.py`), dependencies (install
  commands and Requirements lists vs `requirements*.txt`, `pyproject.toml`, `setup.py/.cfg`,
  `Pipfile`, `environment.yml`, `package.json`, `Cargo.toml`, `go.mod`, `Gemfile`,
  `composer.json`), installation commands vs the setup files they need, code examples
  (scripts, npm scripts, make targets, Python modules and imported names), and project
  details (languages, frameworks and tools vs files and manifests).
- **Statuses:** each claim is *verified*, *mismatch* or *unverified*. Missing evidence
  always gives *unverified*, never *mismatch*.
- **Score:** `100 × verified / (verified + mismatch)`. Unverified claims do not count
  either way. If nothing could be checked, the score is "not available", not 0. Fewer than
  3 checkable claims is flagged as low evidence.
- **Safety:** nothing from the repository is executed. GitHub input uses the API (the
  file tree plus at most 60 small files), and `GITHUB_TOKEN` is used only if it is already
  set. ZIP input is read in memory with size and entry limits, and unsafe paths are skipped.
- **Limitations:** most prose cannot be verified. Commands are not run. Only root-level
  setup files are parsed, and `setup.py` is read as text. Technology mentions are matched
  by name with heuristic phrase rules. Links are checked against the default branch only.
  See [reports/readme_accuracy_report.md](reports/readme_accuracy_report.md).

## Experiment: file-reference match rate as a model input (`experiments/file_references/`)

Model A plus `file_reference_match_rate` (with and without the reference counts), on
Model A's split, seed, algorithm and hyperparameters. The results are logged to the MLflow
experiment `readme-quality-file-references`. The feature made no difference on test.
Classification macro-F1 stayed at 0.9003, and the regressor never used the feature, so its
MAE stayed at 4.1762. On validation the classifier lost 0.0076 macro-F1. **The feature is
rejected and Model A stays the recommended model.** The README text (2026-06-27) and the
repository file lists (2026-10-22) are four months apart, which adds noise. Details:
`experiments/file_references/REPORT.md`.

## Installation

Tested on macOS (Apple Silicon) with Python 3.12.

```bash
cd ~/Documents/mlops
python3.12 -m venv .venv            # or: uv venv --python 3.12 .venv
source .venv/bin/activate
pip install -r requirements.txt     # or: uv pip install -r requirements.txt
sh scripts/fix_lightgbm_macos.sh    # macOS only, see below
```

**LightGBM on macOS.** The LightGBM wheel needs the OpenMP library `libomp`, which
normally comes from Homebrew (`brew install libomp`). This Mac has no Homebrew, and
building LightGBM from source failed because the Xcode Command Line Tools linker is
broken here (`unknown architecture arm64e.x1-macos`). `scripts/fix_lightgbm_macos.sh`
works around this: it points LightGBM at the copy of `libomp` that scikit-learn already
ships inside the venv (one `install_name_tool -add_rpath` plus an ad-hoc `codesign`).
Re-run it after any reinstall of LightGBM. If LightGBM still cannot load, `train.py`
skips the LightGBM candidates, records the reason in the MLflow tag `lightgbm_status`,
and the rest of the pipeline still runs.

## Running the pipeline

All at once (recommended; reruns only what changed):

```bash
dvc repro
```

Or one step at a time:

```bash
python src/inspect_data.py
python src/clean_data.py
python src/split_data.py
python src/eda.py
python src/train.py
python src/evaluate.py
python src/analyze.py          # feature importance + error analysis
python src/check_pipeline.py   # leakage / reproducibility checks
python src/train_metadata.py    # Model B: metadata experiments (validation)
python src/evaluate_metadata.py # Model A vs Model B on the test set
python src/train_readme_features.py    # extra README features (validation)
python src/evaluate_readme_features.py # Model A vs best extra-feature model on test
python src/train_repo_metadata.py      # repository metadata, fuller experiment (validation)
python src/evaluate_repo_metadata.py   # Model A vs best metadata candidate on test
```

Tests:

```bash
pytest
```

To experiment, edit `params.yaml` (threshold, split sizes, TF-IDF settings, LightGBM grid,
selection tolerances) and run
`dvc repro`. `dvc params diff` and `dvc metrics diff` show what changed.

## MLflow

Runs are stored locally, so no server is needed:

- run metadata → `mlflow.db` (SQLite)
- artifacts (models, plots) → `mlartifacts/`
- experiment name: **`readme-quality-phase1`**

Each run logs:

- the algorithm and its hyperparameters;
- train and validation metrics, and `train_time_seconds`;
- the fitted pipeline as an MLflow model;
- tags for the task, good/bad threshold, the split (method, seed, near-duplicate
  threshold, train/val/test sizes), MD5 hashes of the raw and split data files (the data
  version), `complexity_rank`, `lightgbm_status` and `experiment_round`;
- `selected=true` on the two chosen runs (`false` on all others). Those two runs also
  carry `test_*` metrics and the test plots.

The experiment holds 64 runs: 26 from Phase 1 (no `experiment_round` tag) and 38 from
round 2 (`experiment_round=2`). Filter in the UI with
`tags.experiment_round = "2" and tags.selected = "true"`.

Model B runs go to a **separate experiment, `readme-quality-model-b`**, so the Model A
records above are untouched. Each run has the tags `experiment` (e.g. `model_a+stars`),
`metadata_features`, `selected`, `improves_over_model_a` (on the selected runs) and the same
data-version hashes. The selected Model B runs also carry `test_*` metrics. The `model_a`
run in that experiment is Model A refitted by the same code; its validation score matches
the original record exactly (`matches_model_a_record` in `reports/metadata_experiments.csv`).

Extra-README-feature runs go to their own experiment, **`readme-quality-readme-features`**,
with the tags `experiment`, `feature_groups`, `selected` and `improves_over_model_a`.

The fuller repository metadata runs go to **`readme-quality-repository-metadata`**, with the
tags `experiment`, `metadata_features`, `selected` and `improves_over_model_a`.

View the runs:

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000
# then open http://127.0.0.1:5000
```

Both `mlflow.db` and `mlartifacts/` (several hundred MB) are git-ignored. Running `dvc repro`
on a fresh clone recreates them by retraining. Note that re-running `train.py` by hand
adds a new set of runs; it does not overwrite the old ones.

## Git + DVC

- **Git** stores the code, `params.yaml`, `dvc.yaml`, `dvc.lock`, the small reports and
  figures, and the small `.dvc` pointer files.
- **DVC** stores the large files (`data/raw/`, `data/processed/`, `models/*.joblib`) in
  its cache and in a remote. Git only stores their hashes (`data/raw.dvc`, `dvc.lock`).
  Checking out an old Git commit and running `dvc checkout` restores the exact data and
  models that went with it.
- The default remote is **DagsHub** (`dagshub` =
  https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer.dvc, private). A second remote,
  `localremote` (`~/dvc-storage/mlops`), is a backup on the original developer's Mac only.

Get the data on a fresh clone (you need DagsHub access; full steps in `TEAMMATE_SETUP.md`):

```bash
dvc remote modify dagshub --local user <your-dagshub-username>
dvc remote modify dagshub --local password <your-dagshub-token>   # saved in the git-ignored .dvc/config.local
dvc pull           # downloads data/raw, data/processed and models from the remote
```

Do not run `dvc repro` on a fresh clone unless you mean to: it can retrain models.

To use cloud storage later: `dvc remote add -d myremote s3://bucket/path` (or `gdrive://…`),
then `dvc push`.

## Project structure

```
data/raw/            original CSVs (DVC)          data/processed/   cleaned data + splits (DVC)
src/common.py        shared helpers               src/features.py   README structure features
src/inspect_data.py  step 1                       src/clean_data.py step 2
src/split_data.py    train/val/test split         src/eda.py        EDA plots + report
src/train.py         train + MLflow + selection   src/evaluate.py   test-set evaluation
src/lgbm.py          optional LightGBM import     src/analyze.py    importance + errors
src/check_pipeline.py leakage/repro checks         scripts/          LightGBM macOS fix
src/metadata.py      Model B join + preprocessing src/train_metadata.py / evaluate_metadata.py  Model B
src/readme_features.py extra README features    src/train_readme_features.py / evaluate_readme_features.py
src/repo_metadata.py derived metadata + checks    src/train_repo_metadata.py / evaluate_repo_metadata.py
src/github_inventory.py GitHub file-tree pilot     data/github_pilot/  its outputs (Git, not DVC)
src/github_inventory_full.py full inventory     src/readme_references.py  README file-reference checker
src/github_inventory_report.py full report     data/github_inventory/  full outputs (large files git-ignored)
src/readme_accuracy.py README Accuracy Checker (rule-based, separate from the Quality Score)
models/              chosen models (DVC) + selection.json
reports/             inspection, EDA, comparison, test metrics, figures/
tests/               pytest tests (192)                notebooks/        (empty, for ad-hoc exploration)
params.yaml          all settings                 dvc.yaml/dvc.lock pipeline definition / state
```

I added `split_data.py` and `features.py` to the suggested layout. They keep splitting and
feature logic in one place, so training, EDA and the tests all reuse them.

## Known limitations

- **The label is probably rule-generated**, so the models reproduce those rules and not
  human judgement. High scores here do not prove the models capture real documentation
  quality.
- **The good/bad threshold (61) is the training median**, not a validated standard.
  READMEs near 61 are effectively coin-flips in their labelling.
- **The dataset is small:** 933 READMEs, 141 in the test set, so test metrics have
  roughly ±5 percentage points of sampling noise.
- **The data is skewed toward popular repositories** (every repository has at least 199 stars). Results may
  not transfer to small or private projects.
- Only `README.md` files exist in the data, so no other README formats (`.rst`, `.txt`)
  were seen in training.
- READMEs are written in several languages. TF-IDF treats each language's words
  separately; the structure features are language-independent. Non-English READMEs
  appear among the largest regression errors.
- The classifier's top words are topic words (e.g. `terraform`, `vue`) rather than
  documentation words, so it may judge READMEs partly by project type.
- Training times come from a single run on one laptop and will vary a little between runs.
- LightGBM on this Mac depends on the `libomp` workaround described under Installation.
- Model B: repository metadata is a snapshot taken on one day (2026-06-27), and every
  repository has at least 199 stars. Stars and forks may matter more for small projects
  that are not in this data. Validation gains of under 0.01 F1 or 0.1 MAE come down to one
  or two READMEs out of 139, which is why they are not counted as improvements.

## Future improvements

- Validate the score against human ratings for a sample of READMEs. Without this, no
  model here can claim to measure real documentation quality.
- Use cross-validation (grouped by repository) on train+val for selection, which is more
  stable than one 139-README validation set.
- Add language detection and either filter to English or use language-independent
  features.
- Detect sections from body keywords as well as headings (the regressor's top words
  suggest the rule does this).
- Drop topic-specific words (stricter `min_df` or a domain stop-list) to make the
  classifier less dependent on project type.
- Predict the score and derive good/bad from it, which avoids training a separate
  classifier on a hard cut at 61.
