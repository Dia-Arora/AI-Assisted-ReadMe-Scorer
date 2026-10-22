# Does `file_reference_match_rate` improve Model A?

Separate experiment (`experiments/file_references/`, MLflow experiment
`readme-quality-file-references`). Model A's saved models, `models/selection.json`, the DVC
stages, the train/val/test splits and every earlier MLflow run are unchanged. It is not
called "Model B", because that name already belongs to the repository-metadata experiment.

Run: `python experiments/file_references/run_experiment.py` (about 20 s).
Results: `outputs/results.csv`, `outputs/coverage.json`. Tests:
`tests/test_file_reference_experiment.py`.

**Answer: reject the feature.** It does not improve either model, and on validation it
slightly hurts the classifier.

## 1. How many READMEs had usable file-reference data

Of the 933 READMEs in Model A's splits, **670 have a match rate**: 476 of 653 in train,
105 of 139 in validation, and 89 of 141 in test. The other 263 have no checkable link to a
file in their own repository, so their rate is missing (NaN), not zero. 86% of the
training READMEs that do have a rate score exactly 1.0, so the feature has little spread.

## 2. How the feature was calculated

- Source: every link in the README text from `documentation.csv` (collected 2026-06-27)
  was checked against the repository's current default-branch file list. The file lists
  came from the GitHub Git Trees API on 2026-10-22 (`src/github_inventory_full.py`).
  Repository code was never downloaded or run.
- Only links to files or folders in the same repository count. Other websites, page
  anchors, GitHub pages (issues, wiki), links to the repository itself and empty links are
  ignored.
- Links that can't be checked, such as links to another branch or tag, malformed
  markdown, or a path missing from a truncated tree, are kept apart. They are not counted
  as missing files.
- `file_reference_match_rate = found / (found + not_found)`. It is NaN when there is no
  checkable reference. Two counts are also recorded: `n_checkable_file_refs` and
  `n_file_refs_found`.
- Missing rates are filled with the training-set median (1.0) inside the pipeline, so
  validation and test rows never affect the filled value. Counts use log1p and are then
  standardised.
- No leakage: the feature is built from the README text and the file list only.
  `readme_quality_score`, the labels and validation or test results are never used. On
  the training set its Spearman correlation with the score is -0.16. This was checked
  for information only and not used to choose anything.

## 3. Model A vs the experiment

Everything else is the same as Model A: split, seed, target, algorithm, hyperparameters
and metrics. The baseline was refit here, and its validation and test scores match Model
A's recorded and saved results exactly.

Classification (logistic regression on TF-IDF + structure; good = score ≥ 61)

| model | val macro-F1 | val accuracy | test macro-F1 | test accuracy |
|---|---|---|---|---|
| Model A | 0.8964 | 0.8993 | 0.9003 | 0.9007 |
| + match rate | 0.8888 (**−0.0076**) | 0.8921 (**−0.0072**) | 0.9003 (0.0000) | 0.9007 (0.0000) |
| + match rate + counts | 0.8817 (**−0.0147**) | 0.8849 (**−0.0144**) | 0.9003 (0.0000) | 0.9007 (0.0000) |

Regression (LightGBM on TF-IDF + structure)

| model | val MAE | val RMSE | val R² | test MAE | test RMSE | test R² |
|---|---|---|---|---|---|---|
| Model A | 3.2959 | 4.3166 | 0.9572 | 4.1762 | 5.8087 | 0.9399 |
| + match rate | 3.2959 (0.0000) | 4.3166 (0.0000) | 0.9572 (0.0000) | 4.1762 (0.0000) | 5.8087 (0.0000) | 0.9399 (0.0000) |
| + match rate + counts | 3.2959 (0.0000) | 4.3166 (0.0000) | 0.9572 (0.0000) | 4.1762 (0.0000) | 5.8087 (0.0000) | 0.9399 (0.0000) |

Differences are experiment minus Model A.

## 4. Did the feature genuinely help?

No.
- **Classification:** adding the feature changed 1 validation prediction for the worse
  (2 with the counts). It changed no test prediction, so the test scores are identical.
  The validation drops are within the project's 0.01 macro-F1 tolerance for the rate
  alone, and just beyond it with the counts. Either way, they are not improvements.
- **Regression:** LightGBM never split on the new columns (0 splits), so its predictions
  are exactly the same as Model A's.
- The likely reason is that most READMEs score a perfect 1.0, and the quality score
  mostly tracks README length and structure, which Model A already captures.

## 5. Risks from using current file lists instead of historical ones

- The README text dates from 2026-06-27, but the file lists are from 2026-10-22, about
  four months later. A file the README linked to may have been renamed or deleted since
  then. So `not_found` does not prove the README was wrong when it was written, and the
  feature mixes README errors with changes to the repository.
- No historical file lists were collected. Getting them would mean fetching each
  repository's tree at its commit from 2026-06-27 (one extra API call per repository to
  find that commit).
- If the feature were used for future READMEs, the gap between the README and the file
  list could differ again, so its meaning would drift.

## 6. Keep or reject?

**Reject it as a model input.** It adds no measurable value and the gap between the two
snapshots makes it noisy. Model A stays the recommended model. The per-reference results
are still useful as a separate broken-link report for READMEs.
