"""README Accuracy Checker: do a README's verifiable claims match its repository's files?

Rule-based, no model is trained. This is separate from the README Quality Score:
the quality score (Model A, models/regressor.joblib) is only *read* here and shown
next to the accuracy score, never combined with it and never used as a label.

Input: a GitHub repository URL or a local .zip of a repository.
  * GitHub URL: two API calls for the default branch and its recursive file tree
    (src/github_inventory.py), then a size-limited number of individual files
    (the README, setup files such as package.json / requirements.txt, and Python
    modules named in code examples) through the contents API. GITHUB_TOKEN is
    used only if it is already set in the environment; it is never printed.
  * ZIP: entries are listed and a few small text files are read in memory. Nothing
    is extracted to disk; absolute paths, `..` paths, symlinks and encrypted
    entries are never read; per-file, total-read and entry-count limits apply.
Nothing from the repository is executed: manifests are parsed with json / tomllib /
yaml.safe_load / configparser or regular expressions (setup.py is read as text).

Claims and checks. Every claim gets exactly one status:
    verified    the repository files support it
    mismatch    the repository files contradict it (the evidence needed to check
                it was available and complete)
    unverified  there is not enough evidence either way (placeholder, tree
                truncated, file not readable, external tool, no manifest, ...)
Five checks:
    file_reference  links/images to paths in the repository exist
                    (reuses src/readme_references.py)
    dependency      packages named in install commands (pip/npm/yarn/cargo/go/...)
                    or in a Requirements/Dependencies list are declared in
                    requirements*.txt, pyproject.toml, setup.py/.cfg, Pipfile,
                    environment.yml, package.json, Cargo.toml, go.mod, Gemfile,
                    composer.json
    installation    setup commands have the files they need
                    (pip install -r X -> X, npm install -> package.json, ...)
    code_example    scripts, npm scripts, make targets, Python modules and
                    imported names used in examples exist
    project_detail  languages, frameworks and tools named in the prose have file
                    or manifest evidence

Score (shown with its counts; unverified claims count neither for nor against):
    accuracy = 100 * verified / (verified + mismatch), None if nothing was checkable

Usage:
    python src/readme_accuracy.py https://github.com/OWNER/REPO
    python src/readme_accuracy.py path/to/repo.zip [--json out.json] [--no-quality]
"""
import argparse
import base64
import configparser
import json
import os
import posixpath
import re
import shlex
import stat
import sys
import tomllib
import urllib.parse
import zipfile
from dataclasses import asdict, dataclass, field

import yaml

from common import PROJECT_ROOT, is_readme
from github_inventory import OK, TRUNCATED, GitHubClient, RateLimited, fetch_repository
from readme_references import INLINE_CODE_RE, Tree, check_readme, strip_code

VERIFIED, MISMATCH, UNVERIFIED = "verified", "mismatch", "unverified"
STATUSES = [VERIFIED, MISMATCH, UNVERIFIED]
CATEGORIES = ["file_reference", "dependency", "installation", "code_example", "project_detail"]
CATEGORY_NAMES = {"file_reference": "File references", "dependency": "Dependencies",
                  "installation": "Installation", "code_example": "Code examples",
                  "project_detail": "Project details"}
MIN_CHECKED = 3  # fewer checkable claims than this -> the score is flagged as low-evidence

MAX_FILE_BYTES = 1_000_000        # any single file read
MAX_ZIP_BYTES = 200_000_000       # the .zip on disk
MAX_ZIP_ENTRIES = 100_000
MAX_ZIP_READ_BYTES = 20_000_000   # all reads from one .zip together
MAX_API_FILE_FETCHES = 60         # contents-API calls for one repository

LIMITATIONS = [
    "Only claims that can be checked against repository files are scored; most prose "
    "(what the project does, performance, behaviour) cannot be verified automatically.",
    "Nothing is executed: commands are not run, so a command whose files exist can still fail.",
    "Only root-level setup files are parsed (no monorepo sub-packages), and setup.py is "
    "read as text, so computed dependency lists are reported as unverified.",
    "Links are checked against the default branch now; a README written for another "
    "branch or an older version can show mismatches that were once correct.",
    "Technology mentions are matched by name; a mention in a comparison "
    "(\"unlike React\") is treated as unverified, never as a mismatch, but the "
    "phrase rules are heuristic.",
]


class SourceError(Exception):
    """Bad input or a repository that cannot be loaded; the message is safe to show."""


@dataclass
class Claim:
    category: str
    claim: str
    status: str
    evidence: str


# ---------------------------------------------------------------- repository snapshot
class RepoSnapshot:
    """File and folder paths of one repository plus lazy, size-limited reads of text files."""

    def __init__(self, entries, reader, full_name="", default_branch="", truncated=False,
                 source=""):
        files = {p: s for p, t, s in entries if t == "blob"}
        dirs = {p for p, t, _ in entries if t == "tree"}
        for p in list(files) + list(dirs):  # make sure every parent folder is known
            parent = posixpath.dirname(p)
            while parent:
                dirs.add(parent)
                parent = posixpath.dirname(parent)
        self.files, self.dirs = files, dirs
        self.full_name, self.default_branch = full_name, default_branch
        self.truncated, self.source = truncated, source
        self.root_name = ""  # top folder of a ZIP, e.g. "repo-main"
        tree_entries = ([(p, "blob", s) for p, s in files.items()] + [(p, "tree", None) for p in dirs]
                        + [(p, t, s) for p, t, s in entries if t == "commit"])
        self.tree = Tree(TRUNCATED if truncated else OK, tree_entries, truncated, default_branch)
        self._reader, self._cache = reader, {}
        self.unread = {}  # path -> why it could not be read

    def exists(self, path):
        """True / False, or None when the tree is truncated and the path is not in it."""
        path = posixpath.normpath(path).lstrip("/") if path else ""
        if path in ("", ".") or path in self.files or path in self.dirs:
            return True
        return None if self.truncated else False

    def read(self, path):
        """Text of one file, or None (missing, too large, binary-ish failures are recorded)."""
        if path in self._cache:
            return self._cache[path]
        text = None
        if path in self.files:
            size = self.files[path]
            if size and size > MAX_FILE_BYTES:
                self.unread[path] = f"larger than {MAX_FILE_BYTES} bytes"
            else:
                try:
                    text = self._reader(path)
                except SourceError as e:
                    self.unread[path] = str(e)
        self._cache[path] = text
        return text

    def first(self, *names):
        """First of the given paths that is a file, else None."""
        return next((n for n in names if n in self.files), None)


# ---------------------------------------------------------------- loading: GitHub
GITHUB_URL_RE = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
                           r"([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$")


def parse_github_url(url):
    """'https://github.com/owner/repo(.git)' -> ('owner', 'repo'); SourceError otherwise."""
    m = GITHUB_URL_RE.match(url.strip()) if isinstance(url, str) else None
    if not m or m.group(2) in (".", ".."):
        raise SourceError(f"not a GitHub repository URL (expected https://github.com/OWNER/REPO): "
                          f"{str(url)[:200]!r}")
    return m.group(1), m.group(2)


def load_github(url, client=None, max_fetches=MAX_API_FILE_FETCHES):
    owner, repo = parse_github_url(url)
    client = client or GitHubClient(token=os.environ.get("GITHUB_TOKEN") or None)
    try:
        result = fetch_repository(client, f"{owner}/{repo}")
    except RateLimited:
        raise SourceError("GitHub API rate limit reached; try again later or set GITHUB_TOKEN") from None
    if result["fetch_status"] not in (OK, TRUNCATED):
        detail = f": {result['error']}" if result.get("error") else ""
        raise SourceError(f"could not fetch {owner}/{repo} ({result['fetch_status']}{detail})")
    full, branch = result["resolved_full_name"], result["default_branch"]
    entries = [(e["path"], e.get("type"), e.get("size")) for e in result["entries"]
               if isinstance(e, dict) and e.get("path")]
    fetched = [0]

    def reader(path):
        if fetched[0] >= max_fetches:
            raise SourceError(f"file-read limit ({max_fetches}) reached")
        fetched[0] += 1
        api_path = (f"/repos/{full}/contents/{urllib.parse.quote(path)}"
                    f"?ref={urllib.parse.quote(branch, safe='')}")
        try:
            status, data = client.get(api_path)
        except RateLimited:
            raise SourceError("GitHub API rate limit reached") from None
        if status != 200 or not isinstance(data, dict) or data.get("encoding") != "base64":
            raise SourceError(f"could not read file (HTTP {status})")
        raw = base64.b64decode(data.get("content") or "")
        if len(raw) > MAX_FILE_BYTES:
            raise SourceError(f"larger than {MAX_FILE_BYTES} bytes")
        return raw.decode("utf-8", "replace")

    return RepoSnapshot(entries, reader, full_name=full, default_branch=branch,
                        truncated=result["truncated"], source=f"https://github.com/{full}")


# ---------------------------------------------------------------- loading: ZIP
def _safe_member(name):
    """Normalised relative path of a ZIP member, or None if it could escape the repository."""
    name = name.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
        return None
    return name


def load_zip(path, repo_name=""):
    if not os.path.isfile(path):
        raise SourceError(f"ZIP file not found: {path}")
    if os.path.getsize(path) > MAX_ZIP_BYTES:
        raise SourceError(f"ZIP file is larger than {MAX_ZIP_BYTES} bytes")
    if not zipfile.is_zipfile(path):
        raise SourceError(f"not a valid ZIP file: {path}")
    try:
        zf = zipfile.ZipFile(path)
        infos = zf.infolist()
    except (zipfile.BadZipFile, OSError) as e:
        raise SourceError(f"cannot open ZIP file: {e}") from None
    if len(infos) > MAX_ZIP_ENTRIES:
        raise SourceError(f"ZIP has more than {MAX_ZIP_ENTRIES} entries")
    members = [(n, i) for i in infos if (n := _safe_member(i.filename))]
    # GitHub zipballs (and most hand-made ZIPs) wrap everything in one top folder
    tops = {n.split("/", 1)[0] for n, _ in members}
    prefix = next(iter(tops)) + "/" if len(tops) == 1 and all("/" in n for n, _ in members) else ""
    entries, readable = [], {}
    for name, info in members:
        rel = name[len(prefix):].rstrip("/")
        if not rel:
            continue
        if info.is_dir():
            entries.append((rel, "tree", None))
            continue
        entries.append((rel, "blob", info.file_size))
        is_link = stat.S_ISLNK(info.external_attr >> 16)
        readable[rel] = None if (is_link or info.flag_bits & 0x1) else info
    total = [0]

    def reader(rel):
        info = readable.get(rel)
        if info is None:
            raise SourceError("symlink or encrypted ZIP entry; not read")
        if total[0] > MAX_ZIP_READ_BYTES:
            raise SourceError("ZIP read limit reached")
        with zf.open(info) as f:
            data = f.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise SourceError(f"larger than {MAX_FILE_BYTES} bytes")
        total[0] += len(data)
        return data.decode("utf-8", "replace")

    snap = RepoSnapshot(entries, reader, full_name=repo_name, source=os.path.basename(path))
    snap.root_name = prefix.rstrip("/")
    return snap


def load_source(source, repo_name="", client=None):
    """A GitHub URL or a .zip path -> RepoSnapshot."""
    if not isinstance(source, str) or not source.strip():
        raise SourceError("no repository given (expected a GitHub URL or a .zip file)")
    s = source.strip()
    if re.match(r"^[a-z]+://", s, re.I) or s.lower().startswith(("github.com", "www.github.com")):
        return load_github(s, client=client)
    if s.lower().endswith(".zip") or os.path.isfile(s):
        return load_zip(s, repo_name=repo_name)
    raise SourceError(f"expected a GitHub URL or a .zip file, got {s[:200]!r}")


def find_readme(snap, readme_path=None):
    if readme_path:
        if readme_path not in snap.files:
            raise SourceError(f"README not found in repository: {readme_path}")
        return readme_path
    root = [p for p in snap.files if "/" not in p and is_readme(p)]
    if not root:
        raise SourceError("no README file at the repository root")
    # README.md before README.rst/README; README.md before README.zh-CN.md
    return sorted(root, key=lambda p: (not p.lower().endswith((".md", ".markdown")), len(p), p))[0]


# ---------------------------------------------------------------- setup files (never executed)
ECOSYSTEM_FILES = {
    "python": "requirements*.txt, pyproject.toml, setup.py, setup.cfg, Pipfile, environment.yml",
    "node": "package.json", "rust": "Cargo.toml", "go": "go.mod",
    "ruby": "Gemfile / *.gemspec", "php": "composer.json",
}
REQ_FILE_RE = re.compile(r"^(?:requirements/)?[\w.-]*requirements[\w.-]*\.(?:txt|in)$|^requirements/[\w.-]+\.txt$",
                         re.I)
REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def norm_py(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_name(spec):
    """'Flask[async]>=2 ; python_version>"3"' -> 'flask'; None for URLs, paths and options."""
    spec = spec.split("#", 1)[0].strip() if not spec.strip().startswith("-e") else spec.strip()
    if not spec:
        return None
    if spec.startswith("-e") or "://" in spec.split("@")[0]:
        m = re.search(r"#egg=([\w.-]+)", spec)
        return norm_py(m.group(1)) if m else None
    if spec.startswith(("-", ".", "/")):
        return None
    m = REQ_NAME_RE.match(spec)
    return norm_py(m.group(1)) if m else None


@dataclass
class ProjectInfo:
    deps: dict = field(default_factory=dict)        # ecosystem -> set of names
    sources: dict = field(default_factory=dict)     # ecosystem -> [files parsed]
    incomplete: dict = field(default_factory=dict)  # ecosystem -> [reasons]
    names: set = field(default_factory=set)         # the project's own package names
    bins: set = field(default_factory=set)          # CLI commands the project declares
    npm_scripts: dict = None                        # None: no readable package.json
    make_targets: set = None                        # None: no readable Makefile
    make_dynamic: bool = False
    poetry: bool = False

    def add(self, eco, names, source):
        self.deps.setdefault(eco, set()).update(n for n in names if n)
        if source not in self.sources.setdefault(eco, []):
            self.sources[eco].append(source)

    def gap(self, eco, reason):
        self.sources.setdefault(eco, [])
        self.incomplete.setdefault(eco, []).append(reason)


def _read_or_gap(snap, info, eco, path):
    text = snap.read(path)
    if text is None:
        info.gap(eco, f"{path} could not be read ({snap.unread.get(path, 'unknown reason')})")
    return text


def _parse_requirements(snap, info, path, seen):
    if path in seen:
        return
    seen.add(path)
    text = _read_or_gap(snap, info, "python", path)
    if text is None:
        return
    names = []
    for line in text.splitlines():
        line = line.strip()
        inc = re.match(r"^(?:-r|--requirement|-c|--constraint)[\s=]*(\S+)", line)
        if inc:
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), inc.group(1)))
            if target in snap.files:
                _parse_requirements(snap, info, target, seen)
            continue
        names.append(requirement_name(line))
    info.add("python", names, path)


def _toml(snap, info, eco, path):
    text = _read_or_gap(snap, info, eco, path)
    if text is None:
        return None
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        info.gap(eco, f"{path} is not valid TOML ({e})")
        return None


def _parse_python(snap, info):
    seen = set()
    for path in sorted(p for p in snap.files if REQ_FILE_RE.match(p)):
        _parse_requirements(snap, info, path, seen)
    if "pyproject.toml" in snap.files:
        data = _toml(snap, info, "python", "pyproject.toml")
        if data is not None:
            proj, poetry = data.get("project") or {}, (data.get("tool") or {}).get("poetry") or {}
            names = [requirement_name(s) for s in proj.get("dependencies") or [] if isinstance(s, str)]
            for group in (proj.get("optional-dependencies") or {}).values():
                names += [requirement_name(s) for s in group if isinstance(s, str)]
            for group in (data.get("dependency-groups") or {}).values():
                names += [requirement_name(s) for s in group if isinstance(s, str)]
            names += [requirement_name(s) for s in (data.get("build-system") or {}).get("requires") or []
                      if isinstance(s, str)]
            poetry_groups = [poetry.get("dependencies") or {}, poetry.get("dev-dependencies") or {}]
            poetry_groups += [(g or {}).get("dependencies") or {} for g in (poetry.get("group") or {}).values()]
            for group in poetry_groups:
                names += [norm_py(k) for k in group if k.lower() != "python"]
            info.add("python", names, "pyproject.toml")
            info.poetry = bool(poetry)
            for n in (proj.get("name"), poetry.get("name")):
                if isinstance(n, str):
                    info.names.add(norm_py(n))
            info.bins.update(proj.get("scripts") or {})
            info.bins.update(poetry.get("scripts") or {})
    if "setup.py" in snap.files:
        text = _read_or_gap(snap, info, "python", "setup.py")
        if text is not None:
            m = re.search(r"install_requires\s*=\s*\[(.*?)\]", text, re.S)
            if m:
                info.add("python", [requirement_name(s) for s in re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))],
                         "setup.py")
            elif "install_requires" in text:
                info.gap("python", "setup.py builds install_requires in code (read as text, never executed)")
            else:
                info.add("python", [], "setup.py")
            n = re.search(r"\bname\s*=\s*['\"]([^'\"]+)['\"]", text)
            if n:
                info.names.add(norm_py(n.group(1)))
            info.bins.update(re.findall(r"['\"]\s*([\w.-]+)\s*=\s*[\w.]+:[\w.]+", text))
    if "setup.cfg" in snap.files:
        text = _read_or_gap(snap, info, "python", "setup.cfg")
        if text is not None:
            cfg = configparser.ConfigParser(interpolation=None)
            try:
                cfg.read_string(text)
                req = cfg.get("options", "install_requires", fallback="")
                info.add("python", [requirement_name(s) for s in req.splitlines()], "setup.cfg")
                n = cfg.get("metadata", "name", fallback="")
                if n:
                    info.names.add(norm_py(n))
                scripts = cfg.get("options.entry_points", "console_scripts", fallback="")
                info.bins.update(s.split("=")[0].strip() for s in scripts.splitlines() if "=" in s)
            except configparser.Error as e:
                info.gap("python", f"setup.cfg could not be parsed ({type(e).__name__})")
    if "Pipfile" in snap.files:
        data = _toml(snap, info, "python", "Pipfile")
        if data is not None:
            info.add("python", [norm_py(k) for sec in ("packages", "dev-packages")
                                for k in (data.get(sec) or {})], "Pipfile")
    env = snap.first("environment.yml", "environment.yaml")
    if env:
        text = _read_or_gap(snap, info, "python", env)
        if text is not None:
            try:
                data = yaml.safe_load(text) or {}
            except yaml.YAMLError:
                data = None
                info.gap("python", f"{env} is not valid YAML")
            if isinstance(data, dict):
                names = []
                for d in data.get("dependencies") or []:
                    if isinstance(d, str):
                        names.append(norm_py(re.split(r"[=<>!~ ]", d.split("::")[-1], 1)[0]))
                    elif isinstance(d, dict):
                        names += [requirement_name(s) for s in d.get("pip") or [] if isinstance(s, str)]
                info.add("python", names, env)


def _parse_json(snap, info, eco, path):
    text = _read_or_gap(snap, info, eco, path)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        info.gap(eco, f"{path} is not valid JSON")
        return None
    return data if isinstance(data, dict) else None


def _parse_other(snap, info):
    if "package.json" in snap.files:
        data = _parse_json(snap, info, "node", "package.json")
        if data is not None:
            names = [k.lower() for sec in ("dependencies", "devDependencies", "peerDependencies",
                                           "optionalDependencies")
                     for k in (data.get(sec) or {}) if isinstance(data.get(sec), dict)]
            info.add("node", names, "package.json")
            scripts = data.get("scripts")
            info.npm_scripts = scripts if isinstance(scripts, dict) else {}
            if isinstance(data.get("name"), str):
                info.names.add(data["name"].lower())
            b = data.get("bin")
            if isinstance(b, dict):
                info.bins.update(b)
            elif isinstance(b, str) and isinstance(data.get("name"), str):
                info.bins.add(data["name"].split("/")[-1])
    if "Cargo.toml" in snap.files:
        data = _toml(snap, info, "rust", "Cargo.toml")
        if data is not None:
            names = [k for sec in ("dependencies", "dev-dependencies", "build-dependencies")
                     for k in (data.get(sec) or {})]
            names += list(((data.get("workspace") or {}).get("dependencies") or {}))
            info.add("rust", [n.lower() for n in names], "Cargo.toml")
            pkg = (data.get("package") or {}).get("name")
            if isinstance(pkg, str):
                info.names.add(pkg.lower())
                info.bins.add(pkg)
            info.bins.update(b["name"] for b in data.get("bin") or [] if isinstance(b, dict) and "name" in b)
    if "go.mod" in snap.files:
        text = _read_or_gap(snap, info, "go", "go.mod")
        if text is not None:
            m = re.search(r"^module\s+(\S+)", text, re.M)
            if m:
                info.names.add(m.group(1).lower())
            reqs = re.findall(r"^require\s+([^\s(]+)", text, re.M)
            for block in re.findall(r"^require\s*\((.*?)\)", text, re.M | re.S):
                reqs += re.findall(r"^\s*([^\s/][^\s]*)\s+v", block, re.M)
            info.add("go", [r.lower() for r in reqs], "go.mod")
    if "Gemfile" in snap.files:
        text = _read_or_gap(snap, info, "ruby", "Gemfile")
        if text is not None:
            info.add("ruby", [g.lower() for g in re.findall(r"^\s*gem\s+['\"]([^'\"]+)", text, re.M)], "Gemfile")
    for spec in sorted(p for p in snap.files if "/" not in p and p.endswith(".gemspec")):
        text = _read_or_gap(snap, info, "ruby", spec)
        if text is not None:
            info.add("ruby", [g.lower() for g in re.findall(
                r"add_(?:runtime_|development_)?dependency\s*\(?\s*['\"]([^'\"]+)", text)], spec)
            n = re.search(r"\.name\s*=\s*['\"]([^'\"]+)", text)
            if n:
                info.names.add(n.group(1).lower())
    if "composer.json" in snap.files:
        data = _parse_json(snap, info, "php", "composer.json")
        if data is not None:
            info.add("php", [k.lower() for sec in ("require", "require-dev")
                             for k in (data.get(sec) or {}) if isinstance(data.get(sec), dict)],
                     "composer.json")
            if isinstance(data.get("name"), str):
                info.names.add(data["name"].lower())
    mk = snap.first("Makefile", "makefile", "GNUmakefile")
    if mk:
        text = snap.read(mk)
        if text is not None:
            info.make_targets = set()
            for m in re.finditer(r"^([^\s:#=\t][^:=#]*?)\s*::?(?!=)", text, re.M):
                for t in m.group(1).split():
                    if "%" in t or "$" in t:
                        info.make_dynamic = True
                    elif not t.startswith("."):
                        info.make_targets.add(t)
            info.make_dynamic |= bool(re.search(r"^\s*-?s?include\s", text, re.M))


def project_info(snap):
    info = ProjectInfo()
    _parse_python(snap, info)
    _parse_other(snap, info)
    return info


# ---------------------------------------------------------------- README parsing
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\s`{]*)[^\n]*\n(.*?)^ {0,3}\1[ \t]*$", re.S | re.M)
SHELL_LANGS = {"", "bash", "sh", "shell", "console", "zsh", "shell-session", "shellsession",
               "sh-session", "terminal", "cmd", "bat", "powershell", "ps1", "pwsh", "fish", "text"}
PYTHON_LANGS = {"python", "py", "python3", "pycon", "ipython"}
PROMPT_RE = re.compile(r"^\s*(?:\$|%|>|❯|PS [^>]*>)\s+")
PLACEHOLDER_RE = re.compile(r"[<>{}$*?\[\]]|\bpath/to\b|\byour[_-]|YOUR|\.\.\.|xxx", re.I)
PYTHON_CMDS = re.compile(r"^(?:python|python[23](?:\.\d+)?|py)$")
COMMAND_WORDS = {"pip", "pip3", "python", "python3", "py", "npm", "yarn", "pnpm", "make", "docker",
                 "docker-compose", "cargo", "go", "poetry", "pipenv", "conda", "mamba", "uv", "bundle",
                 "gem", "composer", "mvn", "gradle", "node", "bash", "sh", "streamlit", "uvicorn",
                 "gunicorn", "cmake"}


def code_blocks(markdown):
    """[(language, body)] of fenced code blocks."""
    return [(m.group(2).lower(), m.group(3)) for m in FENCE_RE.finditer(markdown or "")]


def shell_blocks(markdown):
    """Commands grouped by code block: [[command, ...], ...]. Inline code spans that start
    with a known command word are one-command blocks."""
    blocks = []
    for lang, body in code_blocks(markdown):
        if lang not in SHELL_LANGS:
            continue
        lines = re.sub(r"\\\n\s*", " ", body).splitlines()
        prompted = [ln for ln in lines if PROMPT_RE.match(ln)]
        lines = [PROMPT_RE.sub("", ln) for ln in prompted] if prompted else lines
        cmds = []
        for ln in lines:
            ln = ln.strip()
            if ln and not ln.startswith(("#", "//", "REM ")):
                cmds += [c for c in re.split(r"\s*(?:&&|\|\||;|\|)\s*", ln) if c]
        if cmds:
            blocks.append(cmds)
    text = FENCE_RE.sub("", markdown or "")
    for m in INLINE_CODE_RE.finditer(text):
        span = m.group(0).strip("`").strip()
        if span.split(" ", 1)[0] in COMMAND_WORDS and " " in span:
            blocks.append([c for c in re.split(r"\s*(?:&&|;)\s*", span) if c])
    return blocks


def tokens(command):
    try:
        toks = shlex.split(command, comments=True)
    except ValueError:
        toks = command.split()
    while toks and (re.match(r"^\w+=", toks[0]) or toks[0] in ("sudo", "time", "exec", "!")):
        toks = toks[1:]
    while len(toks) > 2 and (toks[:2] in (["uv", "run"], ["poetry", "run"], ["pipenv", "run"])):
        toks = toks[2:]
    return toks


# ---------------------------------------------------------------- command checks
TOOLING = {"python": {"pip", "setuptools", "wheel", "virtualenv", "pipenv", "poetry", "uv", "build",
                      "twine", "pip-tools"},
           "node": {"npm", "yarn", "pnpm"}}
NPM_BUILTINS = {"install", "i", "add", "ci", "remove", "rm", "uninstall", "upgrade", "update", "global",
                "init", "create", "why", "info", "dlx", "exec", "x", "config", "cache", "link", "unlink",
                "pack", "publish", "version", "workspace", "workspaces", "set", "login", "logout",
                "audit", "outdated", "list", "ls", "import", "dedupe", "help", "bin", "run", "run-script",
                "start", "test", "t", "stop", "restart", "store", "env", "setup", "plugin", "node", "-v",
                "--version", "self-update"}
PY_EXTERNAL_MODULES = {"pip", "venv", "virtualenv", "http", "pytest", "unittest", "ensurepip", "build",
                       "twine", "json", "doctest", "pdb", "cProfile", "timeit", "idlelib", "site",
                       "pydoc", "zipfile", "tarfile", "compileall", "jupyter", "notebook", "ipykernel",
                       "spacy", "nltk", "black", "flake8", "mypy", "isort", "coverage", "uvicorn",
                       "streamlit", "flask", "django", "torch", "tensorboard"}
MAKE_INSTALL_TARGETS = {"", "install", "setup", "deps", "dependencies", "build", "all", "init", "env",
                        "venv", "requirements", "bootstrap", "dev"}
GENERATED_RE = re.compile(r"^(\.?venv|env|\.env|node_modules|build|dist|target|out|bin|\.tox)(/|$)")
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")


class CommandChecker:
    """Turns README shell commands and Python examples into claims."""

    def __init__(self, snap, info):
        self.snap, self.info = snap, info
        self.claims = []
        self.cwd = ""           # folder the next command runs in; None = unknown
        self.example_code = False  # the README contains Python code blocks
        self.root_aliases = set()
        if snap.full_name:
            self.root_aliases.add(snap.full_name.split("/")[-1].lower())
        if snap.root_name:
            self.root_aliases.add(snap.root_name.lower())

    # ---- helpers
    def add(self, category, claim, status, evidence):
        self.claims.append(Claim(category, claim, status, evidence))

    def resolve(self, path):
        """Repository-relative path, or None if it cannot be placed in the repository."""
        if self.cwd is None or path.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", path):
            return None
        p = posixpath.normpath(posixpath.join(self.cwd, path))
        return None if p.startswith("..") else ("" if p == "." else p)

    def path_claim(self, category, claim, path, what="file"):
        if PLACEHOLDER_RE.search(path):
            return self.add(category, claim, UNVERIFIED, f"'{path}' contains a placeholder")
        rp = self.resolve(path)
        if rp is None:
            return self.add(category, claim, UNVERIFIED,
                            f"'{path}' is outside the repository or follows an unrecognised `cd`")
        found = self.snap.exists(rp)
        if not found and GENERATED_RE.match(rp):
            return self.add(category, claim, UNVERIFIED, f"{rp} is normally created by a setup or build "
                                                         f"step, not committed")
        if found:
            self.add(category, claim, VERIFIED, f"{what} {rp or '.'} exists")
        elif found is False:
            self.add(category, claim, MISMATCH, f"{what} {rp} is not in the repository")
        else:
            self.add(category, claim, UNVERIFIED, f"{rp} not in the tree, but the tree is truncated")

    def needs_any(self, category, claim, candidates):
        """The command needs one of these files (relative to cwd)."""
        if self.cwd is None:
            return self.add(category, claim, UNVERIFIED, "runs after an unrecognised `cd`")
        paths = [self.resolve(c) for c in candidates]
        hit = next((p for p in paths if p and p in self.snap.files), None)
        if hit:
            self.add(category, claim, VERIFIED, f"{hit} exists")
        elif self.snap.truncated:
            self.add(category, claim, UNVERIFIED, "required file not found, but the tree is truncated")
        else:
            self.add(category, claim, MISMATCH, f"needs {' or '.join(p for p in paths if p)}, "
                                                f"which is not in the repository")

    def dependency(self, eco, name, claim, strict=True):
        """Is a package named in the README declared in the project's setup files?"""
        key = norm_py(name) if eco == "python" else name.lower()
        if key in TOOLING.get(eco, ()):
            return
        claim = f"{name} (from `{claim}`)"
        if PLACEHOLDER_RE.search(name):
            return self.add("dependency", claim, UNVERIFIED, f"'{name}' contains a placeholder")
        info = self.info
        if eco not in info.sources:
            return self.add("dependency", claim, UNVERIFIED,
                            f"no {eco} dependency file ({ECOSYSTEM_FILES[eco]}) to compare with")
        declared = info.deps.get(eco, set())
        if eco == "go":
            hit = any(key == d or key.startswith(d + "/") for d in declared)
        else:
            hit = key in declared
        if hit:
            return self.add("dependency", claim, VERIFIED, f"declared in {', '.join(info.sources[eco])}")
        if key in info.names or (eco == "go" and any(key.startswith(n) for n in info.names)):
            return self.add("dependency", claim, VERIFIED, "is this project's own package name")
        if info.incomplete.get(eco):
            return self.add("dependency", claim, UNVERIFIED,
                            "not in the parsed files, but " + "; ".join(info.incomplete[eco]))
        if not strict:
            return self.add("dependency", claim, UNVERIFIED,
                            f"not declared in {', '.join(info.sources[eco])}; may be a system "
                            f"package or a separately installed tool")
        self.add("dependency", claim, MISMATCH, f"not declared in {', '.join(info.sources[eco])}")

    # ---- commands
    def run_blocks(self, blocks):
        for cmds in blocks:  # a `cd` carries over to later blocks, as in the reader's terminal
            for c in cmds:
                self.command(c)

    def command(self, text):
        t = tokens(text)
        if not t:
            return
        head, args, cmd = t[0], t[1:], " ".join(t)[:120]
        if head == "cd":
            return self.cd(args[0] if args else "")
        if head == "git" and args[:1] == ["clone"]:
            return self.git_clone(args[1:], cmd)
        if PYTHON_CMDS.match(head):
            return self.python(args, cmd)
        if head in ("pip", "pip3"):
            return self.pip(args, cmd)
        if head == "uv":
            if args[:2] == ["pip", "install"]:
                return self.pip(args[1:], cmd)
            if args[:1] == ["add"]:
                return [self.dependency("python", a, cmd) for a in args[1:] if not a.startswith("-")]
            if args[:1] == ["sync"]:
                return self.needs_any("installation", cmd, ["pyproject.toml"])
            return
        if head in ("npm", "yarn", "pnpm"):
            return self.node(head, args, cmd)
        if head == "poetry":
            if args[:1] == ["install"]:
                return self.needs_any("installation", cmd, ["pyproject.toml"])
            if args[:1] == ["add"]:
                return [self.dependency("python", a, cmd) for a in args[1:] if not a.startswith("-")]
            return
        if head == "pipenv" and args[:1] == ["install"]:
            pkgs = [a for a in args[1:] if not a.startswith("-")]
            if not pkgs:
                return self.needs_any("installation", cmd, ["Pipfile"])
            return [self.dependency("python", requirement_name(a) or a, cmd) for a in pkgs]
        if head in ("conda", "mamba", "micromamba"):
            return self.conda(args, cmd)
        if head == "make":
            return self.make(args, cmd)
        if head in ("docker", "docker-compose"):
            return self.docker(head, args, cmd)
        if head == "cargo":
            return self.cargo(args, cmd)
        if head == "go":
            return self.go(args, cmd)
        if head == "bundle" and args[:1] in ([], ["install"]):
            return self.needs_any("installation", cmd, ["Gemfile"])
        if head == "gem" and args[:1] == ["install"]:
            return [self.dependency("ruby", a, cmd, strict=False) for a in args[1:] if not a.startswith("-")]
        if head == "composer":
            if args[:1] == ["install"]:
                return self.needs_any("installation", cmd, ["composer.json"])
            if args[:1] == ["require"]:
                return [self.dependency("php", a.split(":")[0], cmd) for a in args[1:] if not a.startswith("-")]
            return
        if head == "mvn":
            return self.needs_any("installation", cmd, ["pom.xml"])
        if head == "gradle":
            return self.needs_any("installation", cmd, ["build.gradle", "build.gradle.kts", "settings.gradle",
                                                        "settings.gradle.kts"])
        if head == "cmake":
            return self.needs_any("installation", cmd, ["CMakeLists.txt"]) if self.cwd == "" else None
        if head in ("node", "ts-node", "tsx", "deno", "bun", "Rscript", "ruby", "php", "perl"):
            script = next((a for a in args if not a.startswith("-") and a not in ("run",)), None)
            if script and re.search(r"\.\w+$", script):
                return self.path_claim("code_example", cmd, script, "script")
            return
        if head in ("bash", "sh", "zsh", "source", "."):
            if args and not args[0].startswith("-"):
                return self.path_claim("code_example", cmd, args[0], "script")
            return
        if head == "streamlit" and args[:1] == ["run"] and len(args) > 1:
            return self.path_claim("code_example", cmd, args[1], "script")
        if head in ("uvicorn", "gunicorn"):
            target = next((a for a in args if not a.startswith("-") and ":" in a), None)
            if target:
                return self.module(target.split(":")[0], cmd)
            return
        if head in ("jupyter",) and len(args) > 1 and args[0] in ("notebook", "lab", "nbconvert"):
            nb = next((a for a in args[1:] if a.endswith(".ipynb")), None)
            return self.path_claim("code_example", cmd, nb, "notebook") if nb else None
        if head.startswith("./") or head.startswith("../"):
            return self.path_claim("code_example", cmd, head, "script")
        if head in self.info.bins:
            return self.add("code_example", cmd, VERIFIED, f"`{head}` is a command declared by this project")

    def cd(self, target):
        if self.cwd is None:
            return
        target = target.rstrip("/")
        if (not target or target.split("/")[-1].lower() in self.root_aliases
                or PLACEHOLDER_RE.search(target)):
            self.cwd = ""  # cd into the freshly cloned repository
            return
        rp = self.resolve(target)
        self.cwd = rp if rp is not None and rp in self.snap.dirs else None

    def git_clone(self, args, cmd):
        pos = [a for a in args if not a.startswith("-")]
        if not pos:
            return
        url = pos[0]
        self.root_aliases.add((pos[1] if len(pos) > 1 else url.rstrip("/").split("/")[-1])
                              .removesuffix(".git").lower())
        m = re.search(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)
        if m and self.snap.full_name:
            if f"{m.group(1)}/{m.group(2)}".lower() == self.snap.full_name.lower():
                self.add("installation", cmd, VERIFIED, "clone URL is this repository")
            else:
                self.add("installation", cmd, UNVERIFIED,
                         f"clone URL points at {m.group(1)}/{m.group(2)}, not {self.snap.full_name} "
                         f"(fork, rename or upstream?)")

    def python(self, args, cmd):
        i = 0
        while i < len(args) and args[i].startswith("-") and args[i] not in ("-m", "-c"):
            i += 1
        if i >= len(args):
            return
        if args[i] == "-c":
            return
        if args[i] == "-m":
            if i + 1 >= len(args):
                return
            mod = args[i + 1]
            if mod == "pip" and args[i + 2:i + 3] == ["install"]:
                return self.pip(args[i + 2:], cmd)
            return self.module(mod, cmd)
        script = args[i]
        if script == "setup.py" and args[i + 1:i + 2] and args[i + 1] in ("install", "develop", "build",
                                                                          "build_ext", "sdist", "bdist_wheel"):
            return self.path_claim("installation", cmd, script)
        if script.endswith(".py") or "/" in script:
            if ("/" not in script and self.example_code and self.snap.exists(self.resolve(script) or script) is False):
                return self.add("code_example", cmd, UNVERIFIED, f"{script} is not in the repository, but the "
                                                                 f"README shows Python code it may ask you to save "
                                                                 f"as this file")
            self.path_claim("code_example", cmd, script, "script")

    def module(self, mod, cmd):
        """`python -m pkg.mod` / `uvicorn pkg.mod:app`: only modules that live in this repository."""
        if PLACEHOLDER_RE.search(mod) or not re.match(r"^[\w.]+$", mod):
            return
        top = mod.split(".")[0]
        roots = [r for r in ("", "src/") if self.snap.exists(r + top) or (r + top + ".py") in self.snap.files]
        if not roots:
            return  # an installed package or the standard library, not a claim about this repository
        base = roots[0] + mod.replace(".", "/")
        if (base + ".py") in self.snap.files or base in self.snap.dirs:
            self.add("code_example", cmd, VERIFIED, f"module {mod} exists ({base}.py or {base}/)")
        elif self.snap.truncated:
            self.add("code_example", cmd, UNVERIFIED, f"module {mod} not found, but the tree is truncated")
        else:
            self.add("code_example", cmd, MISMATCH, f"package {roots[0]}{top} exists but module {mod} does not")

    def pip(self, args, cmd):
        if args[:1] != ["install"]:
            return
        args, i, value_flags = args[1:], 0, {"-i", "--index-url", "--extra-index-url", "-f", "--find-links",
                                              "-t", "--target", "--prefix", "--python", "--platform", "--root"}
        while i < len(args):
            a = args[i]
            req = re.match(r"^(?:-r|--requirement|-c|--constraint)(?:=?(.+))?$", a)
            if req:
                path = req.group(1) or (args[i + 1] if i + 1 < len(args) else "")
                i += 1 if req.group(1) else 2
                if path:
                    self.path_claim("installation", cmd, path, "requirements file")
                continue
            if a in ("-e", "--editable"):
                target = args[i + 1] if i + 1 < len(args) else ""
                i += 2
                if target and "://" not in target and not target.startswith("git+"):
                    self.local_install(target, cmd)
                continue
            if a in value_flags:
                i += 2
                continue
            i += 1
            if a.startswith("-"):
                continue
            if a.startswith((".", "/")) or re.search(r"\.(whl|tar\.gz|zip)$", a):
                if a.startswith("."):
                    self.local_install(a, cmd)
                continue
            if "://" in a or a.startswith("git+"):
                continue
            name = requirement_name(a)
            if name:
                self.dependency("python", name, cmd)

    def local_install(self, target, cmd):
        """`pip install .` / `pip install -e ./pkg`: that folder needs a Python build file."""
        target = re.sub(r"\[.*\]$", "", target)  # ".[dev]"
        rp = self.resolve(target)
        if rp is None:
            return self.add("installation", cmd, UNVERIFIED, f"'{target}' cannot be placed in the repository")
        prefix = rp + "/" if rp else ""
        self.needs_any("installation", cmd, [prefix + f for f in ("pyproject.toml", "setup.py", "setup.cfg")]
                       if not self.cwd else [posixpath.relpath(prefix + f, self.cwd) for f in
                                             ("pyproject.toml", "setup.py", "setup.cfg")])

    def node(self, tool, args, cmd):
        sub = args[0] if args else "install"
        rest = args[1:]
        if sub in ("install", "i", "add", "ci") or (tool == "yarn" and not args):
            pkgs = [a for a in rest if not a.startswith("-")]
            glob = any(a in ("-g", "--global") for a in rest) or (tool == "yarn" and sub == "global")
            if not pkgs:
                if sub == "ci":
                    return self.needs_any("installation", cmd, ["package-lock.json", "npm-shrinkwrap.json"])
                return self.needs_any("installation", cmd, ["package.json"])
            for p in pkgs:
                if p.startswith((".", "/", "git", "http", "github:", "file:")) or ("/" in p and not p.startswith("@")):
                    continue
                name = "@" + p[1:].split("@")[0] if p.startswith("@") else p.split("@")[0]
                if glob:
                    self.add("dependency", cmd, UNVERIFIED, f"{name} is installed globally, not as a "
                                                            f"project dependency")
                else:
                    self.dependency("node", name, cmd)
            return
        if sub in ("run", "run-script"):
            if rest:
                self.npm_script(rest[0], cmd)
            return
        if sub in ("start", "test", "t", "stop", "restart"):
            return self.npm_script("test" if sub == "t" else sub, cmd)
        if tool in ("yarn", "pnpm") and sub not in NPM_BUILTINS and not sub.startswith("-"):
            return self.npm_script(sub, cmd)

    def npm_script(self, name, cmd):
        if PLACEHOLDER_RE.search(name):
            return self.add("code_example", cmd, UNVERIFIED, f"'{name}' contains a placeholder")
        if self.cwd != "":
            return self.add("code_example", cmd, UNVERIFIED, "runs in a sub-folder whose package.json "
                                                             "is not parsed")
        scripts = self.info.npm_scripts
        if scripts is None:
            if "package.json" in self.snap.files or self.snap.truncated:
                return self.add("code_example", cmd, UNVERIFIED, "package.json could not be read")
            return self.add("code_example", cmd, MISMATCH, "there is no package.json")
        if name in scripts:
            return self.add("code_example", cmd, VERIFIED, f"package.json defines script '{name}'")
        if name == "start" and "server.js" in self.snap.files:
            return self.add("code_example", cmd, VERIFIED, "npm start falls back to server.js, which exists")
        have = ", ".join(sorted(scripts)) or "none"
        self.add("code_example", cmd, MISMATCH, f"package.json has no script '{name}' (scripts: {have})")

    def make(self, args, cmd):
        targets = [a for a in args if not a.startswith("-") and "=" not in a]
        if self.cwd != "":
            return self.add("installation", cmd, UNVERIFIED, "runs in a sub-folder; its Makefile is not parsed")
        has_file = self.snap.first("Makefile", "makefile", "GNUmakefile")
        category = ("installation" if all(t in MAKE_INSTALL_TARGETS for t in targets or [""])
                    else "code_example")
        if not has_file:
            if self.snap.truncated:
                return self.add(category, cmd, UNVERIFIED, "no Makefile found, but the tree is truncated")
            return self.add(category, cmd, MISMATCH, "there is no Makefile")
        if not targets:
            return self.add(category, cmd, VERIFIED, f"{has_file} exists")
        known = self.info.make_targets
        for t in targets:
            claim = f"make {t}"
            if known is None:
                self.add(category, claim, UNVERIFIED, f"{has_file} could not be read")
            elif t in known:
                self.add(category, claim, VERIFIED, f"{has_file} defines target '{t}'")
            elif self.info.make_dynamic or PLACEHOLDER_RE.search(t):
                self.add(category, claim, UNVERIFIED, f"'{t}' not found, but {has_file} uses includes or "
                                                      f"pattern rules")
            else:
                self.add(category, claim, MISMATCH, f"{has_file} has no target '{t}'")

    def docker(self, head, args, cmd):
        if head == "docker" and args[:1] == ["build"]:
            f = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-f", "--file")), None)
            if f:
                return self.path_claim("installation", cmd, f, "Dockerfile")
            ctx = next((a for a in reversed(args[1:]) if not a.startswith("-")), ".")
            if ctx.startswith(("http", "git")) or PLACEHOLDER_RE.search(ctx):
                return
            return self.needs_any("installation", cmd, [posixpath.join(ctx, "Dockerfile")])
        if head == "docker-compose" or args[:1] == ["compose"]:
            rest = args if head == "docker-compose" else args[1:]
            f = next((rest[i + 1] for i, a in enumerate(rest[:-1]) if a in ("-f", "--file")), None)
            if f:
                return self.path_claim("installation", cmd, f, "compose file")
            return self.needs_any("installation", cmd, list(COMPOSE_FILES))

    def conda(self, args, cmd):
        if args[:2] in (["env", "create"], ["env", "update"]) or args[:1] == ["create"] and "-f" in args:
            f = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-f", "--file")), None)
            if f:
                return self.path_claim("installation", cmd, f, "environment file")
            if args[:1] == ["env"]:
                return self.needs_any("installation", cmd, ["environment.yml", "environment.yaml"])
            return
        if args[:1] == ["install"]:
            skip_next = False
            for a in args[1:]:
                if skip_next:
                    skip_next = False
                elif a in ("-c", "--channel", "-n", "--name", "-p", "--prefix"):
                    skip_next = True
                elif not a.startswith("-"):
                    self.dependency("python", requirement_name(a.split("::")[-1]) or a, cmd, strict=False)

    def cargo(self, args, cmd):
        sub = args[0] if args else ""
        if sub == "add":
            return [self.dependency("rust", a, cmd) for a in args[1:] if not a.startswith("-")]
        if sub == "install" and "--path" not in args:
            names = [a for a in args[1:] if not a.startswith("-")]
            for n in names:
                self.add("dependency", cmd, UNVERIFIED, f"{n} is installed as a global tool")
            return
        if sub in ("build", "run", "test", "install", "bench", "check", "doc"):
            return self.needs_any("installation", cmd, ["Cargo.toml"])

    def go(self, args, cmd):
        sub = args[0] if args else ""
        if sub == "get":
            return [self.dependency("go", a.split("@")[0], cmd) for a in args[1:] if not a.startswith("-")]
        if sub == "run" and len(args) > 1 and args[1].endswith(".go"):
            return self.path_claim("code_example", cmd, args[1], "Go file")
        if sub == "install" and any("@" in a for a in args[1:]):
            mod = next(a for a in args[1:] if "@" in a).split("@")[0]
            if not any(mod.lower().startswith(n) for n in self.info.names):
                return self.add("dependency", cmd, UNVERIFIED, f"{mod} is installed as a global tool")
            return self.add("installation", cmd, VERIFIED, "installs this project's own module")
        if sub in ("build", "run", "test", "install", "generate") or args[:2] == ["mod", "download"]:
            return self.needs_any("installation", cmd, ["go.mod"])

    # ---- Python examples
    def python_examples(self, markdown):
        for lang, body in code_blocks(markdown):
            if lang not in PYTHON_LANGS:
                continue
            body = re.sub(r"^(?:>>>|\.\.\.) ?", "", body, flags=re.M)
            for m in re.finditer(r"^[ \t]*from\s+([\w.]+)\s+import[ \t]+(\([\w\s,]+\)|[\w \t,]+)", body, re.M):
                if m.group(1).startswith("."):
                    continue
                names = [n.split(" as ")[0].strip() for n in m.group(2).strip("()").replace("\n", " ").split(",")]
                self.python_import(m.group(1), [n for n in names if n and n.isidentifier()])
            for m in re.finditer(r"^\s*import\s+([\w.]+)", body, re.M):
                self.python_import(m.group(1), [])

    def python_import(self, mod, names):
        top = mod.split(".")[0]
        roots = [r for r in ("", "src/") if (r + top) in self.snap.dirs or (r + top + ".py") in self.snap.files]
        if not roots:
            return  # not a module of this repository
        base = roots[0] + mod.replace(".", "/")
        files = [f for f in (base + ".py", base + "/__init__.py") if f in self.snap.files]
        claim = f"from {mod} import {', '.join(names)}" if names else f"import {mod}"
        if not files and base not in self.snap.dirs:
            status = UNVERIFIED if self.snap.truncated else MISMATCH
            return self.add("code_example", claim, status, f"module {mod} not found under {roots[0] or 'the root'}")
        if not names:
            return self.add("code_example", claim, VERIFIED, f"module {mod} exists")
        source = self.snap.read(files[0]) if files else ""
        for n in names:
            one = f"from {mod} import {n}"
            if (base + "/" + n + ".py") in self.snap.files or (base + "/" + n) in self.snap.dirs:
                self.add("code_example", one, VERIFIED, f"submodule {mod}.{n} exists")
            elif source is None:
                self.add("code_example", one, UNVERIFIED, f"{files[0]} could not be read")
            elif re.search(rf"^\s*(?:async\s+)?(?:def|class)\s+{n}\b|^\s*{n}\s*[:=]|\bimport\b[^\n]*\b{n}\b",
                           source, re.M):
                self.add("code_example", one, VERIFIED, f"'{n}' is defined or imported in {files[0]}")
            elif re.search(r"import \*|__getattr__|__all__\s*\+=", source) or not files:
                self.add("code_example", one, UNVERIFIED, f"'{n}' not found directly in "
                                                          f"{files[0] if files else base}; it may be "
                                                          f"re-exported dynamically")
            else:
                self.add("code_example", one, MISMATCH, f"'{n}' is not defined in {files[0]}")


# ---------------------------------------------------------------- dependency lists in prose
DEP_HEADING_RE = re.compile(r"depend|requirement|prerequisite", re.I)


def section_dependency_claims(markdown, checker, tech_names):
    """List items under a Dependencies/Requirements heading: verified if declared in a setup
    file, otherwise unverified (it may be a system requirement), never a mismatch."""
    text = FENCE_RE.sub("", markdown or "")
    heading, out = "", []
    all_deps = {d: eco for eco, ds in checker.info.deps.items() for d in ds}
    for line in text.splitlines():
        h = re.match(r"^\s*#{1,6}\s+(.*)", line)
        if h:
            heading = h.group(1)
            continue
        item = re.match(r"^\s*[-*+]\s+(.*)", line)
        if not item or not DEP_HEADING_RE.search(heading):
            continue
        body = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", item.group(1)).replace("*", "").replace("`", "").strip()
        tok = re.match(r"^([A-Za-z@][\w./@-]*)", body)
        if not tok or tok.group(1).lower() in tech_names:
            continue
        name = tok.group(1).rstrip(".:")
        key_py, key = norm_py(name), name.lower()
        claim = f"'{name}' listed under '{heading.strip()[:40]}'"
        eco = all_deps.get(key) or all_deps.get(key_py)
        if eco:
            out.append(Claim("dependency", claim, VERIFIED, f"declared in {', '.join(checker.info.sources[eco])}"))
        elif key_py in checker.info.names or key in checker.info.names:
            out.append(Claim("dependency", claim, VERIFIED, "is this project's own package name"))
        else:
            out.append(Claim("dependency", claim, UNVERIFIED,
                             "not found in the parsed dependency files; may be a system requirement"))
    return out


# ---------------------------------------------------------------- project details
# (name, kind, mention regex, evidence) with evidence keys:
#   ext: file extensions; files: path regex; deps: (ecosystem, names); content: (path regex, text regex)
# kind decides when absent evidence can be a mismatch:
#   language  -> the file tree is complete
#   framework -> the ecosystem's dependency files were parsed completely
#   tool      -> only if strict_tool, the tree is complete
TECH = [
    ("Python", "language", r"\bPython\b", {"ext": (".py", ".pyi", ".ipynb")}),
    ("JavaScript", "language", r"\bJavaScript\b|\bNode\.?js\b", {"ext": (".js", ".mjs", ".cjs", ".jsx"),
                                                                  "files": r"^package\.json$"}),
    ("TypeScript", "language", r"\bTypeScript\b", {"ext": (".ts", ".tsx"), "files": r"(^|/)tsconfig[\w.]*\.json$"}),
    ("Go", "language", r"\bGolang\b|\b(?:in|with|using) Go\b|\bGo (?:module|program|library|package|1\.\d+)",
     {"ext": (".go",), "files": r"^go\.mod$"}),
    ("Rust", "language", r"\bRust\b", {"ext": (".rs",), "files": r"^Cargo\.toml$"}),
    ("Java", "language", r"\bJava\b(?!\s*Script)", {"ext": (".java",)}),
    ("Kotlin", "language", r"\bKotlin\b", {"ext": (".kt", ".kts")}),
    ("C++", "language", r"C\+\+", {"ext": (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")}),
    ("C#", "language", r"\bC#", {"ext": (".cs",)}),
    ("Ruby", "language", r"\bRuby\b", {"ext": (".rb",), "files": r"^Gemfile$"}),
    ("PHP", "language", r"\bPHP\b", {"ext": (".php",)}),
    ("Swift", "language", r"\bSwift\b", {"ext": (".swift",)}),
    ("Scala", "language", r"\bScala\b", {"ext": (".scala",)}),
    ("Dart", "language", r"\bDart\b", {"ext": (".dart",)}),
    ("Django", "framework", r"\bDjango\b", {"deps": ("python", ("django",))}),
    ("Flask", "framework", r"\bFlask\b", {"deps": ("python", ("flask",))}),
    ("FastAPI", "framework", r"\bFastAPI\b", {"deps": ("python", ("fastapi",))}),
    ("PyTorch", "framework", r"\bPyTorch\b", {"deps": ("python", ("torch", "pytorch"))}),
    ("TensorFlow", "framework", r"\bTensorFlow\b", {"deps": ("python", ("tensorflow", "tensorflow-cpu",
                                                                         "tensorflow-gpu", "tensorflow-macos"))}),
    ("Keras", "framework", r"\bKeras\b", {"deps": ("python", ("keras", "tensorflow"))}),
    ("scikit-learn", "framework", r"\bscikit-learn\b|\bsklearn\b", {"deps": ("python", ("scikit-learn", "sklearn"))}),
    ("pandas", "framework", r"\bpandas\b", {"deps": ("python", ("pandas",))}),
    ("NumPy", "framework", r"\bNumPy\b", {"deps": ("python", ("numpy",))}),
    ("Streamlit", "framework", r"\bStreamlit\b", {"deps": ("python", ("streamlit",))}),
    ("MLflow", "framework", r"\bMLflow\b", {"deps": ("python", ("mlflow",))}),
    ("React", "framework", r"\bReact(?:\.js|JS)?\b(?! Native)", {"deps": ("node", ("react",))}),
    ("React Native", "framework", r"\bReact Native\b", {"deps": ("node", ("react-native",))}),
    ("Vue", "framework", r"\bVue(?:\.js)?\b", {"deps": ("node", ("vue",))}),
    ("Angular", "framework", r"\bAngular\b", {"deps": ("node", ("@angular/core",))}),
    ("Svelte", "framework", r"\bSvelte\b", {"deps": ("node", ("svelte",))}),
    ("Next.js", "framework", r"\bNext\.js\b", {"deps": ("node", ("next",))}),
    ("Express", "framework", r"\bExpress(?:\.js|JS)?\b", {"deps": ("node", ("express",))}),
    ("Electron", "framework", r"\bElectron\b", {"deps": ("node", ("electron",))}),
    ("Webpack", "framework", r"\b[Ww]ebpack\b", {"deps": ("node", ("webpack",)), "files": r"^webpack\.config\."}),
    ("Vite", "framework", r"\bVite\b", {"deps": ("node", ("vite",)), "files": r"^vite\.config\."}),
    ("Jest", "framework", r"\bJest\b", {"deps": ("node", ("jest",))}),
    ("Tailwind CSS", "framework", r"\bTailwind(?: ?CSS)?\b", {"deps": ("node", ("tailwindcss",))}),
    ("Ruby on Rails", "framework", r"\bRails\b", {"deps": ("ruby", ("rails",))}),
    ("Laravel", "framework", r"\bLaravel\b", {"deps": ("php", ("laravel/framework",))}),
    ("Spring Boot", "tool", r"\bSpring Boot\b", {"content": (r"^(pom\.xml|build\.gradle(\.kts)?)$", r"spring-boot")}),
    ("Docker", "tool", r"\bDocker\b(?![- ]?[Cc]ompose)", {"files": r"(^|/)Dockerfile[\w.-]*$|(^|/)(docker-)?compose\.ya?ml$"}),
    ("Docker Compose", "tool", r"\b[Dd]ocker[- ][Cc]ompose\b", {"files": r"(^|/)(docker-)?compose\.ya?ml$"}),
    ("Kubernetes", "tool", r"\bKubernetes\b|\bk8s\b", {"files": r"(^|/)(k8s|kubernetes|helm|charts?)(/|$)|(^|/)Chart\.yaml$"}),
    ("GitHub Actions", "tool!", r"\bGitHub Actions\b", {"files": r"^\.github/workflows/[^/]+\.ya?ml$"}),
    ("Travis CI", "tool!", r"\bTravis(?: CI)?\b", {"files": r"^\.travis\.yml$"}),
    ("CircleCI", "tool!", r"\bCircleCI\b", {"files": r"^\.circleci/"}),
    ("GitLab CI", "tool!", r"\bGitLab CI\b", {"files": r"^\.gitlab-ci\.yml$"}),
    ("Terraform", "tool!", r"\bTerraform\b", {"ext": (".tf",)}),
    ("Poetry", "tool!", r"\bPoetry\b", {"files": r"^poetry\.lock$", "poetry": True}),
    ("DVC", "tool!", r"\bDVC\b", {"files": r"^(dvc\.yaml|\.dvc/)|\.dvc$", "deps": ("python", ("dvc",))}),
    ("pytest", "tool", r"\bpytest\b", {"files": r"(^|/)(pytest\.ini|conftest\.py)$", "deps": ("python", ("pytest",))}),
]
STRONG_HEADING_RE = re.compile(r"built with|tech(nology|nologies)?(\s+stack)?|stack|languages?|frameworks?|"
                               r"tools?|requirements?|prerequisites?|dependenc", re.I)
CLAIM_VERB_RE = re.compile(r"\b(written|built|implemented|developed|coded|made|powered|based|created|"
                           r"uses?|using|requires?|runs? (?:on|with))\b", re.I)
HEDGE_RE = re.compile(r"\b(unlike|instead of|alternative|port of|ported|inspired|similar to|compared|"
                      r"vs\.?|versus|not|without|no longer|bindings?|wrappers?|plugins? for|"
                      r"integrat\w*|compatible|support\w*|optional\w*|e\.g\.|such as)\b", re.I)


def prose_text(markdown):
    """README text without code, link targets, URLs and HTML tags (alt and link text stay)."""
    text = strip_code(markdown or "")
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"https?://\S+", " ", text)
    return re.sub(r"<[^>]+>", " ", text)


def tech_mentions(markdown):
    """{name: (strong, sentence)} for each technology mentioned in the prose; strong if any
    mention reads as a claim about this project."""
    found, heading = {}, ""
    for line in prose_text(markdown).splitlines():
        h = re.match(r"^\s*#{1,6}\s+(.*)", line)
        if h:
            heading = h.group(1)
            continue
        for name, _, rx, _ in TECH:
            for m in re.finditer(rx, line):
                sentence = next((s for s in re.split(r"(?<=[.!?])\s+", line) if m.group(0) in s), line)
                strong = (bool(STRONG_HEADING_RE.search(heading)) and bool(re.match(r"^\s*[-*+|]", line))
                          or bool(CLAIM_VERB_RE.search(sentence)) and not HEDGE_RE.search(sentence))
                strong = strong and not HEDGE_RE.search(sentence)
                if name not in found or (strong and not found[name][0]):
                    found[name] = (strong, sentence.strip()[:100])
    return found


def tech_evidence(spec, snap, info):
    hits = []
    if "ext" in spec:
        n = sum(1 for p in snap.files if p.lower().endswith(spec["ext"]))
        if n:
            hits.append(f"{n} {'/'.join(spec['ext'])} file(s)")
    if "files" in spec:
        m = next((p for p in sorted(set(snap.files) | snap.dirs) if re.search(spec["files"], p)), None)
        if m:
            hits.append(m)
    if spec.get("poetry") and info.poetry:
        hits.append("pyproject.toml [tool.poetry]")
    if "deps" in spec:
        eco, names = spec["deps"]
        hit = [n for n in names if n in info.deps.get(eco, set())]
        if hit:
            hits.append(f"{hit[0]} in {', '.join(info.sources[eco])}")
    if "content" in spec:
        path_rx, text_rx = spec["content"]
        for p in sorted(p for p in snap.files if re.search(path_rx, p))[:3]:
            text = snap.read(p)
            if text and re.search(text_rx, text):
                hits.append(p)
                break
    return hits


def project_detail_claims(markdown, snap, info):
    out = []
    for name, (strong, sentence) in tech_mentions(markdown).items():
        kind, spec = next((k, s) for n, k, _, s in TECH if n == name)
        hits = tech_evidence(spec, snap, info)
        own = [n for n in spec.get("deps", ("", ()))[1] if n in info.names]
        if own:
            hits.append(f"this repository is the {own[0]} package itself")
        claim = f"{name}: \"{sentence}\""
        if hits:
            out.append(Claim("project_detail", claim, VERIFIED, "; ".join(hits)))
            continue
        if kind == "framework":
            eco = spec["deps"][0]
            checkable = eco in info.sources and not info.incomplete.get(eco)
            where = ", ".join(info.sources.get(eco) or []) or f"no {eco} dependency file"
        else:
            checkable = (kind in ("language", "tool!")) and not snap.truncated
            where = "no matching files in the repository"
        if strong and checkable:
            out.append(Claim("project_detail", claim, MISMATCH, f"stated as part of the project, but {where}"
                             if kind != "framework" else f"stated as part of the project, but not declared in {where}"))
        elif not checkable:
            out.append(Claim("project_detail", claim, UNVERIFIED, f"no evidence ({where})"))
        else:
            out.append(Claim("project_detail", claim, UNVERIFIED,
                             f"no evidence ({where}); the mention is not worded as a claim about this project"))
    return out


# ---------------------------------------------------------------- all checks + score
def file_reference_claims(markdown, snap, readme_path):
    out = []
    for r in check_readme(markdown, snap.full_name, snap.tree, posixpath.dirname(readme_path)):
        if r["ref_kind"] != "internal_file":
            continue
        claim = f"link to {r['target'][:100]}"
        if r["check_status"] == "found":
            out.append(Claim("file_reference", claim, VERIFIED, f"{r['repo_path']} exists"))
        elif r["check_status"] == "not_found":
            out.append(Claim("file_reference", claim, MISMATCH,
                             f"{r['repo_path']} is not in the repository" + (f" ({r['reason']})" if r["reason"] else "")))
        else:
            out.append(Claim("file_reference", claim, UNVERIFIED, r["reason"]))
    return out


def run_checks(markdown, snap, readme_path="README.md"):
    info = project_info(snap)
    checker = CommandChecker(snap, info)
    checker.example_code = any(lang in PYTHON_LANGS for lang, _ in code_blocks(markdown))
    checker.run_blocks(shell_blocks(markdown))
    checker.python_examples(markdown)
    tech_names = {n.lower() for n, *_ in TECH} | {"node", "node.js", "nodejs", "npm", "git", "docker"}
    claims = (file_reference_claims(markdown, snap, readme_path) + checker.claims
              + section_dependency_claims(markdown, checker, tech_names)
              + project_detail_claims(markdown, snap, info))
    seen, unique = set(), []
    for c in claims:
        if (c.category, c.claim) not in seen:
            seen.add((c.category, c.claim))
            unique.append(c)
    order = {c: i for i, c in enumerate(CATEGORIES)}
    return sorted(unique, key=lambda c: order[c.category]), info


def accuracy_score(claims):
    """Counts, score = 100 * verified / (verified + mismatch), and a per-check breakdown."""
    counts = {s: sum(c.status == s for c in claims) for s in STATUSES}
    checked = counts[VERIFIED] + counts[MISMATCH]
    score = round(100 * counts[VERIFIED] / checked, 1) if checked else None
    by_category = {cat: {s: sum(c.category == cat and c.status == s for c in claims) for s in STATUSES}
                   for cat in CATEGORIES}
    if score is None:
        explanation = "No claim could be checked, so no accuracy score is given (this is not a score of 0)."
    else:
        explanation = (f"score = 100 x verified / (verified + mismatch) = 100 x {counts[VERIFIED]} / {checked} "
                       f"= {score}. Unverified claims ({counts[UNVERIFIED]}) count neither for nor against.")
    return {"score": score, "verified": counts[VERIFIED], "mismatch": counts[MISMATCH],
            "unverified": counts[UNVERIFIED], "checked": checked, "total_claims": len(claims),
            "coverage": round(checked / len(claims), 3) if claims else None,
            "low_evidence": checked < MIN_CHECKED,
            "formula": "100 * verified / (verified + mismatch)", "explanation": explanation,
            "by_category": by_category}


def quality_score(readme_text, models_dir=PROJECT_ROOT / "models"):
    """Model A's README Quality Score (read-only; the model is loaded, never refit or saved)."""
    try:
        import joblib
        import numpy as np

        selection = json.loads((models_dir / "selection.json").read_text())
        reg = joblib.load(models_dir / "regressor.joblib")
        score = float(np.clip(reg.predict([readme_text])[0], 0, 100))
    except Exception as e:  # missing model, LightGBM not loadable, ...
        return {"score": None, "error": f"Model A could not be used ({type(e).__name__}: {str(e)[:200]})"}
    threshold = selection["good_threshold"]
    return {"score": round(score, 1), "label": "good" if score >= threshold else "bad",
            "good_threshold": threshold, "model": f"Model A ({selection['regression']['algorithm']})"}


def check_repository(source, readme_path=None, repo_name="", client=None, with_quality=True):
    """Full check of one repository. Raises SourceError for bad input or unreachable repositories."""
    snap = load_source(source, repo_name=repo_name, client=client)
    readme = find_readme(snap, readme_path)
    text = snap.read(readme)
    if text is None:
        raise SourceError(f"README could not be read ({snap.unread.get(readme, 'unknown reason')})")
    claims, info = run_checks(text, snap, readme)
    return {
        "source": snap.source, "repository": snap.full_name or None,
        "default_branch": snap.default_branch or None, "readme_path": readme,
        "tree_truncated": snap.truncated, "n_files": len(snap.files),
        "dependency_files": info.sources,
        "files_not_read": snap.unread,
        "quality": quality_score(text) if with_quality else {"score": None, "error": "not requested"},
        "accuracy": accuracy_score(claims),
        "claims": [asdict(c) for c in claims],
        "limitations": LIMITATIONS,
    }


# ---------------------------------------------------------------- CLI
def format_report(result):
    q, a = result["quality"], result["accuracy"]
    lines = ["README Accuracy Checker", f"Source: {result['source']}"]
    if result["repository"]:
        lines.append(f"Repository: {result['repository']} (branch {result['default_branch']})")
    lines.append(f"README: {result['readme_path']} | {result['n_files']} files"
                 + (" | WARNING: file tree truncated by GitHub" if result["tree_truncated"] else ""))
    lines += ["", "1. README Quality Score (how well the README is written and organised)"]
    if q.get("score") is None:
        lines.append(f"   not available: {q.get('error')}")
    else:
        lines.append(f"   {q['score']} / 100 ({q['label']}, threshold {q['good_threshold']}) from {q['model']}, "
                     f"unchanged")
    lines += ["", "2. README Accuracy Score (how well its verifiable claims match the repository)"]
    lines.append(f"   {'not available' if a['score'] is None else str(a['score']) + ' / 100'}"
                 + ("  [low evidence: fewer than %d checkable claims]" % MIN_CHECKED
                    if a["low_evidence"] and a["score"] is not None else ""))
    lines.append(f"   verified {a['verified']} | mismatch {a['mismatch']} | unverified {a['unverified']} "
                 f"({a['checked']} of {a['total_claims']} claims could be checked)")
    lines.append(f"   {a['explanation']}")
    lines += ["", "   The two scores are separate and are never combined.", "", "By check:"]
    for cat in CATEGORIES:
        b = a["by_category"][cat]
        lines.append(f"   {CATEGORY_NAMES[cat]:<17} verified {b[VERIFIED]:>3}  mismatch {b[MISMATCH]:>3}  "
                     f"unverified {b[UNVERIFIED]:>3}")
    for status, title in ((MISMATCH, "Mismatches"), (UNVERIFIED, "Unverified (not counted in the score)"),
                          (VERIFIED, "Verified")):
        rows = [c for c in result["claims"] if c["status"] == status]
        if rows:
            lines += ["", f"{title}:"]
            lines += [f"   [{CATEGORY_NAMES[c['category']]}] {c['claim']}\n      -> {c['evidence']}" for c in rows]
    lines += ["", "Limitations: the checker cannot verify every claim automatically."]
    lines += [f"   - {s}" for s in result["limitations"]]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a README's verifiable claims against its repository.")
    ap.add_argument("source", help="https://github.com/OWNER/REPO or a path to a .zip of the repository")
    ap.add_argument("--readme", help="README path inside the repository (default: the root README)")
    ap.add_argument("--repo-name", default="", help="OWNER/REPO for a ZIP, so absolute GitHub links can be checked")
    ap.add_argument("--json", help="also write the full result as JSON to this path")
    ap.add_argument("--no-quality", action="store_true", help="skip the Model A quality score")
    args = ap.parse_args(argv)
    try:
        result = check_repository(args.source, args.readme, args.repo_name, with_quality=not args.no_quality)
    except SourceError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(format_report(result))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
