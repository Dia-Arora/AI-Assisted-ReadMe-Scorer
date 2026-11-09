# Phase 2, Step 2: Model Risk and Quality Assessment of Model A

Date: 2026-11-09. Everything in this report comes from `python phase2/src/run_assessment.py`
and `pytest phase2/tests`. All numbers can be found in the CSV/JSON files next to this report.

**Model under review (unchanged from Phase 1):**

| part | file | pipeline | Phase 1 result |
|---|---|---|---|
| classifier | `models/classifier.joblib` | TF-IDF + README structure features + Logistic Regression (C=1) | test macro F1 0.900 |
| regressor | `models/regressor.joblib` | TF-IDF + README structure features + LightGBM (7 leaves, lr 0.05, 300 trees) | test MAE 4.18 |
| threshold | `models/selection.json` | score ≥ 61 = "good" (61 = train-set median) | not validated |

**How we kept Phase 1 safe.** We did no retraining and changed no parameters. All new code,
tests and reports live in `phase2/`. Before and after every run, the MD5 checksums of
`classifier.joblib`, `regressor.joblib` and `selection.json` are compared with
`phase2/model_checksums.json`. They match each other and the hashes in `dvc.lock`
(`run_summary.json`: `models_unchanged: true`). The existing Phase 1 tests still pass (204/204).

**Which data we used.**
- The **validation set** (139 READMEs) is used for every analysis.
- The **test set** is never used in the threshold analysis. Its only use is in the bias
  section, as a second, report-only view (val+test pooled, 280 READMEs), because some
  groups are very small. No decision in this report is based on it.
- The **training set** is used only for reference statistics: the README length range for
  warnings, and the bootstrap of the median.

**Facts vs assumptions.** Sentences marked **Finding** are measured results. Sentences
marked **Assumption** or **Interpretation** are our judgement.

> **Most important limitation (from Phase 1, confirmed here).** The label
> `readme_quality_score` looks rule-generated and follows README length and structure.
> Model A learns to copy that score very well. **No check in this report can say whether
> the score matches human opinion of README quality**, because we have no human labels.

---

## Test suite summary

`pytest phase2/tests` gives **110 passed, 6 xfailed, 0 failed**.

An *xfail* test describes behaviour we **want** before deployment that the model does
**not** have today. These are known problems, recorded on purpose rather than hidden.
They use `strict=True`, so the suite will report it if one of them starts passing.

| file | what it checks | passed | known problems (xfail) |
|---|---|---:|---:|
| `test_input_validation.py` | edge cases on the raw models and on the proposed input wrapper | 67 | 3 |
| `test_reliability.py` | small edits, determinism, calibration, agreement between classifier and regressor | 31 | 3 |
| `test_bias_and_threshold.py` | model integrity, language/length/repo-type error, threshold checks | 12 | 0 |

The six known problems:
1. Filler text with many headings, code blocks and lists is rated **good** (score 64.9, P(good) 0.96).
2. A short but complete README is rated **bad** (score 28.9).
3. A 1-million-character file of random words is **classified good** while the regressor gives it ~29.
4. Pasting a README twice raises its score by +7.3 points on average.
5. Appending 5 filler sections raises the score by +10.3 points and flips 22% of labels.
6. The classifier and "regressor score ≥ 61" disagree on 10% of validation READMEs (the target was ≥ 95% agreement).

---

## 1. Input validation and edge cases

We fed 29 unusual inputs to the **raw saved models** (`edge_cases.csv`), then fed the same
inputs to a proposed wrapper `phase2/src/safe_predict.py`. The wrapper checks the input
and then calls the unchanged models.

**Findings (raw models):**

| input | result |
|---|---|
| empty `""` / whitespace only | **No error.** Scored 4.45, "bad". An empty file gets a score with no warning. |
| 500 newlines | scored 12.0, "bad" |
| one word / title only / one sentence | 4.5–6.9, "bad" |
| 3.9 million characters (a real README × 20) | no crash, 1.8 s. **Classifier "good" (0.97) but regressor 57**, so the two parts disagree |
| 1 million characters of random words | no crash, 0.4 s. **Classifier "good" (0.72) but regressor 28.7**, so the two parts disagree |
| 500,000 × "a" | 13.3, "bad" |
| good README with all headings removed | 65.3 → **43.7** (good → bad) |
| good README without the Installation…Usage sections | 65.3 → **45.5** (good → bad) |
| emoji-heavy, HTML only, symbols only, base64 blob, null/control characters, unclosed code fence | no crash; all "bad" (5.6–21.7) |
| Chinese / Arabic text | no crash; "bad" (11.7 / 14.3). These samples are short repeated sentences, so this says nothing about language bias |
| Windows line endings (`\r\n`) | same score as `\n` (28.87 vs 28.87) |
| **None, NaN, pandas NA, int, list, dict, bytes** | **All 8 crash** (`AttributeError` / `TypeError` / `UnicodeDecodeError`) |
| a batch with one `None` inside | **the whole batch fails** |

**Findings (wrapper):** 0 crashes on all 29 inputs.
- It rejects with a clear reason: None, NaN, NA, numbers, lists, dicts, invalid UTF-8,
  empty or whitespace-only text, and text over 1,000,000 characters.
- It decodes valid UTF-8 bytes and gives the same score as the string.
- It adds warnings: `very_short` (below the 1st percentile of training word counts),
  `very_long` (above the training maximum), `no_headings`, `mostly_non_text`,
  `control_chars`, `models_disagree`, `near_threshold` (within 5 points of 61) and
  `score_clipped`.

**Interpretation.** Edge cases don't break the models when the input is a string. Outputs
always stay inside 0–100 and 0–1. The real risks are that empty or garbage text is scored
without any warning, that non-string input crashes, and that giant inputs make the
classifier and regressor disagree. The wrapper (or something like it) must sit in front
of the models in any API.

---

## 2. Prediction reliability

### 2a. Small edits (validation set, 139 READMEs, `perturbation_summary.csv`)

**Assumption (our tolerance):** an "unusually large" change is more than **10 score points**
(about 3× the validation MAE of 3.30).

| edit | mean change | 95% of changes within | largest change | label flips | flips of clear cases (>10 pts from 61) |
|---|---:|---:|---:|---:|---:|
| trailing whitespace | +0.07 | 0.06 | 3.1 | 0% | 0% |
| Windows line endings | +0.06 | 0.19 | 2.1 | 0% | 0% |
| extra blank lines | +0.46 | 2.99 | 5.1 | 2.2% | 0% |
| lowercase everything | 0.00 | 0.00 | 0.0 | 0% | 0% |
| typos in 2% of words | +0.02 | 0.17 | 0.6 | 0% | 0% |
| delete one text line | −0.27 | 1.66 | 5.9 | 0% | 0% |
| delete one heading line | −0.85 | 4.21 | 7.4 | 0.7% | 0% |
| add one short section | +0.78 | 4.04 | 6.7 | 0% | 0% |
| **paste the README twice** | **+7.32** | 17.5 | 24.4 | 10.1% | 6.9% |
| **append 5 filler sections** | **+10.33** | 21.9 | 29.6 | 22.3% | 18.4% |

**Finding.** Small, meaning-preserving edits never moved a score by more than 7.4 points,
and they never flipped a README that was far from the threshold. The model is stable for
normal editing.

**Finding.** Adding *length or structure without new information* raises the score a lot.
This is a gaming risk: an author can raise their score by padding. It comes from the
label, which rewards length and structure.

### 2b. Classifier vs regressor (validation, `consistency_val.json`)

| check | result |
|---|---|
| classifier label = (regressor score ≥ 61) | **89.9%** (14 of 139 disagree) |
| disagreements within 5 points of 61 | 12 of 14 (mostly close calls) |
| who was right in the 14 disagreements | **regressor 11, classifier 3** |
| Spearman, P(good) vs regressor score | 0.948 |
| classifier macro F1 at 61 | 0.896 |
| **"regressor score ≥ 61" macro F1** | **0.956** |
| ROC AUC: classifier probability / regressor score | 0.964 / 0.992 |
| Brier score (classifier) | 0.072 |
| same input twice / batch vs one-by-one | identical / identical |
| raw regressor range on validation | 6.5 – 93.5 (never outside 0–100) |

Calibration (`consistency_val.json` → `calibration_bins`): when the classifier says above
0.9, all 50 READMEs were good. When it says below 0.1, 1 of 37 was good. The middle bins
are small (6–22 READMEs) and less reliable. In the 0.1–0.3 bin the model says ~19% while
7% were good.

**Interpretation.** The two models give sensible and mostly consistent outputs. One case
is not a close call: README 2118 has a true score of 75 and the regressor gives 76, but
the classifier says "bad" (0.35). On validation, the regressor's score used as a classifier
is **better** than the dedicated classifier. Both models were chosen using this same
validation set, so the gap may be a little optimistic. We did **not** check it on the test
set, because that would be a model-selection decision and needs your approval.

### 2c. New, hand-written READMEs (`new_readmes.csv`, no ground truth)

| README | words | our expectation (**assumption**) | score | label |
|---|---:|---|---:|---|
| short but well-written C library | 36 | good | 28.9 | bad |
| long, complete Python library | 176 | good | 65.3 | good (near threshold) |
| placeholder "my project" | 4 | bad | 5.4 | bad |
| 25 sections of lorem ipsum with lists and code | 1,827 | bad | **64.9** | **good (0.96)** |
| same short README in Chinese | 25 | good | 21.8 | bad |
| awesome-list (60 links) | 491 | unclear | 33.2 | bad |

**Interpretation.** On new inputs the model rewards size and structure, not content. That
is reasonable for copying the dataset score, but it is not what a user would call
"documentation quality".

---

## 3. Bias and model limitations

Two questions are kept apart:
- **Model bias**: is the model's *error* different for a group?
- **Label bias**: is the *dataset score itself* different for a group? The model copies the
  label, so a label bias is inherited, not created by the model.

Languages with fewer than 8 READMEs are pooled into "other". Group sizes are small (8–34),
so differences of 1–2 MAE points are within noise.

### 3a. Programming language (`bias_by_language_*.csv`)

"Language" is the repository's main GitHub language, **not** the language the README is written in.

Validation, MAE by language: C++ 1.8, Go 2.6, other 2.9, JavaScript 3.1, Shell 3.2,
Rust 3.4, Python 4.0, Ruby 4.0, Kotlin 4.1, CSS 4.8.

| test | validation p | val+test pooled p (report only) |
|---|---:|---:|
| absolute error differs by language (Kruskal-Wallis) | 0.14 | 0.38 |
| signed error (over/under-prediction) differs by language | 0.72 | 0.86 |
| **true score** differs by language | **0.04** | **0.002** |

**Finding.** There is no evidence that the model's error differs by language. Mean signed
error stays between −2.6 and +1.7 points in every group.
**Finding.** The *dataset scores* do differ by language. For example, the validation means
are Go 71.6, Ruby 71.5, JavaScript 47.9 and CSS 51.8. The model reproduces these
differences, so it predicts different scores for different languages because the label
does.
**Watch item (not proven bias).** In validation, C++ has the lowest label accuracy (0.75,
12 READMEs) and predicts "good" for 25% where 50% are good. In the pooled view, C++ is
0.83 and Java is 0.79. These groups are too small to conclude anything.

### 3b. README length (`bias_by_length_band_*.csv`)

| validation band | READMEs | median words | true score | predicted score | MAE | true good % | predicted good % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Q1 shortest | 35 | 168 | 36.9 | 35.8 | 3.8 | 5.7% | 8.6% |
| Q2 | 35 | 486 | 62.7 | 62.4 | 3.2 | 57% | 63% |
| Q3 | 34 | 822 | 69.9 | 68.5 | 3.0 | 79% | 71% |
| Q4 longest | 35 | 2,303 | 80.8 | 80.2 | 3.2 | 89% | 94% |

- Spearman, word count vs true score: **0.75** (pooled 0.81). Word count vs predicted score: 0.75 (pooled 0.82).
- Spearman, word count vs model error: −0.03 (pooled −0.14, p for bands = 0.07, not significant).

**Finding.** The model **does favour longer READMEs**, in two ways. It copies a label that
strongly favours length: only 5.7% of the shortest quarter are "good". It also *causes*
higher scores when length is added (Section 2a: +7 to +10 points). It does **not** add
extra error for long or short READMEs beyond what the label already contains.

### 3c. Simple but well-written READMEs

**Finding.** Only 3 validation READMEs (5 pooled) are in the shortest quarter *and* have both
an install and a usage section. Their true scores are 39–63 and the predictions are close
(36.7–65.9). That is too few to measure.
**Finding.** Our hand-written short, complete README scored 28.9 ("bad"). Without its code
example and License section it drops to 16.5.
**Interpretation.** Short, clear READMEs will usually get low scores. That is "correct"
with respect to the dataset label, but probably unfair by human judgement. We can't prove
the second part without human ratings.

### 3d. Repository type (`bias_by_repo_type_*.csv`)

**Assumption:** the repository type comes from a keyword rule on the repo name, description
and topics: list/resources (awesome, curated, list…), learning material (tutorial, course,
book…), otherwise software. Nobody has checked this rule by hand.

| validation | READMEs | true score | predicted | MAE | accuracy |
|---|---:|---:|---:|---:|---:|
| software | 117 | 63.8 | 63.1 | 3.26 | 0.89 |
| learning material | 12 | 57.7 | 55.9 | 3.85 | 0.92 |
| list / resources | 10 | 54.4 | 52.3 | 3.08 | 1.00 |

Kruskal-Wallis tests: error differs by type p = 0.78 (pooled 0.76); true score differs by
type p = 0.26 (pooled 0.90).
**Finding.** There is no evidence that different repository types receive different
treatment. The non-software groups are small.

---

## 4. Classification threshold (validation only; test set not used)

Files: `threshold_val.json`, `threshold_label_sweep_val.csv`, `threshold_decision_sweep_val.csv`,
`figures/val_score_distribution.png`, `figures/threshold_label_sweep.png`, `figures/threshold_decision_sweep.png`.

### 4a. Score distribution (validation)

- Mean 62.6, median 63, standard deviation 21.0. Percentiles: 10th 35, 25th 52, 75th 79, 90th 90.
- 61 sits at the 42nd percentile of validation, so 57.6% of validation READMEs are "good".
- **The 60–64 band is the busiest 5-point band (16 READMEs).** 15 READMEs lie within ±2
  points of 61 and 25 (18%) within ±5. Many READMEs are therefore close calls, and a
  1–2 point error flips their label.
- The train median (the rule that produced 61) has a bootstrap 95% interval of **59–64**,
  so 61 itself is a sample estimate. The validation median is 63.
- There is no natural gap in the distribution near 61 that would make it a "natural" cut.

### 4b. Different label thresholds T

The saved classifier was trained with T = 61. Re-labelling would mean retraining, which is
not allowed, so for other T values we classify with the saved regressor (score ≥ T). We
also score the saved classifier against labels at each T.

| T | % good | regressor P / R (good) | regressor macro F1 | confusion [TN FP; FN TP] | saved classifier macro F1 |
|---:|---:|---|---:|---|---:|
| 51 | 76% | 0.99 / 0.92 | 0.916 | [32 1; 8 98] | 0.803 |
| 55 | 68% | 0.97 / 0.95 | 0.934 | [41 3; 5 90] | 0.883 |
| 59 | 60% | 0.94 / 0.96 | 0.939 | [50 5; 3 81] | 0.910 |
| **61** | **58%** | **0.96 / 0.96** | **0.956** | **[56 3; 3 77]** | **0.896** |
| 63 | 55% | 0.97 / 0.95 | 0.957 | [61 2; 4 72] | 0.912 |
| 65 | 49% | 0.93 / 0.93 | 0.928 | [66 5; 5 63] | 0.884 |
| 69 | 45% | 0.96 / 0.81 | 0.896 | [75 2; 12 50] | 0.842 |
| 74 | 33% | 1.00 / 0.96 | 0.984 (best) | [93 0; 2 44] | 0.725 |

- Over T = 40–80, regressor macro F1 stays between 0.91 and 0.98. Inside the balanced
  range 50–70, 61 is within 0.001 of the best value (63: 0.957).
- The overall best is T = 74 (0.984), but it is only about 4 fewer mistakes out of 139.
  It would also change the meaning of "good" from "top ~half" to "top third". That is a
  product decision, not something F1 on 139 READMEs can settle.
- The saved classifier works only near 61 (0.90–0.91 for T 59–63) and falls quickly away
  from it (0.73 at 74, 0.68 at 41). **Changing T would require retraining the classifier.**

### 4c. Probability cut-off of the classifier (labels at 61)

| cut-off | precision | recall | macro F1 | [TN FP; FN TP] |
|---:|---:|---:|---:|---|
| 0.30 | 0.886 | 0.975 | 0.910 | [49 10; 2 78] |
| 0.35 | 0.897 | 0.975 | **0.918** | [50 9; 2 78] |
| 0.40 | 0.905 | 0.950 | 0.911 | [51 8; 4 76] |
| **0.50** | 0.902 | 0.925 | 0.896 | [51 8; 6 74] |
| 0.60 | 0.909 | 0.875 | 0.876 | [52 7; 10 70] |

A cut-off of 0.35 is better than 0.5 by 0.02 macro F1, which is 3 READMEs. The same
validation set already chose the classifier, so this gain is not reliable enough to act on.

### 4d. Recommendation

**Keep 61 for now, as a provisional threshold, and say clearly what it means.**
- *Why keep it:* it balances the classes, it is inside the uncertainty range of the train
  median (59–64), and on validation it performs as well as any threshold in the balanced
  50–70 range. The classifier was trained for it, and moving it means retraining.
- *Why it is not "validated" in a deeper sense:* 61 means "top ~half of this dataset's
  rule-based score". It is **not** a standard for good documentation, and only human
  ratings can make it one.
- *What to change around it:*
  1. Report READMEs scoring **56–66 (±5)** as "borderline" instead of a hard good/bad. That covers 18% of validation.
  2. Decide whether the label should come from the regressor (`score ≥ 61`) instead of a
     separate classifier. On validation that was more accurate (0.956 vs 0.896) and it
     removes the 10% disagreement. Confirm it once on the test set before adopting it
     (needs your approval).
  3. Do not move to 74 or change the 0.5 cut-off based on this data alone.

---

## 5. Risks and limitations

| # | risk / limitation | evidence | severity |
|---|---|---|---|
| R1 | Score copies a rule-based label tied to length and structure, never checked against human judgement | Phase 1; Spearman 0.75–0.81 with word count | **High** |
| R2 | Easy to game: padding or filler raises the score | +7.3 (duplicate), +10.3 (filler); lorem-ipsum README scored 64.9 "good" | **High** |
| R3 | Raw models crash on None/NaN/non-string; one bad row kills a whole batch | 8/8 invalid inputs crash | **High** (for an API) without the wrapper |
| R4 | Empty or garbage text is scored silently | empty → 4.45 with no warning | Medium |
| R5 | Classifier and regressor disagree on 10% of READMEs; users would see "score 76, bad" | 14/139, including one clear case | Medium |
| R6 | Short, well-written and non-English READMEs score low | hand-written examples 28.9 and 21.8 | Medium |
| R7 | Many READMEs sit near 61, so small errors flip labels | 18% of validation within ±5 points | Medium |
| R8 | Very large inputs (>1M chars) make the classifier say "good" against the regressor | 3.9M-char case: P(good) 0.97 vs score 57 | Low (with the wrapper's size limit) |
| R9 | Group analyses rest on small samples (8–34 per group) | group sizes | Limitation |
| R10 | The repository-type rule and the "new README" expectations are our assumptions | rule-based, hand-written | Limitation |

## 6. Suggested improvements before deployment

1. **Put the input wrapper in front of the model** (`phase2/src/safe_predict.py` or
   equivalent): reject invalid or empty input, cap the size, and return warnings with
   every prediction.
2. **Show uncertainty**: a "borderline" status for 56–66, plus the warnings.
3. **Settle the classifier/regressor disagreement**: derive the label from the regressor,
   or show only one of them (needs a decision and one test-set confirmation).
4. **Collect a small human-rated set** (for example 100–200 READMEs rated by 2–3 people)
   to check whether the score matches human opinion. This is the only way to validate the
   threshold and the "short but good" concern.
5. **Write a model card** for the registry that lists R1–R10, the training data period,
   and the statement "predicts the dataset's rule-based score".
6. **Monitor in production**: input length distribution vs training, the share of
   borderline predictions, the disagreement rate, and the rate of rejected inputs.
7. Optionally, reduce gaming: penalise repeated paragraphs or lorem-style filler. This
   needs a new model version, so it is out of scope for Model A.

## 7. Is Model A ready for the MLflow Model Registry?

**Yes, as a registered candidate (for example stage "Staging" or alias "candidate"), not
yet as a production model.**
- *Ready:* the files are intact and reproducible (checksums match `dvc.lock`), predictions
  are deterministic, outputs always stay in range, it is stable under normal edits, it
  shows no evidence of language or repository-type error bias, and its validation results
  match Phase 1.
- *Before "Production":* add the input wrapper (R3, R4), decide on the classifier/regressor
  disagreement (R5), and record R1, R2 and R6 in the model card so users know the score
  measures README size and structure, not true quality.

## 8. What remains unresolved

- No human labels, so whether the score reflects real documentation quality is unknown (R1).
- Whether "regressor ≥ 61" beats the classifier on the test set is not checked (it needs approval to use the test set for this decision).
- Group-level findings for small groups (C++, Java, non-software repositories) are inconclusive.
- README *natural* language (English vs others) is not in the data. Our non-English finding rests on one hand-written example.
- The wrapper is a tested proposal. It is not yet part of any serving code.
- The Phase 2 results are not logged to MLflow yet. This can be done when the model is registered.

## How to reproduce

```bash
source .venv/bin/activate
python phase2/src/run_assessment.py   # writes phase2/reports/*
pytest phase2/tests                   # 110 passed, 6 xfailed
```
