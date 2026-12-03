"""SHAP explanations for Model A (classifier and regressor), without changing the models.

Model A's inputs are 20,014 columns: 20,000 TF-IDF word/phrase columns + 14 README
structure features (log-scaled, then standardised inside the pipeline).

Explainers (chosen for the actual model types)
  * Classifier = Logistic Regression -> shap.LinearExplainer with an Independent masker
    built from the TRAINING split (653 READMEs). Exact for a linear model; values are in
    log-odds of "good". Works directly on the sparse TF-IDF matrix.
  * Regressor = LightGBM -> shap.TreeExplainer (exact tree SHAP). Values are in score
    points. For a sparse input SHAP returns its values as a scipy sparse matrix; rows are
    densified in small batches so both models return plain arrays (checked: sparse and
    dense give identical values). Every explanation is checked for additivity
    (base value + sum of SHAP values == raw model output) and fails loudly otherwise.

Limitations
  * Explanations describe the MODEL, not README quality: the model mostly follows
    length/structure, so SHAP will show that too.
  * TF-IDF columns are individual words/phrases. A single word's contribution is small
    and depends on the rest of the text; we therefore also report the total of all word
    columns ("words and phrases combined") next to the structure features.
  * Structure features are explained on the model's transformed scale; the raw counts
    are shown alongside for readability.
  * Global importance is the mean |SHAP| over a split (default: validation, 139 READMEs);
    dense conversion is done in batches to keep memory low (20,014 floats per README).

CLI (project root, main venv):
    python -m phase3.explain.shap_explainer explain --file path/to/README.md
    python -m phase3.explain.shap_explainer global --split val
"""
import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

from phase3.core.settings import OUTPUTS_DIR, PROJECT_ROOT

for p in (PROJECT_ROOT / "phase2" / "src", PROJECT_ROOT / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import p2common  # noqa: E402  (Phase 2 loader; registry-aware in the API)
from features import structure_features  # noqa: E402

STRUCTURE_NAMES = {
    "n_chars": "Length in characters", "n_words": "Length in words",
    "n_lines": "Number of lines", "n_headings": "Number of headings",
    "n_code_blocks": "Number of code blocks", "n_links": "Number of links",
    "n_images": "Number of images", "n_list_items": "Number of list items",
    "n_table_rows": "Number of table rows", "has_badges": "Has badges",
    "has_install_section": "Has an installation section",
    "has_usage_section": "Has a usage/example section",
    "has_license_section": "Has a license section",
    "has_contributing_section": "Has a contributing section",
}
ADDITIVITY_TOL = 1e-6
OUT_DIR = OUTPUTS_DIR / "shap"


class AdditivityError(RuntimeError):
    pass


def display_name(feature):
    kind, _, name = feature.partition("__")
    if kind == "tfidf":
        return f'word/phrase "{name}"'
    return STRUCTURE_NAMES.get(name, name)


@lru_cache(maxsize=1)
def _explainers():
    import shap
    clf, reg = p2common.load_models()
    train = p2common.load_split("train")["content"].tolist()
    background = clf[:-1].transform(train)
    lin = shap.LinearExplainer(clf[-1], shap.maskers.Independent(background,
                                                                 max_samples=len(train)))
    tree = shap.TreeExplainer(reg[-1])
    names = np.asarray(clf[:-1].get_feature_names_out())
    reg_names = np.asarray(reg[:-1].get_feature_names_out())
    return clf, reg, lin, tree, names, reg_names


def _classifier_shap(texts):
    clf, _, lin, _, names, _ = _explainers()
    X = clf[:-1].transform(texts)
    ex = lin(X)
    values = np.asarray(ex.values)
    base = np.asarray(ex.base_values, dtype=float).reshape(-1)
    logit = clf[-1].decision_function(X)
    err = np.abs(values.sum(1) + base - logit).max()
    if err > ADDITIVITY_TOL:
        raise AdditivityError(f"classifier SHAP additivity error {err:.3g}")
    return values, base, logit, names


def _regressor_shap(texts, batch=64):
    _, reg, _, tree, _, names = _explainers()
    vals, bases, raws = [], [], []
    for i in range(0, len(texts), batch):
        X = reg[:-1].transform(texts[i:i + batch])
        Xd = X.toarray() if hasattr(X, "toarray") else np.asarray(X)   # plain arrays
        ex = tree(Xd)
        raw = reg[-1].predict(Xd)
        v = np.asarray(ex.values)
        b = np.asarray(ex.base_values, dtype=float).reshape(-1)
        err = np.abs(v.sum(1) + b - raw).max()
        if err > 1e-6 * max(1.0, np.abs(raw).max()):
            raise AdditivityError(f"regressor SHAP additivity error {err:.3g}")
        vals.append(v), bases.append(b), raws.append(raw)
    return np.vstack(vals), np.concatenate(bases), np.concatenate(raws), names


def _top(values, names, raw_struct, k):
    order = np.argsort(values)
    def row(i):
        f = str(names[i])
        kind, _, short = f.partition("__")
        item = {"feature": f, "name": display_name(f), "shap": round(float(values[i]), 5)}
        if kind == "structure":
            item["value"] = raw_struct.get(short)
        return item
    pos = [row(i) for i in order[::-1][:k] if values[i] > 0]
    neg = [row(i) for i in order[:k] if values[i] < 0]
    return pos, neg


def _groups(values, names):
    is_word = np.char.startswith(names.astype(str), "tfidf__")
    return {"words_and_phrases_combined": round(float(values[is_word].sum()), 5),
            "structure_features_combined": round(float(values[~is_word].sum()), 5)}


def explain_text(text, top_k=10):
    """Explain one README for both models. Returns a JSON-serialisable dict."""
    raw_struct = structure_features(text)
    cv, cb, logit, cnames = _classifier_shap([text])
    rv, rb, raw, rnames = _regressor_shap([text])
    prob = float(1 / (1 + np.exp(-logit[0])))
    cpos, cneg = _top(cv[0], cnames, raw_struct, top_k)
    rpos, rneg = _top(rv[0], rnames, raw_struct, top_k)
    rgroups = _groups(rv[0], rnames)
    summary = (
        f"The regressor starts from an average score of {rb[0]:.1f} and predicts "
        f"{raw[0]:.1f} (shown clipped to 0-100). "
        f"Structure features moved it by {rgroups['structure_features_combined']:+.1f} points "
        f"and words/phrases by {rgroups['words_and_phrases_combined']:+.1f}. "
        + (f"The biggest push up was: {rpos[0]['name']}. " if rpos else "")
        + (f"The biggest push down was: {rneg[0]['name']}." if rneg else ""))
    return {
        "classifier": {
            "explainer": "LinearExplainer (exact, log-odds of 'good')",
            "base_value_log_odds": round(float(cb[0]), 5),
            "output_log_odds": round(float(logit[0]), 5),
            "probability_good": round(prob, 4),
            "towards_good": cpos, "towards_bad": cneg,
            "groups_log_odds": _groups(cv[0], cnames),
        },
        "regressor": {
            "explainer": "TreeExplainer (exact tree SHAP, score points)",
            "base_value": round(float(rb[0]), 4),
            "raw_output": round(float(raw[0]), 4),
            "score_clipped": round(float(np.clip(raw[0], 0, 100)), 2),
            "raising_score": rpos, "lowering_score": rneg,
            "groups_points": rgroups,
        },
        "plain_language_summary": summary,
        "caveat": "SHAP explains what the model learned (mostly length and structure), not "
                  "whether the README is genuinely good. Word contributions depend on the "
                  "rest of the text.",
    }


def global_importance(texts):
    """Mean |SHAP| per feature for both models over a list of READMEs."""
    import pandas as pd
    out = {}
    cv, _, _, cnames = _classifier_shap(texts)
    rv, _, _, rnames = _regressor_shap(texts)
    for task, vals, names in (("classifier", cv, cnames), ("regressor", rv, rnames)):
        mean_abs = np.abs(vals).mean(0)
        df = pd.DataFrame({"feature": names.astype(str), "mean_abs_shap": mean_abs,
                           "mean_shap": vals.mean(0)})
        df["name"] = df.feature.map(display_name)
        df["group"] = np.where(df.feature.str.startswith("tfidf__"), "words_and_phrases",
                               "structure")
        df = df.sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
        total = df.mean_abs_shap.sum()
        groups = (df.groupby("group").mean_abs_shap.sum() / total).round(4).to_dict()
        out[task] = {"table": df, "group_share": groups,
                     "n_nonzero_features": int((mean_abs > 0).sum()), "n_rows": len(texts)}
    return out


def _plot(df, title, path, k=20):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    top = df.head(k).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(top.name, top.mean_abs_shap,
            color=["#4C78A8" if g == "structure" else "#F58518" for g in top.group])
    ax.set_xlabel("mean |SHAP value|")
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def write_global(split="val", out_dir=OUT_DIR):
    from phase3.core.versioning import code_version, describe_file
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    texts = p2common.load_split(split)["content"].tolist()
    res = global_importance(texts)
    summary = {"split": split, "n_rows": len(texts), "code_version": code_version(),
               "data": describe_file(f"data/processed/{split}.csv"),
               "models_md5": p2common.model_checksums(), "tasks": {}}
    units = {"classifier": "log-odds of 'good'", "regressor": "score points"}
    for task, r in res.items():
        r["table"].to_csv(out_dir / f"global_importance_{task}.csv", index=False)
        _plot(r["table"], f"Model A {task}: top features by mean |SHAP| ({split})",
              out_dir / f"global_importance_{task}.png")
        summary["tasks"][task] = {
            "unit": units[task], "group_share_of_mean_abs_shap": r["group_share"],
            "n_features_with_nonzero_shap": r["n_nonzero_features"],
            "top10": r["table"].head(10)[["name", "mean_abs_shap"]].round(5)
                     .to_dict(orient="records")}
    (out_dir / "global_importance_summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description="SHAP explanations for Model A")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("explain")
    e.add_argument("--file", required=True)
    e.add_argument("--top-k", type=int, default=10)
    g = sub.add_parser("global")
    g.add_argument("--split", default="val", choices=["train", "val", "test"])
    args = ap.parse_args(argv)
    if args.cmd == "explain":
        print(json.dumps(explain_text(Path(args.file).read_text(encoding="utf-8"),
                                      args.top_k), indent=2))
    else:
        print(json.dumps(write_global(args.split), indent=2))


if __name__ == "__main__":
    main()
