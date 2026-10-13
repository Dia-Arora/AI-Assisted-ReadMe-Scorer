"""Step 1: inspect the three raw CSV files and print what is actually in them.

Usage:  python src/inspect_data.py
Writes: reports/data_inspection.txt (same text that is printed)
"""
import io
from contextlib import redirect_stdout

import pandas as pd

from common import PROJECT_ROOT, load_documentation, load_params

pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 30)


def describe_frame(name, df):
    print(f"\n{'=' * 70}\n{name}: {len(df):,} rows x {df.shape[1]} columns\n{'=' * 70}")
    info = pd.DataFrame({
        "dtype": df.dtypes.astype(str),
        "missing": df.isna().sum(),
        "missing_%": (df.isna().mean() * 100).round(2),
        "n_unique": df.nunique(dropna=True),
    })
    print(info.to_string())
    print(f"Exact duplicate rows: {df.duplicated().sum():,}")


def main():
    params = load_params()
    raw = PROJECT_ROOT / params["data"]["raw_dir"]

    docs = load_documentation(raw / "documentation.csv")
    repos = pd.read_csv(raw / "repositories.csv")
    stats = pd.read_csv(raw / "summary_stats.csv")

    for name, df in [("documentation.csv", docs), ("repositories.csv", repos),
                     ("summary_stats.csv", stats)]:
        describe_frame(name, df)

    print("\n--- documentation.csv: file_name values (top 25) ---")
    print(docs["file_name"].value_counts(dropna=False).head(25).to_string())

    content = docs["content"].fillna("")
    print(f"\nEmpty/whitespace-only content: {(content.str.strip() == '').sum():,}")
    print(f"Duplicate content values (ignoring first): {docs['content'].duplicated().sum():,}")
    print(f"Duplicate (repo, file_name) pairs: {docs.duplicated(['repo_full_name', 'file_name']).sum():,}")
    print(f"Distinct repositories in documentation.csv: {docs['repo_full_name'].nunique():,}")

    print("\n--- readme_quality_score ---")
    score = docs["readme_quality_score"]
    print(score.describe().to_string())
    print("Number of distinct score values:", score.nunique())
    print("Most common values:")
    print(score.value_counts().head(15).to_string())
    print("Score missing by file_name (top 10 file names):")
    top = docs["file_name"].value_counts().head(10).index
    print(docs[docs["file_name"].isin(top)].groupby("file_name")["readme_quality_score"]
          .agg(["count", "size", "mean", "min", "max"]).to_string())

    print("\n--- repositories.csv vs documentation.csv ---")
    in_repos = docs["repo_full_name"].isin(repos["full_name"])
    print(f"documentation rows whose repo is in repositories.csv: {in_repos.sum():,} / {len(docs):,}")
    print("has_readme values:", repos["has_readme"].value_counts(dropna=False).to_dict())


if __name__ == "__main__":
    buf = io.StringIO()
    with redirect_stdout(buf):
        main()
    text = buf.getvalue()
    print(text)
    out = PROJECT_ROOT / "reports" / "data_inspection.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
