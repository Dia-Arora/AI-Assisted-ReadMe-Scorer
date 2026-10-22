# Do README Accuracy Checker features improve Model A?

This is a separate experiment in `experiments/accuracy_checker/`, logged to the MLflow
experiment `readme-quality-accuracy-checker` (28 runs). Model A's saved models,
`models/selection.json`, the DVC stages, the splits, the test labels and every earlier
MLflow run and report are unchanged.

Run it with `python experiments/accuracy_checker/run_experiment.py`, which takes about a
minute. The features are cached in `outputs/checker_features.csv`. Results are in
`outputs/results.csv`, `outputs/selection.json` and `outputs/coverage.json`, and the tests
are in `tests/test_accuracy_checker_experiment.py`.

**Answer: no genuine improvement. Keep Model A.** The candidate chosen on validation
scored 1.45 points *lower* on test macro-F1 (0.8858 vs 0.9003). Regression gains stayed
inside the 0.1 MAE tolerance.

## 1. Features and how they were computed

- Every README in `documentation.csv` (933 in Model A's splits) was run through
  `src/readme_accuracy.py`. It was checked against the repository's **cached**
  default-branch file tree from the full inventory, collected on 2026-10-22. No new API
  calls were made, and every one of the 933 READMEs had a cached tree.
- **File contents were not collected**, so the experiment works from file paths only:
  - **Can be verified or contradicted:** file references, installation commands (whether
    the setup file each one needs exists), script and Python module paths, and
    language/tool claims.
  - **Always unverified:** dependency checks, npm scripts, make targets and imported
    names. Fetching file contents would take roughly 2,400 or more extra API calls, so I
    left these out.
- Per-README features:
  - `n_verified`, `n_mismatch`, `n_unverified`
  - `coverage` = checked ÷ claims
  - `accuracy_score` = 100 × verified ÷ (verified + mismatch)
  - `reliable_score`: the same score, but set to NaN when fewer than 3 claims were
    checkable
  - `low_evidence`: a 0/1 flag for that case
  - verified and mismatch counts per check
- **Missing values and low-evidence cases:**
  - A missing score means there was no evidence. It is not treated as 0.
  - Scores and coverage are filled with the training median. Counts and flags are filled
    with 0 and then log1p-scaled and standardised.
  - All imputers are fitted inside the pipeline, so they only ever see training rows.
  - Low-evidence scores (fewer than 3 checked claims) are blanked in `reliable_score`
    and flagged by `low_evidence`.
- **How much data was usable:**
  - 578 of 653 training READMEs have an accuracy score, but only 388 have 3 or more
    checkable claims.
  - 42% of training READMEs score exactly 100.

## 2. Setup

- Same split, seed, target, threshold (61) and algorithms as Model A.
- **Classification** (logistic regression) tuned C ∈ {0.3, 1, 3} for every feature set,
  including the baseline, so a gain from tuning is not credited to the features.
- **Regression** kept Model A's LightGBM settings.
- **Selection rule (validation only):** the best validation candidate replaces Model A
  only if it beats Model A by more than 0.01 macro-F1 or 0.1 MAE.
- **Test set:** scored once per model, reported here, and never used for any choice.
- **Baseline check:** the refit baseline (C = 1) reproduces Model A exactly, with
  validation F1 0.8964, test F1 0.9003 and test accuracy 0.9007.

## 3. Results (actual metrics)

Classification shows the best C per feature set on validation, with ties going to
C = 1. Every run is in `results.csv`.

| model | C | val macro-F1 | val acc | test macro-F1 | test acc |
|---|---|---|---|---|---|
| **Model A** | 1 | 0.8964 | 0.8993 | **0.9003** | **0.9007** |
| + accuracy_score | 1 | 0.9036 | 0.9065 | 0.9075 | 0.9078 |
| + reliable_score + low_evidence (**selected**) | 3 | **0.9108** | **0.9137** | 0.8858 (**−0.0145**) | 0.8865 (**−0.0142**) |
| + coverage | 0.3 | 0.8964 | 0.8993 | 0.9075 | 0.9078 |
| + counts | 1 | 0.8964 | 0.8993 | 0.9075 | 0.9078 |
| + score + counts + coverage | 0.3 | 0.9036 | 0.9065 | 0.8933 | 0.8936 |
| + everything incl. per-check counts | any | 0.8898 | 0.8921 | 0.8720 | 0.8723 |

Regression (LightGBM, Model A's settings):

| model | val MAE | val R² | test MAE | test R² |
|---|---|---|---|---|
| **Model A** | 3.2959 | 0.9572 | 4.1762 | 0.9399 |
| + accuracy_score | 3.2959 | 0.9572 | 4.1762 | 0.9399 |
| + reliable_score + low_evidence | 3.2994 | 0.9564 | 4.1813 | 0.9388 |
| + coverage | 3.2608 | 0.9568 | 4.1625 | 0.9398 |
| + counts (best on val, gain 0.040 < 0.1) | 3.2560 | 0.9578 | 4.1653 | 0.9396 |
| + score + counts + coverage | 3.2995 | 0.9571 | 4.1374 | 0.9402 |

## 4. Did anything genuinely help?

No.

- **Classification:**
  - The selection rule picked `+reliable_score+low_evidence` with C = 3. Its validation
    gain of +0.0144 means 2 more of 139 READMEs were classified correctly.
  - On test it got 2 *more* of 141 READMEs wrong, falling from 90.07% to 88.65%
    accuracy.
  - That swing is the same size as the validation noise, and it goes the other way. The
    other feature sets move by at most one README either way.
  - Some feature sets reach 0.9075 on test, but validation could not tell them apart from
    Model A. Choosing them because of their test score would be test-set selection, so
    they are not claimed as improvements.
- **Regression:** no candidate beat the 0.1 MAE tolerance on validation. The best gain
  was 0.04.

**Why the features don't help:**
- **The counts mostly measure README length.** `n_verified` has Spearman 0.48 with the
  quality score on train, and most of it comes from file links. Model A's structure
  features (`n_links`, `n_images`, `n_chars`, ...) already capture that.
- **The accuracy score has little spread.** 42% of training READMEs score exactly 100,
  and 41% are low evidence. It is weakly *negatively* related to quality (Spearman
  −0.18), because longer, better-scored READMEs make more claims and so have more
  chances to show a mismatch.
- **Only path-based checks were possible.** The content-based checks, such as
  dependencies, npm scripts and make targets, were all unverified.
- **The data comes from two different dates.** The README text is from 2026-06-27 and the
  trees from 2026-10-22, so some mismatches reflect later repository changes rather than
  README errors.

## 5. Recommendation

Keep **Model A** as the quality model, with test accuracy 0.9007 and macro-F1 0.9003.
Keep the accuracy checker as a **separate** score, which is what it was designed for, and
don't use it as a quality-model input.

If you revisit this, two things could change the picture:
- Fetch the setup files so the content-based checks can produce evidence.
- Use the README-date commit trees, so the README and file tree come from the same date.

Neither is likely to recover the 1–2 points, given how closely the counts track length.
