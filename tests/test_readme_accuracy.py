"""Tests for the README Accuracy Checker: fixture repositories built as temporary ZIPs."""
import base64
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from github_inventory import GitHubClient  # noqa: E402
from readme_accuracy import (MISMATCH, UNVERIFIED, VERIFIED, Claim, SourceError,  # noqa: E402
                             accuracy_score, check_repository, load_source, main,
                             parse_github_url)

PY_FILES = {
    "requirements.txt": "requests>=2\nFlask==3.0  # web\n",
    "app.py": "print('hi')\n",
    "mypkg/__init__.py": "from .core import greet\n",
    "mypkg/core.py": "def greet(name):\n    return name\n",
    "docs/guide.md": "# Guide\n",
    "Makefile": "install:\n\tpip install -r requirements.txt\ntest:\n\tpytest\n",
}


def make_zip(tmp_path, files, top="repo-main"):
    path = tmp_path / "repo.zip"
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(f"{top}/{name}" if top else name, text)
    return str(path)


def run(tmp_path, readme, files=PY_FILES):
    result = check_repository(make_zip(tmp_path, {"README.md": readme, **files}), with_quality=False)
    by = {}
    for c in result["claims"]:
        by.setdefault(c["status"], []).append(c)
    return result, by


def claims_with(result, text):
    return [c for c in result["claims"] if text in c["claim"]]


# ---------------------------------------------------------------- fixture repositories
ALL_MATCH = """# Demo
A small tool written in Python, built with Flask.
See the [guide](docs/guide.md).

```bash
git clone https://github.com/someone/demo.git
cd demo
pip install -r requirements.txt
pip install requests
make install
make test
python app.py
```

```python
from mypkg import greet
from mypkg.core import greet
```
"""


def test_all_claims_match(tmp_path):
    result, by = run(tmp_path, ALL_MATCH)
    a = result["accuracy"]
    assert a["mismatch"] == 0 and a["verified"] >= 8
    assert a["score"] == 100.0
    cats = {c["category"] for c in by[VERIFIED]}
    assert cats == {"file_reference", "dependency", "installation", "code_example", "project_detail"}


def test_wrong_file_references(tmp_path):
    readme = "# Demo\n[guide](docs/guide.md) [old](docs/missing.md) ![logo](img/logo.png)\n"
    result, by = run(tmp_path, readme)
    assert {c["claim"] for c in by[MISMATCH]} == {"link to docs/missing.md", "link to img/logo.png"}
    assert result["accuracy"]["score"] == pytest.approx(33.3)


def test_dependencies_do_not_match(tmp_path):
    readme = ("# Demo\n```bash\npip install requests numpy\nnpm install left-pad\n```\n"
              "## Requirements\n- Flask\n- requests\n- libfoo\n")
    result, by = run(tmp_path, readme)
    assert claims_with(result, "requests (from")[0]["status"] == VERIFIED  # requests
    numpy = [c for c in result["claims"] if c["status"] == MISMATCH and c["category"] == "dependency"]
    assert len(numpy) == 1 and "requirements.txt" in numpy[0]["evidence"]
    # no package.json at all: npm package cannot be checked -> unverified, not a mismatch
    assert claims_with(result, "left-pad")[0]["status"] == UNVERIFIED
    # prose lists never produce mismatches
    assert claims_with(result, "'libfoo'")[0]["status"] == UNVERIFIED
    assert claims_with(result, "'requests'")[0]["status"] == VERIFIED


def test_unverifiable_claims_are_not_mismatches(tmp_path):
    readme = ("# Demo\nUnlike React, this is tiny. Deploy on Kubernetes.\n"
              "[branch](https://github.com/o/r/blob/dev/x.md)\n"
              "```bash\npython path/to/your_script.py\nnpm install -g yarn\ncd somewhere-else\n"
              "python run.py\n```\n")
    result, by = run(tmp_path, readme)
    assert MISMATCH not in by
    assert result["accuracy"]["score"] is None  # nothing checkable -> no score, not 0
    assert result["accuracy"]["unverified"] >= 4
    assert "not a score of 0" in result["accuracy"]["explanation"]


def test_required_project_files_missing(tmp_path):
    readme = ("# Demo\n```bash\npip install -r requirements-dev.txt\nnpm install\nnpm run build\n"
              "docker compose up\nmake test\npip install -e .\n```\n")
    files = {"main.py": "x = 1\n"}
    result, by = run(tmp_path, readme, files)
    mism = {c["claim"] for c in by[MISMATCH]}
    assert {"pip install -r requirements-dev.txt", "npm install", "npm run build", "docker compose up",
            "make test", "pip install -e ."} <= mism
    assert result["accuracy"]["score"] == 0.0


def test_npm_scripts_and_package_json(tmp_path):
    files = {"package.json": json.dumps({"name": "web", "dependencies": {"react": "^18"},
                                         "scripts": {"start": "vite"}}), "src/index.jsx": ""}
    readme = "# Web\nBuilt with React.\n```\nnpm install\nnpm start\nnpm run deploy\nnpm install react\n```\n"
    result, by = run(tmp_path, readme, files)
    assert claims_with(result, "npm run deploy")[0]["status"] == MISMATCH
    assert claims_with(result, "npm start")[0]["status"] == VERIFIED
    assert claims_with(result, "React")[0]["status"] == VERIFIED


def test_python_import_mismatch(tmp_path):
    readme = "```python\nfrom mypkg.core import greet, shout\nimport mypkg.nothere\nimport numpy\n```\n"
    result, by = run(tmp_path, readme)
    assert claims_with(result, "import greet")[0]["status"] == VERIFIED
    assert claims_with(result, "import shout")[0]["status"] == MISMATCH
    assert claims_with(result, "mypkg.nothere")[0]["status"] == MISMATCH
    assert not claims_with(result, "numpy")  # external library: no claim


def test_strong_language_claim_without_files_is_mismatch(tmp_path):
    result, _ = run(tmp_path, "# Demo\nThis library is written in Rust.\n")
    assert claims_with(result, "Rust")[0]["status"] == MISMATCH


# ---------------------------------------------------------------- score
def test_score_formula_ignores_unverified():
    claims = ([Claim("file_reference", f"v{i}", VERIFIED, "") for i in range(3)]
              + [Claim("dependency", "m", MISMATCH, "")]
              + [Claim("project_detail", f"u{i}", UNVERIFIED, "") for i in range(10)])
    a = accuracy_score(claims)
    assert a["score"] == 75.0 and a["checked"] == 4 and a["unverified"] == 10
    assert a["by_category"]["dependency"][MISMATCH] == 1
    assert not a["low_evidence"]
    # adding unverified claims never moves the score
    assert accuracy_score(claims + [Claim("dependency", "x", UNVERIFIED, "")])["score"] == 75.0


def test_score_empty_and_low_evidence():
    assert accuracy_score([])["score"] is None
    a = accuracy_score([Claim("file_reference", "v", VERIFIED, "")])
    assert a["score"] == 100.0 and a["low_evidence"]


# ---------------------------------------------------------------- input safety
@pytest.mark.parametrize("url", ["https://gitlab.com/a/b", "https://github.com/a", "github.com/a/b/c/d",
                                 "https://github.com/a/b?x=1", "javascript:alert(1)", ""])
def test_malformed_urls_rejected(url):
    with pytest.raises(SourceError):
        parse_github_url(url)


def test_valid_urls():
    assert parse_github_url("https://github.com/pallets/flask.git") == ("pallets", "flask")
    assert parse_github_url("github.com/a-b/c.d/") == ("a-b", "c.d")


def test_bad_inputs(tmp_path):
    bad = tmp_path / "x.zip"
    bad.write_text("not a zip")
    for src in [str(bad), str(tmp_path / "missing.zip"), "some words", ""]:
        with pytest.raises(SourceError):
            load_source(src)
    with pytest.raises(SourceError, match="no README"):
        check_repository(make_zip(tmp_path, {"a.py": ""}), with_quality=False)


def test_zip_path_traversal_entries_are_ignored(tmp_path):
    path = tmp_path / "evil.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("README.md", "[x](../etc/passwd)\n")
        z.writestr("../evil.txt", "boom")
        z.writestr("/abs.txt", "boom")
    snap = load_source(str(path))
    assert set(snap.files) == {"README.md"}
    assert not (tmp_path.parent / "evil.txt").exists()  # nothing is extracted


def test_cli_reports_errors_without_traceback(capsys):
    assert main(["https://example.com/a/b"]) == 2
    assert "error:" in capsys.readouterr().err


# ---------------------------------------------------------------- GitHub (mocked, no network)
def fake_github(files, fail=None):
    tree = [{"path": p, "type": "blob", "size": len(t)} for p, t in files.items()]

    def get(url, headers):
        if fail == "network":
            raise OSError("down")
        if url.endswith("/repos/o/r"):
            return 200, {}, {"full_name": "o/r", "default_branch": "main"}
        if "/git/trees/" in url:
            return 200, {}, {"tree": tree, "truncated": False}
        if "/contents/" in url:
            path = url.split("/contents/")[1].split("?")[0]
            return 200, {}, {"encoding": "base64", "content": base64.b64encode(files[path].encode()).decode()}
        return 404, {}, {"message": "Not Found"}
    return GitHubClient(get=get, sleep=lambda s: None)


def test_github_source_mocked():
    files = {"README.md": "[g](docs/guide.md) [x](https://github.com/o/r/blob/main/nope.md)\n"
                          "```\npip install -r requirements.txt\n```\n",
             "docs/guide.md": "", "requirements.txt": "requests\n"}
    result = check_repository("https://github.com/o/r", client=fake_github(files), with_quality=False)
    assert result["repository"] == "o/r"
    assert result["accuracy"]["verified"] == 2 and result["accuracy"]["mismatch"] == 1


def test_github_network_error_is_safe():
    with pytest.raises(SourceError, match="network_error"):
        check_repository("https://github.com/o/r", client=fake_github({}, fail="network"), with_quality=False)


def test_github_not_found():
    client = GitHubClient(get=lambda u, h: (404, {}, {"message": "Not Found"}), sleep=lambda s: None)
    with pytest.raises(SourceError, match="not_found"):
        check_repository("https://github.com/o/r", client=client, with_quality=False)


def test_example_script_shown_in_readme_is_unverified(tmp_path):
    readme = "```python\nimport mypkg\n```\nSave it as hello.py:\n```\npython hello.py\n```\n"
    result, _ = run(tmp_path, readme)
    assert claims_with(result, "python hello.py")[0]["status"] == UNVERIFIED
