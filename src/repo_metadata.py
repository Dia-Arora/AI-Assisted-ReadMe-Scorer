"""Repository metadata experiment: join, derived features, checks, preprocessing.

Builds on Model B (src/metadata.py), whose join is reused unchanged:
documentation.repo_full_name == repositories.full_name, a left join on the
rows that already exist in train/val/test, so the split never changes.

New compared with Model B:
  * four derived repository features with a clear reason to help:
      repo_age_days      older projects have had more time to grow their docs
      days_since_update  actively maintained projects may keep the README current
      n_topics           maintainers who tag their repo may also document it more
      has_description    a filled-in GitHub description is another sign of care
    They are computed from created_at / updated_at / topics / description, but
    the raw date and text fields themselves are never model inputs.
  * file_size is NOT a candidate (it duplicates README length, see the
    README-feature experiment).
  * leakage and data-quality checks: duplicated README rows after the join,
    dtypes, missing values, and how strongly each feature tracks the target
    on the training split.
"""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from features import StructureFeatures
from metadata import (CATEGORICAL_METADATA, FORBIDDEN_INPUTS, check_no_forbidden,
                      join_metadata)
from train import tfidf

# skewed non-negative counts -> median impute, log1p, standardise
COUNT_FEATURES = ["stars", "forks", "repo_age_days", "days_since_update", "n_topics"]
# yes/no flags -> 0/1, standardise
BOOLEAN_FEATURES = ["archived", "has_readme", "has_description"]
# categories -> one-hot (rare ones merged, unseen ones ignored)
CATEGORICAL_FEATURES = list(CATEGORICAL_METADATA)  # license, language
DERIVED_FEATURES = ["repo_age_days", "days_since_update", "n_topics", "has_description"]
EXCLUDED = {"file_size": "duplicates README length (n_chars), tested in earlier experiments"}

# raw columns the derived features come from; joined only to compute them
_DERIVED_SOURCES = ["created_at", "updated_at", "topics", "description", "collected_at"]


# ---------------------------------------------------------------- join
def derive_features(repos):
    """Per-repository derived features (one row per full_name)."""
    collected = pd.to_datetime(repos["collected_at"], utc=True, format="mixed")
    created = pd.to_datetime(repos["created_at"], utc=True)
    updated = pd.to_datetime(repos["updated_at"], utc=True)
    topics = repos["topics"].fillna("").astype(str)
    desc = repos["description"].fillna("").astype(str).str.strip()
    return pd.DataFrame({
        "repo_full_name": repos["full_name"],
        "repo_age_days": (collected - created).dt.total_seconds() / 86400,
        "days_since_update": ((collected - updated).dt.total_seconds() / 86400).clip(lower=0),
        "n_topics": topics.map(lambda t: len([x for x in t.split(",") if x.strip()])),
        "has_description": (desc != "").astype(float),
    })


def join_repository_metadata(split_df, repos, docs):
    """Model B's join + derived features; returns (joined, checks)."""
    joined, checks = join_metadata(split_df, repos, docs)
    joined = joined.merge(derive_features(repos), on="repo_full_name", how="left",
                          validate="many_to_one")
    joined["has_readme"] = joined["has_readme"].astype(float)
    checks["rows_after_derived"] = int(len(joined))
    checks["duplicate_readme_ids"] = int(joined["id"].duplicated().sum())
    checks["missing_values"].update({c: int(joined[c].isna().sum())
                                     for c in DERIVED_FEATURES + ["has_readme"]})
    checks["dtypes"] = {c: str(joined[c].dtype) for c in all_features()}
    if checks["rows_after_derived"] != checks["rows_before"] or checks["duplicate_readme_ids"]:
        raise RuntimeError(f"metadata join duplicated README rows: {checks}")
    return joined, checks


def all_features():
    return COUNT_FEATURES + BOOLEAN_FEATURES + CATEGORICAL_FEATURES


# ---------------------------------------------------------------- leakage checks
def leakage_checks(train, columns, target="readme_quality_score"):
    """Checks that no input is, or is a stand-in for, the target or an identifier.

    * no forbidden column (target, ids, names, URLs, raw dates/text) is an input
    * file_size (a copy of README length) is not an input
    * Spearman rank correlation of every numeric feature with the target on the
      TRAINING split; |rho| > 0.9 would mean the feature nearly copies the score
    * each repository has exactly one metadata row (checked in the join)
    """
    check_no_forbidden(columns)
    if set(columns) & set(EXCLUDED):
        raise ValueError(f"excluded inputs: {sorted(set(columns) & set(EXCLUDED))}")
    corr = {}
    for c in columns:
        if c in CATEGORICAL_FEATURES:
            # share of target variance explained by the category means (eta squared)
            means = train.groupby(c)[target].transform("mean")
            eta2 = float(((means - train[target].mean()) ** 2).sum()
                         / ((train[target] - train[target].mean()) ** 2).sum())
            corr[c] = {"measure": "eta_squared", "value": round(eta2, 4)}
        else:
            rho = spearmanr(train[c], train[target], nan_policy="omit").statistic
            corr[c] = {"measure": "spearman_rho", "value": round(float(rho), 4)}
    flagged = [c for c, v in corr.items() if abs(v["value"]) > 0.9]
    return {"forbidden_inputs_used": [], "excluded_inputs_used": [],
            "never_inputs": sorted(FORBIDDEN_INPUTS | set(EXCLUDED)),
            "association_with_target_train": corr, "flagged_as_possible_leak": flagged}


# ---------------------------------------------------------------- preprocessing
def repo_metadata_transformer(columns, params):
    """ColumnTransformer: README text -> TF-IDF + structure, metadata -> numbers.

    Same blocks and settings as Model B's metadata_transformer, so with
    stars/forks/license/language it gives the same features; an empty list
    gives Model A's features. Everything is fitted on the training split only.
    """
    check_no_forbidden(columns)
    counts = [c for c in columns if c in COUNT_FEATURES]
    flags = [c for c in columns if c in BOOLEAN_FEATURES]
    cats = [c for c in columns if c in CATEGORICAL_FEATURES]
    unknown = sorted(set(columns) - set(counts) - set(flags) - set(cats))
    if unknown:
        raise ValueError(f"no preprocessing defined for: {unknown}")
    parts = [("tfidf", tfidf(params), "content"),
             ("structure", make_pipeline(StructureFeatures(), StandardScaler()), "content")]
    if counts:
        parts.append(("numeric", make_pipeline(
            SimpleImputer(strategy="median"),
            FunctionTransformer(np.log1p, feature_names_out="one-to-one"),
            StandardScaler()), counts))
    if flags:
        parts.append(("boolean", make_pipeline(SimpleImputer(strategy="most_frequent"),
                                               StandardScaler()), flags))
    if cats:
        parts.append(("categorical", OneHotEncoder(handle_unknown="infrequent_if_exist",
                                                   min_frequency=5), cats))
    return ColumnTransformer(parts, sparse_threshold=1.0)


def feature_groups(feature_names, columns):
    """Map each transformed column index to an importance group.

    Groups: 'README words (TF-IDF)', 'README structure', and one group per
    metadata column (all one-hot columns of a category count as one group).
    """
    groups = {}
    for j, name in enumerate(feature_names):
        block, feat = name.split("__", 1)
        if block == "tfidf":
            g = "README words (TF-IDF)"
        elif block == "structure":
            g = "README structure"
        else:
            g = next(c for c in sorted(columns, key=len, reverse=True)
                     if feat == c or feat.startswith(c + "_"))
        groups.setdefault(g, []).append(j)
    return groups
