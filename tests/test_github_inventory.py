"""Tests for the GitHub file-inventory pilot. A fake HTTP function stands in for
the GitHub API, so these tests never touch the network."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from github_inventory import (INVENTORY_COLUMNS, GitHubClient, RateLimited,  # noqa: E402
                              collect, extract_references, fetch_repository,
                              file_extension, match_readme_references,
                              select_repositories, to_repo_path, valid_repo_url)

OK_HDRS = {"x-ratelimit-remaining": "50"}
TREE = {"truncated": False, "tree": [
    {"path": "README.md", "type": "blob", "size": 120},
    {"path": "docs", "type": "tree"},
    {"path": "docs/guide.md", "type": "blob", "size": 40},
    {"path": "LICENSE", "type": "blob", "size": 1000},
    {"path": "vendor/lib", "type": "commit"},
]}


def fake_api(routes, calls=None):
    """routes: {url suffix: (status, headers, data) or Exception}."""
    def get(url, headers):
        if calls is not None:
            calls.append(url)
        for suffix, resp in routes.items():
            if url.endswith(suffix):
                if isinstance(resp, Exception):
                    raise resp
                return resp
        return 404, OK_HDRS, {"message": "Not Found"}
    return get


def client_for(routes, calls=None):
    return GitHubClient(get=fake_api(routes, calls), sleep=lambda s: None)


def repo_routes(name="o/r", branch="main", tree=TREE):
    return {f"/repos/{name}": (200, OK_HDRS, {"full_name": name, "private": False,
                                               "default_branch": branch}),
            f"/repos/{name}/git/trees/{branch}?recursive=1": (200, OK_HDRS, tree)}


def selected(*names):
    return pd.DataFrame({"id": range(len(names)), "full_name": list(names),
                         "repo_url": [f"https://github.com/{n}" for n in names]})


# ---------------------------------------------------------------- selection
def test_valid_repo_url():
    assert valid_repo_url("https://github.com/a-b/c.d_e", "a-b/c.d_e")
    assert valid_repo_url("https://github.com/Owner/Repo/", "owner/repo")
    assert not valid_repo_url("https://github.com/a/b", "a/c")
    assert not valid_repo_url("http://github.com/a/b", "a/b")
    assert not valid_repo_url("https://gitlab.com/a/b", "a/b")
    assert not valid_repo_url("https://github.com/a/b/tree/main", "a/b")
    assert not valid_repo_url(None, "a/b")


def test_select_repositories_filters_and_is_deterministic():
    repos = pd.DataFrame({"id": range(6),
                          "full_name": ["a/1", "a/2", "a/3", "a/4", "a/5", "a/6"],
                          "repo_url": ["https://github.com/a/1", "https://github.com/a/2",
                                       "bad-url", "https://github.com/a/4",
                                       "https://github.com/a/5", "https://github.com/x/6"]})
    docs = pd.DataFrame({"repo_full_name": ["a/1", "a/2", "a/3", "a/4", "a/6", "a/5"],
                         "file_name": ["README.md"] * 5 + ["LICENSE"]})
    pick = select_repositories(repos, docs, n=10, seed=1)
    assert pick["full_name"].tolist() == ["a/1", "a/2", "a/4"]  # bad url, no README, mismatch dropped
    a = select_repositories(repos, docs, n=2, seed=7)
    b = select_repositories(repos, docs, n=2, seed=7)
    assert a["full_name"].tolist() == b["full_name"].tolist() and len(a) == 2


# ---------------------------------------------------------------- one repository
def test_fetch_success_uses_default_branch():
    calls = []
    res = fetch_repository(client_for(repo_routes(branch="develop"), calls), "o/r")
    assert res["fetch_status"] == "ok" and res["default_branch"] == "develop"
    assert calls[1].endswith("/repos/o/r/git/trees/develop?recursive=1")
    assert len(res["entries"]) == 5


def test_branch_with_slash_is_url_encoded():
    calls = []
    routes = repo_routes(branch="release/v1")
    routes["/git/trees/release%2Fv1?recursive=1"] = (200, OK_HDRS, TREE)
    res = fetch_repository(client_for(routes, calls), "o/r")
    assert res["fetch_status"] == "ok"
    assert calls[1].endswith("release%2Fv1?recursive=1")


def test_renamed_repo_uses_resolved_name():
    calls = []
    routes = {"/repos/old/name": (200, OK_HDRS, {"full_name": "new/name", "default_branch": "main"}),
              "/repos/new/name/git/trees/main?recursive=1": (200, OK_HDRS, TREE)}
    res = fetch_repository(client_for(routes, calls), "old/name")
    assert res["fetch_status"] == "ok" and res["resolved_full_name"] == "new/name"


@pytest.mark.parametrize("status,expected", [(404, "not_found"), (451, "unavailable_legal"),
                                             (403, "forbidden"), (502, "server_error")])
def test_repo_call_failures(status, expected):
    res = fetch_repository(client_for({"/repos/o/r": (status, OK_HDRS, {"message": "x"})}), "o/r")
    assert res["fetch_status"] == expected and res["entries"] == []


def test_server_error_retried_once():
    calls = []
    fetch_repository(client_for({"/repos/o/r": (502, OK_HDRS, None)}, calls), "o/r")
    assert len(calls) == 2


def test_private_flag():
    routes = {"/repos/o/r": (200, OK_HDRS, {"full_name": "o/r", "private": True,
                                            "default_branch": "main"})}
    assert fetch_repository(client_for(routes), "o/r")["fetch_status"] == "private"


def test_empty_repository():
    routes = repo_routes()
    routes["/repos/o/r/git/trees/main?recursive=1"] = (409, OK_HDRS, {"message": "Git Repository is empty."})
    assert fetch_repository(client_for(routes), "o/r")["fetch_status"] == "empty_repository"


def test_truncated_tree_is_kept_and_flagged():
    res = fetch_repository(client_for(repo_routes(tree={**TREE, "truncated": True})), "o/r")
    assert res["fetch_status"] == "truncated" and res["truncated"] and len(res["entries"]) == 5


def test_network_error_retried_once_then_reported():
    calls = []
    res = fetch_repository(client_for({"/repos/o/r": OSError("timeout")}, calls), "o/r")
    assert res["fetch_status"] == "network_error" and len(calls) == 2


@pytest.mark.parametrize("status,hdrs", [(403, {"x-ratelimit-remaining": "0"}),
                                         (429, {}), (403, {"retry-after": "60"})])
def test_rate_limit_raises(status, hdrs):
    with pytest.raises(RateLimited):
        fetch_repository(client_for({"/repos/o/r": (status, hdrs, {"message": "rate"})}), "o/r")


# ---------------------------------------------------------------- whole run
def test_collect_one_row_per_path_and_failures_kept():
    routes = {**repo_routes("o/a"), "/repos/o/gone": (404, OK_HDRS, {"message": "Not Found"})}
    inv, summary = collect(client_for(routes), selected("o/a", "o/gone"), now=lambda: "T")
    assert list(inv.columns) == INVENTORY_COLUMNS
    a = inv[inv["repo_full_name"] == "o/a"]
    assert len(a) == 5 and a["path"].is_unique
    assert set(a["file_type"]) == {"file", "directory", "submodule"}
    assert a.set_index("path").loc["docs/guide.md", "file_extension"] == ".md"
    gone = inv[inv["repo_full_name"] == "o/gone"]
    assert len(gone) == 1 and gone["fetch_status"].iloc[0] == "not_found" and gone["path"].iloc[0] == ""
    assert summary.set_index("repo_full_name").loc["o/a", "n_files"] == 3
    assert inv["repo_id"].notna().all() and (inv["collected_at"] == "T").all()


def test_collect_stops_at_rate_limit_without_retrying():
    calls = []
    routes = {**repo_routes("o/a"), "/repos/o/b": (403, {"x-ratelimit-remaining": "0"}, {})}
    inv, summary = collect(client_for(routes, calls), selected("o/a", "o/b", "o/c"))
    assert summary["fetch_status"].tolist() == ["ok", "rate_limited", "skipped_rate_limited"]
    assert len(calls) == 3  # o/a twice, o/b once, o/c never


# ---------------------------------------------------------------- helpers
def test_file_extension():
    assert file_extension("src/App.PY", "file") == ".py"
    assert file_extension(".gitignore", "file") == ""
    assert file_extension("Makefile", "file") == ""
    assert file_extension("a.tar.gz", "file") == ".gz"
    assert file_extension("docs.d", "directory") == ""


def test_extract_references_skips_code_blocks():
    md = ("See [guide](docs/guide.md) and ![logo](./img/logo.png \"Logo\").\n"
          "```\n[not](a/link.md)\n```\n"
          '<img src="assets/x.svg"> [site](https://example.com)\n'
          "[ref]: CONTRIBUTING.md\n")
    assert extract_references(md) == ["docs/guide.md", "./img/logo.png", "assets/x.svg",
                                      "https://example.com", "CONTRIBUTING.md"]
    assert extract_references(None) == []


@pytest.mark.parametrize("ref,expected", [
    ("docs/guide.md", "docs/guide.md"),
    ("./docs/guide.md#install", "docs/guide.md"),
    ("/LICENSE", "LICENSE"),
    ("docs/", "docs"),
    ("my%20file.md", "my file.md"),
    ("https://github.com/o/r/blob/main/src/a.py", "src/a.py"),
    ("https://github.com/O/R/tree/main/examples", "examples"),
    ("https://raw.githubusercontent.com/o/r/main/img/x.png", "img/x.png"),
    ("https://raw.githubusercontent.com/o/r/refs/heads/main/img/x.png", "img/x.png"),
    ("https://github.com/other/repo/blob/main/a.py", None),
    ("https://example.com/a.md", None),
    ("#usage", None),
    ("mailto:a@b.c", None),
    ("../outside.md", None),
])
def test_to_repo_path(ref, expected):
    assert to_repo_path(ref, "o/r") == expected


def test_match_readme_references():
    docs = pd.DataFrame({"repo_full_name": ["o/a", "o/a"],
                         "file_name": ["README.md", "LICENSE"],
                         "content": ["[g](docs/guide.md) [l](license) [m](missing.md) "
                                     "[x](https://example.com)", "MIT"],
                         "collected_at": ["2026-06-27", "2026-06-27"]})
    inv, _ = collect(client_for(repo_routes("o/a")), selected("o/a"))
    refs = match_readme_references(docs, inv)
    assert refs.set_index("repo_path")["match"].to_dict() == {
        "docs/guide.md": "found", "license": "found_case_insensitive", "missing.md": "not_found"}
