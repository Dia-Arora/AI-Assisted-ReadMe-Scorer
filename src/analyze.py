"""Step 7: feature importance and error analysis for the two SELECTED models.

Everything here uses the VALIDATION set, so the test set stays untouched and
nothing learned from these errors leaks into the final test numbers.
No repository names or README text are written out; rows are identified by
the dataset's numeric `id` only.

Usage:  python src/analyze.py   (after train.py)
Writes: reports/feature_importance_classification.csv
        reports/feature_importance_regression.csv
        reports/structure_permutation_importance.csv
        reports/error_analysis_classification.csv
        reports/error_analysis_regression.csv
        reports/error_analysis.md
        reports/figures/importance_*.png
"""
import json
import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import joblib  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import sparse  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.metrics import f1_score, mean_absolute_error  # noqa: E402
from sklearn.pipeline import FeatureUnion  # noqa: E402

from common import PROJECT_ROOT, load_params, to_label  # noqa: E402
from features import StructureFeatures, structure_frame  # noqa: E402
from train import load_split  # noqa: E402

REPORTS = PROJECT_ROOT / "reports"
FIG = REPORTS / "figures"
STRUCT_NAMES = list(StructureFeatures().get_feature_names_out())


# ---------------------------------------------------------------- importance
def feature_names(features_step):
    """Readable names for the columns produced by a pipeline's "features" step."""
    parts = features_step.transformer_list if isinstance(features_step, FeatureUnion) \
        else [("only", features_step)]
    names = []
    for _, step in parts:
        last = step.steps[0][1] if hasattr(step, "steps") else step
        if isinstance(last, TfidfVectorizer):
            names += [f"word: {w}" for w in last.get_feature_names_out()]
        else:
            names += [f"structure: {n}" for n in STRUCT_NAMES]
    return names


def model_importance(pipe):
    """Importance built into the model: coefficients (linear) or gain (LightGBM)."""
    if "features" not in pipe.named_steps:
        return None
    names = feature_names(pipe.named_steps["features"])
    model = pipe.named_steps["model"]
    if hasattr(model, "coef_"):
        coef = np.ravel(model.coef_)
        return pd.DataFrame({"feature": names, "value": coef, "importance": np.abs(coef),
                             "method": "coefficient (positive = pushes towards 'good'/higher)"})
    if hasattr(model, "booster_"):
        gain = model.booster_.feature_importance(importance_type="gain")
        return pd.DataFrame({"feature": names, "value": gain, "importance": gain,
                             "method": "LightGBM total gain"})
    return None  # e.g. HistGradientBoosting: use permutation importance only


def structure_permutation(pipe, X, y, score_fn, higher_is_better, seed, repeats=10):
    """How much the validation score drops when one structure feature is shuffled.

    The structure features are always the LAST 14 columns of the "features"
    output, so we shuffle those columns directly and re-use the fitted model.
    """
    Xt = pipe.named_steps["features"].transform(X)
    is_sparse = sparse.issparse(Xt)
    S = Xt[:, -len(STRUCT_NAMES):]
    S = S.toarray() if is_sparse else np.asarray(S)
    rest = Xt[:, :-len(STRUCT_NAMES)]
    model = pipe.named_steps["model"]

    def score(S_new):
        full = sparse.hstack([rest, sparse.csr_matrix(S_new)]).tocsr() if is_sparse \
            else np.hstack([rest, S_new])
        return score_fn(y, model.predict(full))

    base = score(S)
    rng = np.random.default_rng(seed)
    rows = []
    for j, name in enumerate(STRUCT_NAMES):
        drops = []
        for _ in range(repeats):
            S_perm = S.copy()
            S_perm[:, j] = rng.permutation(S_perm[:, j])
            new = score(S_perm)
            drops.append(base - new if higher_is_better else new - base)
        rows.append({"feature": name, "mean_score_drop": np.mean(drops),
                     "std": np.std(drops)})
    return pd.DataFrame(rows).sort_values("mean_score_drop", ascending=False), base


def barh(series, title, xlabel, path, color="#4C72B0"):
    fig, ax = plt.subplots(figsize=(7, max(3, 0.28 * len(series))))
    series.plot.barh(ax=ax, color=color)
    ax.invert_yaxis()
    ax.set(title=title, xlabel=xlabel)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------- error analysis
def describe_rows(texts):
    """A few numbers per README that help explain errors (no text is kept)."""
    feats = structure_frame(texts)
    non_ascii = [sum(ord(c) > 127 for c in t) / max(len(t), 1) for t in texts]
    return pd.DataFrame({
        "n_chars": feats["n_chars"], "n_headings": feats["n_headings"],
        "n_code_blocks": feats["n_code_blocks"], "n_links": feats["n_links"],
        "n_images": feats["n_images"], "has_install_section": feats["has_install_section"],
        "non_ascii_ratio": np.round(non_ascii, 3),
    })


def main():
    params = load_params()
    seed = params["split"]["seed"]
    selection = json.loads((PROJECT_ROOT / "models" / "selection.json").read_text())
    thr = selection["good_threshold"]
    val = load_split("val", params)
    X, y_score = val["content"], val["readme_quality_score"].to_numpy()
    y_cls = to_label(y_score, thr)
    info = describe_rows(X.tolist())
    md = ["# Feature importance and error analysis (validation set)", "",
          "Generated by `src/analyze.py` for the two selected models. Rows are identified by "
          "dataset `id` only; no repository names or README text are saved.", ""]

    # ---------------- classification
    clf = joblib.load(PROJECT_ROOT / "models" / "classifier.joblib")
    algo_c = selection["classification"]["algorithm"]
    imp = model_importance(clf)
    if imp is not None:
        imp = imp.sort_values("importance", ascending=False)
        imp.to_csv(REPORTS / "feature_importance_classification.csv", index=False)
        if (imp["value"] < 0).any():  # linear model: show both directions
            # words only here; structure features are in the permutation plot
            words = imp[imp.feature.str.startswith("word")]
            top = pd.concat([words.nlargest(15, "value"), words.nsmallest(15, "value")])
            top = top.set_index("feature")["value"].sort_values(ascending=False)
            barh(top, f"{algo_c}: top word coefficients\n(+ = predicts good, - = predicts bad)",
                 "coefficient", FIG / "importance_classification.png")
        else:
            barh(imp.head(25).set_index("feature")["importance"], f"{algo_c}: top features",
                 imp["method"].iloc[0], FIG / "importance_classification.png")
    perm_c, base_c = structure_permutation(
        clf, X, y_cls, lambda a, b: f1_score(a, b, average="macro"), True, seed)
    perm_c.insert(0, "task", "classification")

    pred_c = clf.predict(X)
    wrong = pred_c != y_cls
    err_c = pd.DataFrame({"id": val["id"], "true_score": y_score, "true_label": y_cls,
                          "predicted_label": pred_c,
                          "distance_to_threshold": np.abs(y_score - thr)}).join(info)
    err_c[wrong].sort_values("distance_to_threshold", ascending=False).to_csv(
        REPORTS / "error_analysis_classification.csv", index=False)

    near = err_c["distance_to_threshold"] <= 10
    md += [f"## Classification: {algo_c}", "",
           f"- Validation macro-F1 {base_c:.3f}; {wrong.sum()} of {len(val)} READMEs "
           f"misclassified ({(pred_c[wrong] == 1).sum()} bad READMEs called good, "
           f"{(pred_c[wrong] == 0).sum()} good READMEs called bad).",
           f"- {int((wrong & near).sum())} of the {wrong.sum()} errors have a true score within "
           f"10 points of the threshold ({thr:g}); only {int(near.sum())} of {len(val)} READMEs "
           "are that close overall. Error rate within ±10 of the threshold: "
           f"{(wrong & near).sum() / max(near.sum(), 1):.0%}; further away: "
           f"{(wrong & ~near).sum() / max((~near).sum(), 1):.0%}.",
           "", "Median feature values, misclassified vs correct:", "",
           pd.DataFrame({"misclassified": err_c[wrong].median(numeric_only=True),
                         "correct": err_c[~wrong].median(numeric_only=True)})
           .drop(["id", "true_label", "predicted_label"]).round(3).to_markdown(), ""]
    if imp is not None:
        words = imp[imp.feature.str.startswith("word")]
        structs = imp[imp.feature.str.startswith("structure")]
        md += ["Strongest words/phrases towards **good**: "
               + ", ".join(f"`{w[6:]}`" for w in words.nlargest(12, "value").feature),
               "", "Strongest words/phrases towards **bad**: "
               + ", ".join(f"`{w[6:]}`" for w in words.nsmallest(12, "value").feature),
               "", "Structure features by coefficient size:", "",
               structs[["feature", "value"]].round(3).to_markdown(index=False), ""]

    # ---------------- regression
    reg = joblib.load(PROJECT_ROOT / "models" / "regressor.joblib")
    algo_r = selection["regression"]["algorithm"]
    imp_r = model_importance(reg)
    if imp_r is not None:
        imp_r = imp_r.sort_values("importance", ascending=False)
        imp_r.to_csv(REPORTS / "feature_importance_regression.csv", index=False)
        top = imp_r.head(25).set_index("feature")["importance"]
        barh(top / top.sum() * 100 if imp_r["value"].min() >= 0 else top,
             f"{algo_r}: top 25 features", "% of the top-25 gain"
             if imp_r["value"].min() >= 0 else imp_r["method"].iloc[0],
             FIG / "importance_regression.png", color="#55A868")
    perm_r, base_r = structure_permutation(
        reg, X, y_score, lambda a, b: mean_absolute_error(a, np.clip(b, 0, 100)), False, seed)
    perm_r.insert(0, "task", "regression")

    perm = pd.concat([perm_c, perm_r])
    perm.round(4).to_csv(REPORTS / "structure_permutation_importance.csv", index=False)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, (task, part), xlabel in zip(axes, perm.groupby("task", sort=False),
                                        ["drop in macro-F1", "increase in MAE"]):
        part.set_index("feature")["mean_score_drop"].plot.barh(ax=ax, xerr=part["std"],
                                                               color="#C44E52")
        ax.invert_yaxis()
        ax.set(title=f"{task}: shuffle one structure feature", xlabel=xlabel)
    fig.tight_layout()
    fig.savefig(FIG / "importance_structure_permutation.png", dpi=120)
    plt.close(fig)

    pred_r = np.clip(reg.predict(X), 0, 100)
    err = pred_r - y_score
    err_r = pd.DataFrame({"id": val["id"], "true_score": y_score,
                          "predicted_score": np.round(pred_r, 1),
                          "error": np.round(err, 1), "abs_error": np.round(np.abs(err), 1)}
                         ).join(info).sort_values("abs_error", ascending=False)
    err_r.to_csv(REPORTS / "error_analysis_regression.csv", index=False)
    bucket = pd.cut(y_score, [-1, 30, 50, 70, 85, 100],
                    labels=["0-30", "31-50", "51-70", "71-85", "86-100"])
    by_bucket = pd.DataFrame({"abs_error": np.abs(err), "error": err, "bucket": bucket}) \
        .groupby("bucket", observed=False).agg(n=("error", "size"), MAE=("abs_error", "mean"),
                                               mean_signed_error=("error", "mean")).round(2)
    big = err_r["abs_error"] >= 10
    md += [f"## Regression: {algo_r}", "",
           f"- Validation MAE {base_r:.2f}. {int(big.sum())} of {len(val)} READMEs have an "
           "absolute error of 10 points or more (listed in error_analysis_regression.csv).",
           "", "Error by true-score range (signed error > 0 means the model predicts too high):",
           "", by_bucket.to_markdown(), "",
           "Median feature values, large errors (≥10) vs the rest:", "",
           pd.DataFrame({"large_error": err_r[big].median(numeric_only=True),
                         "rest": err_r[~big].median(numeric_only=True)})
           .drop(["id"]).round(3).to_markdown(), ""]
    if imp_r is not None:
        md += ["Top 15 features by LightGBM gain:" if "gain" in imp_r["method"].iloc[0]
               else "Top 15 features:", "",
               imp_r.head(15)[["feature", "importance"]].round(1).to_markdown(index=False), ""]

    md += ["## Structure features: permutation importance (both models)", "",
           "Shuffle one structure feature across validation READMEs and measure how much the "
           "score gets worse (10 repeats). Larger = the model relies on it more.", "",
           perm.round(4).to_markdown(index=False), ""]
    (REPORTS / "error_analysis.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
