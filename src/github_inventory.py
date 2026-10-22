"""GitHub file-inventory pilot: fetch each repository's file and folder paths.

Data collection only. Nothing here trains a model or touches DVC/MLflow, and the
raw datasets are only read.

For each selected repository it makes two GitHub REST API calls:
  1. GET /repos/{owner}/{repo}                                  -> default branch
  2. GET /repos/{owner}/{repo}/git/trees/{branch}?recursive=1   -> every path
     (https://docs.github.com/en/rest/git/trees)

No repository content is downloaded and no repository code is executed; the trees
endpoint returns only paths, types, sizes and SHAs.

Failure handling:
  * 404 on the repo call      -> not_found (deleted, renamed away, or private:
                                 GitHub answers 404 for private repos without access)
  * 403 / 451                 -> forbidden / unavailable_legal (blocked, DMCA, ...)
  * 409 on the trees call     -> empty_repository (no commits)
  * rate limit (403/429 with x-ratelimit-remaining: 0, or Retry-After)
                              -> rate_limited; the run STOPS and every remaining
                                 repo is recorded as skipped_rate_limited. No retry.
  * network error / 5xx       -> retried once after a short pause, then network_error
                                 / server_error
  * truncated tree            -> GitHub caps recursive trees (100,000 entries / 7 MB).
                                 The rows that came back are kept and the repo is
                                 marked truncated (incomplete), not re-walked.

Usage:
    python src/github_inventory.py            # 20-repo pilot, settings below
    python src/github_inventory.py --n 5      # smaller run
A GITHUB_TOKEN environment variable is used if set (higher rate limit); otherwise
requests are unauthenticated (60 per hour).
"""
import argparse
import json
import os
import posixpath
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pandas as pd

from common import PROJECT_ROOT, is_readme, load_documentation

API = "https://api.github.com"
OUT_DIR = PROJECT_ROOT / "data" / "github_pilot"
INVENTORY_CSV = OUT_DIR / "repository_file_inventory.csv"
SUMMARY_CSV = OUT_DIR / "repository_fetch_summary.csv"
REFERENCES_CSV = OUT_DIR / "readme_reference_matches.csv"
RUN_JSON = OUT_DIR / "fetch_run.json"
REPORT_MD = PROJECT_ROOT / "reports" / "github_inventory_pilot.md"

PILOT_N = 20
PILOT_SEED = 42
TIMEOUT_S = 30
NETWORK_RETRY_PAUSE_S = 3

# https://github.com/<owner>/<repo> with GitHub's allowed name characters
REPO_URL_RE = re.compile(r"^https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)/?$")

INVENTORY_COLUMNS = [
    "repo_id", "repo_full_name", "repo_url", "default_branch", "path", "file_type",
    "file_extension", "size_bytes", "fetch_status", "tree_truncated", "http_status",
    "error", "collected_at",
]
# git tree entry types -> readable names
TYPE_NAMES = {"blob": "file", "tree": "directory", "commit": "submodule"}
OK, TRUNCATED = "ok", "truncated"
RATE_LIMITED, SKIPPED = "rate_limited", "skipped_rate_limited"


# ---------------------------------------------------------------- selection
def valid_repo_url(url, full_name):
    """True if url is https://github.com/<owner>/<repo> and matches full_name."""
    if not isinstance(url, str) or not isinstance(full_name, str):
        return False
    m = REPO_URL_RE.match(url.strip())
    return bool(m) and f"{m.group(1)}/{m.group(2)}".lower() == full_name.strip().lower()


def select_repositories(repos, docs, n=PILOT_N, seed=PILOT_SEED):
    """Pick n repositories with a valid public GitHub URL and a README in docs.

    Deterministic: a seeded random sample, sorted by full_name.
    """
    with_readme = set(docs.loc[docs["file_name"].map(is_readme), "repo_full_name"].dropna())
    ok = repos[[valid_repo_url(u, f) for u, f in zip(repos["repo_url"], repos["full_name"])]]
    ok = ok[ok["full_name"].isin(with_readme)].drop_duplicates("full_name")
    pick = ok.sample(n=min(n, len(ok)), random_state=seed)
    return pick.sort_values("full_name").reset_index(drop=True)


# ---------------------------------------------------------------- HTTP
class RateLimited(Exception):
    def __init__(self, msg, reset_at=None, retry_after=None):
        super().__init__(msg)
        self.reset_at, self.retry_after = reset_at, retry_after  # epoch seconds / seconds


def urllib_get(url, headers):
    """GET url -> (status, headers dict with lower-case keys, parsed JSON or None).

    Never raises for HTTP error statuses; raises OSError for network failures.
    """
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            status, hdrs, body = resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as e:
        status, hdrs, body = e.code, e.headers, e.read()
    try:
        data = json.loads(body) if body else None
    except ValueError:
        data = None
    return status, {k.lower(): v for k, v in hdrs.items()}, data


class GitHubClient:
    """Minimal GitHub REST client. `get` is injectable so tests never hit the network."""

    def __init__(self, token=None, get=urllib_get, sleep=time.sleep):
        self.headers = {"Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28",
                        "User-Agent": "readme-quality-mlops-pilot"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self._get, self._sleep = get, sleep
        self.calls = 0
        self.last_remaining = None
        self.last_reset = None

    def get(self, path):
        """-> (status, data). Raises RateLimited; retries a network/5xx failure once."""
        url = API + path
        for attempt in (1, 2):
            try:
                self.calls += 1
                status, hdrs, data = self._get(url, self.headers)
            except OSError as e:
                if attempt == 2:
                    return None, {"message": f"network error: {e}"}
                self._sleep(NETWORK_RETRY_PAUSE_S)
                continue
            self.last_remaining = hdrs.get("x-ratelimit-remaining", self.last_remaining)
            self.last_reset = hdrs.get("x-ratelimit-reset", self.last_reset)
            if is_rate_limited(status, hdrs):
                reset, retry = hdrs.get("x-ratelimit-reset"), hdrs.get("retry-after")
                raise RateLimited(f"HTTP {status}, reset at {reset}",
                                  reset_at=int(reset) if reset and reset.isdigit() else None,
                                  retry_after=int(retry) if retry and retry.isdigit() else None)
            if status >= 500 and attempt == 1:
                self._sleep(NETWORK_RETRY_PAUSE_S)
                continue
            return status, data
        return status, data


def is_rate_limited(status, hdrs):
    if status == 429:
        return True
    return status == 403 and (hdrs.get("x-ratelimit-remaining") == "0" or "retry-after" in hdrs)


# ---------------------------------------------------------------- one repository
def file_extension(path, file_type):
    """'src/app.py' -> '.py'; '.gitignore' -> '' ; directories -> ''. Lower-cased."""
    if file_type != "file":
        return ""
    return posixpath.splitext(posixpath.basename(path))[1].lower()


def status_from_http(status, data, stage):
    """Map a failed HTTP response to (fetch_status, error message)."""
    msg = (data or {}).get("message", "") if isinstance(data, dict) else ""
    if status is None:
        return "network_error", msg
    if status == 404:
        return ("not_found" if stage == "repo" else "tree_not_found"), msg
    if status == 409:
        return "empty_repository", msg
    if status == 451:
        return "unavailable_legal", msg
    if status == 403:
        return "forbidden", msg
    if status >= 500:
        return "server_error", msg
    return f"http_{status}", msg


def fetch_repository(client, full_name):
    """Fetch one repository's tree. Raises RateLimited (caller stops the run).

    Returns dict: fetch_status, http_status, error, default_branch, truncated,
    resolved_full_name, entries (list of git tree entries).
    """
    out = {"default_branch": "", "truncated": False, "entries": [], "error": "",
           "resolved_full_name": full_name}
    status, data = client.get(f"/repos/{full_name}")
    out["http_status"] = status
    if status != 200 or not isinstance(data, dict):
        out["fetch_status"], out["error"] = status_from_http(status, data, "repo")
        return out
    out["resolved_full_name"] = data.get("full_name", full_name)  # differs if renamed
    if data.get("private"):
        out["fetch_status"], out["error"] = "private", "repository is private"
        return out
    branch = data.get("default_branch")
    if not branch:
        out["fetch_status"], out["error"] = "no_default_branch", ""
        return out
    out["default_branch"] = branch
    out.update(fetch_tree(client, out["resolved_full_name"], branch))
    return out


def fetch_tree(client, full_name, branch):
    """The recursive tree of one branch. Raises RateLimited.

    Returns dict: fetch_status, http_status, error, truncated, entries.
    """
    out = {"truncated": False, "entries": [], "error": ""}
    ref = urllib.parse.quote(branch, safe="")
    status, data = client.get(f"/repos/{full_name}/git/trees/{ref}?recursive=1")
    out["http_status"] = status
    if status != 200 or not isinstance(data, dict):
        out["fetch_status"], out["error"] = status_from_http(status, data, "tree")
        return out
    out["entries"] = data.get("tree") or []
    out["truncated"] = bool(data.get("truncated"))
    out["fetch_status"] = TRUNCATED if out["truncated"] else OK
    if out["truncated"]:
        out["error"] = "GitHub truncated the recursive tree; paths are incomplete"
    return out


def inventory_rows(repo, result, collected_at):
    """One row per path; one row with empty path if nothing came back."""
    base = {"repo_id": repo["id"], "repo_full_name": repo["full_name"],
            "repo_url": repo["repo_url"], "default_branch": result["default_branch"],
            "fetch_status": result["fetch_status"], "tree_truncated": result["truncated"],
            "http_status": result["http_status"], "error": result["error"],
            "collected_at": collected_at}
    if not result["entries"]:
        return [{**base, "path": "", "file_type": "", "file_extension": "", "size_bytes": None}]
    rows = []
    for e in result["entries"]:
        ftype = TYPE_NAMES.get(e.get("type"), e.get("type", ""))
        rows.append({**base, "path": e.get("path", ""), "file_type": ftype,
                     "file_extension": file_extension(e.get("path", ""), ftype),
                     "size_bytes": e.get("size")})
    return rows


# ---------------------------------------------------------------- whole run
def collect(client, selected, now=lambda: datetime.now(timezone.utc).isoformat()):
    """-> (inventory DataFrame, summary DataFrame). Stops at the first rate limit."""
    rows, summary, stopped = [], [], None
    for _, repo in selected.iterrows():
        collected_at = now()
        if stopped:
            result = {"fetch_status": SKIPPED, "http_status": None, "default_branch": "",
                      "truncated": False, "entries": [], "resolved_full_name": "",
                      "error": f"not attempted: {stopped}"}
        else:
            try:
                result = fetch_repository(client, repo["full_name"])
            except RateLimited as e:
                stopped = f"rate limited ({e})"
                result = {"fetch_status": RATE_LIMITED, "http_status": None,
                          "default_branch": "", "truncated": False, "entries": [],
                          "resolved_full_name": "", "error": str(e)}
        rows += inventory_rows(repo, result, collected_at)
        types = pd.Series([TYPE_NAMES.get(e.get("type"), "") for e in result["entries"]],
                          dtype="object")
        summary.append({"repo_id": repo["id"], "repo_full_name": repo["full_name"],
                        "resolved_full_name": result["resolved_full_name"],
                        "default_branch": result["default_branch"],
                        "fetch_status": result["fetch_status"],
                        "http_status": result["http_status"],
                        "tree_truncated": result["truncated"],
                        "n_paths": len(result["entries"]),
                        "n_files": int((types == "file").sum()),
                        "n_directories": int((types == "directory").sum()),
                        "error": result["error"], "collected_at": collected_at})
    inventory = pd.DataFrame(rows, columns=INVENTORY_COLUMNS)
    inventory["size_bytes"] = inventory["size_bytes"].astype("Int64")  # directories have none
    return inventory, pd.DataFrame(summary)


# ---------------------------------------------------------------- README references
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^)]*[\"'])?\s*\)")
REF_DEF_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s+.*)?$", re.M)
HTML_ATTR_RE = re.compile(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", re.I)
CODE_FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.S)


def extract_references(markdown):
    """All link/image targets in a README (markdown links, reference definitions,
    HTML src/href), outside fenced code blocks, in order of appearance."""
    if not isinstance(markdown, str):
        return []
    text = CODE_FENCE_RE.sub("", markdown)
    refs = []
    for rx in (MD_LINK_RE, REF_DEF_RE, HTML_ATTR_RE):
        refs += [(m.start(), m.group(1)) for m in rx.finditer(text)]
    return [r for _, r in sorted(refs)]


def to_repo_path(ref, full_name, readme_dir=""):
    """Normalise a README reference to a repo-relative path, or None if it points
    outside the repository (other sites, anchors, mailto, other repos)."""
    ref = ref.strip()
    if not ref or ref.startswith(("#", "mailto:", "tel:", "data:", "javascript:")):
        return None
    m = re.match(r"^https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/(?:blob|tree|raw)/[^/]+/(.*)$",
                 ref, re.I)
    if m:
        if f"{m.group(1)}/{m.group(2)}".lower() != full_name.lower():
            return None
        ref = "/" + m.group(3)
    else:
        m = re.match(r"^https?://raw\.githubusercontent\.com/([^/]+)/([^/]+)/(?:refs/heads/)?[^/]+/(.*)$",
                     ref, re.I)
        if m:
            if f"{m.group(1)}/{m.group(2)}".lower() != full_name.lower():
                return None
            ref = "/" + m.group(3)
        elif re.match(r"^[a-z][a-z0-9+.-]*:|^//", ref, re.I):
            return None  # any other absolute URL
    ref = urllib.parse.unquote(ref.split("#", 1)[0].split("?", 1)[0])
    if not ref:
        return None
    path = ref.lstrip("/") if ref.startswith("/") else posixpath.join(readme_dir, ref)
    path = posixpath.normpath(path)
    if path in (".", "") or path.startswith(".."):
        return None
    return path.rstrip("/")


def match_readme_references(docs, inventory):
    """For every successfully fetched repo, check its README's in-repo references
    against the collected paths. Returns one row per reference.

    This only reports whether a referenced path exists in the tree; it is a
    feasibility check, not an accuracy score.
    """
    readmes = docs[docs["file_name"].map(is_readme)].copy()
    readmes["_ts"] = pd.to_datetime(readmes["collected_at"], errors="coerce")
    readmes = readmes.sort_values("_ts").drop_duplicates("repo_full_name", keep="last")
    fetched = inventory[inventory["fetch_status"].isin([OK, TRUNCATED])]
    rows = []
    for name, grp in fetched.groupby("repo_full_name"):
        r = readmes[readmes["repo_full_name"] == name]
        if r.empty:
            continue
        paths = set(grp["path"])
        lower = {p.lower() for p in paths}
        truncated = bool(grp["tree_truncated"].iloc[0])
        readme_dir = posixpath.dirname(r["file_name"].iloc[0])
        for ref in extract_references(r["content"].iloc[0]):
            path = to_repo_path(ref, name, readme_dir)
            if path is None:
                continue
            if path in paths:
                result = "found"
            elif path.lower() in lower:
                result = "found_case_insensitive"
            else:
                result = "not_found_in_truncated_tree" if truncated else "not_found"
            rows.append({"repo_full_name": name, "reference": ref, "repo_path": path,
                         "match": result})
    return pd.DataFrame(rows, columns=["repo_full_name", "reference", "repo_path", "match"])


# ---------------------------------------------------------------- report
def write_report(summary, inventory, refs, run, path=REPORT_MD):
    counts = summary["fetch_status"].value_counts()
    ok = summary[summary["fetch_status"].isin([OK, TRUNCATED])]
    files = inventory[inventory["file_type"] == "file"]
    lines = [
        "# GitHub file inventory pilot",
        "",
        "Written by `src/github_inventory.py`. Data collection feasibility only: no "
        "model, DVC stage or MLflow run uses this data.",
        "",
        "## Fetch results",
        "",
        f"- Attempted: {int((summary['fetch_status'] != SKIPPED).sum())} of {len(summary)} selected",
        f"- Fetched with a complete tree: {int(counts.get(OK, 0))}",
        f"- Fetched but truncated (incomplete tree): {int(counts.get(TRUNCATED, 0))}",
        f"- Failed: {int((~summary['fetch_status'].isin([OK, TRUNCATED, SKIPPED])).sum())}",
        f"- Skipped after a rate limit: {int(counts.get(SKIPPED, 0))}",
        f"- API calls made: {run['api_calls']}; rate-limit remaining afterwards: "
        f"{run['rate_limit_remaining']} ({'token' if run['authenticated'] else 'unauthenticated'})",
        f"- Inventory rows: {len(inventory)} ({len(files)} files, "
        f"{int((inventory['file_type'] == 'directory').sum())} directories)",
        "",
        summary.drop(columns=["collected_at"]).to_markdown(index=False),
        "",
        "## Example file paths (real API output)",
        "",
    ]
    for name, grp in files.groupby("repo_full_name"):
        sample = grp["path"].head(3).tolist()
        lines.append(f"- `{name}`: " + ", ".join(f"`{p}`" for p in sample))
    lines += ["", "## Most common file extensions", "",
              files["file_extension"].replace("", "(none)").value_counts().head(15)
              .rename_axis("extension").reset_index(name="files").to_markdown(index=False),
              "", "## README references vs collected paths", "",
              "In-repo links and images in each README (from `documentation.csv`) are "
              "normalised to repo-relative paths and looked up in the tree. External URLs "
              "and anchors are skipped. This is a feasibility check, not an accuracy score: "
              "the README snapshot (2026-06-27) and the tree (today) are months apart, so a "
              "miss can mean the file moved, not that the README is wrong.", ""]
    if refs.empty:
        lines.append("No in-repo references found.")
    else:
        lines += [refs["match"].value_counts().rename_axis("match").reset_index(name="references")
                  .to_markdown(index=False), "",
                  f"Repositories with at least one in-repo reference: {refs['repo_full_name'].nunique()} "
                  f"of {len(ok)} fetched.", "", "Examples:", ""]
        for kind in ["found", "found_case_insensitive", "not_found", "not_found_in_truncated_tree"]:
            for _, r in refs[refs["match"] == kind].head(4).iterrows():
                lines.append(f"- {kind}: `{r['repo_full_name']}` `{r['reference']}` → `{r['repo_path']}`")
    path.write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=PILOT_N)
    ap.add_argument("--seed", type=int, default=PILOT_SEED)
    ap.add_argument("--references-only", action="store_true",
                    help="no API calls: redo the README check and report from the saved inventory")
    args = ap.parse_args()

    docs = load_documentation(PROJECT_ROOT / "data" / "raw" / "documentation.csv")
    if args.references_only:
        inventory = pd.read_csv(INVENTORY_CSV, dtype={"path": "string"}, keep_default_na=False,
                                na_values={"size_bytes": [""], "http_status": [""]})
        refs = match_readme_references(docs, inventory)
        refs.to_csv(REFERENCES_CSV, index=False)
        write_report(pd.read_csv(SUMMARY_CSV, keep_default_na=False), inventory, refs,
                     json.loads(RUN_JSON.read_text()))
        print(refs["match"].value_counts().to_string())
        return

    repos = pd.read_csv(PROJECT_ROOT / "data" / "raw" / "repositories.csv")
    selected = select_repositories(repos, docs, args.n, args.seed)
    print(f"selected {len(selected)} repositories")

    client = GitHubClient(token=os.environ.get("GITHUB_TOKEN"))
    inventory, summary = collect(client, selected)
    refs = match_readme_references(docs, inventory)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    inventory.to_csv(INVENTORY_CSV, index=False)
    summary.to_csv(SUMMARY_CSV, index=False)
    refs.to_csv(REFERENCES_CSV, index=False)
    run = {"n_selected": len(selected), "seed": args.seed, "api_calls": client.calls,
           "rate_limit_remaining": client.last_remaining, "authenticated": "Authorization" in client.headers}
    RUN_JSON.write_text(json.dumps(run, indent=2) + "\n")
    write_report(summary, inventory, refs, run)
    print(summary[["repo_full_name", "fetch_status", "n_paths"]].to_string(index=False))
    print(f"API calls: {client.calls}, remaining: {client.last_remaining}")
    print(f"wrote {INVENTORY_CSV}, {SUMMARY_CSV}, {REFERENCES_CSV}, {REPORT_MD}")


if __name__ == "__main__":
    main()
