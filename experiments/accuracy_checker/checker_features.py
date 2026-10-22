"""README Accuracy Checker features for the accuracy-checker experiment.

Each README in documentation.csv (text collected 2026-06-27) is run through
src/readme_accuracy.py against its repository's cached default-branch file tree
(src/github_inventory_full.py, collected 2026-10-22). No new API calls are made and
no file contents are available, so:
  * file references, installation commands (needed setup file present?), script
    paths, Python module paths and language/tool claims can be verified or
    contradicted from the tree;
  * dependency, npm-script, make-target and imported-name checks need file contents
    and therefore come out `unverified` (never mismatch).
The label, readme_quality_score and validation/test results are never read here.

Features per README (missing tree -> NaN, flagged by has_tree = 0):
    n_verified, n_mismatch, n_unverified, n_claims
    coverage          = (verified + mismatch) / claims          NaN if no claims
    accuracy_score    = 100 * verified / (verified + mismatch)  NaN if nothing checkable
    reliable_score    = accuracy_score, but NaN when fewer than 3 claims were checkable
    low_evidence      = 1 when fewer than 3 claims were checkable
    v_<category>, m_<category> per check (file_reference, installation, code_example,
    project_detail; dependency is always unverified without file contents)
"""
import posixpath

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from common import PROJECT_ROOT, is_readme, load_documentation
from github_inventory import OK, TRUNCATED
from github_inventory_full import read_cached
from readme_accuracy import (MIN_CHECKED, MISMATCH, UNVERIFIED, VERIFIED, RepoSnapshot,
                             SourceError, run_checks)
from readme_features import readme_transformer

FEATURES_CSV = PROJECT_ROOT / "experiments" / "accuracy_checker" / "outputs" / "checker_features.csv"
CATS = ["file_reference", "installation", "code_example", "project_detail"]
COUNTS = ["n_verified", "n_mismatch", "n_unverified"]
CAT_COUNTS = [f"{s}_{c}" for c in CATS for s in ("v", "m")]
RATES = ["accuracy_score", "reliable_score", "coverage"]
FLAGS = ["low_evidence", "has_tree"]
FEATURE_SETS = {  # experiment name -> extra input columns (besides README content)
    "model_a": [],
    "+accuracy_score": ["accuracy_score"],
    "+reliable_score+low_evidence": ["reliable_score", "low_evidence"],
    "+coverage": ["coverage"],
    "+counts": COUNTS,
    "+score+counts+coverage": ["reliable_score", "low_evidence", "coverage"] + COUNTS,
    "+all_incl_per_check": ["reliable_score", "low_evidence", "coverage", "has_tree"] + COUNTS + CAT_COUNTS,
}


def _no_contents(path):
    raise SourceError("file contents were not collected")


def snapshot(full_name):
    rec = read_cached(full_name)
    if rec is None or rec["fetch_status"] not in (OK, TRUNCATED):
        return None
    entries = [tuple(e) for e in rec["entries"]]
    return RepoSnapshot(entries, _no_contents, full_name=rec.get("resolved_full_name") or full_name,
                        default_branch=rec["default_branch"], truncated=rec["tree_truncated"])


def readme_row(content, full_name, file_name):
    snap = snapshot(full_name)
    if snap is None or not isinstance(content, str):
        return {"has_tree": 0}
    claims, _ = run_checks(content, snap, file_name)
    n = {s: sum(c.status == s for c in claims) for s in (VERIFIED, MISMATCH, UNVERIFIED)}
    checked = n[VERIFIED] + n[MISMATCH]
    score = 100 * n[VERIFIED] / checked if checked else np.nan
    row = {"has_tree": 1, "n_verified": n[VERIFIED], "n_mismatch": n[MISMATCH],
           "n_unverified": n[UNVERIFIED], "n_claims": len(claims),
           "coverage": checked / len(claims) if claims else np.nan,
           "accuracy_score": score, "reliable_score": score if checked >= MIN_CHECKED else np.nan,
           "low_evidence": int(checked < MIN_CHECKED)}
    for c in CATS:
        row[f"v_{c}"] = sum(x.category == c and x.status == VERIFIED for x in claims)
        row[f"m_{c}"] = sum(x.category == c and x.status == MISMATCH for x in claims)
    return row


def build_features(docs):
    readmes = docs[docs["file_name"].map(is_readme)]
    rows = [{"id": r.id, "repo_full_name": r.repo_full_name,
             **readme_row(r.content, r.repo_full_name, posixpath.normpath(r.file_name))}
            for r in readmes.itertuples()]
    return pd.DataFrame(rows)


def load_checker_features(path=FEATURES_CSV):
    if not path.exists():
        docs = load_documentation(PROJECT_ROOT / "data" / "raw" / "documentation.csv")
        path.parent.mkdir(parents=True, exist_ok=True)
        build_features(docs).to_csv(path, index=False)
    return pd.read_csv(path)


def add_checker_features(split_df, feats):
    """Left-join by README id; every split row must find exactly one feature row."""
    joined = split_df.merge(feats.drop(columns=["repo_full_name"]), on="id", how="left",
                            validate="one_to_one", indicator=True)
    if len(joined) != len(split_df) or (joined.pop("_merge") != "both").any():
        raise RuntimeError("some README ids have no checker feature row")
    return joined


def transformer(extra, tfidf_vectorizer):
    """Model A's TF-IDF + structure plus extra columns. Imputers are fitted inside the
    pipeline, so only on training rows: rates -> training median, counts/flags -> 0."""
    parts = list(readme_transformer([], tfidf_vectorizer).transformers)
    rates = [c for c in extra if c in RATES]
    counts = [c for c in extra if c in COUNTS + CAT_COUNTS]
    flags = [c for c in extra if c in FLAGS]
    if rates:
        parts.append(("checker_rates", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), rates))
    if counts:
        parts.append(("checker_counts", make_pipeline(
            SimpleImputer(strategy="constant", fill_value=0),
            FunctionTransformer(np.log1p, feature_names_out="one-to-one"), StandardScaler()), counts))
    if flags:
        parts.append(("checker_flags", SimpleImputer(strategy="constant", fill_value=0), flags))
    return ColumnTransformer(parts, sparse_threshold=1.0)
