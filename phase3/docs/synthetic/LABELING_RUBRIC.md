# Synthetic labeling rubric: `original-pattern-v1`

**The labels are simulated ground truth** (`label_source = synthetic_simulated`). They are not
human annotations, never count as human feedback, and are never used for retraining.

## Why this rubric

The original label `readme_quality_score` (0-100, from the Kaggle dataset) has no documented
definition. In this project, "good" just means a score of 61 or more, and 61 is the median of
the training split.

On the Phase 1 training split the score mostly follows README length, code blocks, headings,
badges and the presence of Install / Usage / License / Contributing sections. Nothing in the
data rewards clarity or penalises filler.

Two options were put to DA on 2026-12-02: an independent quality rubric, or copying the
original score's pattern. **DA chose to copy the original score's pattern.**

## The formula

```
points = 2.68
       + 3.58 x ln(1 + words)            + 2.76 x ln(1 + headings)
       + 6.62 x ln(1 + code blocks)      + 1.95 x ln(1 + links)
       + 0.53 x ln(1 + images)           + 0.97 x ln(1 + list items)
       + 9.35 x ln 2 if badges           + 7.51 x ln 2 if an install/setup/getting-started heading
       + 5.29 x ln 2 if a usage/example heading
       + 7.47 x ln 2 if a license heading
       + 4.15 x ln 2 if a contributing heading
score  = round(points), clipped to 0-100
label  = good if score >= 61, else bad
```

The counts come from the Phase 1 feature extractor (`src/features.py`, unchanged). These are
the same structure features Model A uses.

**How the points were set.** A linear regression with non-negative weights, on log(1 + feature),
fitted to `readme_quality_score` on the Phase 1 **train split only** (653 READMEs). Re-run it
with `phase3.synthetic.rubric.fit_original_pattern()`; a test checks that it reproduces the
frozen weights.

**Fit on the validation split:**
- MAE 6.08 against the original score.
- 89.9% agreement with the original good/bad label.
- Macro-F1 0.898 against the original label.

Characters, lines and table rows got weight 0, because words, headings and code blocks already
carry that information.

## How the 8 requested criteria map to it

| Criterion | How this rubric covers it |
|---|---|
| Project clarity, description quality | Only through length (words). The formula cannot read meaning. |
| Installation instructions | Install/setup heading present (+5.2 points) and code blocks. |
| Usage instructions | Usage/example heading present (+3.7) and code blocks. |
| Technical completeness | Headings, code blocks, links, list items. |
| Organisation | Number of Markdown headings. |
| Relevance of content | **Not measured.** Filler raises the score. |
| Useful information | Links, images, license and contributing sections. |

## Independence from Model A

The labels use only the README text, through the Phase 1 feature extractor, plus weights
learned from the original dataset labels. They never use:
- Model A's predictions
- Model A's probabilities
- Model A's scores
- Model A's TF-IDF vocabulary

A test checks that the rubric module does not import the model loaders.

## Limitations (read before using the results)

1. **Same features as Model A.** Model A uses these 14 structure features plus 20,000 TF-IDF
   words. So agreement between Model A and these labels is naturally high on typical READMEs.
   High simulated accuracy therefore says that Model A copies this pattern, not that it
   judges README quality well.
2. **Length and structure are rewarded; content is not.** Padded or repeated READMEs can be
   labelled good. This is the accepted consequence of DA's choice, and it matches
   Phase 2 risk R2.
3. **Approximation.** The formula explains about 87% of the original score's variance, not
   all of it. Its labels differ from what the original (unknown) scorer would give, by about
   6 points on average.
4. **Keyword headings.** Section detection depends on heading keywords in English. Spanish or
   German headings ("Instalación", "Verwendung") and unusual headings ("Bootstrapping") are not
   recognised, so those READMEs get fewer points. That is how the original pattern behaves
   too, but it is not a fair judgement of quality.
5. **No rater noise.** The labels are a deterministic function of the text. Real labels would
   be noisier.
6. **Not for retraining.** Synthetic labels are not eligible training data: the retraining
   pipeline refuses `synthetic_simulated` labels.
