"""Step 8: automatic checks for data leakage, feature consistency and reproducibility.

Each check prints PASS/FAIL and the details go to reports/pipeline_checks.json.
The script exits with an error if any check fails, so `dvc repro` stops loudly.

Usage:  python src/check_pipeline.py   (after train.py)
"""
import json
import os
import sys

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.metrics.pairwise import cosine_similarity  # noqa: E402

from common import PROJECT_ROOT, good_threshold, load_params, to_label  # noqa: E402
from train import load_split  # noqa: E402


def find_tfidf(pipe):
    """Return the fitted TfidfVectorizer inside a pipeline, or None."""
    feats = pipe.named_steps.get("features")
    if isinstance(feats, TfidfVectorizer):
        return feats
    for _, step in getattr(feats, "transformer_list", []):
        if isinstance(step, TfidfVectorizer):
            return step
    return None


def main():
    params = load_params()
    seed = params["split"]["seed"]
    splits = {s: load_split(s, params) for s in ["train", "val", "test"]}
    train = splits["train"]
    selection = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    models = {"classification": joblib.load(PROJECT_ROOT / "models" / "classifier.joblib"),
              "regression": joblib.load(PROJECT_ROOT / "models" / "regressor.joblib")}
    results = {}

    def check(name, passed, **details):
        results[name] = {"passed": bool(passed), **details}
        print(f"[{'PASS' if passed else 'FAIL'}] {name}  {details}")

    # 1. No repository in more than one split
    pairs = [("train", "val"), ("train", "test"), ("val", "test")]
    shared = {f"{a}-{b}": len(set(splits[a].repo_full_name) & set(splits[b].repo_full_name))
              for a, b in pairs}
    check("no_repository_in_two_splits", sum(shared.values()) == 0, shared_repositories=shared)

    # 2. No identical README text in more than one split (ignoring case and spacing)
    norm = {s: set(df.content.str.lower().str.split().str.join(" ")) for s, df in splits.items()}
    dup = {f"{a}-{b}": len(norm[a] & norm[b]) for a, b in pairs}
    check("no_identical_text_in_two_splits", sum(dup.values()) == 0, shared_texts=dup)

    # 3. No near-duplicate READMEs across splits (same similarity measure as split_data.py)
    thr = params["split"]["near_dup_threshold"]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(5, 5))
    vec.fit(np.concatenate([df.content.to_numpy() for df in splits.values()]))
    mat = {s: vec.transform(df.content) for s, df in splits.items()}
    max_sim, n_close = {}, {}
    for a, b in pairs:
        sim = cosine_similarity(mat[a], mat[b])
        max_sim[f"{a}-{b}"] = round(float(sim.max()), 3)
        n_close[f"{a}-{b}"] = int((sim >= thr).sum())
    check("no_near_duplicates_across_splits", sum(n_close.values()) == 0,
          threshold=thr, pairs_above_threshold=n_close, highest_similarity=max_sim)

    # 4. Threshold for good/bad comes from training scores only
    expected = good_threshold(train.readme_quality_score, params)
    check("threshold_from_training_data_only", expected == selection["good_threshold"],
          threshold_used=selection["good_threshold"], train_median=expected)

    # 5. TF-IDF inside each saved model was fitted on the training READMEs only
    for task, pipe in models.items():
        tf = find_tfidf(pipe)
        if tf is None:
            check(f"tfidf_fitted_on_train_only_{task}", True, note="model has no TF-IDF step")
            continue
        refit = clone(tf).fit(train.content)
        with_val = clone(tf).fit(np.concatenate([train.content, splits["val"].content]))
        same_vocab = refit.vocabulary_ == tf.vocabulary_
        same_idf = same_vocab and np.allclose(refit.idf_, tf.idf_)
        check(f"tfidf_fitted_on_train_only_{task}", same_vocab and same_idf,
              vocabulary_size=len(tf.vocabulary_),
              matches_fit_on_train=bool(same_vocab and same_idf),
              matches_fit_on_train_plus_val=bool(with_val.vocabulary_ == tf.vocabulary_))

    # 6. Same number of feature columns for train/val/test, matching what the model expects
    for task, pipe in models.items():
        widths = {}
        for s, df in splits.items():
            out = pipe.named_steps["features"].transform(df.content) \
                if "features" in pipe.named_steps else df[["content"]]
            widths[s] = int(out.shape[1])
        expected_width = getattr(pipe.named_steps["model"], "n_features_in_", widths["train"])
        preds = {s: int(len(pipe.predict(df.content))) for s, df in splits.items()}
        ok = len(set(widths.values())) == 1 and widths["train"] == expected_width and \
            all(preds[s] == len(splits[s]) for s in splits)
        check(f"consistent_feature_columns_{task}", ok, feature_columns=widths,
              model_expects=int(expected_width), prediction_lengths=preds)

    # 7. Retraining with the same seed gives the same predictions as the saved model
    thr_label = selection["good_threshold"]
    targets = {"classification": to_label(train.readme_quality_score, thr_label),
               "regression": train.readme_quality_score.to_numpy()}
    val_text = splits["val"].content
    for task, pipe in models.items():
        p1 = clone(pipe).fit(train.content, targets[task]).predict(val_text)
        p2 = clone(pipe).fit(train.content, targets[task]).predict(val_text)
        saved = pipe.predict(val_text)
        check(f"reproducible_with_fixed_seed_{task}",
              np.allclose(p1, p2) and np.allclose(p1, saved),
              algorithm=selection[task]["algorithm"], seed=seed,
              two_retrains_identical=bool(np.allclose(p1, p2)),
              retrain_matches_saved_model=bool(np.allclose(p1, saved)))

    out = PROJECT_ROOT / "reports" / "pipeline_checks.json"
    out.write_text(json.dumps(results, indent=2))
    failed = [k for k, v in results.items() if not v["passed"]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        sys.exit(f"Failed checks: {failed}")


if __name__ == "__main__":
    main()
