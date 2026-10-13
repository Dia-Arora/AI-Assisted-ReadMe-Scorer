"""Step 2: keep only README files, clean them, and save a separate cleaned dataset.

Usage:  python src/clean_data.py
Reads:  data/raw/documentation.csv, data/raw/repositories.csv (never modified)
Writes: data/processed/readmes_clean.csv
        reports/cleaning_log.json   (rows removed at each step, and why)
"""
import json

import pandas as pd

from common import PROJECT_ROOT, is_readme, load_documentation, load_params

SCORE_MIN, SCORE_MAX = 0, 100  # the score is documented as a 0-100 quality score


def filter_readmes(df):
    """Keep only rows whose file_name is a README."""
    return df[df["file_name"].apply(is_readme)].copy()


def drop_missing_text(df):
    """Drop rows whose README text is missing or only whitespace."""
    text = df["content"].fillna("")
    return df[text.str.strip() != ""].copy()


def drop_invalid_scores(df):
    """Drop rows with a missing score or a score outside 0-100."""
    s = pd.to_numeric(df["readme_quality_score"], errors="coerce")
    ok = s.notna() & s.between(SCORE_MIN, SCORE_MAX)
    out = df[ok].copy()
    out["readme_quality_score"] = s[ok].astype(int)
    return out


def drop_duplicate_repos(df):
    """Keep one README per repository (the most recently collected copy)."""
    df = df.sort_values("collected_at")
    return df.drop_duplicates("repo_full_name", keep="last")


def drop_duplicate_content(df):
    """Remove exact duplicate README text (after trimming surrounding whitespace)."""
    key = df["content"].str.strip()
    return df[~key.duplicated(keep="first")].copy()


def clean(docs, repos=None):
    """Run every cleaning step in order and return (clean_df, log)."""
    log = [{"step": "raw documentation.csv", "rows": len(docs), "removed": 0,
            "reason": "starting point"}]

    def record(step, before, after, reason):
        log.append({"step": step, "rows": len(after), "removed": len(before) - len(after),
                    "reason": reason})

    steps = [
        ("keep README files", filter_readmes,
         "documentation.csv also holds LICENSE, CONTRIBUTING.md, package.json, ...; "
         "all of those have score 0 and are not READMEs"),
        ("drop missing/empty text", drop_missing_text, "no text to learn from"),
        ("drop invalid scores", drop_invalid_scores, "score missing or outside 0-100"),
        ("one README per repository", drop_duplicate_repos,
         "same repository collected more than once (identical README text)"),
        ("drop exact duplicate text", drop_duplicate_content,
         "identical README text in different repositories would leak across splits"),
    ]
    df = docs
    for name, fn, reason in steps:
        new = fn(df)
        record(name, df, new, reason)
        df = new

    if repos is not None:  # add a few repository columns (useful for EDA only)
        extra = repos[["full_name", "language", "stars"]].rename(
            columns={"full_name": "repo_full_name"})
        df = df.merge(extra, on="repo_full_name", how="left")

    keep = ["id", "repo_full_name", "file_name", "content", "readme_quality_score",
            "collected_at"] + (["language", "stars"] if repos is not None else [])
    return df[keep].reset_index(drop=True), log


def main():
    params = load_params()
    raw = PROJECT_ROOT / params["data"]["raw_dir"]
    out_dir = PROJECT_ROOT / params["data"]["processed_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)

    docs = load_documentation(raw / "documentation.csv")
    repos = pd.read_csv(raw / "repositories.csv")
    df, log = clean(docs, repos)

    df.to_csv(out_dir / "readmes_clean.csv", index=False)
    (PROJECT_ROOT / "reports").mkdir(exist_ok=True)
    with open(PROJECT_ROOT / "reports" / "cleaning_log.json", "w") as f:
        json.dump(log, f, indent=2)

    print(pd.DataFrame(log).to_string(index=False))
    print(f"\nSaved {len(df):,} cleaned READMEs to {out_dir / 'readmes_clean.csv'}")


if __name__ == "__main__":
    main()
