"""Repository metadata for Model B: joining, checking and preprocessing.

Model A only reads the README text. Model B asks: does adding facts about the
repository (stars, forks, licence, ...) help? This module

  * joins the existing train/val/test rows to repositories.csv
    (documentation.repo_full_name == repositories.full_name) and to the
    README's file_size in documentation.csv (by document id),
  * records join checks (key matches, duplicates, missing values, row counts),
  * builds a ColumnTransformer that turns README text + chosen metadata
    columns into one feature matrix.

The join never changes which rows are in which split: it is a left join on
rows that already exist, so Model A and Model B are compared on exactly the
same READMEs.
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from features import StructureFeatures
from train import tfidf

# Columns that must never be model inputs: identifiers, the target itself,
# and free-text/URL/date fields that identify a repository.
FORBIDDEN_INPUTS = {"id", "repo_full_name", "full_name", "name", "owner", "repo_url",
                    "readme_quality_score", "group", "collected_at", "description",
                    "topics", "created_at", "updated_at"}

# Metadata columns we know how to preprocess.
NUMERIC_METADATA = ["file_size", "stars", "forks"]        # skewed counts -> log1p
CATEGORICAL_METADATA = ["license", "language"]
BOOLEAN_METADATA = ["archived"]
MISSING_CATEGORY = "missing"

REPO_COLUMNS = ["full_name", "stars", "forks", "archived", "license", "language", "has_readme"]


def join_metadata(split_df, repos, docs):
    """Add repository metadata + file_size to one split; return (joined, checks).

    split_df: rows of train/val/test (has id, repo_full_name, content, score)
    repos:    repositories.csv
    docs:     documentation.csv (only id + file_size are used)
    """
    base = split_df.drop(columns=[c for c in ["stars", "language"] if c in split_df],
                         errors="ignore")
    repo_meta = repos[REPO_COLUMNS].rename(columns={"full_name": "repo_full_name"})
    joined = base.merge(repo_meta, on="repo_full_name", how="left", validate="many_to_one",
                        indicator="_repo_match")
    joined = joined.merge(docs[["id", "file_size"]], on="id", how="left",
                          validate="one_to_one", indicator="_doc_match")
    checks = {
        "rows_before": int(len(split_df)),
        "rows_after": int(len(joined)),
        "repo_key_matched": int((joined["_repo_match"] == "both").sum()),
        "repo_key_unmatched": int((joined["_repo_match"] == "left_only").sum()),
        "file_size_matched": int((joined["_doc_match"] == "both").sum()),
        "missing_values": {c: int(joined[c].isna().sum())
                           for c in NUMERIC_METADATA + CATEGORICAL_METADATA + BOOLEAN_METADATA},
    }
    joined = joined.drop(columns=["_repo_match", "_doc_match"])
    joined["archived"] = joined["archived"].astype(float)
    for c in CATEGORICAL_METADATA:
        joined[c] = joined[c].fillna(MISSING_CATEGORY).replace("", MISSING_CATEGORY)
    return joined, checks


def repository_checks(repos, docs):
    """Whole-file checks of the join keys (before any filtering)."""
    doc_repos, repo_names = set(docs["repo_full_name"]), set(repos["full_name"])
    return {
        "repositories_rows": int(len(repos)),
        "repositories_duplicate_full_name": int(repos["full_name"].duplicated().sum()),
        "documentation_rows": int(len(docs)),
        "documentation_repos": len(doc_repos),
        "documentation_repos_missing_in_repositories": len(doc_repos - repo_names),
        "repositories_without_documentation": len(repo_names - doc_repos),
        "repositories_missing_values": {c: int(v) for c, v in repos.isna().sum().items() if v},
    }


def constant_columns(df, columns):
    """Columns with a single value in df: they carry no information."""
    return [c for c in columns if df[c].nunique(dropna=False) <= 1]


def check_no_forbidden(columns):
    """Raise if an identifier or the target would be used as a model input."""
    bad = sorted(set(columns) & FORBIDDEN_INPUTS)
    if bad:
        raise ValueError(f"forbidden model inputs: {bad}")


def metadata_transformer(columns, params):
    """ColumnTransformer: README text -> TF-IDF + structure, metadata -> numbers.

    `columns` is the list of metadata columns to add (empty list = Model A).
    TF-IDF settings are the same as Model A's (params.yaml -> tfidf).
    All statistics (TF-IDF vocabulary, scaler means, one-hot categories,
    imputer medians) are learned in .fit(), i.e. from the training split only.
    Text + structure are built exactly like Model A's text_plus_structure, so
    an empty `columns` list reproduces Model A's features.
    """
    check_no_forbidden(columns)
    numeric = [c for c in columns if c in NUMERIC_METADATA + BOOLEAN_METADATA]
    categorical = [c for c in columns if c in CATEGORICAL_METADATA]
    unknown = sorted(set(columns) - set(numeric) - set(categorical))
    if unknown:
        raise ValueError(f"no preprocessing defined for: {unknown}")
    parts = [("tfidf", tfidf(params), "content"),
             ("structure", make_pipeline(StructureFeatures(), StandardScaler()), "content")]
    if numeric:
        parts.append(("numeric", make_pipeline(
            SimpleImputer(strategy="median"),
            FunctionTransformer(np.log1p, feature_names_out="one-to-one"),
            StandardScaler()), numeric))
    if categorical:
        # Rare categories (< 5 training rows) are merged into one bucket;
        # categories never seen in training are ignored at prediction time.
        parts.append(("categorical", OneHotEncoder(handle_unknown="infrequent_if_exist",
                                                   min_frequency=5), categorical))
    return ColumnTransformer(parts, sparse_threshold=1.0)
