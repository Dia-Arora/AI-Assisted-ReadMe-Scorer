# AI Assistant Technical Documentation System: Phase 1

Phase 1 of an MLOps project that reads a software project's `README.md` and predicts its
documentation quality. This phase covers the data and the experiments: cleaning, EDA,
feature engineering, baseline models, Git, DVC and MLflow.
(The API, frontend, Docker and monitoring are planned for later phases.)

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
train.py ─────────► 26 MLflow runs, models/classifier.joblib, models/regressor.joblib,
      │             models/selection.json, reports/model_comparison.csv   (uses train + val only)
      ▼
evaluate.py ──────► reports/test_metrics.json, confusion matrix   (test set, used once)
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
| classification | majority-class baseline; TF-IDF + Logistic Regression (C = 0.1/1/10); TF-IDF + Linear SVM (C = 0.1/1/10); TF-IDF + Multinomial NB (α = 0.1/1); TF-IDF + structure + Logistic Regression (C = 0.1/1/10); structure + HistGradientBoosting (lr = 0.05/0.1) |
| regression | mean baseline; TF-IDF + Ridge; structure + Ridge; TF-IDF + structure + Ridge (α = 0.1/1/10 each); structure + HistGradientBoosting (lr = 0.05/0.1) |

## Results (actual output of `dvc repro`)

Full table: `reports/model_comparison.csv`.

**Classification, validation set (best of each family):**

| model | val accuracy | val macro-F1 |
|---|---:|---:|
| majority baseline | 0.576 | 0.365 |
| TF-IDF + Multinomial NB (α=0.1) | 0.748 | 0.726 |
| TF-IDF + Logistic Regression (C=1) | 0.799 | 0.791 |
| TF-IDF + Linear SVM (C=10) | 0.813 | 0.803 |
| structure + HistGradientBoosting (lr=0.05) | 0.899 | 0.896 |
| **TF-IDF + structure + Logistic Regression (C=1)** ← selected | 0.899 | 0.896 |

The selected model and the gradient-boosting model tie on validation macro-F1. The tie
goes to the candidate trained first, which is the simpler linear model.

**Regression, validation set (best of each family):**

| model | val MAE | val RMSE | val R² |
|---|---:|---:|---:|
| mean baseline | 17.11 | 21.02 | −0.01 |
| TF-IDF + Ridge (α=0.1) | 8.93 | 11.63 | 0.689 |
| structure + Ridge (α=0.1) | 5.93 | 7.41 | 0.874 |
| TF-IDF + structure + Ridge (α=0.1) | 5.45 | 6.90 | 0.891 |
| **structure + HistGradientBoosting (lr=0.05)** ← selected | 4.38 | 5.52 | 0.930 |

**Test set (141 READMEs, evaluated once):**

| task | model | results |
|---|---|---|
| classification | TF-IDF + structure + LogReg | accuracy 0.901, macro precision 0.901, macro recall 0.900, **macro-F1 0.900** |
| regression | structure + HistGradientBoosting | **MAE 4.92**, RMSE 6.60, R² 0.922 |

Per-class test results (`reports/classification_report.txt`):

| class | precision | recall | F1 | support |
|---|---:|---:|---:|---:|
| bad | 0.908 | 0.881 | 0.894 | 67 |
| good | 0.895 | 0.919 | 0.907 | 74 |

Confusion matrix (rows = true, columns = predicted): bad→bad 59, bad→good 8, good→bad 6, good→good 68.

Structure features alone get close to the best text models, which again suggests the
target follows rules about structure.

## Installation

Tested on macOS (Apple Silicon) with Python 3.12.

```bash
cd ~/Documents/mlops
python3.12 -m venv .venv            # or: uv venv --python 3.12 .venv
source .venv/bin/activate
pip install -r requirements.txt     # or: uv pip install -r requirements.txt
```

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
```

Tests:

```bash
pytest
```

To experiment, edit `params.yaml` (threshold, split sizes, TF-IDF settings) and run
`dvc repro`. `dvc params diff` and `dvc metrics diff` show what changed.

## MLflow

Runs are stored locally, so no server is needed:

- run metadata → `mlflow.db` (SQLite)
- artifacts (models, plots) → `mlartifacts/`
- experiment name: **`readme-quality-phase1`**

Each run logs: algorithm and hyperparameters; train and validation metrics; the fitted
pipeline as an MLflow model; and tags for task, good/bad threshold, row counts and MD5
hashes of the raw and split data files (the data version). The two selected runs are
tagged `selected=true` and also carry `test_*` metrics and the test plots.

View the runs:

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000
# then open http://127.0.0.1:5000
```

Both `mlflow.db` and `mlartifacts/` (about 315 MB) are git-ignored. Running `dvc repro`
on a fresh clone recreates them by retraining. Note that re-running `train.py` by hand
adds a new set of runs; it does not overwrite the old ones.

## Git + DVC

- **Git** stores the code, `params.yaml`, `dvc.yaml`, `dvc.lock`, the small reports and
  figures, and the small `.dvc` pointer files.
- **DVC** stores the large files (`data/raw/`, `data/processed/`, `models/*.joblib`) in
  its cache and in a remote. Git only stores their hashes (`data/raw.dvc`, `dvc.lock`).
  Checking out an old Git commit and running `dvc checkout` restores the exact data and
  models that went with it.
- The remote is a **local folder**: `~/dvc-storage/mlops` (no cloud account needed).

Get the data on a fresh clone:

```bash
dvc pull           # downloads data/raw, data/processed and models from the remote
dvc repro          # or rebuild everything else from data/raw
```

To use cloud storage later: `dvc remote add -d myremote s3://bucket/path` (or `gdrive://…`),
then `dvc push`.

## Project structure

```
data/raw/            original CSVs (DVC)          data/processed/   cleaned data + splits (DVC)
src/common.py        shared helpers               src/features.py   README structure features
src/inspect_data.py  step 1                       src/clean_data.py step 2
src/split_data.py    train/val/test split         src/eda.py        EDA plots + report
src/train.py         train + MLflow               src/evaluate.py   test-set evaluation
models/              chosen models (DVC) + selection.json
reports/             inspection, EDA, comparison, test metrics, figures/
tests/               pytest tests                 notebooks/        (empty, for ad-hoc exploration)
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
  separately; the structure features are language-independent.
