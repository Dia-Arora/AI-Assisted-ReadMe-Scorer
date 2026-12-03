# Phase 3: synthetic production dataset and drift experiment

Date: 2026-12-02 to 2026-12-03. Branch `phase3/mlops-pipeline` (local only: not pushed, not deployed).

> **Everything in this report is SIMULATED.**
> - The READMEs are generated.
> - The ground-truth labels are simulated (`label_source = synthetic_simulated`). They are not human annotations.
> - "Actual" metrics are real arithmetic against simulated labels. They say how Model A behaves
>   relative to a rubric that copies the original score's pattern. They are **not** evidence of
>   real-world production performance.
>
> Measurement labels used throughout:
> - **MEASURED**: computed from real distributions or real requests.
> - **ESTIMATED**: NannyML CBPE/DLE, without labels.
> - **SIMULATED**: against simulated labels.
> - **UNAVAILABLE**: no data.

## 1. Methodology

1. **Inspection first.** I derived the schema from the existing code:
   - `DATA_INTERFACE.md`, `dataset_interface.py`
   - the Phase 1 features in `src/features.py`
   - the API, triggers and dashboards
2. **Label definition check.** The original label `readme_quality_score` has no documented
   definition. As DA asked, I stopped and explained the issue before assigning labels. DA
   chose to **copy the original score's pattern** (section 4).
3. **Generator** (`phase3/synthetic/generator.py`).
   - Built from content pools, with no LLM and no copied real READMEs. 17 project types.
   - Normal READMEs come in five quality tiers: excellent 20%, good 30%, fair 25%, poor 17%,
     minimal 8%.
   - Drifted READMEs come in 5 drift types and 18 variants.
   - A fixed seed (20261202) is used, and each sample gets its own RNG
     (`seed-key-attempt`). Duplicates are regenerated.
4. **Labels.** Applied by the rubric from the README text only (`rubric.py`). The rubric never
   uses Model A.
5. **Validation.** Run before integration (`build_dataset validate`). The validation fails if a
   check fails, and nothing is integrated in that case.
6. **Integration through the existing pipeline**, with no duplicate pipeline:
   - The YAML config and `dataset_interface.normalise` (plus an optional `extra_columns`
     pass-through).
   - `drift_experiment` (score, monitor, analyse, shap), which reuses `export` and `nannyml_job`.
   - `triggers`, the existing Streamlit app and the existing Grafana dashboard.
7. **What stayed unchanged:**
   - Model A is unchanged and was not retrained. The MD5s were checked before and after.
   - The Phase 1 training data is unchanged.
   - The threshold of 61 and the borderline range of 56–66 are unchanged.

## 2. Schema and counts

**File:** `data/synthetic/production_synthetic_v1.csv`
- 1,000 rows. MD5 `826e70570cb4dfd2f608deb206520bed`.
- Tracked with DVC: `data/synthetic.dvc`, together with the manifest and the validation report.

**Interface columns (names unchanged):**
- `sample_id`, `timestamp`, `scenario`, `readme_text`, `ground_truth_label`, `label_source`

**Added metadata columns:**
- `drift_type`, `drift_variant`, `project_type`, `quality_tier`
- `ground_truth_score`, `rubric_version`, `rubric_components` (JSON)
- `quality_attributes` (JSON, recorded by the generator)
- `generation_seed`, `generator_version`

| | normal | drifted | total |
|---|---|---|---|
| rows | 500 | 500 (100 per drift type) | 1,000 |
| simulated Good | 221 (44.2%) | 186 (37.2%) | 407 |
| simulated Bad | 279 | 314 | 593 |
| median words | 376 | 457 | |
| mean words | 400 | 504 | |

**Simulated Good by drift type:**
- content 42
- formatting 57
- length 46
- structure 34
- vocabulary 7

**Timestamps:**
- normal: 2026-11-01 to 2026-11-15
- drifted: 2026-11-16 to 2026-11-30

## 3. Scenarios

| Drift type | Variants (count) | What changes |
|---|---|---|
| length | very_short 41, very_long 28, repetitive 31 | Size and repetition |
| structure | no_install 15, no_usage 36, no_headings 30, unusual_headings 19 | Missing sections and unusual organisation |
| content | filler 19, generic 31, code_heavy 25, link_heavy 25 | Low-information or lopsided content |
| vocabulary | new_domain 50, research_style 23, non_english 27 | Words and topics Model A has not seen |
| formatting | html_heavy 20, list_heavy 26, table_heavy 24, nested_inconsistent 30 | Same content, different Markdown |

- **Some drifted READMEs are deliberately reasonable**, for example well-organised research
  READMEs or HTML-formatted complete READMEs. That is why 186 drifted READMEs are simulated Good.
- One example per tier and per variant is saved in `phase3/docs/synthetic/examples/`
  (23 files).

## 4. Rubric

See [`synthetic/LABELING_RUBRIC.md`](synthetic/LABELING_RUBRIC.md) for the full rubric.

**Rubric `original-pattern-v1`:**
- A non-negative linear formula on log(1 + feature) of the 14 Phase 1 structure features.
- Fitted to `readme_quality_score` on the **Phase 1 train split only**. The weights are then
  frozen.
- Good when the score is ≥ 61.

**Fit on the validation split:**
- MAE 6.08 against the original score.
- 89.9% agreement with the original label.
- Macro-F1 0.898.

**Independence.** The rubric uses only the README text. It never uses Model A's predictions,
probabilities, scores or TF-IDF. A test checks this.

**Accepted consequence (DA's choice).** Length, code blocks, badges and sections earn points,
and filler or padding can make a README Good. The rubric does not judge meaning.

## 5. Validation (passed)

Report: `data/synthetic/validation_report.json`. Summary:
[`synthetic/DATASET_SUMMARY.md`](synthetic/DATASET_SUMMARY.md).

**Checks that passed:**
- 1,000 rows; 500/500 split; 100 per drift type.
- 0 duplicate texts, 0 duplicate IDs, 0 texts with the same first 300 characters.
- 0 empty texts, 0 missing required values.
- Label recomputation from the text: 0 mismatches. Every label is `synthetic_simulated`.
- The interface validator (`normalise`) passed.

**Normal vs drifted differ.** 12 of 14 structure features differ at KS p<0.01.

**Known gap.** The synthetic READMEs are shorter than the Phase 1 data:
- normal mean is about 400 words; Phase 1 mean is about 1,367 words
- KS on n_chars between normal and Phase 1 is 0.325

So "normal" synthetic data already looks drifted against Phase 1 (section 6).

## 6. Drift results

Model A predictions use the threshold 61; borderline is 56–66.

**Phase 1 reference** (val + test, 280 real labelled READMEs):
- predicted Good share 0.564
- macro-F1 0.899
- MAE 3.74

### Against the Phase 1 reference

| Group | n | Features shifted (KS p<0.01) | NannyML univariate alerts | Multivariate alerts | Prediction columns alerting | Predicted Good share | Mean predicted score | Simulated true Good share |
|---|---|---|---|---|---|---|---|---|
| normal | 500 | 13 | 99 | 0 | prob_good | 0.484 | 53.6 | 0.442 |
| drifted (all) | 500 | 13 | 53 | 0 | y_pred | 0.466 | 55.7 | 0.372 |
| content | 100 | 8 | 12 | 0 | none | 0.480 | 57.6 | 0.42 |
| formatting | 100 | 11 | 16 | 0 | none | 0.610 | 63.1 | 0.57 |
| length | 100 | 11 | 19 | 0 | prob_good, score | 0.500 | 51.1 | 0.46 |
| structure | 100 | 10 | 16 | 0 | y_pred | 0.380 | 55.6 | 0.34 |
| vocabulary | 100 | 10 | 24 | 0 | prob_good, score, y_pred | 0.360 | 51.2 | 0.07 |
| timeline (1,000 in time order) | 1000 | 13 | 160 | 0 | prob_good, score, y_pred | 0.475 | 54.7 | 0.407 |

### Against the synthetic normal reference

This shows the change from normal to drifted with the same generator.

| Group | Features shifted | Univariate alerts | Multivariate alerts | Prediction columns alerting |
|---|---|---|---|---|
| drifted (all) | 13 | 18 | 12 | none |
| content | 5 | 4 | 2 | none |
| formatting | 9 | 9 | 2 | none |
| length | 9 | 15 | 2 | score |
| structure | 2 | 6 | 0 | none |
| vocabulary | 10 | 21 | 2 | prob_good, score, y_pred |
| **no-drift control** (normal 1st half → 2nd half) | **0** | **0** | 2 (not in the latest chunk) | none |

### Simulated actual performance

**Classification [SIMULATED]:**

| Group | Accuracy | Precision Good | Recall Good | F1 Good | Macro-F1 |
|---|---|---|---|---|---|
| normal | 0.958 | 0.913 | 1.000 | 0.955 | 0.958 |
| drifted | 0.906 | 0.798 | 1.000 | 0.888 | 0.903 |
| content | 0.940 | 0.875 | 1.000 | 0.933 | 0.939 |
| formatting | 0.960 | 0.934 | 1.000 | 0.966 | 0.959 |
| length | 0.960 | 0.920 | 1.000 | 0.958 | 0.960 |
| structure | 0.960 | 0.895 | 1.000 | 0.944 | 0.957 |
| **vocabulary** | **0.710** | **0.194** | 1.000 | **0.326** | **0.570** |
| timeline | 0.932 | 0.857 | 1.000 | 0.923 | 0.931 |

**Regression [SIMULATED]:**

| Group | MAE | RMSE |
|---|---|---|
| normal | 3.68 | 4.56 |
| drifted | 4.92 | 6.19 |
| content | 3.80 | 4.93 |
| formatting | 5.53 | 6.78 |
| length | 5.34 | 6.86 |
| structure | 4.68 | 5.87 |
| vocabulary | 5.26 | 6.31 |
| timeline | 4.30 | 5.44 |

### What this shows

The four effects are kept separate:

1. **Data drift [MEASURED].**
   - Every group shifts against Phase 1, including "normal", because the synthetic READMEs
     are shorter (section 5).
   - Against the synthetic normal reference, drift detection separates the drift types well.
     Vocabulary and length shift most; structure shifts least.
   - The no-drift control raises no univariate alert.
2. **Prediction drift [MEASURED].**
   - Vocabulary drift pushes the prediction distribution:
     - predicted Good share 0.36, against a simulated true share of 0.07
     - all three prediction columns alert
   - Formatting drift raises the predicted Good share to 0.61.
3. **Actual degradation [SIMULATED].**
   - Only vocabulary drift clearly degrades classification (macro-F1 0.957 → 0.570).
   - Formatting and length drift degrade the regression (MAE 3.68 → 5.53 / 5.34).
   - Recall is 1.0 everywhere: **every classification error is a false "Good"**.
   - Model A labels new-domain, research-style and non-English READMEs Good when the rubric
     does not. Its TF-IDF part has not seen those words, and the rubric does not recognise
     their non-English or unusual headings.
4. **Estimated degradation [ESTIMATED]** is covered in section 7.

## 7. NannyML estimated vs actual performance

CBPE estimates classification and DLE estimates regression. "Actual" here uses the simulated
labels on the same chunks.

| Group (Phase 1 reference) | F1 Good, CBPE [EST] | F1 Good [SIM] | Accuracy, CBPE [EST] | Accuracy [SIM] | MAE, DLE [EST] | MAE [SIM] |
|---|---|---|---|---|---|---|
| normal | 0.911 | 0.955 | 0.916 | 0.958 | 3.55 | 3.69 |
| drifted | 0.884 | 0.889 | 0.894 | 0.906 | 3.54 | 4.90 |
| content | 0.891 | 0.932 | 0.895 | 0.938 | 3.82 | 3.88 |
| formatting | 0.924 | 0.964 | 0.909 | 0.958 | 3.11 | 5.56 |
| length | 0.958 | 0.958 | 0.957 | 0.958 | 3.09 | 5.40 |
| structure | 0.866 | 0.957 | 0.898 | 0.967 | 3.78 | 4.59 |
| **vocabulary** | **0.721** | **0.343** | 0.813 | 0.721 | 3.99 | 5.18 |
| control (normal_half) | 0.916 | 0.957 | 0.919 | 0.960 | 3.60 | 3.73 |

**Findings:**
- **CBPE saw the vocabulary drop, but greatly underestimated it.** It estimated F1 0.72
  against an actual 0.34. CBPE trusts Model A's own probabilities, and Model A is confidently
  wrong on unfamiliar vocabulary.
- **DLE missed the regression degradation.** It estimated MAE 3.1 for formatting and length,
  against actual MAE 5.4–5.6.
- On non-drifted data, CBPE is slightly pessimistic (0.91 vs 0.96).
- **Lesson:** estimated performance is a useful alarm but not a substitute for real labels.
  It was most wrong exactly where the drift was most harmful.

## 8. Retraining triggers

The triggers were evaluated with the existing rules and thresholds. Nothing was weakened, and
there is no auto-promotion. Each run was evaluated in its own in-memory store. The results
are recorded in `trigger_results.json` and in the experiment database, with
`retrain_trigger_simulated` events.

| Run | Triggered | Reasons (shortened) | Retraining recommended |
|---|---|---|---|
| phase1→normal | yes | 9 features alert | **no** |
| phase1→drifted | yes | 7 features alert; ESTIMATED F1 −0.077 | **no** |
| phase1→vocabulary | yes | 10 features; ESTIMATED F1 −0.203; SIMULATED macro-F1 0.570 vs 0.900 | **no** |
| phase1→formatting / length | yes | features; SIMULATED MAE 5.53 / 5.34 vs 4.18 | **no** |
| normal→drifted | yes | 3 features; multivariate alert; ESTIMATED F1 −0.085 | **no** |
| normal→content | yes | multivariate alert only | **no** |
| **control normal_half** | **no** | none | no |

**Why retraining is never recommended.** It is blocked every time by:
"only 0 new eligible validated samples (< 50)". This is correct behaviour. Simulated labels
are not eligible feedback, so retraining would add no data.

**Cooldown replay** (phase1→drifted):

| When | Cooldown block |
|---|---|
| T | none |
| T + 1 day | blocked ("last trigger … < 14 days") |
| T + 15 days | clear |

**Caveat.** The simulated MAE is compared with the Phase 1 MAE baseline of 4.18. The synthetic
normal MAE is 3.68, so the MAE rule is a little less sensitive here than it would be against a
synthetic baseline. I left the baseline unchanged so the thresholds stay as they are.

## 9. Streamlit

There is a new page in the existing app: **Drift experiment (SIMULATED)**. It has:
- A violet SIMULATED badge.
- A reference selector (phase1, normal, normal_half).
- Sections:
  1. data drift
  2. prediction changes (chart)
  3. simulated vs estimated performance (side-by-side charts)
  4. triggers and the cooldown table
  5. SHAP shares and examples
- The dataset summary in an expander.

Every column is tagged [MEASURED], [ESTIMATED, CBPE/DLE] or [SIMULATED].

**Keeping experiment runs apart from production:**
- On the existing pages, experiment runs appear only when the sidebar box "Include SIMULATED
  experiment runs" is ticked.
- They are then prefixed "[SIMULATED]", and a red banner is shown.
- The Overview page counts only `traffic_type = production`.

Screenshots:
- `docs/screenshots/streamlit_experiment_drift_SIMULATED.jpg`
- `docs/screenshots/streamlit_experiment_performance_triggers_SIMULATED.jpg`

## 10. Grafana

I sent 1,000 synthetic README requests through the existing API code, at about 4 per second:
- normal READMEs first, then drifted
- about 20% as file uploads and about 5% deliberately invalid

They went to a **separate API instance** on port 8011, with
`PHASE3_TRAFFIC_TYPE=synthetic_experiment` and its own database
(`outputs/experiments/synthetic_v1/api_traffic.db`).

**How synthetic traffic is kept apart from production:**
- Prometheus scrapes it as job `readme-quality-api-synthetic`, with the label
  `traffic_type=synthetic_experiment`.
- The existing dashboard got a **Traffic source** selector (`$job`). No duplicate dashboard
  was made.
- Alert rules only look at the production job.
- The production prediction store got 0 rows. The synthetic store holds 1,000 rows, all
  tagged `synthetic_experiment`.

**Verified values [MEASURED, synthetic traffic]:**

| Item | Value |
|---|---|
| Requests | 1,000 predictions + 3 health checks. Sender: 949 × 200, 37 × 422 (23 empty text, 14 empty file), 14 × 415 (unsupported file) |
| Successes vs failures | 949 vs 51. The failures were all the deliberate invalid ones. No 5xx. Error ratio panel: 0 |
| Prediction distribution | bad 454, good 372, borderline 123, rejected 51. The score histogram covers 10–100 |
| Latency | mean 13.9 ms (/predict), 13.2 ms (/predict/file). Grafana p95 about 24 ms, p50 about 16 ms |
| Health | Model A loaded: UP. Prediction store: UP. Requests in progress: 0. Synthetic target UP |

Screenshot: `docs/screenshots/grafana_synthetic_traffic_SIMULATED.jpg`

**Two notes, reported as they are:**
1. **"API reachable" shows a DOWN tile next to UP.** It is a stale series from my first
   attempt, when the synthetic job pointed at port 8001. That port turned out to be another
   project's server, so I moved it to 8011. The stale series disappears after the 30-minute
   window.
2. **The production job** (`readme-quality-api`, port 8000) was **down** the whole time.
   DA's running Docker container `readme-quality-analyzer` answers `/metrics` with 404,
   because it is an older image without the Phase 3 metrics. So no production panel had
   data. I did not touch the container.

## 11. SHAP

SHAP was run on Model A for 100 READMEs per group, with two examples per group: a typical
correctly classified one, and the misclassified one with the highest P(good). Output is in
`shap_results.json` and on the Streamlit page.

| Group | Classifier: structure share | Regressor: structure share | Classifier top features |
|---|---|---|---|
| normal | 0.83 | 0.58 | code blocks, words, headings, lines |
| content | 0.83 | 0.58 | code blocks, headings, words, badges |
| formatting | 0.80 | 0.54 | code blocks, headings, badges, install section |
| length | 0.89 | 0.65 | words, code blocks, lines, headings |
| structure | 0.82 | 0.58 | code blocks, headings, words, lines |
| vocabulary | 0.82 | 0.53 | words, code blocks, badges, lines |

**Findings:**
- The most misclassified example in every group has a simulated score of 60, just under the
  threshold. Model A predicted between 58 and 74.
- **SHAP explains which features drove Model A's output. It does not explain why drift
  happened, and it does not measure README quality.**

## 12. Tests

**Results** (main `.venv` unless noted):

| Suite | Result |
|---|---|
| Phase 1 `tests/` | 204 passed |
| Phase 2 `phase2/tests/` | 110 passed, 6 xfailed (the same expected failures as before; they document known limits) |
| Phase 2 app `phase2/app/backend/tests/` | 115 passed |
| Phase 3 `phase3/tests/` | 102 passed (including about 20 new tests in `test_synthetic_dataset.py`) |
| Monitoring env `test_monitoring_env.py` (`.venv-monitoring`) | 9 passed |

**What the new tests cover:**
- generator determinism and schema
- no duplicates; all drift variants present
- the rubric does not use Model A
- the rubric weights reproduce from the train split
- labels follow the threshold of 61 and are `synthetic_simulated`
- validation catches duplicates, empty texts and tampered labels
- the real file matches its manifest
- interface extra columns, experiment groups and separate metrics
- triggers are simulated; cooldown
- the dashboard marks runs SIMULATED
- synthetic traffic stays out of production; the sender refuses non-local hosts
- Grafana job filter, production-only alerts, the synthetic Prometheus job

**Changed existing test (reported honestly).** `test_dataset_not_configured_by_default`
asserted that no dataset is connected. That premise is no longer true. It became
`test_dataset_not_configured`, with the same assertions on an unconnected temporary config.
`test_experiment_requires_dataset` uses the same temporary config. A dated comment explains
why. No assertion was weakened.

**Model A after all runs:**
- classifier MD5 `0ff78e3e…`, regressor MD5 `ef8e8df8…`, selection MD5 `5a7f8121…`
- all unchanged

## 13. DVC and reproducibility

**DVC:**
- `dvc add data/synthetic` created `data/synthetic.dvc` (md5 `21877f3c…`, 3 files).
- **Not pushed to DagsHub.** That uploads data, so it waits for DA's go-ahead. It is one
  command: `dvc push data/synthetic.dvc`.

**Recorded for reproducibility:**
- Seed 20261202, generator 1.0.0, rubric `original-pattern-v1`.
- The dataset version string is in the YAML. The file MD5 is in `generation_manifest.json`.
- `experiment.json` records:
  - the code commit `6826c80` (with uncommitted changes, before this commit)
  - the model MD5s: classifier `0ff78e3e…`, regressor `ef8e8df8…`, unchanged
  - the library versions
- Every NannyML run has its own run ID under `outputs/experiments/synthetic_v1/monitoring/`.

**Regeneration** gives a byte-identical CSV. A test checks determinism.

**History:** no Git history was rewritten.

## 14. Files

**New:**
- `phase3/synthetic/`:
  - `pools.py`, `generator.py`, `rubric.py`, `build_dataset.py`, `send_traffic.py`
- `data/synthetic.dvc`
- `phase3/docs/synthetic/`:
  - `DATASET_SUMMARY.md`, `LABELING_RUBRIC.md`, `examples/`
- `phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md`
- `phase3/tests/test_synthetic_dataset.py`
- screenshots

**Changed:**
- `phase3/config/production_dataset.yaml` (connected)
- `phase3/pipeline/dataset_interface.py` (`extra_columns`)
- `phase3/pipeline/drift_experiment.py`:
  - separate classification and regression metrics
  - reference sources
  - per-drift-type groups
  - analyse and shap commands
- `phase3/pipeline/triggers.py` (experiment evaluation and cooldown replay)
- `phase3/dashboard/data.py`, `app.py`
- Grafana dashboard (a `$job` variable; no new dashboard)
- `prometheus.yml` (separate synthetic job)
- `alert_rules.yml` (production job only)
- `phase3/tests/test_dataset_and_experiment.py` (see section 12)
- `DATA_INTERFACE.md`, `phase3/README.md`

**Not committed (gitignored outputs):**
- `phase3/outputs/experiments/synthetic_v1/`

## 15. Limitations

1. **Generator realism.**
   - Template-based READMEs are less varied than real ones, and shorter (about 400 vs 1,367
     words).
   - Absolute drift numbers against Phase 1 therefore partly measure "synthetic vs real", not
     only the scenarios. The normal reference and the no-drift control are there to separate
     the two.
2. **The rubric copies the original score's length and structure bias** (DA's choice). Padding
   can earn a Good label.
   - It shares Model A's 14 structure features, so high agreement is expected and is not
     evidence of quality.
   - Its English-keyword section detection penalises non-English and unusual headings. That
     is part of why vocabulary looks worst.
3. **Labels are simulated.** They are deterministic, with no rater noise, and are not usable
   for retraining. No production conclusion should be drawn from them.
4. **MAE baseline.** The trigger compares with the Phase 1 baseline (4.18), not the synthetic
   normal baseline (3.68). See section 8.
5. **NannyML** used 100-row chunks for the per-drift-type runs, so the estimates have wide
   confidence bands.
6. **Production Prometheus target.** It was down during the experiment, because DA's Docker
   container on port 8000 exposes no `/metrics` at that path. So only the synthetic job had
   data. I did not touch that container.
7. **One existing test changed premise.** `test_dataset_not_configured_by_default` assumed no
   dataset was connected. Now one is, so it was replaced by a test that uses an unconnected
   temporary config (same assertions), plus a new test that the project config points to the
   simulated dataset. The assertions were not weakened.

## 16. What could not be completed

- **`dvc push` to DagsHub:** waiting for DA's go-ahead (no uploads without approval).
- **Production Grafana comparison:** the production target was down (old container without
  `/metrics`), so production panels had no data. That is reported as is, not invented.
- **Nothing pushed, merged or deployed.** As agreed, the hosting and merge decisions are
  still open.
