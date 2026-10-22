"""Full GitHub file inventory: every eligible repository in repositories.csv.

Builds on the pilot (src/github_inventory.py), whose client, tree fetch and
failure mapping are reused unchanged. Data collection only: no model, DVC stage
or MLflow run reads this data, and data/raw is only read.

What the full run adds:
  * Resume. Each repository's result is cached in data/github_inventory/trees/
    as soon as it is fetched. A re-run skips every repository with a final
    status and only retries network/server errors and rate-limited ones, so the
    run can be stopped and restarted at any time.
  * No duplicate fetches. Repositories are unique by full_name, and the 20 pilot
    repositories are seeded into the cache from the pilot inventory.
  * Fewer core API calls. Default branches come from the search API in batches
    (`repo:a/b repo:c/d ...`, its own 10/minute quota), so most repositories
    need one core call (the tree) instead of two. Repositories the search does
    not return (renamed, deleted, private) fall back to GET /repos/{owner}/{repo}.
  * Rate limits. Calls are paced; when the hourly quota is used up the run
    sleeps until GitHub's reset time and continues. A repository that is still
    rate-limited after MAX_RATE_LIMIT_WAITS waits stops the run (no retry loop).
  * Network/5xx errors: one immediate retry (pilot client), then the repository
    is recorded as failed and retried only on the next run, at most
    MAX_ATTEMPTS times in total.

Usage:
    python src/github_inventory_full.py                 # collect (resumable), then build
    python src/github_inventory_full.py --max-hours 1   # stop after an hour
    python src/github_inventory_full.py --build-only    # no API calls: rebuild CSVs
A GITHUB_TOKEN environment variable is used if set; it is never printed or saved.
"""
import argparse
import gzip
import json
import os
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from common import PROJECT_ROOT, is_readme, load_documentation
from github_inventory import (INVENTORY_COLUMNS, OK, TRUNCATED, GitHubClient, RateLimited,
                              fetch_repository, fetch_tree, inventory_rows, valid_repo_url)

OUT_DIR = PROJECT_ROOT / "data" / "github_inventory"
TREE_CACHE = OUT_DIR / "trees"
BRANCH_CACHE = OUT_DIR / "default_branches.json"
LOG_FILE = OUT_DIR / "collection.log"
INVENTORY_CSV = OUT_DIR / "repository_file_inventory_full.csv"
SUMMARY_CSV = OUT_DIR / "repository_fetch_summary_full.csv"
STATS_JSON = OUT_DIR / "collection_stats.json"
PILOT_INVENTORY = PROJECT_ROOT / "data" / "github_pilot" / "repository_file_inventory.csv"

# statuses that will not change by asking again soon
FINAL = {OK, TRUNCATED, "not_found", "private", "forbidden", "unavailable_legal",
         "empty_repository", "tree_not_found", "no_default_branch"}
MAX_ATTEMPTS = 3            # per repository, across runs, for network/server errors
MAX_RATE_LIMIT_WAITS = 3    # per repository within one run
CORE_PAUSE_S = 1.0          # between core API calls
SEARCH_PAUSE_S = 6.5        # search allows 10/minute unauthenticated
SEARCH_QUERY_MAX = 240      # GitHub rejects search queries over 256 characters
RESET_MARGIN_S = 5


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def log(msg):
    line = f"{now_iso()} {msg}"
    print(line, flush=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")


# ---------------------------------------------------------------- eligibility
def eligible_repositories(repos, docs):
    """Unique repositories with a valid public GitHub URL, README repos first.

    Returns (eligible DataFrame, number of invalid-URL rows, number of duplicates).
    """
    valid = [valid_repo_url(u, f) for u, f in zip(repos["repo_url"], repos["full_name"])]
    ok = repos[valid]
    n_dupes = int(ok["full_name"].str.lower().duplicated().sum())
    ok = ok[~ok["full_name"].str.lower().duplicated()].copy()
    with_readme = set(docs.loc[docs["file_name"].map(is_readme), "repo_full_name"].dropna())
    ok["has_readme_row"] = ok["full_name"].isin(with_readme)
    ok = ok.sort_values(["has_readme_row", "full_name"], ascending=[False, True])
    return ok.reset_index(drop=True), int(len(repos) - sum(valid)), n_dupes


# ---------------------------------------------------------------- cache
def cache_path(full_name, cache_dir=TREE_CACHE):
    return Path(cache_dir) / (full_name.replace("/", "__") + ".json.gz")


def read_cached(full_name, cache_dir=TREE_CACHE):
    p = cache_path(full_name, cache_dir)
    if not p.exists():
        return None
    with gzip.open(p, "rt") as f:
        return json.load(f)


def write_cached(record, cache_dir=TREE_CACHE):
    """Write atomically, so an interrupted run never leaves a half-written file."""
    p = cache_path(record["repo_full_name"], cache_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with gzip.open(tmp, "wt") as f:
        json.dump(record, f)
    os.replace(tmp, p)


def make_record(repo, result, collected_at, branch_source, attempts):
    """Compact cache record; entries are [path, type, size]."""
    return {"repo_id": int(repo["id"]), "repo_full_name": repo["full_name"],
            "repo_url": repo["repo_url"],
            "resolved_full_name": result.get("resolved_full_name", repo["full_name"]),
            "default_branch": result.get("default_branch", ""),
            "branch_source": branch_source, "fetch_status": result["fetch_status"],
            "http_status": result.get("http_status"), "tree_truncated": bool(result.get("truncated")),
            "error": result.get("error", ""), "collected_at": collected_at, "attempts": attempts,
            "entries": [[e.get("path", ""), e.get("type", ""), e.get("size")]
                        for e in result.get("entries", [])]}


def seed_from_pilot(eligible, pilot_csv=PILOT_INVENTORY, cache_dir=TREE_CACHE):
    """Copy the pilot's 20 trees into the cache so they are not fetched again."""
    if not Path(pilot_csv).exists():
        return 0
    pilot = pd.read_csv(pilot_csv, keep_default_na=False, dtype={"path": str})
    names = set(eligible["full_name"])
    back = {"file": "blob", "directory": "tree", "submodule": "commit"}
    n = 0
    for name, grp in pilot.groupby("repo_full_name"):
        if name not in names or read_cached(name, cache_dir):
            continue
        first = grp.iloc[0]
        entries = [] if first["path"] == "" else [
            {"path": r.path, "type": back.get(r.file_type, r.file_type),
             "size": int(float(r.size_bytes)) if str(r.size_bytes) != "" else None}
            for r in grp.itertuples()]
        result = {"fetch_status": first["fetch_status"], "http_status": int(first["http_status"]),
                  "default_branch": first["default_branch"], "error": first["error"],
                  "truncated": str(first["tree_truncated"]) == "True", "entries": entries}
        repo = {"id": first["repo_id"], "full_name": name, "repo_url": first["repo_url"]}
        write_cached(make_record(repo, result, first["collected_at"], "pilot", 1), cache_dir)
        n += 1
    return n


# ---------------------------------------------------------------- rate limits
def wait_for_reset(client, err=None, sleep=time.sleep, clock=time.time):
    """Sleep until the quota resets (or Retry-After passes). Returns seconds slept."""
    reset = (err.reset_at if err else None) or (
        int(client.last_reset) if client.last_reset and str(client.last_reset).isdigit() else None)
    wait = err.retry_after if err and err.retry_after else None
    if wait is None:
        wait = max(0, reset - clock()) if reset else 60
    wait = min(wait + RESET_MARGIN_S, 3700)  # never more than about an hour
    log(f"rate limit: sleeping {wait:.0f}s")
    sleep(wait)
    return wait


def quota_exhausted(client):
    return client.last_remaining is not None and str(client.last_remaining) == "0"


# ---------------------------------------------------------------- default branches
def search_batches(names, max_len=SEARCH_QUERY_MAX):
    """Group repo names so each `repo:a repo:b ...` query stays under max_len."""
    batch, length = [], 0
    for n in names:
        q = f"repo:{n}"
        if batch and length + len(q) + 1 > max_len:
            yield batch
            batch, length = [], 0
        batch.append(n)
        length += len(q) + 1
    if batch:
        yield batch


def resolve_default_branches(client, names, cache=None, sleep=time.sleep, deadline=None):
    """{full_name(lower): {default_branch, full_name, private}} via the search API.

    Names the search does not return are recorded as None (fall back to /repos).
    """
    cache = dict(cache or {})
    todo = [n for n in names if n.lower() not in cache]
    for batch in search_batches(todo):
        if deadline and time.time() > deadline:
            break
        q = urllib.parse.quote(" ".join(f"repo:{n}" for n in batch))
        for wait_round in range(MAX_RATE_LIMIT_WAITS + 1):
            try:
                status, data = client.get(f"/search/repositories?q={q}&per_page=100")
                break
            except RateLimited as e:
                if wait_round == MAX_RATE_LIMIT_WAITS:
                    raise
                wait_for_reset(client, e, sleep)
        if status != 200 or not isinstance(data, dict):
            log(f"search failed (HTTP {status}) for {len(batch)} repos; they fall back to /repos")
            sleep(SEARCH_PAUSE_S)
            continue
        found = {i["full_name"].lower(): {"default_branch": i.get("default_branch"),
                                          "full_name": i["full_name"],
                                          "private": i.get("private", False)}
                 for i in data.get("items", [])}
        for n in batch:
            cache[n.lower()] = found.get(n.lower())
        sleep(SEARCH_PAUSE_S)
    return cache


# ---------------------------------------------------------------- one repository
def fetch_one(client, repo, branch_info):
    """Tree for one repo; uses the searched branch if known, else the pilot's two calls."""
    if branch_info and branch_info.get("default_branch") and not branch_info.get("private"):
        result = fetch_tree(client, branch_info["full_name"], branch_info["default_branch"])
        if result["fetch_status"] not in ("tree_not_found",):
            result.update(default_branch=branch_info["default_branch"],
                          resolved_full_name=branch_info["full_name"])
            return result, "search"
        # branch renamed since the search? ask the repository API instead
    return fetch_repository(client, repo["full_name"]), "repos_api"


def collect_all(client, eligible, cache_dir=TREE_CACHE, branches=None, sleep=time.sleep,
                deadline=None, now=now_iso):
    """Fetch every repository not yet in the cache with a final status.

    Returns a dict of counts for this run. Stops early (cleanly) at the deadline
    or if a repository stays rate-limited after MAX_RATE_LIMIT_WAITS waits.
    """
    run = {"fetched": 0, "skipped_cached": 0, "gave_up": 0, "stopped": ""}
    branches = branches or {}
    for _, repo in eligible.iterrows():
        cached = read_cached(repo["full_name"], cache_dir)
        if cached and (cached["fetch_status"] in FINAL or cached["attempts"] >= MAX_ATTEMPTS):
            run["skipped_cached"] += 1
            continue
        if deadline and time.time() > deadline:
            run["stopped"] = "deadline reached"
            break
        attempts = (cached["attempts"] if cached else 0) + 1
        result = None
        for wait_round in range(MAX_RATE_LIMIT_WAITS + 1):
            if quota_exhausted(client):
                wait_for_reset(client, sleep=sleep)
                client.last_remaining = None
            try:
                result, source = fetch_one(client, repo, branches.get(repo["full_name"].lower()))
                break
            except RateLimited as e:
                if wait_round == MAX_RATE_LIMIT_WAITS:
                    run["stopped"] = f"still rate limited after {MAX_RATE_LIMIT_WAITS} waits: {e}"
                    break
                wait_for_reset(client, e, sleep)
        if result is None:
            break
        write_cached(make_record(repo, result, now(), source, attempts), cache_dir)
        run["fetched"] += 1
        if result["fetch_status"] not in FINAL and attempts >= MAX_ATTEMPTS:
            run["gave_up"] += 1
        log(f"{repo['full_name']}: {result['fetch_status']} ({len(result.get('entries', []))} paths, "
            f"remaining {client.last_remaining})")
        sleep(CORE_PAUSE_S)
    return run


# ---------------------------------------------------------------- build outputs
def build_outputs(eligible, cache_dir=TREE_CACHE, inventory_csv=INVENTORY_CSV,
                  summary_csv=SUMMARY_CSV):
    """Assemble the inventory (one row per path) and the per-repo summary from the cache.

    Repositories never attempted appear in the summary as `not_collected`.
    """
    types = {"blob": "file", "tree": "directory", "commit": "submodule"}
    summary, header = [], True
    Path(inventory_csv).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(inventory_csv) + ".tmp")
    with open(tmp, "w") as out:
        for _, repo in eligible.iterrows():
            rec = read_cached(repo["full_name"], cache_dir)
            if rec is None:
                summary.append({"repo_id": repo["id"], "repo_full_name": repo["full_name"],
                                "has_readme_row": repo["has_readme_row"],
                                "fetch_status": "not_collected", "n_paths": 0, "n_files": 0,
                                "n_directories": 0, "tree_truncated": False})
                continue
            result = {k: rec[k] for k in ("fetch_status", "http_status", "default_branch", "error")}
            result["truncated"] = rec["tree_truncated"]
            result["entries"] = [{"path": p, "type": t, "size": s} for p, t, s in rec["entries"]]
            rows = pd.DataFrame(inventory_rows(repo, result, rec["collected_at"]),
                                columns=INVENTORY_COLUMNS)
            rows["size_bytes"] = rows["size_bytes"].astype("Int64")
            rows.to_csv(out, index=False, header=header)
            header = False
            kinds = pd.Series([types.get(t, t) for _, t, _ in rec["entries"]], dtype="object")
            summary.append({"repo_id": repo["id"], "repo_full_name": repo["full_name"],
                            "has_readme_row": repo["has_readme_row"],
                            "resolved_full_name": rec["resolved_full_name"],
                            "default_branch": rec["default_branch"],
                            "branch_source": rec["branch_source"],
                            "fetch_status": rec["fetch_status"], "http_status": rec["http_status"],
                            "tree_truncated": rec["tree_truncated"], "n_paths": len(rec["entries"]),
                            "n_files": int((kinds == "file").sum()),
                            "n_directories": int((kinds == "directory").sum()),
                            "attempts": rec["attempts"], "error": rec["error"],
                            "collected_at": rec["collected_at"]})
    os.replace(tmp, inventory_csv)
    summary = pd.DataFrame(summary)
    summary.to_csv(summary_csv, index=False)
    return summary


def acquire_lock(lock=OUT_DIR / "collector.pid"):
    """Refuse to start while another collector is running (two runs would fetch twice)."""
    if lock.exists():
        pid = int(lock.read_text().strip() or 0)
        try:
            os.kill(pid, 0)
            raise SystemExit(f"another collector is running (pid {pid}); stop it with: kill {pid}")
        except (ProcessLookupError, ValueError):
            pass  # stale lock from an interrupted run
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(str(os.getpid()))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build-only", action="store_true", help="no API calls: rebuild the CSVs")
    ap.add_argument("--max-hours", type=float, default=None, help="stop collecting after this long")
    args = ap.parse_args()

    repos = pd.read_csv(PROJECT_ROOT / "data" / "raw" / "repositories.csv")
    docs = load_documentation(PROJECT_ROOT / "data" / "raw" / "documentation.csv")
    eligible, n_invalid, n_dupes = eligible_repositories(repos, docs)
    log(f"{len(repos)} rows, {len(eligible)} eligible, {n_invalid} invalid URLs, {n_dupes} duplicates")
    stats = json.loads(STATS_JSON.read_text()) if STATS_JSON.exists() else {"runs": []}

    if not args.build_only:
        acquire_lock()
        seeded = seed_from_pilot(eligible)
        log(f"seeded {seeded} repositories from the pilot")
        client = GitHubClient(token=os.environ.get("GITHUB_TOKEN"))
        deadline = time.time() + args.max_hours * 3600 if args.max_hours else None
        started = now_iso()
        todo = [n for n in eligible["full_name"]
                if not (c := read_cached(n)) or (c["fetch_status"] not in FINAL
                                                 and c["attempts"] < MAX_ATTEMPTS)]
        branches = json.loads(BRANCH_CACHE.read_text()) if BRANCH_CACHE.exists() else {}
        if "Authorization" not in client.headers:  # with a token, 2 calls per repo fit the quota
            branches = resolve_default_branches(client, todo, branches, deadline=deadline)
        BRANCH_CACHE.write_text(json.dumps(branches, indent=1) + "\n")
        client.last_remaining = client.last_reset = None  # those headers were the search quota
        log(f"default branches: {sum(v is not None for v in branches.values())} from search, "
            f"{sum(v is None for v in branches.values())} need /repos")
        run = collect_all(client, eligible, branches=branches, deadline=deadline)
        again = run
        while not again["stopped"] and again["fetched"]:  # retry network/server errors (bounded)
            again = collect_all(client, eligible, branches=branches, deadline=deadline)
            run = {**again, "fetched": run["fetched"] + again["fetched"]}
        run.update(started=started, finished=now_iso(), api_calls=client.calls,
                   authenticated="Authorization" in client.headers,
                   rate_limit_remaining=client.last_remaining)
        stats["runs"].append(run)
        log(f"run finished: {run}")

    summary = build_outputs(eligible)
    stats.update(n_rows=len(repos), n_eligible=len(eligible), n_invalid_url=n_invalid,
                 n_duplicates=n_dupes, status_counts=summary["fetch_status"].value_counts().to_dict(),
                 n_paths=int(summary["n_paths"].sum()), built_at=now_iso())
    STATS_JSON.write_text(json.dumps(stats, indent=2) + "\n")
    log(f"built outputs: {stats['status_counts']}, {stats['n_paths']} paths")


if __name__ == "__main__":
    main()
