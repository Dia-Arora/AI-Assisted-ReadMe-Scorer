# Phase 1 build summary

> **Historical record, superseded.** This is the log of the first Phase 1 build. Its results
> (regressor = structure + HistGradientBoosting, test MAE 4.92) are NOT the final model.
> The final model is Model A from round 2 (TF-IDF + structure features; Logistic Regression
> classifier, test macro-F1 0.9003; LightGBM regressor, test MAE 4.1762). See
> `reports/test_metrics.json`, `reports/round2_summary.md` and the README "Results" section.

## Files created
- `src/`: common.py, features.py, inspect_data.py, clean_data.py, split_data.py, eda.py, train.py, evaluate.py
- `tests/test_pipeline.py` (13 tests), `pytest.ini`
- `params.yaml`, `dvc.yaml`, `dvc.lock`, `data/raw.dvc`, `requirements.txt`, `.gitignore`, `README.md`
- `data/raw/` (copied from ~/Downloads; originals untouched), `data/processed/` (cleaned data + train/val/test)
- `models/classifier.joblib`, `models/regressor.joblib`, `models/selection.json`
- `reports/`: data_inspection.txt, cleaning_log.json, split_summary.json, eda_report.md, model_comparison.csv,
  test_metrics.json, classification_report.txt, figures/ (8 PNGs)
- Outside the project: `~/dvc-storage/mlops` (the local DVC remote)

## Commands executed (main ones)
```
cp ~/Downloads/{documentation,repositories,summary_stats}.csv data/raw/
uv venv --python 3.12 .venv && uv pip install -r requirements.txt
python src/inspect_data.py; python src/clean_data.py; python src/split_data.py; python src/eda.py
python src/train.py; python src/evaluate.py          # debugging runs
pytest                                                # 13 passed
git init -b main; git config user.name/user.email (this repo only)
dvc init; dvc add data/raw; dvc remote add -d localremote ~/dvc-storage/mlops
rm -rf mlflow.db mlartifacts; dvc repro               # clean, full reproducible run
dvc push                                              # 10 files pushed
git add -A; git commit                                # commit 3c6af9a
```

## Bugs hit and fixed
- pandas grouped boxplot raised `ValueError` in eda.py → replaced with a plain matplotlib boxplot.
- MLflow 3 (skops format) refused to save models containing the custom `StructureFeatures`
  transformer and HistGradientBoosting trees → listed those types as trusted (we created them)
  and ship `features.py` with each logged model.
- Two of my own tests had wrong expectations (dedup keeps the earliest-collected copy;
  synthetic texts were all near-duplicates) → fixed the tests.

## Tests
`pytest`: 13 passed (run twice; last run after the final commit's code).

## Results
See README.md "Results". Test set: classifier macro-F1 0.900 (accuracy 0.901);
regressor MAE 4.92, RMSE 6.60, R² 0.922.

## Not done / needs you
- No GitHub remote (needs your account). Steps:
  1. Create an empty repo on github.com (no README/.gitignore), e.g. `readme-quality-mlops`.
  2. `git remote add origin https://github.com/<you>/readme-quality-mlops.git`
  3. `git push -u origin main` (sign in when prompted, or use `gh auth login` first).
- DVC remote is local only; the data does not leave this Mac until you add a cloud remote.
- Git identity was set for this repo only (name "DA", your account email). Change with
  `git config user.name "..."` / `git config user.email "..."` if you prefer.
