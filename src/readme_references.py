"""README file-reference checker and per-README features.

Data collection / feature preparation only: nothing here trains a model, and the
features are not added to DVC or MLflow. File-reference consistency is NOT the
same as README accuracy: it only asks whether paths the README links to exist in
the repository's current default-branch tree.

For every README row in documentation.csv:
  1. Extract link targets: markdown links and images, reference definitions, and
     HTML href/src, ignoring fenced code blocks, inline code and HTML comments.
  2. Classify each target. Only `internal_file` targets are file references;
     the rest are recorded but never checked:
       empty          `[x]()`
       anchor         `#section`
       external       other sites, other repositories, mailto:, data:, ...
       github_web     the same repo's GitHub pages (issues, wiki, releases, ...)
       repo_root      a link to the repository itself
       internal_file  a path in this repository (relative, /rooted, or a
                      github.com/raw.githubusercontent.com URL to this repo)
  3. Check each internal_file target against the collected tree:
       found          the path (file or folder) is in the tree
       not_found      the tree is complete and the path is not in it
       uncheckable    with a reason: tree not collected, tree truncated, link
                      points at another branch/tag/commit, inside a submodule,
                      template placeholder, or a GitHub web route
     A not_found is not a confirmed error: the README snapshot (2026-06-27) and
     the tree (collected later) can differ.

Features per README (documentation.csv `id`):
    n_internal_file_refs, n_file_refs_found, n_file_refs_not_found,
    n_file_refs_uncheckable, file_reference_match_rate = found / (found + not_found),
    missing (NaN) when there is nothing checkable.
`id` and `repo_full_name` are join keys only, never model inputs.

Usage:
    python src/readme_references.py      # uses whatever the collector has cached so far
"""
import argparse
import json
import posixpath
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

from common import PROJECT_ROOT, is_readme, load_documentation
from github_inventory import OK, TRUNCATED
from github_inventory_full import OUT_DIR, SUMMARY_CSV, TREE_CACHE, read_cached

CHECKS_CSV = OUT_DIR / "readme_reference_checks.csv"
FEATURES_CSV = OUT_DIR / "readme_file_reference_features.csv"
CHECK_STATS_JSON = OUT_DIR / "reference_check_stats.json"
VERIFY_CSV = OUT_DIR / "reference_check_verification.csv"

FEATURE_COLUMNS = ["n_internal_file_refs", "n_file_refs_found", "n_file_refs_not_found",
                   "n_file_refs_uncheckable", "file_reference_match_rate"]
JOIN_KEYS = ["id", "repo_full_name"]  # for joining only, never model inputs

# first path segment of GitHub's own pages for a repository (github.com/o/r/<route>)
GITHUB_ROUTES = {"issues", "pulls", "pull", "wiki", "releases", "actions", "discussions",
                 "projects", "security", "pulse", "graphs", "network", "stargazers",
                 "watchers", "forks", "compare", "commits", "commit", "tags", "branches",
                 "settings", "milestones", "labels", "contributors", "deployments",
                 "packages", "activity", "community", "fork", "subscription", "archive",
                 "search", "sponsors"}
FILE_ROUTES = {"blob", "tree", "raw"}

CODE_FENCE_RE = re.compile(r"^ {0,3}(```|~~~).*?^ {0,3}\1[^\n]*$", re.S | re.M)
INLINE_CODE_RE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)", re.S)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
# [text](target "title") / ![alt](target) ; target may be <...> ; one level of () inside
MD_LINK_RE = re.compile(r"(?P<bang>!?)\[(?P<text>(?:[^\[\]]|\[[^\]]*\])*)\]"
                        r"\(\s*(?P<target><[^>]*>|(?:[^()\s]|\([^()\s]*\))*)"
                        r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)")
REF_DEF_RE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)", re.M)
HTML_ATTR_RE = re.compile(r"<(?:a|img|source|video|audio)\b[^>]*?\b(href|src|srcset)\s*=\s*"
                          r"(?:\"([^\"]*)\"|'([^']*)')", re.I)
PLACEHOLDER_RE = re.compile(r"\{\{|\}\}|\$\{|%7B%7B|<[A-Za-z_-]+>|^\$")


# ---------------------------------------------------------------- extraction
def strip_code(markdown):
    """Remove fenced code blocks, inline code and HTML comments (their links are examples)."""
    text = CODE_FENCE_RE.sub("", markdown)
    text = HTML_COMMENT_RE.sub("", text)
    return INLINE_CODE_RE.sub("", text)


def extract_links(markdown):
    """[(target, source)] in document order. source: md_link, md_image, ref_def, html_href, html_src."""
    if not isinstance(markdown, str):
        return []
    text = strip_code(markdown)
    found = []
    for m in MD_LINK_RE.finditer(text):
        found.append((m.start(), m.group("target").strip("<>").strip(),
                      "md_image" if m.group("bang") else "md_link"))
        for inner in MD_LINK_RE.finditer(m.group("text")):  # badge image inside a link
            found.append((m.start() + 1 + inner.start(), inner.group("target").strip("<>").strip(),
                          "md_image" if inner.group("bang") else "md_link"))
    for m in REF_DEF_RE.finditer(text):
        found.append((m.start(), m.group(1).strip("<>").strip(), "ref_def"))
    for m in HTML_ATTR_RE.finditer(text):
        value = m.group(2) if m.group(2) is not None else m.group(3)
        attr = m.group(1).lower()
        if attr == "srcset":  # "a.png 1x, b.png 2x" -> first URL
            value = value.split(",")[0].strip().split(" ")[0]
        found.append((m.start(), value.strip(), "html_href" if attr == "href" else "html_src"))
    return [(t, s) for _, t, s in sorted(found, key=lambda x: x[0])]


# ---------------------------------------------------------------- classification
def _split_ref_and_path(rest, default_branch):
    """'main/docs/a.md' -> ('main', 'docs/a.md'), allowing slashes in the default branch."""
    rest = rest.removeprefix("refs/heads/")
    for ref in (default_branch, "HEAD"):
        if ref and (rest == ref or rest.startswith(ref + "/")):
            return ref, rest[len(ref) + 1:]
    head, _, tail = rest.partition("/")
    return head, tail


def classify(target, full_name, default_branch="", readme_dir=""):
    """-> dict(ref_kind, repo_path, precheck_reason). Only internal_file has a repo_path."""
    out = {"ref_kind": "internal_file", "repo_path": "", "precheck_reason": ""}
    t = (target or "").strip()
    if not t:
        return {**out, "ref_kind": "empty"}
    if t.startswith("#"):
        return {**out, "ref_kind": "anchor"}
    if PLACEHOLDER_RE.search(t):
        return {**out, "repo_path": t, "precheck_reason": "template placeholder"}
    if re.search(r"[\[\]]|.:/", t) and not re.match(r"^[a-z][a-z0-9+.-]*:", t, re.I):
        # e.g. "[Javadoc](http://...)" left over from broken markdown
        return {**out, "repo_path": t, "precheck_reason": "malformed link target"}
    owner_repo = full_name.lower()
    m = re.match(r"^(?:https?:)?//(?:www\.)?github\.com/([^/?#]+)/([^/?#]+)/?([^?#]*)", t, re.I)
    if m:
        if f"{m.group(1)}/{m.group(2)}".lower().removesuffix(".git") != owner_repo:
            return {**out, "ref_kind": "external"}
        route, _, rest = m.group(3).partition("/")
        if not route:
            return {**out, "ref_kind": "repo_root"}
        if route not in FILE_ROUTES:
            return {**out, "ref_kind": "github_web"}
        ref, path = _split_ref_and_path(urllib.parse.unquote(rest), default_branch)
        return _internal(path, "", other_ref=ref not in (default_branch, "HEAD") and bool(default_branch))
    m = re.match(r"^https?://raw\.githubusercontent\.com/([^/]+)/([^/]+)/(.*)$", t, re.I)
    if m:
        if f"{m.group(1)}/{m.group(2)}".lower() != owner_repo:
            return {**out, "ref_kind": "external"}
        ref, path = _split_ref_and_path(urllib.parse.unquote(m.group(3).split("?")[0].split("#")[0]),
                                        default_branch)
        return _internal(path, "", other_ref=ref not in (default_branch, "HEAD") and bool(default_branch))
    if re.match(r"^[a-z][a-z0-9+.-]*:|^//|^www\.", t, re.I):
        return {**out, "ref_kind": "external"}  # any other scheme or host
    path = t.split("#", 1)[0].split("?", 1)[0]
    if not path:  # e.g. "?raw=true" alone
        return {**out, "ref_kind": "anchor"}
    return _internal(urllib.parse.unquote(path), readme_dir, other_ref=False)


def _internal(path, readme_dir, other_ref):
    out = {"ref_kind": "internal_file", "repo_path": "", "precheck_reason": ""}
    rooted = path.startswith("/")
    joined = posixpath.normpath(path.lstrip("/") if rooted else posixpath.join(readme_dir, path))
    if joined.startswith(".."):
        # ../../issues from a root README is GitHub's issues page, not a file
        return {**out, "ref_kind": "github_web"}
    if joined in (".", ""):
        return {**out, "ref_kind": "repo_root"}
    out["repo_path"] = joined
    if other_ref:
        out["precheck_reason"] = "points to another branch, tag or commit"
    return out


# ---------------------------------------------------------------- checking
class Tree:
    """Paths of one repository's default-branch tree."""

    def __init__(self, fetch_status, entries=(), truncated=False, default_branch=""):
        self.fetch_status, self.truncated, self.default_branch = fetch_status, truncated, default_branch
        self.paths = {p for p, _, _ in entries}
        self.lower = {p.lower(): p for p, _, _ in entries}
        self.submodules = [p for p, t, _ in entries if t == "commit"]

    @property
    def collected(self):
        return self.fetch_status in (OK, TRUNCATED)


def check(repo_path, precheck_reason, tree):
    """-> (check_status, reason) for one internal_file reference."""
    if tree is None or not tree.collected:
        status = tree.fetch_status if tree else "not collected yet"
        return "uncheckable", f"repository tree not collected ({status})"
    if precheck_reason:
        return "uncheckable", precheck_reason
    if repo_path in tree.paths:
        return "found", ""
    if any(repo_path.startswith(s + "/") for s in tree.submodules):
        return "uncheckable", "inside a git submodule"
    if tree.truncated:
        return "uncheckable", "tree truncated by GitHub; path may exist"
    if repo_path.split("/", 1)[0] in GITHUB_ROUTES:
        return "uncheckable", "looks like a GitHub web page link, not a file"
    if repo_path.lower() in tree.lower:
        return "not_found", f"only a different-case path exists: {tree.lower[repo_path.lower()]}"
    return "not_found", ""


def check_readme(content, full_name, tree, readme_dir=""):
    """One row per extracted link of one README."""
    branch = tree.default_branch if tree else ""
    rows = []
    for target, source in extract_links(content):
        c = classify(target, full_name, branch, readme_dir)
        status, reason = ("", "")
        if c["ref_kind"] == "internal_file":
            status, reason = check(c["repo_path"], c["precheck_reason"], tree)
        rows.append({"target": target, "source": source, "ref_kind": c["ref_kind"],
                     "repo_path": c["repo_path"], "check_status": status, "reason": reason})
    return rows


def readme_features(checks, readme_ids):
    """Per-README feature table; READMEs with no file references get zeros and NaN rate."""
    internal = checks[checks["ref_kind"] == "internal_file"]
    counts = (internal.groupby(["id", "check_status"]).size().unstack(fill_value=0)
              .reindex(columns=["found", "not_found", "uncheckable"], fill_value=0))
    feats = readme_ids[JOIN_KEYS].drop_duplicates("id").set_index("id").join(counts).fillna(
        {"found": 0, "not_found": 0, "uncheckable": 0})
    feats = feats.rename(columns={"found": "n_file_refs_found", "not_found": "n_file_refs_not_found",
                                  "uncheckable": "n_file_refs_uncheckable"})
    for c in ["n_file_refs_found", "n_file_refs_not_found", "n_file_refs_uncheckable"]:
        feats[c] = feats[c].astype(int)
    feats["n_internal_file_refs"] = (feats["n_file_refs_found"] + feats["n_file_refs_not_found"]
                                     + feats["n_file_refs_uncheckable"])
    checkable = feats["n_file_refs_found"] + feats["n_file_refs_not_found"]
    feats["file_reference_match_rate"] = np.where(
        checkable > 0, feats["n_file_refs_found"] / checkable.where(checkable > 0, 1), np.nan)
    return feats.reset_index()[JOIN_KEYS + FEATURE_COLUMNS]


# ---------------------------------------------------------------- run
def load_trees(names, cache_dir=TREE_CACHE):
    trees = {}
    for n in names:
        rec = read_cached(n, cache_dir)
        if rec is not None:
            trees[n] = Tree(rec["fetch_status"], rec["entries"], rec["tree_truncated"],
                            rec["default_branch"])
    return trees


def run_checks(docs, trees):
    readmes = docs[docs["file_name"].map(is_readme)]
    rows = []
    for r in readmes.itertuples():
        readme_dir = posixpath.dirname(r.file_name)
        for row in check_readme(r.content, r.repo_full_name, trees.get(r.repo_full_name), readme_dir):
            rows.append({"id": r.id, "repo_full_name": r.repo_full_name, **row})
    checks = pd.DataFrame(rows, columns=["id", "repo_full_name", "target", "source", "ref_kind",
                                         "repo_path", "check_status", "reason"])
    return checks, readme_features(checks, readmes)


def web_status(full_name, branch, path, timeout=20):
    """HTTP status of the path's github.com page (an independent check: the web
    site, not the API tree). Only response headers are read."""
    url = (f"https://github.com/{full_name}/blob/{urllib.parse.quote(branch, safe='')}/"
           f"{urllib.parse.quote(path)}")
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "readme-quality-mlops"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # follows blob -> tree for folders
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return None


def verify_sample(checks, trees, n=25, seed=0, pause=1.0):
    """Re-check a random sample of found and not_found references on github.com."""
    internal = checks[checks["check_status"].isin(["found", "not_found"])]
    sample = pd.concat([g.sample(min(n, len(g)), random_state=seed)
                        for _, g in internal.groupby("check_status")])
    rows = []
    for r in sample.itertuples():
        status = web_status(r.repo_full_name, trees[r.repo_full_name].default_branch, r.repo_path)
        web = {200: "exists", 404: "missing"}.get(status, f"unknown ({status})")
        agrees = (web == "exists") == (r.check_status == "found") if web in ("exists", "missing") else None
        rows.append({"id": r.id, "repo_full_name": r.repo_full_name, "target": r.target,
                     "repo_path": r.repo_path, "check_status": r.check_status,
                     "web_status": status, "web_says": web, "agrees": agrees})
        time.sleep(pause)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verify", type=int, default=0,
                    help="also re-check N found and N not_found references on github.com")
    args = ap.parse_args()
    docs = load_documentation(PROJECT_ROOT / "data" / "raw" / "documentation.csv")
    readme_repos = sorted(docs.loc[docs["file_name"].map(is_readme), "repo_full_name"].unique())
    trees = load_trees(readme_repos)
    checks, feats = run_checks(docs, trees)
    checks.to_csv(CHECKS_CSV, index=False)
    feats.to_csv(FEATURES_CSV, index=False)

    internal = checks[checks["ref_kind"] == "internal_file"]
    stats = {
        "n_readmes": int(len(feats)), "n_readme_repos": len(readme_repos),
        "n_readme_repos_with_tree": sum(t.collected for t in trees.values()),
        "n_links": int(len(checks)),
        "links_by_kind": checks["ref_kind"].value_counts().to_dict(),
        "file_refs_by_status": internal["check_status"].value_counts().to_dict(),
        "uncheckable_reasons": internal.loc[internal["check_status"] == "uncheckable", "reason"]
        .str.replace(r"\(.*\)", "(...)", regex=True).value_counts().to_dict(),
        "readmes_with_file_refs": int((feats["n_internal_file_refs"] > 0).sum()),
        "readmes_with_match_rate": int(feats["file_reference_match_rate"].notna().sum()),
        "match_rate_median": float(feats["file_reference_match_rate"].median()),
        "summary_csv_exists": SUMMARY_CSV.exists(),
    }
    if args.verify:
        v = verify_sample(checks, trees, n=args.verify)
        v.to_csv(VERIFY_CSV, index=False)
        stats["verification"] = {"n": len(v), "agrees": int((v["agrees"] == True).sum()),  # noqa: E712
                                 "disagrees": int((v["agrees"] == False).sum()),  # noqa: E712
                                 "unknown": int(v["agrees"].isna().sum())}
    CHECK_STATS_JSON.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
