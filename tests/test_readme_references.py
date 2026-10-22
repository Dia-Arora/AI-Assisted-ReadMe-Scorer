"""Tests for the README file-reference checker and its per-README features."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from readme_references import (FEATURE_COLUMNS, Tree, check, check_readme,  # noqa: E402
                               classify, extract_links, readme_features, run_checks)

ENTRIES = [("README.md", "blob", 10), ("docs", "tree", None), ("docs/guide.md", "blob", 5),
           ("docs/img", "tree", None), ("docs/img/logo.png", "blob", 7), ("LICENSE", "blob", 3),
           ("my file.md", "blob", 1), ("vendor/lib", "commit", None)]
TREE = Tree("ok", ENTRIES, truncated=False, default_branch="main")


# ---------------------------------------------------------------- extraction
def test_extract_links_kinds_and_order():
    md = ('[guide](docs/guide.md "Guide") ![logo](<docs/img/logo.png>)\n'
          '<a href="LICENSE">l</a> <img src=\'docs/img/logo.png\' />\n'
          '[ref]: ./docs/guide.md\n')
    assert extract_links(md) == [("docs/guide.md", "md_link"), ("docs/img/logo.png", "md_image"),
                                 ("LICENSE", "html_href"), ("docs/img/logo.png", "html_src"),
                                 ("./docs/guide.md", "ref_def")]


def test_extract_links_ignores_code_and_comments():
    md = ("```bash\n[x](in/fence.md)\n```\nUse `[y](inline.md)` here.\n"
          "<!-- [z](comment.md) -->\n[real](LICENSE)\n~~~\n![a](tilde.png)\n~~~\n")
    assert extract_links(md) == [("LICENSE", "md_link")]


def test_extract_links_nested_image_badge_and_parentheses():
    md = "[![Build](https://ci.example/badge.svg)](docs/guide.md) [w](https://x.org/A_(b))"
    targets = [t for t, _ in extract_links(md)]
    assert "https://ci.example/badge.svg" in targets and "docs/guide.md" in targets
    assert "https://x.org/A_(b)" in targets


def test_extract_links_empty_and_non_string():
    assert extract_links("[empty]()") == [("", "md_link")]
    assert extract_links(None) == []


# ---------------------------------------------------------------- classification
@pytest.mark.parametrize("target,kind,path", [
    ("", "empty", ""),
    ("#install", "anchor", ""),
    ("https://example.com/docs/a.md", "external", ""),
    ("http://other.org", "external", ""),
    ("www.example.com", "external", ""),
    ("mailto:a@b.c", "external", ""),
    ("//cdn.example/x.js", "external", ""),
    ("https://github.com/other/repo/blob/main/a.md", "external", ""),
    ("https://github.com/o/r", "repo_root", ""),
    ("https://github.com/o/r/issues/new", "github_web", ""),
    ("https://github.com/o/r/wiki", "github_web", ""),
    ("../../issues", "github_web", ""),
    ("./", "repo_root", ""),
    ("docs/guide.md", "internal_file", "docs/guide.md"),
    ("./docs/guide.md#usage", "internal_file", "docs/guide.md"),
    ("/LICENSE", "internal_file", "LICENSE"),
    ("docs/", "internal_file", "docs"),
    ("docs/img/../guide.md", "internal_file", "docs/guide.md"),
    ("my%20file.md", "internal_file", "my file.md"),
    ("docs/img/logo.png?raw=true", "internal_file", "docs/img/logo.png"),
    ("https://github.com/O/R/blob/main/docs/guide.md", "internal_file", "docs/guide.md"),
    ("https://github.com/o/r/tree/main/docs", "internal_file", "docs"),
    ("https://github.com/o/r/raw/HEAD/LICENSE", "internal_file", "LICENSE"),
    ("https://raw.githubusercontent.com/o/r/main/docs/img/logo.png", "internal_file", "docs/img/logo.png"),
    ("https://raw.githubusercontent.com/o/r/refs/heads/main/LICENSE", "internal_file", "LICENSE"),
])
def test_classify(target, kind, path):
    c = classify(target, "o/r", "main")
    assert (c["ref_kind"], c["repo_path"]) == (kind, path)


def test_classify_relative_to_readme_folder():
    assert classify("guide.md", "o/r", "main", readme_dir="docs")["repo_path"] == "docs/guide.md"
    assert classify("../LICENSE", "o/r", "main", readme_dir="docs")["repo_path"] == "LICENSE"


def test_classify_branch_with_slash_and_other_refs():
    c = classify("https://github.com/o/r/blob/release/v2/docs/a.md", "o/r", "release/v2")
    assert c["repo_path"] == "docs/a.md" and c["precheck_reason"] == ""
    c = classify("https://github.com/o/r/blob/v1.0/docs/a.md", "o/r", "main")
    assert c["precheck_reason"] == "points to another branch, tag or commit"


def test_classify_placeholder():
    assert classify("{{ site.url }}/x", "o/r", "main")["precheck_reason"] == "template placeholder"


def test_classify_malformed_target():
    # seen in ReactiveX/RxJava: broken markdown leaves a whole link as the target
    c = classify("[Javadoc](http://reactivex.io/RxJava/1.x/javadoc/)", "o/r", "main")
    assert c["precheck_reason"] == "malformed link target"
    assert check(c["repo_path"], c["precheck_reason"], TREE)[0] == "uncheckable"


# ---------------------------------------------------------------- checking
def test_check_found_file_and_folder():
    assert check("docs/guide.md", "", TREE) == ("found", "")
    assert check("docs/img", "", TREE) == ("found", "")


def test_check_missing_path():
    assert check("docs/old.md", "", TREE) == ("not_found", "")


def test_check_case_mismatch_is_not_found_with_reason():
    status, reason = check("license", "", TREE)
    assert status == "not_found" and "LICENSE" in reason


def test_check_truncated_tree_is_uncheckable():
    t = Tree("truncated", ENTRIES, truncated=True, default_branch="main")
    assert check("docs/guide.md", "", t) == ("found", "")
    assert check("docs/old.md", "", t)[0] == "uncheckable"


def test_check_uncollected_and_failed_repos():
    assert check("a.md", "", None) == ("uncheckable", "repository tree not collected (not collected yet)")
    assert check("a.md", "", Tree("not_found")) == ("uncheckable",
                                                     "repository tree not collected (not_found)")


def test_check_submodule_and_github_route():
    assert check("vendor/lib/README.md", "", TREE) == ("uncheckable", "inside a git submodule")
    assert check("issues/new", "", TREE)[0] == "uncheckable"


# ---------------------------------------------------------------- features
README = ("# Demo\n[Guide](docs/guide.md) [Old](docs/old.md) [Site](https://example.com) "
          "[Top](#demo) ![Logo](./docs/img/logo.png) [v1](https://github.com/o/r/blob/v1/x.md)")


def test_check_readme_end_to_end():
    rows = pd.DataFrame(check_readme(README, "o/r", TREE))
    internal = rows[rows["ref_kind"] == "internal_file"]
    assert internal["check_status"].tolist() == ["found", "not_found", "found", "uncheckable"]
    assert set(rows.loc[rows["ref_kind"] != "internal_file", "check_status"]) == {""}


def test_readme_features_rate_and_missing():
    docs = pd.DataFrame({"id": [1, 2, 3], "repo_full_name": ["o/r", "o/r", "o/none"],
                         "file_name": ["README.md"] * 3,
                         "content": [README, "only [external](https://a.org)", "[a](a.md)"]})
    checks, feats = run_checks(docs, {"o/r": TREE})
    f = feats.set_index("id")
    assert list(feats.columns) == ["id", "repo_full_name"] + FEATURE_COLUMNS
    assert f.loc[1, ["n_internal_file_refs", "n_file_refs_found", "n_file_refs_not_found",
                     "n_file_refs_uncheckable"]].tolist() == [4, 2, 1, 1]
    assert f.loc[1, "file_reference_match_rate"] == pytest.approx(2 / 3)
    assert f.loc[2, "n_internal_file_refs"] == 0 and np.isnan(f.loc[2, "file_reference_match_rate"])
    # repo without a collected tree: counted as uncheckable, rate missing (not zero)
    assert f.loc[3, "n_file_refs_uncheckable"] == 1 and np.isnan(f.loc[3, "file_reference_match_rate"])


def test_readme_features_empty_checks():
    ids = pd.DataFrame({"id": [5], "repo_full_name": ["o/r"]})
    empty = pd.DataFrame(columns=["id", "ref_kind", "check_status"])
    f = readme_features(empty, ids)
    assert f.loc[0, "n_internal_file_refs"] == 0 and np.isnan(f.loc[0, "file_reference_match_rate"])


# ---------------------------------------------------------------- manually verified examples
# Real README links from the pilot (Oct 2026); the expected kind and path were worked out by hand.
MANUAL = [
    # repo, link as written in the README, expected repo path, expected kind
    ("CszYihen/Yihen-Drama", "./assets/image-20260224191748119.png",
     "assets/image-20260224191748119.png", "internal_file"),
    ("quantumlib/Cirq",
     "https://raw.githubusercontent.com/quantumlib/Cirq/refs/heads/main/docs/images/Cirq_logo_color.svg",
     "docs/images/Cirq_logo_color.svg", "internal_file"),
    ("Light-City/CPlusPlusThings", "./cpp2.0/template_template.cpp",
     "cpp2.0/template_template.cpp", "internal_file"),
    ("hookdeck/outpost",
     "https://github.com/hookdeck/outpost/issues/new?assignees=&labels=bug", "", "github_web"),
    ("Leaflet/Leaflet", "https://leafletjs.com", "", "external"),
]


@pytest.mark.parametrize("repo,target,path,kind", MANUAL)
def test_manually_verified_examples(repo, target, path, kind):
    c = classify(target, repo, "main" if repo != "Light-City/CPlusPlusThings" else "master")
    assert (c["ref_kind"], c["repo_path"]) == (kind, path)
