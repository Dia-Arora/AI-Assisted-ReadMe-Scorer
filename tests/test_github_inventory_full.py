"""Tests for the full, resumable GitHub inventory run. A fake API stands in for
GitHub and a temporary folder for the cache, so nothing touches the network or data/."""
import sys
import time
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import github_inventory_full as full  # noqa: E402
from github_inventory import GitHubClient  # noqa: E402

HDRS = {"x-ratelimit-remaining": "50", "x-ratelimit-reset": "100"}
TREE = {"truncated": False, "tree": [{"path": "README.md", "type": "blob", "size": 5},
                                     {"path": "docs", "type": "tree"}]}


@pytest.fixture(autouse=True)
def quiet_log(tmp_path, monkeypatch):
    monkeypatch.setattr(full, "OUT_DIR", tmp_path)
    monkeypatch.setattr(full, "LOG_FILE", tmp_path / "log.txt")


def api(routes, calls):
    def get(url, headers):
        calls.append(url)
        for suffix, resp in routes.items():
            if url.endswith(suffix):
                return resp.pop(0) if isinstance(resp, list) else resp
        return 404, HDRS, {"message": "Not Found"}
    return get


def client(routes, calls):
    return GitHubClient(get=api(routes, calls), sleep=lambda s: None)


def eligible(*names):
    return pd.DataFrame({"id": range(len(names)), "full_name": list(names),
                         "repo_url": [f"https://github.com/{n}" for n in names],
                         "has_readme_row": True})


def test_eligible_repositories_dedupes_and_orders_readme_first():
    repos = pd.DataFrame({"id": [1, 2, 3, 4], "full_name": ["z/z", "a/a", "A/a", "b/b"],
                          "repo_url": ["https://github.com/z/z", "https://github.com/a/a",
                                       "https://github.com/A/a", "not a url"]})
    docs = pd.DataFrame({"repo_full_name": ["z/z"], "file_name": ["README.md"]})
    ok, n_invalid, n_dupes = full.eligible_repositories(repos, docs)
    assert ok["full_name"].tolist() == ["z/z", "a/a"]
    assert (n_invalid, n_dupes) == (1, 1)


def test_search_batches_respect_query_length():
    names = [f"owner{i}/repository-name-{i}" for i in range(40)]
    batches = list(full.search_batches(names, max_len=240))
    assert sum(len(b) for b in batches) == 40
    assert all(len(" ".join(f"repo:{n}" for n in b)) <= 240 for b in batches)


def test_resolve_default_branches_marks_missing_repos():
    calls = []
    routes = {"per_page=100": (200, HDRS, {"items": [
        {"full_name": "o/a", "default_branch": "dev", "private": False}]})}
    got = full.resolve_default_branches(client(routes, calls), ["o/a", "o/gone"], sleep=lambda s: None)
    assert got == {"o/a": {"default_branch": "dev", "full_name": "o/a", "private": False},
                   "o/gone": None}
    assert len(calls) == 1  # one search for both


def test_collect_uses_search_branch_then_resumes_without_refetching(tmp_path):
    calls = []
    routes = {"/repos/o/a/git/trees/dev?recursive=1": (200, HDRS, TREE),
              "/repos/o/b": (200, HDRS, {"full_name": "o/b", "default_branch": "main"}),
              "/repos/o/b/git/trees/main?recursive=1": (200, HDRS, TREE)}
    branches = {"o/a": {"default_branch": "dev", "full_name": "o/a", "private": False}, "o/b": None}
    c = client(routes, calls)
    run = full.collect_all(c, eligible("o/a", "o/b"), cache_dir=tmp_path, branches=branches,
                           sleep=lambda s: None)
    assert run["fetched"] == 2 and len(calls) == 3  # o/a: 1 call, o/b: 2 calls
    assert full.read_cached("o/a", tmp_path)["branch_source"] == "search"
    assert full.read_cached("o/b", tmp_path)["branch_source"] == "repos_api"
    run = full.collect_all(c, eligible("o/a", "o/b"), cache_dir=tmp_path, branches=branches,
                           sleep=lambda s: None)
    assert run == {"fetched": 0, "skipped_cached": 2, "gave_up": 0, "stopped": ""}
    assert len(calls) == 3


def test_network_errors_retried_at_most_max_attempts(tmp_path):
    calls = []
    def get(url, headers):
        calls.append(url)
        raise OSError("down")
    c = GitHubClient(get=get, sleep=lambda s: None)
    for _ in range(5):
        full.collect_all(c, eligible("o/a"), cache_dir=tmp_path, sleep=lambda s: None)
    rec = full.read_cached("o/a", tmp_path)
    assert rec["fetch_status"] == "network_error" and rec["attempts"] == full.MAX_ATTEMPTS
    assert len(calls) == 2 * full.MAX_ATTEMPTS  # the client retries each attempt once


def test_rate_limit_waits_for_reset_then_continues(tmp_path):
    calls, slept = [], []
    reset = str(int(time.time()) + 600)
    limited = (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": reset}, {})
    routes = {"/repos/o/a": [limited, (200, HDRS, {"full_name": "o/a", "default_branch": "m"})],
              "/repos/o/a/git/trees/m?recursive=1": (200, HDRS, TREE)}
    c = client(routes, calls)
    run = full.collect_all(c, eligible("o/a"), cache_dir=tmp_path, sleep=slept.append)
    assert run["fetched"] == 1 and full.read_cached("o/a", tmp_path)["fetch_status"] == "ok"
    assert any(s > 60 for s in slept)  # waited for the reset, did not hammer the API


def test_rate_limit_stops_after_bounded_waits(tmp_path):
    calls = []
    limited = (429, {"retry-after": "1"}, {})
    c = client({"/repos/o/a": limited}, calls)
    run = full.collect_all(c, eligible("o/a", "o/b"), cache_dir=tmp_path, sleep=lambda s: None)
    assert run["stopped"].startswith("still rate limited")
    assert len(calls) == full.MAX_RATE_LIMIT_WAITS + 1
    assert full.read_cached("o/a", tmp_path) is None  # nothing recorded, retried next run


def test_truncated_tree_cached_as_final(tmp_path):
    routes = {"/repos/o/a/git/trees/m?recursive=1": (200, HDRS, {**TREE, "truncated": True})}
    branches = {"o/a": {"default_branch": "m", "full_name": "o/a", "private": False}}
    full.collect_all(client(routes, []), eligible("o/a"), cache_dir=tmp_path, branches=branches,
                     sleep=lambda s: None)
    rec = full.read_cached("o/a", tmp_path)
    assert rec["fetch_status"] == "truncated" and rec["tree_truncated"] and len(rec["entries"]) == 2


def test_build_outputs_one_row_per_path_and_not_collected(tmp_path):
    branches = {"o/a": {"default_branch": "m", "full_name": "o/a", "private": False}}
    routes = {"/repos/o/a/git/trees/m?recursive=1": (200, HDRS, TREE)}
    full.collect_all(client(routes, []), eligible("o/a"), cache_dir=tmp_path / "c",
                     branches=branches, sleep=lambda s: None)
    summary = full.build_outputs(eligible("o/a", "o/later"), cache_dir=tmp_path / "c",
                                 inventory_csv=tmp_path / "inv.csv", summary_csv=tmp_path / "s.csv")
    inv = pd.read_csv(tmp_path / "inv.csv")
    assert inv["path"].tolist() == ["README.md", "docs"]
    assert inv["file_type"].tolist() == ["file", "directory"]
    assert summary.set_index("repo_full_name")["fetch_status"].to_dict() == {
        "o/a": "ok", "o/later": "not_collected"}


def test_seed_from_pilot(tmp_path):
    pilot = pd.DataFrame({"repo_id": [7, 7], "repo_full_name": ["o/a", "o/a"],
                          "repo_url": ["https://github.com/o/a"] * 2, "default_branch": ["m", "m"],
                          "path": ["README.md", "docs"], "file_type": ["file", "directory"],
                          "file_extension": [".md", ""], "size_bytes": [5, None],
                          "fetch_status": ["ok", "ok"], "tree_truncated": [False, False],
                          "http_status": [200, 200], "error": ["", ""], "collected_at": ["T", "T"]})
    pilot.to_csv(tmp_path / "pilot.csv", index=False)
    n = full.seed_from_pilot(eligible("o/a"), tmp_path / "pilot.csv", tmp_path / "c")
    rec = full.read_cached("o/a", tmp_path / "c")
    assert n == 1 and rec["branch_source"] == "pilot"
    assert rec["entries"] == [["README.md", "blob", 5], ["docs", "tree", None]]
    assert full.seed_from_pilot(eligible("o/a"), tmp_path / "pilot.csv", tmp_path / "c") == 0
