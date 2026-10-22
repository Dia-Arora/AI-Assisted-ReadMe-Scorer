"""Write reports/github_inventory_full_report.md from the collector and checker outputs.

Reads only files that src/github_inventory_full.py and src/readme_references.py
wrote, so every number in the report comes from the actual run. No API calls.

Usage:
    python src/github_inventory_report.py
"""
import json

import numpy as np
import pandas as pd

from common import PROJECT_ROOT
from github_inventory_full import INVENTORY_CSV, STATS_JSON, SUMMARY_CSV
from readme_references import CHECK_STATS_JSON, CHECKS_CSV, FEATURES_CSV, VERIFY_CSV

REPORT_MD = PROJECT_ROOT / "reports" / "github_inventory_full_report.md"
COLLECTED = ("ok", "truncated")


def table(df):
    return df.to_markdown(index=False)


def counts(series, name):
    return series.value_counts().rename_axis(name).reset_index(name="count")


def main():
    stats = json.loads(STATS_JSON.read_text())
    cstats = json.loads(CHECK_STATS_JSON.read_text())
    summary = pd.read_csv(SUMMARY_CSV, keep_default_na=False)
    checks = pd.read_csv(CHECKS_CSV, keep_default_na=False)
    feats = pd.read_csv(FEATURES_CSV)
    inv = pd.read_csv(INVENTORY_CSV, usecols=["repo_full_name", "path", "file_type",
                                              "file_extension"], keep_default_na=False)

    st = summary["fetch_status"]
    n_ok, n_trunc = int((st == "ok").sum()), int((st == "truncated").sum())
    n_notcol = int((st == "not_collected").sum())
    n_failed = len(summary) - n_ok - n_trunc - n_notcol
    runs = stats.get("runs", [])
    files = inv[inv["file_type"] == "file"]
    collected = summary[st.isin(COLLECTED)]
    internal = checks[checks["ref_kind"] == "internal_file"]
    by_status = internal["check_status"].value_counts()

    L = ["# GitHub file inventory and README file references (full run)", "",
         "Written by `src/github_inventory_report.py` from the outputs of "
         "`src/github_inventory_full.py` (collection) and `src/readme_references.py` "
         "(checker). Data collection and feature preparation only: no model was trained, "
         "and nothing here is in DVC or MLflow.", "",
         "**File-reference consistency is not README accuracy.** It only asks whether paths "
         "a README links to exist in the repository's current default-branch tree. A README "
         "can link only to real files and still be wrong, outdated or unhelpful.", "",
         "## 1. Collection results", "",
         f"- Rows in `repositories.csv`: {stats['n_rows']}; eligible unique repositories "
         f"(valid `https://github.com/<owner>/<repo>` URL matching `full_name`): {stats['n_eligible']} "
         f"({stats['n_invalid_url']} invalid URLs, {stats['n_duplicates']} duplicates)",
         f"- Fetched with a complete tree: **{n_ok}**",
         f"- Fetched but truncated by GitHub (incomplete tree): **{n_trunc}**",
         f"- Failed: **{n_failed}**",
         f"- Not collected (run stopped before reaching them): **{n_notcol}**", "",
         table(counts(st, "fetch_status")), ""]
    failed = summary[~st.isin(COLLECTED + ("not_collected",))]
    if len(failed):
        L += ["Failed repositories:", "",
              table(failed[["repo_full_name", "fetch_status", "http_status", "error"]]), ""]
    trunc = summary[st == "truncated"]
    if len(trunc):
        L += ["Truncated trees (paths kept, but incomplete):", "",
              table(trunc[["repo_full_name", "n_paths"]]), ""]
    renamed = collected[(collected["resolved_full_name"] != "")
                        & (collected["resolved_full_name"].str.lower()
                           != collected["repo_full_name"].str.lower())]
    L += [f"Repositories that GitHub now serves under a new name (followed automatically): "
          f"{len(renamed)}.", ""]

    L += ["## 2. API usage and rate-limit handling", ""]
    for i, r in enumerate(runs, 1):
        L.append(f"- Run {i}: {r['started']} to {r['finished']}, "
                 f"{'authenticated (token from the environment, not stored)' if r['authenticated'] else 'unauthenticated'}, "
                 f"{r['api_calls']} API calls, {r['fetched']} repositories fetched, "
                 f"{r['skipped_cached']} skipped as already cached, rate-limit remaining "
                 f"afterwards {r['rate_limit_remaining']}"
                 + (f", stopped: {r['stopped']}" if r["stopped"] else "")
                 + (f". Note: {r['note']}" if r.get("note") else ""))
    L += ["",
          "- Default branch: from `GET /repos/{owner}/{repo}`, or (unauthenticated runs) from "
          "batched search queries, which have their own quota. Then "
          "`GET /repos/{owner}/{repo}/git/trees/{branch}?recursive=1`.",
          "- Each repository is cached as soon as it is fetched, so the run resumes after an "
          "interruption and never fetches a repository twice. The 20 pilot repositories were "
          "reused, not refetched.",
          "- Calls are paced (1 s). When the hourly quota runs out the collector sleeps until "
          "GitHub's reset time; a repository still rate-limited after 3 waits stops the run. "
          "Network/5xx errors get one immediate retry, and at most 3 attempts in total.",
          "- No repository was cloned or downloaded and no repository code was run: the trees "
          "endpoint returns only paths, types and sizes.", ""]

    L += ["## 3. File inventory statistics", "",
          f"- Total paths: **{len(inv[inv['path'] != '']):,}** "
          f"({len(files):,} files, {int((inv['file_type'] == 'directory').sum()):,} directories, "
          f"{int((inv['file_type'] == 'submodule').sum()):,} submodules)",
          f"- Paths per collected repository: median {collected['n_paths'].median():.0f}, "
          f"max {collected['n_paths'].max():,} ({collected.loc[collected['n_paths'].idxmax(), 'repo_full_name']})",
          f"- Saved to `data/github_inventory/repository_file_inventory_full.csv` "
          f"(one row per path; failed repositories have one row with an empty path).", "",
          "Most common file extensions:", "",
          table(files["file_extension"].replace("", "(none)").value_counts().head(15)
                .rename_axis("extension").reset_index(name="files")), ""]

    L += ["## 4. README reference-checking results", "",
          f"- READMEs checked: {cstats['n_readmes']} (from {cstats['n_readme_repos']} repositories; "
          f"{cstats['n_readme_repos_with_tree']} of those repositories have a collected tree)",
          f"- Links extracted: {cstats['n_links']:,}. Only `internal_file` links are file "
          "references; the rest are recorded and never checked.", "",
          table(counts(checks["ref_kind"], "link kind")), "",
          f"File references: **{len(internal):,}**: found **{int(by_status.get('found', 0)):,}**, "
          f"not_found **{int(by_status.get('not_found', 0)):,}**, "
          f"uncheckable **{int(by_status.get('uncheckable', 0)):,}**.", "",
          "Why references were uncheckable:", "",
          table(counts(internal.loc[internal["check_status"] == "uncheckable", "reason"]
                       .str.replace(r"\(.*\)", "(...)", regex=True), "reason")), "",
          "Per-README features (`data/github_inventory/readme_file_reference_features.csv`):", "",
          f"- READMEs with at least one file reference: {int((feats['n_internal_file_refs'] > 0).sum())} "
          f"of {len(feats)}",
          f"- READMEs with a match rate (at least one checkable reference): "
          f"{int(feats['file_reference_match_rate'].notna().sum())}; the rest are missing, not zero",
          f"- Match rate: median {feats['file_reference_match_rate'].median():.3f}, mean "
          f"{feats['file_reference_match_rate'].mean():.3f}; READMEs at 1.0: "
          f"{int((feats['file_reference_match_rate'] == 1).sum())}, below 0.5: "
          f"{int((feats['file_reference_match_rate'] < 0.5).sum())}", "",
          "`id` and `repo_full_name` are join keys only and must never be model inputs.", ""]

    L += ["## 5. Manual verification", ""]
    if VERIFY_CSV.exists():
        v = pd.read_csv(VERIFY_CSV, keep_default_na=False)
        agree = v["agrees"].astype(str)
        L += [f"A random sample of {len(v)} checked references ({int((v['check_status'] == 'found').sum())} "
              f"found, {int((v['check_status'] == 'not_found').sum())} not_found) was re-checked "
              "against each path's github.com page, a source independent of the API tree "
              f"(`data/github_inventory/reference_check_verification.csv`): "
              f"**{int((agree == 'True').sum())} agree, {int((agree == 'False').sum())} disagree, "
              f"{int(~agree.isin(['True', 'False']).sum())} unknown**.", "",
              table(v[["repo_full_name", "repo_path", "check_status", "web_status", "agrees"]]
                    .head(40)), ""]
    L += [MANUAL_NOTES, ""]

    L += ["## 6. Known limitations and next steps", "", LIMITATIONS]
    REPORT_MD.write_text("\n".join(L) + "\n")
    print(f"wrote {REPORT_MD}")


MANUAL_NOTES = """Hand inspection of a random sample of `not_found` and `uncheckable` rows
(2026-10-22) found these patterns:

- Most `not_found` rows look like files that were renamed or moved after the README was
  written, e.g. solution files in `soapyigu/LeetCode-Swift`, docs pages in
  `agentscope-ai/AgentTeams`. A few are links that were already broken, e.g. `/blog/...`
  links in `zhangkaitao/shiro-example` that point at a blog, not the repository.
- Missing paths cluster in a few repositories (`asgeirtj/system_prompts_leaks` alone has
  66), so a handful of READMEs drive most of the `not_found` count.
- Rooted links such as `/exif-js/issues` are `not_found`: GitHub resolves a leading `/`
  against the repository root, so that link really is broken on GitHub.
- Broken markdown such as `[Javadoc](http://...)` nested inside another link's target was
  first read as a path; the checker now marks these `uncheckable` (malformed link target),
  and all 8 such rows were confirmed by hand as broken markdown.
- Most `uncheckable` rows are links to `blob/master/...` where the default branch is now
  `main`, or to tags and commits. GitHub often redirects these, but the checker does not
  assume it.

The unit tests (`tests/test_readme_references.py`) also pin real pilot links
whose expected classification was worked out by hand, plus edge cases: `./`, `../`, URL
encoding, `?raw=true`, anchors, folders, external and other-repository URLs, GitHub web
pages (issues, wiki), branches with slashes, links to other branches or tags, submodules,
template placeholders, empty links, code blocks, case mismatches and truncated trees."""

LIMITATIONS = """- **Snapshot mismatch.** README text dates from 2026-06-27; trees were collected
  later. A `not_found` can mean the file moved or was deleted after the snapshot, so it is
  not a confirmed README error.
- **Default branch only.** Links to other branches, tags or commits are `uncheckable`.
- **Truncated trees** (GitHub caps a recursive tree at 100,000 entries / 7 MB): missing
  paths in those repositories are `uncheckable`, not `not_found`.
- **Case.** GitHub paths are case-sensitive; a case-only mismatch is `not_found`, with the
  existing path given in `reason`.
- **Link extraction is regex-based**, not a full Markdown parser. Rare constructs (nested
  brackets beyond one level, HTML built across lines) may be missed.
- **Not every link is a file reference.** External sites, anchors, GitHub web pages and
  links to the repository itself are excluded, so READMEs with only external links have
  no match rate.
- **Consistency is not accuracy.** The match rate says nothing about whether the README
  describes the project correctly.

Next steps (not done, by request): review the per-reference results and features, decide
whether `file_reference_match_rate` is worth testing as a model feature (with the same
leakage checks as earlier experiments), and only then consider any README accuracy score."""


if __name__ == "__main__":
    main()
