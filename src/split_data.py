"""Step 4: split the cleaned READMEs into train / validation / test sets.

Leakage protection:
  * Splitting is done by *group*, so one repository is only ever in one split.
  * READMEs that are near-identical (character n-gram cosine similarity above
    `near_dup_threshold`) are put in the same group, so a README cannot appear
    in training while an almost identical copy sits in the test set.

Usage:  python src/split_data.py
Writes: data/processed/train.csv, val.csv, test.csv, reports/split_summary.json
"""
import json

import numpy as np
import pandas as pd
from scipy.sparse.csgraph import connected_components
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import GroupShuffleSplit

from common import PROJECT_ROOT, load_params


def near_duplicate_groups(texts, threshold):
    """Give near-identical texts the same group id.

    This similarity model only groups rows for splitting; it never sees labels,
    so fitting it on all rows does not leak target information.
    """
    if len(texts) < 2:
        return np.zeros(len(texts), dtype=int), 0
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(5, 5))
    sim = cosine_similarity(vec.fit_transform(texts))
    np.fill_diagonal(sim, 0)
    adjacency = sim >= threshold
    _, labels = connected_components(adjacency, directed=False)
    n_pairs = int(np.triu(adjacency).sum())
    return labels, n_pairs


def make_splits(df, val_size, test_size, seed, near_dup_threshold):
    """Return (train, val, test) DataFrames split by repository / near-duplicate group."""
    df = df.reset_index(drop=True).copy()
    near_dup, n_pairs = near_duplicate_groups(df["content"].fillna("").tolist(),
                                              near_dup_threshold)
    # Rows share a group if they share a repository OR are near-duplicates.
    repo_codes = pd.factorize(df["repo_full_name"])[0]
    edges = np.zeros((len(df), len(df)), dtype=bool)
    for codes in (repo_codes, near_dup):
        same = codes[:, None] == codes[None, :]
        edges |= same
    _, df["group"] = connected_components(edges, directed=False)

    outer = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    trainval_idx, test_idx = next(outer.split(df, groups=df["group"]))
    trainval, test = df.iloc[trainval_idx], df.iloc[test_idx]

    inner = GroupShuffleSplit(n_splits=1, test_size=val_size / (1 - test_size),
                              random_state=seed)
    train_idx, val_idx = next(inner.split(trainval, groups=trainval["group"]))
    train, val = trainval.iloc[train_idx], trainval.iloc[val_idx]
    return train, val, test, n_pairs


def main():
    params = load_params()
    sp = params["split"]
    proc = PROJECT_ROOT / params["data"]["processed_dir"]
    df = pd.read_csv(proc / "readmes_clean.csv", keep_default_na=False,
                     dtype={"content": str})

    train, val, test, n_pairs = make_splits(df, sp["val_size"], sp["test_size"], sp["seed"],
                                            sp["near_dup_threshold"])
    for name, part in [("train", train), ("val", val), ("test", test)]:
        part.to_csv(proc / f"{name}.csv", index=False)

    overlap = (set(train.repo_full_name) & set(test.repo_full_name)) | \
              (set(train.repo_full_name) & set(val.repo_full_name)) | \
              (set(val.repo_full_name) & set(test.repo_full_name))
    group_overlap = (set(train.group) & set(test.group)) | (set(train.group) & set(val.group)) \
        | (set(val.group) & set(test.group))
    summary = {
        "near_duplicate_pairs": n_pairs,
        "near_dup_threshold": sp["near_dup_threshold"],
        "rows": {"train": len(train), "val": len(val), "test": len(test)},
        "mean_score": {"train": round(train.readme_quality_score.mean(), 2),
                       "val": round(val.readme_quality_score.mean(), 2),
                       "test": round(test.readme_quality_score.mean(), 2)},
        "repos_in_more_than_one_split": len(overlap),
        "groups_in_more_than_one_split": len(group_overlap),
    }
    with open(PROJECT_ROOT / "reports" / "split_summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
