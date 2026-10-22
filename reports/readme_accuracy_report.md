# README Accuracy Checker: design, checks, scoring, tests, limitations

Code: `src/readme_accuracy.py` · tests: `tests/test_readme_accuracy.py` (24 tests).

## What it does, and what it does not

The checker tests whether the statements in a README that **can be checked against
repository files** match those files. It does not judge whether the README is true in
general. Behaviour, performance and feature descriptions cannot be checked from files, so
they are not scored.

It sits beside the existing README Quality Score and does not replace it:

| | README Quality Score | README Accuracy Score |
|---|---|---|
| Question | How well is the README written and organised? | Do its verifiable claims match the repository? |
| Method | Model A (TF-IDF + structure, LightGBM regressor), unchanged | Rule-based checks, no training |
| Label | `readme_quality_score` from the dataset | none: there is no labelled accuracy data |

The two scores are reported separately and never combined. Model A, DVC stages, MLflow
experiments and earlier results were not modified. The checker only loads
`models/regressor.joblib` and `models/selection.json` to show the quality score.

No ML model was trained for accuracy, because no labelled accuracy dataset exists.
`readme_quality_score` measures something else, so it was not used as a proxy label.

## Input and safety

- **GitHub URL** (`https://github.com/OWNER/REPO`, optionally ending in `.git`; anything
  else is rejected): the checker makes two API calls for the default branch and its
  recursive tree (reusing `github_inventory.fetch_repository`). It then reads at most 60
  files of up to 1 MB each through the contents API: the README, setup files, and Python
  modules named in examples. `GITHUB_TOKEN` is used only if it is already in the
  environment, and it is never printed or stored.
- **ZIP file:** entries are listed and small text files are read in memory. Nothing is
  extracted to disk. Entries with absolute paths, `..`, symlinks or encryption are never
  read. Limits: 200 MB per archive, 100,000 entries, 1 MB per file, and 20 MB read in total.
- **Nothing is executed.** Manifests are parsed with `json`, `tomllib`,
  `yaml.safe_load`, `configparser` or regular expressions. `setup.py` is read as text.
- **Errors** (malformed URL, missing or invalid ZIP, repository not found or private, rate
  limit, network failure, no README) raise `SourceError` with a safe message. The CLI
  prints `error: …` and exits with code 2, with no traceback.

## Checks

Every claim gets one status: **verified** (the files support it), **mismatch** (the files
contradict it, and the evidence needed was available and complete) or **unverified** (not
enough evidence either way).

| Check | Claims extracted from the README | Mismatch only when |
|---|---|---|
| File references | Markdown and HTML links and images to repository paths (the existing `readme_references.py`) | the tree is complete and the path is absent |
| Dependencies | packages in `pip/uv/poetry/pipenv install|add`, `npm/yarn/pnpm install|add`, `cargo add`, `go get`, `composer require`; items under Requirements/Dependencies/Prerequisites headings | that ecosystem's setup files were parsed completely and the package is neither declared nor the project's own name. Prose lists, `conda install`, `gem install` and global installs are never mismatches |
| Installation | `pip install -r X`, `pip install [-e] .`, `npm install/ci`, `poetry install`, `pipenv install`, `conda env create`, `docker build`, `docker compose`, `make`, `cargo`, `go build`, `bundle`, `composer`, `mvn`, `gradle`, `cmake`, `git clone` | the required file (for example `requirements.txt`, `package.json`, `Makefile`, `docker-compose.yml` or `pyproject.toml`) is absent from a complete tree |
| Code examples | `python X.py`, `python -m pkg.mod`, `node/bash/sh X`, `./script`, `streamlit run`, `uvicorn mod:app`, `npm run S`/`npm start`/`yarn S`, `make T`, `from pkg.mod import name` in Python blocks, and CLI commands the project declares | the script, module, npm script, make target or imported name is absent. Imports of packages outside the repository create no claim |
| Project details | languages, frameworks and tools named in the prose (about 50, such as Python, TypeScript, React, Django, PyTorch, Docker, GitHub Actions, Poetry and DVC) | the mention reads as a claim about this project ("written in Rust", or a "Built with" list item), contains no hedge words ("unlike", "compatible", "support", "e.g."), and the evidence is complete but absent. Tools such as Docker and Kubernetes never become mismatches |

Commands come from shell-like code blocks (prompt lines only, when prompts are used) and
from inline code that starts with a known command. Commands are split on `&&`, `;` and
`|`. A `cd` into a folder of the repository changes the folder that later paths are
resolved against. A `cd` into an unknown folder makes later path claims unverified.
Placeholders (`<file>`, `path/to/…`, `$VAR`), generated folders (`.venv/`,
`node_modules/`, `build/`) and scripts that the README's own code examples may ask you
to create also become unverified.

## Score

```
accuracy = 100 × verified / (verified + mismatch)
```

- Unverified claims count neither for nor against. Adding unverified claims never moves
  the score, and a test checks this.
- If nothing could be checked, the score is **not available** (`None`), not 0.
- With fewer than 3 checkable claims, the result is flagged **low evidence**.
- The output always shows the verified, mismatch and unverified counts, the coverage
  (checked ÷ all claims), a per-check breakdown, the arithmetic, and the evidence for
  every claim.

## Tests (actual run: 192 passed, 168 earlier tests plus 24 new)

Fixture repositories are built as temporary ZIPs in `tmp_path`:

| Fixture | Expectation | Result |
|---|---|---|
| All checked claims match | 0 mismatches and score 100, with all 5 checks contributing verified claims | pass |
| Some file references are incorrect | 2 wrong links are mismatches, score 33.3 | pass |
| Dependencies do not match | `numpy` is a mismatch against `requirements.txt`; npm package with no `package.json` is unverified; prose list item `libfoo` is unverified | pass |
| Some claims cannot be verified | placeholders, another-branch link, global install, unknown `cd`, hedged tech mention: no mismatches, score `None` | pass |
| Required project files are missing | `-r requirements-dev.txt`, `npm install`, `npm run build`, `docker compose up`, `make test` and `pip install -e .` are all mismatches, score 0 | pass |

Further tests cover npm scripts, Python import names, strong language claims, the score
formula, low evidence, malformed URLs, invalid or missing ZIPs, path-traversal ZIP
entries (ignored and not extracted), CLI errors, and a mocked GitHub API (success, network
error, 404) with no network access.

## Live check on public repositories (single run, 2026-10-23)

These are not a validation, because there is no ground truth. They show the output on
real READMEs, and they are how three false-mismatch rules were found and fixed before
this report: a `cd` carried over from an earlier block, the project's own framework name
(FastAPI), and an example script defined in the README (click).

| Repository | Quality (Model A) | Accuracy | V / M / U |
|---|---|---|---|
| this project (local `git archive` ZIP) | 77.4 | 100 | 30 / 0 / 2 |
| pallets/click | 37.2 | 100 (low evidence) | 2 / 0 / 2 |
| psf/requests | 52.4 | 100 | 5 / 0 / 0 |
| expressjs/express | 93.2 | 100 | 5 / 0 / 4 |
| tiangolo/fastapi | 87.6 | 94.1 | 16 / 1 / 5; the mismatch is `tutorial/#install-fastapi`, a docs-site link that does not resolve on GitHub |

## Limitations (what remains incomplete)

- **Most claims cannot be checked automatically.** The score covers only file-checkable
  claims, so 100 means no contradictions were found among the checked claims. It does not
  mean the README is accurate.
- **Nothing is executed**, so a command whose files exist can still fail.
- **Only root-level setup files** are parsed. Monorepo sub-packages, `setup.py` with
  computed requirements, and Maven/Gradle dependency lists are not compared. The first two
  are reported as unverified.
- **Version claims** (for example "Python 3.8+" compared with `requires-python`) are not
  checked.
- **Technology mentions use heuristic phrase rules.** Hedged mentions are made unverified
  to avoid false mismatches, but some wording will still be misread.
- **Links are checked against the current default branch.** A README written for another
  branch or release can show mismatches that were correct at the time.
- **There is no labelled accuracy data.** The precision of mismatches has only been spot-checked
  on the five repositories above. A hand-labelled sample is the next step before relying
  on the score.
- **There is no web UI.** The interface is a CLI plus `check_repository()`, since the
  FastAPI and frontend work belongs to later phases.
