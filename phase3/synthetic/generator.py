"""Synthetic README generator (simulated production data for the Phase 3 drift experiment).

Each README is composed from a random project (type, name, purpose, technology stack),
a writing style, a set of sections in a random order, and a "quality profile" that decides
how complete and informative each part is. The generator records WHAT it put into each
README (``quality_attributes``): for example whether the installation section has real
commands or a placeholder, or what share of the words is filler. The labeling rubric
(phase3/synthetic/rubric.py) scores those recorded attributes; it never looks at Model A.

Deterministic: every README gets its own ``random.Random`` seeded from
(generation seed, scenario, index), so the same seed always produces the same dataset.
"""
import json
import random
import re

from phase3.synthetic import pools as P

GENERATOR_VERSION = "1.0.0"

# Quality tiers for the NORMAL scenario: probability of each tier. Chosen so that the
# normal data holds good and bad READMEs in roughly equal measure (the original data
# splits at its median, 61); the actual label share is measured, not assumed.
NORMAL_TIERS = {"excellent": 0.20, "good": 0.30, "fair": 0.25, "poor": 0.17, "minimal": 0.08}

TIER_PROFILE = {
    #            description           install                     usage                    n_optional  organisation              filler
    "excellent": (("specific", 1.0), {"complete": .95, "partial": .05}, {"example": .95, "vague": .05}, (3, 6), {"structured": 1.0}, (0.0, 0.05)),
    "good":      (("specific", .9), {"complete": .8, "partial": .2}, {"example": .8, "vague": .2}, (1, 4), {"structured": .85, "flat": .15}, (0.0, 0.10)),
    "fair":      (("specific", .6), {"complete": .4, "partial": .45, "missing": .15}, {"example": .35, "vague": .45, "missing": .2}, (0, 2), {"structured": .5, "flat": .4, "chaotic": .1}, (0.0, 0.25)),
    "poor":      (("specific", .3), {"complete": .1, "partial": .4, "missing": .5}, {"example": .1, "vague": .4, "missing": .5}, (0, 1), {"structured": .25, "flat": .45, "chaotic": .3}, (0.05, 0.4)),
    "minimal":   (("specific", .2), {"partial": .3, "missing": .7}, {"vague": .3, "missing": .7}, (0, 0), {"flat": .6, "chaotic": .4}, (0.0, 0.3)),
}

OPTIONAL_INFORMATIVE = ["features", "requirements", "configuration", "api", "testing",
                        "deployment", "faq", "project_structure"]
TYPE_EXTRA = {"ml_project": ["results", "dataset"], "data_science": ["results", "dataset"],
              "ai_app": ["configuration"], "api": ["api"], "web_app": ["screenshots"],
              "mobile_app": ["screenshots"]}


def pick(rng, dist):
    keys = list(dist)
    return rng.choices(keys, weights=[dist[k] for k in keys])[0]


# ---------------------------------------------------------------- project context
def make_project(rng, ptype=None):
    ptype = ptype or rng.choice(list(P.NAME_PARTS))
    a, b = P.NAME_PARTS[ptype]
    sep = rng.choice(["", "-", "_", ""])
    slug = f"{rng.choice(a)}{sep}{rng.choice(b)}".lower()
    if rng.random() < 0.25:
        slug += rng.choice(["-js", "-py", "2", "-x", "-lite", "-pro", "-core"])
    display = rng.choice([slug, slug.replace("-", " ").replace("_", " ").title().replace(" ", ""),
                          slug.replace("-", " ").replace("_", " ").title()])
    purpose, audience = rng.choice(P.PURPOSES[ptype])
    stack = dict(rng.choice(P.STACKS[ptype]))
    owner = rng.choice(P.OWNERS)
    mod = re.sub(r"[^a-z0-9_]", "_", slug.lower())
    cls = "".join(w.title() for w in re.split(r"[-_ ]", slug) if w) or "Client"
    return {"type": ptype, "slug": slug, "name": display, "purpose": purpose,
            "audience": audience, "lang": stack["lang"], "frameworks": stack["frameworks"],
            "runtime": stack["runtime"], "owner": owner, "mod": mod, "cls": cls,
            "repo": f"https://github.com/{owner}/{slug}", "license": rng.choice(P.LICENSES),
            "verb": rng.choice(P.VERBS), "kind": P.KIND_NAMES[ptype],
            "features": rng.sample(P.FEATURES[ptype], k=min(len(P.FEATURES[ptype]), rng.randint(3, 7)))}


def fmt(s, p):
    return s.format(Name=p["name"], name=p["name"], purpose=p["purpose"], audience=p["audience"],
                    kind=p["kind"], Kind=p["kind"][0].upper() + p["kind"][1:], slug=p["slug"],
                    owner=p["owner"], mod=p["mod"], cls=p["cls"], repo=p["repo"],
                    lic=p["license"], verb=p["verb"])


def code(lang, body):
    return f"```{lang}\n{body.strip()}\n```"


# ---------------------------------------------------------------- section bodies
def install_commands(p, rng):
    lang, t = p["lang"], p["type"]
    clone = f"git clone {p['repo']}.git\ncd {p['slug']}"
    if t == "python_library":
        return code("bash", f"pip install {p['slug']}") + (
            "\n\nOr from source:\n\n" + code("bash", clone + "\npip install -e \".[dev]\"")
            if rng.random() < 0.5 else "")
    if lang == "python":
        venv = rng.choice(["python -m venv .venv\nsource .venv/bin/activate",
                           "conda create -n {0} python=3.11 -y\nconda activate {0}".format(p["mod"]),
                           "uv venv && source .venv/bin/activate"])
        req = rng.choice(["pip install -r requirements.txt", "pip install -e .", "uv pip install -r requirements.txt"])
        extra = ""
        if t == "ai_app":
            extra = "\ncp .env.example .env   # add your model API key or set LLM_PROVIDER=ollama"
        if t == "api":
            extra = "\ndocker compose up -d db redis\nalembic upgrade head"
        return code("bash", f"{clone}\n{venv}\n{req}{extra}")
    if lang in ("typescript", "javascript"):
        if t == "dev_tool":
            return code("bash", f"npm install -g {p['slug']}")
        pm = rng.choice(["npm", "pnpm", "yarn"])
        return code("bash", f"{clone}\n{pm} install\ncp .env.example .env\n{pm} run dev")
    if lang == "ruby":
        return code("bash", f"{clone}\nbundle install\nbin/rails db:setup\nbin/dev")
    if lang == "kotlin":
        return ("1. Install Android Studio (Koala or newer).\n2. Clone the repo and open it.\n"
                "3. Let Gradle sync, then run on an emulator or device.\n\n"
                + code("bash", f"{clone}\n./gradlew installDebug"))
    if lang == "swift":
        return ("Requires Xcode 15+.\n\n" + code("bash", f"{clone}\nopen {p['cls']}.xcodeproj")
                + "\n\nSelect an iPhone simulator and press **⌘R**.")
    if lang == "dart":
        return code("bash", f"{clone}\nflutter pub get\nflutter run")
    if lang == "go":
        if t == "dev_tool":
            return code("bash", f"go install github.com/{p['owner']}/{p['slug']}@latest")
        return code("bash", f"{clone}\ncp .env.example .env\ndocker compose up -d postgres redis\nmake run")
    if lang == "java":
        return code("bash", f"{clone}\n./mvnw spring-boot:run")
    if lang == "rust":
        return code("bash", f"cargo install {p['slug']}") + "\n\nor with Homebrew:\n\n" + \
            code("bash", f"brew install {p['owner']}/tap/{p['slug']}")
    if lang == "r":
        return code("r", 'install.packages("renv")\nrenv::restore()')
    if lang == "solidity":
        if "Foundry" in p["frameworks"]:
            return code("bash", f"{clone}\nforge install\nforge build")
        return code("bash", f"{clone}\nnpm install\nnpx hardhat compile")
    return code("bash", clone)


def usage_example(p, rng):
    lang, t, v = p["lang"], p["type"], p["verb"]
    if t == "python_library":
        body = code("python", f"""
from {p['mod']} import {p['cls']}

{p['mod'][:6]} = {p['cls']}(strict=True)
result = {p['mod'][:6]}.{v}("data/input.csv")
print(result)
""")
        return f"{body}\n\n`{v}()` returns a result object; see the docs for all options."
    if t == "ml_project":
        return ("Train a model with the default config:\n\n"
                + code("bash", f"python train.py --config configs/{rng.choice(['base', 'small', 'resnet50', 'lgbm'])}.yaml --seed 42")
                + "\n\nEvaluate and predict:\n\n"
                + code("bash", "python evaluate.py --checkpoint runs/best.ckpt\npython predict.py --input samples/ --output predictions.csv")
                + f"\n\nMetrics and plots are written to `runs/`.")
    if t == "ai_app":
        if lang == "python":
            return (code("bash", f"python -m {p['mod']} ingest ./docs\npython -m {p['mod']} serve --port 8080")
                    + "\n\nThen open http://localhost:8080 and ask a question. Answers include links to the source passages.")
        return code("bash", "npm run dev") + "\n\nOpen http://localhost:3000, upload a file and start chatting."
    if t == "web_app":
        port = {"typescript": 5173, "python": 8000, "ruby": 3000}.get(lang, 3000)
        return (f"After starting the server, open http://localhost:{port}.\n\n"
                "1. Create an account (or log in with GitHub).\n"
                f"2. Click **New** to create your first {rng.choice(['board', 'budget', 'recipe', 'event', 'plan'])}.\n"
                "3. Invite others with the **Share** button.")
    if t == "mobile_app":
        return ("1. Open the app and allow notifications.\n2. Tap **+** to add an entry.\n"
                "3. Swipe left on an entry to edit or delete it.\n4. The **Stats** tab shows your weekly progress.")
    if t == "api":
        return (code("bash", f"curl -X POST http://localhost:8080/v1/{v} \\\n  -H 'Authorization: Bearer $TOKEN' \\\n  -H 'Content-Type: application/json' \\\n  -d '{{\"id\": \"abc123\"}}'")
                + "\n\nResponse:\n\n" + code("json", '{"id": "abc123", "status": "ok", "took_ms": 12}'))
    if t == "dev_tool":
        return code("bash", f"{p['slug']} {v} --dry-run\n{p['slug']} {v} --all\n{p['slug']} --help") + \
            f"\n\n`--dry-run` shows what would change without touching anything."
    if t == "data_science":
        if lang == "r":
            return code("bash", "Rscript -e 'rmarkdown::render(\"analysis.Rmd\")'") + "\n\nThe report is written to `analysis.html`."
        return code("bash", "jupyter lab notebooks/01_exploration.ipynb") + \
            "\n\nRun the notebooks in order (01 to 04). The cleaned data is in `data/processed/`."
    if t == "blockchain":
        if "Foundry" in p["frameworks"]:
            return code("bash", "forge test -vv\nforge script script/Deploy.s.sol --rpc-url $SEPOLIA_RPC --broadcast")
        return code("bash", "npx hardhat test\nnpx hardhat run scripts/deploy.ts --network sepolia")
    return code("bash", f"{p['slug']} --help")


def vague_usage(p, rng):
    return rng.choice([f"Just run it and it works.", f"Use it like any other {p['lang']} project.",
                       "Run the main file.", "See the code for details.",
                       f"Import {p['name']} in your project and call the functions you need.",
                       "Usage is straightforward."])


def partial_install(p, rng):
    return rng.choice(["Install the requirements and run it.", "Clone the repo and install dependencies.",
                       code("bash", f"git clone {p['repo']}"), "Installation instructions coming soon.",
                       f"You need {p['runtime']}.", code("bash", "npm i")])


def section_body(key, p, rng, attrs):
    t = p["type"]
    if key == "features":
        return "\n".join(f"- {f}" for f in p["features"])
    if key == "requirements":
        return "\n".join(f"- {x}" for x in [p["runtime"]] + p["frameworks"][:rng.randint(1, 3)])
    if key == "configuration":
        names = {"ai_app": ["LLM_PROVIDER", "MODEL_NAME", "EMBEDDING_MODEL", "VECTOR_DB_PATH"],
                 "api": ["DATABASE_URL", "REDIS_URL", "JWT_SECRET", "RATE_LIMIT_PER_MIN"],
                 "web_app": ["DATABASE_URL", "SESSION_SECRET", "SMTP_HOST", "GITHUB_CLIENT_ID"]}.get(
            t, ["LOG_LEVEL", "CACHE_DIR", "TIMEOUT_SECONDS", "MAX_WORKERS"])
        rows = "\n".join(f"| `{n}` | {rng.choice(['required', 'optional'])} | {rng.choice(['-', '`info`', '`30`', '`./cache`', '`4`'])} |" for n in rng.sample(names, k=rng.randint(2, len(names))))
        return "Settings are read from environment variables (or a `.env` file):\n\n| Variable | | Default |\n|---|---|---|\n" + rows
    if key == "api":
        if t == "api" or t == "web_app":
            eps = rng.sample(["GET /v1/items", "POST /v1/items", "GET /v1/items/{id}", "DELETE /v1/items/{id}",
                              "GET /health", "POST /v1/auth/token", f"POST /v1/{p['verb']}"], k=rng.randint(3, 6))
            return "| Method and path | Description |\n|---|---|\n" + "\n".join(
                f"| `{e}` | {rng.choice(['List resources', 'Create a resource', 'Fetch one resource', 'Delete a resource', 'Liveness check', 'Get an access token', 'Run the operation'])} |" for e in eps)
        if t == "dev_tool":
            cmds = rng.sample(["init", "status", "clean", "sync", "check", "fix", "config", "doctor"], k=rng.randint(3, 5))
            return "\n".join(f"- `{p['slug']} {c}`: {c} {rng.choice(['the current project', 'all repositories', 'your settings', 'everything safely'])}" for c in cmds)
        return f"Main entry points:\n\n- `{p['cls']}`: the main class\n- `{p['verb']}()`: runs the operation\n- `configure()`: sets global options"
    if key == "testing":
        cmd = {"python": "pytest -q", "typescript": "npm test", "javascript": "npm test", "go": "go test ./...",
               "rust": "cargo test", "java": "./mvnw test", "ruby": "bin/rails test", "kotlin": "./gradlew test",
               "swift": "xcodebuild test -scheme App", "dart": "flutter test", "r": "Rscript -e 'testthat::test_dir(\"tests\")'",
               "solidity": "npx hardhat test"}.get(p["lang"], "make test")
        return code("bash", cmd) + ("\n\nCI runs the same command on every pull request." if rng.random() < .5 else "")
    if key == "deployment":
        return rng.choice([code("bash", f"docker build -t {p['slug']} .\ndocker run -p 8080:8080 --env-file .env {p['slug']}"),
                           "Deployed automatically to Fly.io from `main` (see `.github/workflows/deploy.yml`).",
                           code("bash", "kubectl apply -f k8s/")])
    if key == "faq":
        return (f"**It fails with a permission error.** Run it from a folder you own, or set `CACHE_DIR`.\n\n"
                f"**Does it work on Windows?** {rng.choice(['Yes, tested on Windows 11.', 'Mostly; WSL is recommended.', 'Not yet, see issue #12.'])}")
    if key == "project_structure":
        dirs = {"python": ["src/", "tests/", "configs/", "notebooks/"], "typescript": ["src/", "server/", "public/", "tests/"]}.get(p["lang"], ["src/", "tests/", "docs/"])
        return code("text", f"{p['slug']}/\n" + "\n".join(f"├── {d}" for d in dirs) + "\n└── README.md")
    if key == "results":
        m1 = round(rng.uniform(0.71, 0.95), 3)
        return f"| Model | {rng.choice(['Accuracy', 'F1', 'AUC', 'RMSE'])} |\n|---|---|\n| Baseline | {round(m1 - rng.uniform(.05, .15), 3)} |\n| Ours | {m1} |\n\nSee `reports/` for the full evaluation."
    if key == "dataset":
        return rng.choice(["The data comes from a public Kaggle dataset (link in `data/README.md`). Download it to `data/raw/` before running.",
                           "We use open data published by the city's statistics office (CSV, updated monthly).",
                           "Run `python scripts/download_data.py` to fetch the data (about 300 MB)."])
    if key == "screenshots":
        return "\n".join(f"![{n}](docs/{n.lower().replace(' ', '_')}.png)" for n in rng.sample(["Home screen", "Dashboard", "Settings", "Dark mode", "Editor"], k=rng.randint(1, 3)))
    if key == "roadmap":
        return "\n".join(f"- [{rng.choice([' ', 'x'])}] {x}" for x in rng.sample(["Plugin system", "Windows support", "i18n", "Mobile layout", "Better docs", "Export to PDF"], k=3))
    if key == "contributing":
        return rng.choice(["Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.",
                           f"See [CONTRIBUTING.md]({p['repo']}/blob/main/CONTRIBUTING.md). Please run the tests before opening a PR.",
                           "Contributions welcome! Fork, create a branch, commit, open a PR."])
    if key == "license":
        attrs["license_stated"] = True
        return rng.choice([f"[{p['license']}](LICENSE)", f"This project is licensed under the {p['license']} License - see [LICENSE](LICENSE).",
                           f"{p['license']} © {rng.randint(2021, 2026)} {p['owner']}"])
    if key == "acknowledgements":
        return rng.choice([f"Thanks to the {p['frameworks'][0]} maintainers.", "Icons by [Lucide](https://lucide.dev).",
                           "Inspired by several open-source projects; see `ACKNOWLEDGEMENTS.md`."])
    return ""


# ---------------------------------------------------------------- elaboration (longer READMEs)
EXTRA_KINDS = ["x_prose", "x_prose", "x_example", "x_example", "x_links", "x_gallery",
               "x_features_detail", "x_changelog", "x_support"]
TIER_EXTRAS = {"excellent": (9, 16), "good": (6, 10), "fair": (3, 6), "poor": (2, 4), "minimal": (0, 1)}


def prose(p, rng, n):
    ctx = dict(Name=p["name"], purpose=p["purpose"], lang=p["lang"], fw0=p["frameworks"][0],
               audience=p["audience"], store=rng.choice(P.STORES), ms=rng.choice([12, 40, 85, 150, 300]),
               sec=rng.choice([5, 10, 20, 30, 60]), batch=rng.choice([64, 100, 500, 1000]),
               gb=rng.choice([2, 4, 10, 50]), feature_l=p["features"][0].lower())
    sents = rng.sample(P.PROSE, k=min(n, len(P.PROSE)))
    return " ".join(s.format(**ctx) for s in sents)


def extra_block(kind, p, rng, org):
    """(heading text, body) of one extra, informative section."""
    if kind == "x_prose":
        h = rng.choice(P.PROSE_HEADINGS).format(Name=p["name"])
        paras = [prose(p, rng, rng.randint(2, 5)) for _ in range(rng.randint(1, 3))]
        return h, "\n\n".join(paras)
    if kind == "x_example":
        task = rng.choice(P.EXAMPLE_TASKS)
        sub = ("### " if org == "structured" else "") + f"Example: {task}"
        verb = rng.choice(P.VERBS)
        return None, sub + "\n\n" + prose(p, rng, 1) + "\n\n" + usage_example(dict(p, verb=verb), rng)
    if kind == "x_links":
        items = rng.sample(P.RESOURCES, k=rng.randint(4, 9))
        return rng.choice(["Resources", "Links", "Documentation", "Learn more"]), "\n".join(
            f"- [{i.format(Name=p['name'])}]({p['repo']}/{rng.choice(['wiki', 'blob/main/docs'])}/"
            f"{re.sub(r'[^a-z0-9]+', '-', i.format(Name=p['name']).lower()).strip('-')})"
            for i in items)
    if kind == "x_gallery":
        shots = rng.sample(["overview", "settings", "dark-mode", "editor", "report", "mobile", "architecture", "demo"], k=rng.randint(2, 5))
        return rng.choice(["Screenshots", "Gallery", "Demo"]), "\n\n".join(
            f"![{s.replace('-', ' ')}](docs/images/{s}.{rng.choice(['png', 'gif', 'jpg'])})" for s in shots)
    if kind == "x_features_detail":
        feats = rng.sample(P.FEATURES[p["type"]], k=min(len(P.FEATURES[p["type"]]), rng.randint(4, 8)))
        return rng.choice(["Feature details", "What you get", "Capabilities"]), "\n".join(
            f"- **{f}**: {prose(p, rng, 1)}" for f in feats)
    if kind == "x_changelog":
        return rng.choice(["Changelog", "Release notes", "What's new"]), "\n".join(
            f"- **{rng.randint(0, 2)}.{k}.0**: {rng.choice(['added', 'improved', 'fixed', 'reworked'])} "
            f"{rng.choice(['configuration loading', 'error messages', 'performance', 'Windows support', 'the CLI', 'docs', 'logging', 'tests'])}"
            for k in range(rng.randint(3, 7), 0, -1)) + f"\n\nFull history: [CHANGELOG.md]({p['repo']}/blob/main/CHANGELOG.md)"
    return rng.choice(["Support", "Contact", "Community", "Getting help"]), (
        f"- Questions: [GitHub Discussions]({p['repo']}/discussions)\n- Bugs: [issue tracker]({p['repo']}/issues)\n"
        f"- Chat: [Discord](https://discord.gg/{re.sub(r'[^a-z0-9]', '', p['slug'])[:8]})" + (f"\n- Email: maintainers@{p['slug'].replace('_', '-')}.dev" if rng.random() < .3 else ""))


# ---------------------------------------------------------------- composition
class Doc:
    """Builds the README and counts which words are filler/repetition."""

    def __init__(self):
        self.parts, self.filler_words = [], 0

    def add(self, text, filler=False):
        if text:
            self.parts.append(text)
            if filler:
                self.filler_words += len(text.split())

    def text(self):
        return "\n\n".join(self.parts).strip() + "\n"


def heading(level, text, organisation, rng):
    if organisation == "flat":
        return rng.choice([f"**{text}**", f"{text}:", text.upper()])
    if organisation == "chaotic":
        lv = rng.randint(1, 5)
        return rng.choice([f"{'#' * lv} {text}", f"**{text}**", f"{text}\n{'-' * len(text)}", text])
    return f"{'#' * level} {text}"


def badges(p, rng):
    items = rng.sample([
        f"[![CI]({p['repo']}/actions/workflows/ci.yml/badge.svg)]({p['repo']}/actions)",
        f"![License](https://img.shields.io/badge/license-{p['license'].replace('-', '--')}-blue)",
        f"![Version](https://img.shields.io/badge/version-{rng.randint(0, 3)}.{rng.randint(0, 12)}.{rng.randint(0, 9)}-green)",
        f"[![Coverage](https://img.shields.io/codecov/c/github/{p['owner']}/{p['slug']})](https://codecov.io/gh/{p['owner']}/{p['slug']})",
        f"![Downloads](https://img.shields.io/pypi/dm/{p['slug']})"], k=rng.randint(1, 4))
    return " ".join(items)


def compose(p, rng, profile, style, *, section_order=None, extra_filler=0.0, force=None):
    """Compose a README from a project and a quality profile.

    profile keys: description, install, usage, optional (list of section keys),
    organisation, filler (target share of filler words), badges, toc, title, links.
    Returns (text, attributes).
    """
    force = force or {}
    org = profile["organisation"]
    attrs = {"description": profile["description"], "install": profile["install"],
             "usage": profile["usage"], "organisation": org, "license_stated": False,
             "informative_sections": [], "has_title": profile.get("title", True),
             "has_reference_links": False, "style": style}
    d = Doc()
    if attrs["has_title"]:
        d.add(heading(1, p["name"], "structured" if org != "chaotic" else org, rng))
    if profile.get("badges"):
        d.add(badges(p, rng))
    if profile["description"] == "specific":
        d.add(fmt(P.INTRO_TEMPLATES[style], p))
        if rng.random() < 0.6:
            d.add(fmt(rng.choice([
                "It is built with {fw}. {extra}", "Under the hood it uses {fw}. {extra}",
                "Stack: {fw}. {extra}"]).replace("{fw}", ", ".join(p["frameworks"])).replace(
                "{extra}", rng.choice(["", "The goal is to keep it small and easy to read.",
                                       "It started as a weekend project and grew from there.",
                                       "Feedback and issues are very welcome."])), p))
    elif profile["description"] == "generic":
        d.add(rng.choice(P.GENERIC_DESCRIPTIONS))
    if profile.get("screenshot_top"):
        d.add(f"![screenshot](docs/screenshot.png)")
    if profile.get("toc") and org == "structured":
        d.add("## Contents\n\n" + "\n".join(f"- [{k.replace('_', ' ').title()}](#{k})" for k in ["installation", "usage"] + profile["optional"][:4]))

    sections = []
    if profile["install"] != "missing":
        sections.append("installation")
    if profile["usage"] != "missing":
        sections.append("usage")
    sections += profile["optional"]
    if section_order == "shuffle":
        rng.shuffle(sections)
    elif section_order is None:
        # usual order with occasional swaps: features/requirements first, license last
        front = [s for s in sections if s in ("features", "requirements", "screenshots")]
        back = [s for s in sections if s in ("contributing", "license", "acknowledgements", "roadmap")]
        mid = [s for s in sections if s not in front + back]
        if rng.random() < 0.3:
            rng.shuffle(mid)
        sections = front + mid + back

    # one-off extras appear at most once (prose and examples may repeat)
    extras, seen_x = [], set()
    for k in profile.get("extras", []):
        if k in ("x_prose", "x_example") or k not in seen_x:
            extras.append(k)
            seen_x.add(k)
    if extras:
        # place extras after install/usage, before contributing/license
        tail = [s for s in sections if s in ("contributing", "license", "acknowledgements")]
        head = [s for s in sections if s not in tail]
        cut = rng.randint(min(len(head), 1), len(head)) if head else 0
        sections = head[:cut] + extras + head[cut:] + tail
    for key in sections:
        if key.startswith("x_"):
            h, body = extra_block(key, p, rng, org)
            if h:
                d.add(heading(2, h, org, rng))
            d.add(body)
            continue
        h = rng.choice(P.HEADINGS.get(key, [key.title()]))
        if key == "installation":
            h = force.get("install_heading", h)
            body = install_commands(p, rng) if profile["install"] == "complete" else partial_install(p, rng)
            if profile["install"] == "complete" and rng.random() < 0.6:
                body = f"Requires {p['runtime']}.\n\n" + body
        elif key == "usage":
            h = force.get("usage_heading", h)
            body = usage_example(p, rng) if profile["usage"] == "example" else vague_usage(p, rng)
        else:
            body = section_body(key, p, rng, attrs)
            if key in OPTIONAL_INFORMATIVE + ["results", "dataset"] and body:
                attrs["informative_sections"].append(key)
        d.add(heading(2, h, org, rng))
        d.add(body)

    if profile.get("links"):
        attrs["has_reference_links"] = True
        d.add(rng.choice([f"Documentation: {p['repo']}#readme · Issues: {p['repo']}/issues",
                          f"Questions? Open an issue at {p['repo']}/issues.",
                          f"Full docs: https://{p['slug']}.readthedocs.io"]))

    # filler / repetition to reach the target share of filler words
    target = min(0.95, profile.get("filler", 0.0) + extra_filler)
    if target > 0:
        real = sum(len(x.split()) for x in d.parts)
        need = int(target * real / (1 - target)) if target < 1 else real
        pool = list(P.FILLER)
        rng.shuffle(pool)
        added, i = [], 0
        while sum(len(s.split()) for s in added) < need:
            added.append(pool[i % len(pool)])
            i += 1
        if added:
            # spread filler through the document
            chunks = [" ".join(added[j:j + rng.randint(2, 4)]) for j in range(0, len(added), 3)]
            for c in chunks:
                pos = rng.randint(1, max(1, len(d.parts)))
                d.parts.insert(pos, c)
                d.filler_words += len(c.split())
    if not d.parts:          # a README is never empty: at least the project name
        d.add(p["name"])
        attrs["has_title"] = True
    text = d.text()
    total = len(text.split())
    attrs["n_words"] = total
    attrs["filler_ratio"] = round(d.filler_words / total, 4) if total else 0.0
    attrs["informative_sections"] = sorted(set(attrs["informative_sections"]))
    return text, attrs


def sample_profile(rng, tier, ptype):
    desc_val, desc_p = TIER_PROFILE[tier][0]
    description = desc_val if rng.random() < desc_p else rng.choice(["generic", "missing"]) \
        if tier in ("poor", "minimal") else "generic"
    install = pick(rng, TIER_PROFILE[tier][1])
    usage = pick(rng, TIER_PROFILE[tier][2])
    lo, hi = TIER_PROFILE[tier][3]
    pool = OPTIONAL_INFORMATIVE + TYPE_EXTRA.get(ptype, [])
    n_opt = rng.randint(lo, hi)
    optional = rng.sample(sorted(set(pool)), k=min(n_opt, len(set(pool))))
    # non-informative but common sections
    for s, prob in (("contributing", {"excellent": .8, "good": .55, "fair": .3, "poor": .1, "minimal": 0}[tier]),
                    ("license", {"excellent": .95, "good": .8, "fair": .5, "poor": .25, "minimal": .1}[tier]),
                    ("roadmap", .15 if tier in ("excellent", "good") else .05),
                    ("acknowledgements", .2 if tier == "excellent" else .05)):
        if rng.random() < prob:
            optional.append(s)
    organisation = pick(rng, TIER_PROFILE[tier][4])
    f_lo, f_hi = TIER_PROFILE[tier][5]
    return {"description": description, "install": install, "usage": usage, "optional": optional,
            "organisation": organisation, "filler": rng.uniform(f_lo, f_hi) if rng.random() < .5 else 0.0,
            "badges": rng.random() < {"excellent": .8, "good": .55, "fair": .3, "poor": .15, "minimal": .05}[tier],
            "toc": tier == "excellent" and rng.random() < .4,
            "links": rng.random() < {"excellent": .8, "good": .5, "fair": .25, "poor": .1, "minimal": 0}[tier],
            "title": tier != "minimal" or rng.random() < .6,
            "screenshot_top": ptype in ("web_app", "mobile_app", "ai_app") and rng.random() < .3,
            "extras": [rng.choice(EXTRA_KINDS if tier in ("excellent", "good") else
                                  [k for k in EXTRA_KINDS if k != "x_example"] if tier == "fair" else
                                  ["x_prose", "x_links", "x_gallery", "x_support", "x_changelog"])
                       for _ in range(rng.randint(*TIER_EXTRAS[tier]))]}


# ---------------------------------------------------------------- scenarios
def generate_normal(rng):
    p = make_project(rng)
    tier = pick(rng, NORMAL_TIERS)
    style = rng.choice(P.STYLES)
    text, attrs = compose(p, rng, sample_profile(rng, tier, p["type"]), style)
    return text, attrs, {"project_type": p["type"], "tier": tier, "drift_type": "none", "drift_variant": "none"}


def _tier(rng, weights):
    return pick(rng, weights)


def generate_drifted(rng, drift_type):
    """One README for a drift type. Each type mixes reasonable and poor READMEs."""
    p = make_project(rng)
    style = rng.choice(P.STYLES)
    meta = {"project_type": p["type"], "drift_type": drift_type}
    q_mix = {"excellent": .25, "good": .3, "fair": .25, "poor": .2}

    if drift_type == "length":
        variant = rng.choice(["very_short", "very_long", "repetitive"])
        if variant == "very_short":
            # tiny READMEs: some are complete in a few lines (fine), most are stubs
            tier = _tier(rng, {"good": .35, "poor": .35, "minimal": .3})
            prof = sample_profile(rng, tier, p["type"])
            prof.update(optional=[], extras=[], badges=False, toc=False, links=False, filler=0.0,
                        organisation="structured" if tier == "good" else prof["organisation"])
            text, attrs = compose(p, rng, prof, "terse")
        elif variant == "very_long":
            tier = _tier(rng, {"excellent": .55, "good": .25, "fair": .2})
            prof = sample_profile(rng, tier, p["type"])
            pool = sorted(set(OPTIONAL_INFORMATIVE + TYPE_EXTRA.get(p["type"], []) + ["roadmap", "acknowledgements", "contributing", "license"]))
            prof["optional"] = pool
            text, attrs = compose(p, rng, prof, style)
            # long changelog + detailed sections, informative but very long
            log = "\n".join(f"### v{rng.randint(0, 3)}.{k}.{rng.randint(0, 9)}\n- {rng.choice(['Fixed', 'Added', 'Improved', 'Removed'])} {rng.choice(['parsing of edge cases', 'Windows paths', 'retry logic', 'the CLI help', 'memory usage', 'docs', 'type hints', 'logging'])}\n- {rng.choice(['Updated dependencies', 'New option `--quiet`', 'Faster start-up', 'Better error messages'])}" for k in range(rng.randint(15, 40), 0, -1))
            text += "\n## Changelog\n\n" + log + "\n"
            attrs["n_words"] = len(text.split())
            attrs["filler_ratio"] = round(attrs["filler_ratio"] * 0.5, 4)
        else:
            tier = _tier(rng, {"good": .4, "fair": .4, "poor": .2})
            prof = sample_profile(rng, tier, p["type"])
            text, attrs = compose(p, rng, prof, style)
            reps = rng.randint(2, 4)
            first = text
            text = "\n".join([first] * reps)        # pasted several times
            attrs["n_words"] = len(text.split())
            attrs["filler_ratio"] = round(1 - 1 / reps + attrs["filler_ratio"] / reps, 4)
        meta.update(drift_variant=variant, tier=tier)

    elif drift_type == "structure":
        variant = rng.choice(["no_install", "no_usage", "no_headings", "unusual_headings"])
        tier = _tier(rng, q_mix)
        prof = sample_profile(rng, tier, p["type"])
        force = {}
        if variant == "no_install":
            prof["install"] = "missing"
        elif variant == "no_usage":
            prof["usage"] = "missing"
        elif variant == "no_headings":
            prof["organisation"] = "flat"        # bold/colon pseudo-headings, no '#'
            prof["title"] = rng.random() < .5
        else:
            # real content under headings the usual keywords don't match
            force = {"install_heading": rng.choice(["Building from source", "Bootstrapping", "Prerequisites and build", "Compiling"]),
                     "usage_heading": rng.choice(["Running it", "Walkthrough", "Common workflows", "Recipes"])}
            if prof["organisation"] == "structured" and rng.random() < .5:
                prof["organisation"] = "structured"
        text, attrs = compose(p, rng, prof, style, force=force,
                              section_order="shuffle" if variant == "unusual_headings" else None)
        if variant == "unusual_headings":
            text = re.sub(r"^## ", lambda m: rng.choice(["#### ", "##### ", "## "]), text, flags=re.M)
        meta.update(drift_variant=variant, tier=tier)

    elif drift_type == "content":
        variant = rng.choice(["filler", "generic", "code_heavy", "link_heavy"])
        if variant == "filler":
            tier = _tier(rng, {"good": .4, "fair": .4, "poor": .2})
            prof = sample_profile(rng, tier, p["type"])
            text, attrs = compose(p, rng, prof, rng.choice(["marketing", "friendly"]), extra_filler=rng.uniform(.35, .7))
        elif variant == "generic":
            tier = _tier(rng, {"fair": .5, "poor": .5})
            prof = sample_profile(rng, tier, p["type"])
            prof["description"] = "generic"
            text, attrs = compose(p, rng, prof, style, extra_filler=rng.uniform(.1, .3))
        elif variant == "code_heavy":
            tier = _tier(rng, {"excellent": .3, "good": .4, "fair": .3})
            prof = sample_profile(rng, tier, p["type"])
            text, attrs = compose(p, rng, prof, "terse")
            blocks = "\n\n".join(usage_example(dict(p, verb=v), rng) if p["type"] not in ("web_app", "mobile_app") else code("bash", f"make {v}")
                                 for v in rng.sample(P.VERBS, k=rng.randint(5, 9)))
            text += "\n## More examples\n\n" + blocks + "\n"
            attrs["n_words"] = len(text.split())
            attrs["informative_sections"] = sorted(set(attrs["informative_sections"] + ["examples"]))
        else:
            tier = _tier(rng, {"good": .3, "fair": .4, "poor": .3})
            prof = sample_profile(rng, tier, p["type"])
            text, attrs = compose(p, rng, prof, style)
            links = "\n".join(f"- [{rng.choice(['Guide', 'Tutorial', 'Blog post', 'Video', 'Docs', 'Paper', 'Thread'])} {k}](https://{rng.choice(['dev.to', 'medium.com', 'youtube.com', 'arxiv.org', 'docs.github.com', 'stackoverflow.com'])}/{p['slug']}-{k})" for k in range(rng.randint(20, 45)))
            text += "\n## Links\n\n" + links + "\n"
            attrs["n_words"] = len(text.split())
            attrs["has_reference_links"] = True
            # link dumps add words but little information: count most of them as low-information
            attrs["filler_ratio"] = round(min(.9, attrs["filler_ratio"] + .5 * len(links.split()) / attrs["n_words"]), 4)
        meta.update(drift_variant=variant, tier=tier)

    elif drift_type == "vocabulary":
        variant = rng.choice(["new_domain", "new_domain", "research_style", "non_english"])
        if variant == "new_domain":
            dom = rng.choice(P.NEW_DOMAINS)
            tier = _tier(rng, {"excellent": .3, "good": .4, "fair": .2, "poor": .1})
            text, attrs = _new_domain_readme(p, dom, rng, tier)
            meta["project_type"] = dom["kind"]
        elif variant == "research_style":
            tier = _tier(rng, {"excellent": .3, "good": .4, "fair": .3})
            text, attrs = _research_readme(p, rng, tier)
        else:
            tier = _tier(rng, {"good": .5, "fair": .3, "poor": .2})
            text, attrs = _foreign_readme(p, rng, tier)
        meta.update(drift_variant=variant, tier=tier)

    else:  # formatting
        variant = rng.choice(["html_heavy", "list_heavy", "table_heavy", "nested_inconsistent"])
        tier = _tier(rng, {"excellent": .3, "good": .35, "fair": .25, "poor": .1})
        prof = sample_profile(rng, tier, p["type"])
        text, attrs = compose(p, rng, prof, style)
        text = _reformat(text, p, rng, variant)
        attrs["n_words"] = len(text.split())
        meta.update(drift_variant=variant, tier=tier)
    return text, attrs, meta


def _new_domain_readme(p, dom, rng, tier):
    q = sample_profile(rng, tier, "python_library")
    slug = rng.choice(dom["names"])
    name = slug
    p = dict(p, slug=slug, name=name, repo=f"https://github.com/{p['owner']}/{slug}")
    attrs = {"description": q["description"], "install": q["install"], "usage": q["usage"],
             "organisation": q["organisation"], "license_stated": False,
             "informative_sections": [], "has_title": True, "has_reference_links": q["links"],
             "style": "domain_specific"}
    d = Doc()
    d.add(heading(1, name, "structured", rng))
    if q["description"] == "specific":
        d.add(f"{name} is a {dom['kind']} for {dom['purpose']}, written for {dom['audience']}. "
              f"It builds on {', '.join(dom['frameworks'])}.")
        d.add("Key concepts: " + ", ".join(rng.sample(dom["terms"], k=min(4, len(dom["terms"])))) + ".")
    elif q["description"] == "generic":
        d.add(rng.choice(P.GENERIC_DESCRIPTIONS))
    org = q["organisation"]
    if q["install"] != "missing":
        d.add(heading(2, rng.choice(["Installation", "Setup", "Building"]), org, rng))
        inst = dom["install"].format(owner=p["owner"], slug=slug)
        d.add((inst if inst.startswith("Copy") else code("bash", inst)) if q["install"] == "complete" else partial_install(p, rng))
    if q["usage"] != "missing":
        d.add(heading(2, rng.choice(["Usage", "Running", "Example"]), org, rng))
        if q["usage"] == "example":
            d.add(code("bash", dom["run"].format(owner=p["owner"], slug=slug)))
            d.add(f"This uses the default {rng.choice(dom['terms'])} settings; see `docs/` for tuning.")
        else:
            d.add(vague_usage(p, rng))
    for s in q["optional"][:4]:
        if s in ("configuration", "testing", "faq", "features"):
            d.add(heading(2, s.title(), org, rng))
            if s == "features":
                d.add("\n".join(f"- {t[0].upper() + t[1:]} support" for t in rng.sample(dom["terms"], k=3)))
            elif s == "testing":
                d.add(code("bash", {"rust": "cargo test", "elixir": "mix test", "julia": "julia --project -e 'using Pkg; Pkg.test()'",
                                    "lua": "busted", "c++": "ctest --test-dir build", "haskell": "cabal test"}.get(dom["lang"], "make test")))
            elif s == "configuration":
                d.add(f"Edit `config/{slug}.toml` to change the {rng.choice(dom['terms'])} and logging level.")
            else:
                d.add(f"**Why is my {rng.choice(dom['terms'])} slow?** Check the release build flags first.")
            attrs["informative_sections"].append(s)
        elif s == "license":
            d.add(heading(2, "License", org, rng))
            d.add(f"{p['license']}")
            attrs["license_stated"] = True
    pd_ = dict(p, lang=dom["lang"], frameworks=dom["frameworks"], purpose=dom["purpose"],
               audience=dom["audience"])
    for _ in range(rng.randint(*TIER_EXTRAS[tier])):
        kind = rng.choice(["x_prose", "x_terms", "x_links", "x_gallery", "x_support", "x_changelog"])
        if kind == "x_terms":
            terms = rng.sample(dom["terms"], k=min(len(dom["terms"]), rng.randint(3, 6)))
            d.add(heading(2, rng.choice(["Concepts", "Glossary", "Background", "Design notes"]), org, rng))
            d.add("\n".join(f"- **{t}**: {rng.choice(['how', 'where', 'why'])} {name} {rng.choice(['handles', 'configures', 'exposes', 'tests'])} the {t} {rng.choice(['step', 'layer', 'stage', 'path'])}; see `docs/{t.replace(' ', '-')}.md`." for t in terms))
        else:
            h, body = extra_block(kind, pd_, rng, org)
            if kind == "x_prose":
                body += " " + f"In {dom['kind']} terms, the main pieces are the {', '.join(rng.sample(dom['terms'], k=2))}."
            if h:
                d.add(heading(2, h, org, rng))
            d.add(body)
    if q["links"]:
        d.add(f"Issues and discussions: {p['repo']}/issues")
    text = d.text()
    attrs["n_words"] = len(text.split())
    attrs["filler_ratio"] = 0.0
    return text, attrs


def _research_readme(p, rng, tier):
    q = sample_profile(rng, tier, "ml_project")
    attrs = {"description": q["description"], "install": q["install"], "usage": q["usage"],
             "organisation": "structured", "license_stated": True, "has_title": True,
             "informative_sections": ["results", "citation"], "has_reference_links": True,
             "style": "academic"}
    yr = rng.randint(2023, 2026)
    venue = rng.choice(["NeurIPS", "ICML", "ACL", "CVPR", "KDD", "ICLR"])
    d = Doc()
    d.add(f"# {p['name']}: {p['purpose'][0].upper() + p['purpose'][1:]}")
    d.add(f"Official implementation of the {venue} {yr} paper. [[arXiv]](https://arxiv.org/abs/{yr % 100}{rng.randint(1, 12):02d}.{rng.randint(10000, 99999)}) [[Project page]](https://{p['owner']}.github.io/{p['slug']})")
    if q["description"] == "specific":
        d.add("## Abstract")
        d.add(f"We study {p['purpose']}. Prior approaches rely on hand-crafted heuristics and degrade under distribution shift. "
              f"We propose a {rng.choice(['contrastive', 'hierarchical', 'sparse', 'probabilistic'])} formulation that is "
              f"{rng.choice(['provably consistent', 'simple to implement', 'computationally efficient'])}, and show "
              f"improvements of {rng.randint(2, 9)}-{rng.randint(10, 18)}% over strong baselines on {rng.randint(3, 6)} benchmarks.")
    if q["install"] != "missing":
        d.add("## Environment")
        d.add(code("bash", f"conda env create -f environment.yml\nconda activate {p['mod']}") if q["install"] == "complete" else "See environment.yml.")
    if q["usage"] != "missing":
        d.add("## Reproducing the experiments")
        d.add(code("bash", "bash scripts/download_data.sh\npython main.py --exp table2 --seed 0\npython main.py --exp ablation --seed 0") if q["usage"] == "example" else "Run main.py with the right flags.")
    d.add("## Results")
    d.add("| Method | Benchmark A | Benchmark B |\n|---|---|---|\n" + "\n".join(f"| {m} | {round(rng.uniform(60, 90), 1)} | {round(rng.uniform(60, 90), 1)} |" for m in ["Baseline", "Prior work", "Ours"]))
    for _ in range(rng.randint(*TIER_EXTRAS[tier])):
        kind = rng.choice(["method", "data", "models", "x_prose", "x_links"])
        if kind == "method":
            d.add("## Method")
            d.add(f"Our model has three parts: an encoder, a {rng.choice(['contrastive', 'variational', 'graph'])} objective and a calibration step. "
                  f"Training uses {rng.choice(['AdamW', 'SGD with momentum', 'Adafactor'])} with a cosine schedule for {rng.randint(10, 300)} epochs. "
                  f"Hyperparameters for every table are in `configs/paper/`.")
        elif kind == "data":
            d.add("## Datasets")
            d.add("\n".join(f"- [{n}](https://{rng.choice(['zenodo.org/records', 'huggingface.co/datasets', 'archive.org/details'])}/{n.lower()}): {rng.choice(['train/val/test splits as in the paper', 'preprocessed version', 'download with scripts/get_data.sh'])}"
                             for n in rng.sample(["BenchA", "BenchB", "OpenSet", "WildCorpus", "MiniSuite", "ShiftEval"], k=3)))
        elif kind == "models":
            d.add("## Pretrained models")
            d.add("| Model | Params | Checkpoint |\n|---|---|---|\n" + "\n".join(
                f"| {p['name']}-{sz} | {pr}M | [download](https://huggingface.co/{p['owner']}/{p['slug']}-{sz}) |" for sz, pr in [("small", 22), ("base", 86), ("large", 304)]))
        else:
            h, body = extra_block(kind, p, rng, "structured")
            if h:
                d.add(f"## {h}")
            d.add(body)
    d.add("## Citation")
    d.add(code("bibtex", f"@inproceedings{{{p['owner'].replace('-', '')}{yr},\n  title={{{p['name']}}},\n  author={{Anonymous}},\n  booktitle={{{venue}}},\n  year={{{yr}}}\n}}"))
    d.add("## License")
    d.add(f"Code under {p['license']}; pretrained weights for research use only.")
    text = d.text()
    attrs["n_words"] = len(text.split())
    attrs["filler_ratio"] = 0.0
    return text, attrs


def _foreign_readme(p, rng, tier):
    L = rng.choice([P.SPANISH, P.GERMAN])
    purpose, audience = rng.choice(L["purposes"])
    q = sample_profile(rng, tier, "web_app")
    attrs = {"description": q["description"], "install": q["install"], "usage": q["usage"],
             "organisation": q["organisation"], "license_stated": False, "has_title": True,
             "informative_sections": [], "has_reference_links": q["links"], "style": "non_english"}
    d = Doc()
    d.add(f"# {p['name']}")
    if q["description"] == "specific":
        d.add(L["intro"].format(Name=p["name"], purpose_es=purpose, audience_es=audience,
                                purpose_de=purpose, audience_de=audience))
    elif q["description"] == "generic":
        d.add(rng.choice(["Proyecto en desarrollo.", "Ein kleines Projekt.", "Mi proyecto."]))
    org = q["organisation"]
    if "features" in q["optional"] or rng.random() < .5:
        d.add(heading(2, L["features_h"], org, rng))
        d.add("\n".join(f"- {f}" for f in rng.sample(L["features"], k=3)))
        attrs["informative_sections"].append("features")
    if q["install"] != "missing":
        d.add(heading(2, L["install_h"], org, rng))
        d.add(L["install_t"] + "\n\n" + (install_commands(p, rng) if q["install"] == "complete" else code("bash", f"git clone {p['repo']}")))
    if q["usage"] != "missing":
        d.add(heading(2, L["usage_h"], org, rng))
        d.add(L["usage_t"] + "\n\n" + (usage_example(p, rng) if q["usage"] == "example" else code("bash", "npm start")))
    more = {"es": ["Documentación", "Capturas de pantalla", "Preguntas frecuentes", "Hoja de ruta"],
            "de": ["Dokumentation", "Bildschirmfotos", "Häufige Fragen", "Roadmap"]}["es" if L is P.SPANISH else "de"]
    for _ in range(rng.randint(*TIER_EXTRAS[tier])):
        h = rng.choice(more)
        d.add(heading(2, h, org, rng))
        if h in ("Capturas de pantalla", "Bildschirmfotos"):
            d.add("\n\n".join(f"![{x}](docs/{x}.png)" for x in rng.sample(["inicio", "panel", "ajustes", "start", "uebersicht"], k=2)))
        elif h in ("Documentación", "Dokumentation"):
            d.add("\n".join(f"- [{x}]({p['repo']}/wiki/{x.replace(' ', '-')})" for x in rng.sample(["Guía rápida", "Configuración", "API", "Schnellstart", "Konfiguration", "Fehlerbehebung"], k=3)))
        else:
            d.add("\n".join(f"- {x}" for x in rng.sample(L["features"], k=3)))
    if rng.random() < .6:
        d.add(heading(2, L["contrib_h"], org, rng))
        d.add(L["contrib_t"])
    if rng.random() < .7:
        d.add(heading(2, L["license_h"], org, rng))
        d.add(L["license_t"].format(lic=p["license"]))
        attrs["license_stated"] = True
    text = d.text()
    attrs["n_words"] = len(text.split())
    attrs["filler_ratio"] = 0.0
    return text, attrs


def _reformat(text, p, rng, variant):
    """Formatting drift: same content, different Markdown."""
    if variant == "html_heavy":
        head = (f'<h1 align="center">\n  <img src="docs/logo.svg" width="120"><br>\n  {p["name"]}\n</h1>\n\n'
                f'<p align="center">\n  <a href="{p["repo"]}/actions"><img src="https://img.shields.io/badge/build-passing-brightgreen"></a>\n'
                f'  <a href="LICENSE"><img src="https://img.shields.io/badge/license-{p["license"].replace("-", "--")}-blue"></a>\n</p>\n')
        body = re.sub(r"^# .*\n", "", text, count=1, flags=re.M)
        # wrap some sections in collapsible blocks
        parts = re.split(r"(?m)^(?=## )", body)
        out = []
        for part in parts:
            if part.startswith("## ") and rng.random() < .5:
                title, _, rest = part.partition("\n")
                out.append(f"<details>\n<summary><b>{title[3:]}</b></summary>\n\n{rest.strip()}\n\n</details>\n")
            else:
                out.append(part)
        return head + "\n" + "".join(out)
    if variant == "list_heavy":
        lines = []
        for line in text.splitlines():
            if line and not line.startswith(("#", "```", "|", "-", "!", "[", "<", " ")) and not re.match(r"\d+\.", line) and len(line.split()) > 8 and "`" not in line:
                for sent in re.split(r"(?<=[.!?])\s+", line):
                    if sent.strip():
                        lines.append(f"- {sent.strip()}")
            else:
                lines.append(line)
        extra = "\n".join(f"  - {rng.choice(['supports', 'handles', 'includes'])} {f.lower()}" for f in rng.sample(P.FEATURES[p['type']], k=min(5, len(P.FEATURES[p['type']]))))
        return "\n".join(lines) + "\n\n## At a glance\n\n- Capabilities\n" + extra + "\n- Platforms\n  - Linux\n  - macOS\n  - Windows\n"
    if variant == "table_heavy":
        rows = "\n".join(f"| {f} | {rng.choice(['✅', '✅', '🚧', '❌'])} | {rng.choice(['v1.0', 'v1.2', 'v2.0', 'planned'])} |" for f in P.FEATURES[p["type"]])
        compat = "\n".join(f"| {os_} | {rng.choice(['✅', '✅', '⚠️ partial'])} |" for os_ in ["Linux", "macOS", "Windows", "Docker"])
        return text + "\n## Feature matrix\n\n| Feature | Status | Since |\n|---|---|---|\n" + rows + \
            "\n\n## Compatibility\n\n| Platform | Supported |\n|---|---|\n" + compat + "\n"
    # nested_inconsistent: mixed heading styles, deep nesting, mixed list markers
    out = []
    for line in text.splitlines():
        if line.startswith("## "):
            t = line[3:]
            out.append(rng.choice([f"## {t}", f"{t}\n{'=' * len(t)}", f"### {t} ###", f"**{t}**", f"#### {t}"]))
        elif line.startswith("- "):
            out.append(rng.choice(["- ", "* ", "+ ", "  - ", "    * "]) + line[2:])
        else:
            out.append(line)
    out.append("\n### Notes\n#### Platform notes\n##### Linux\nWorks out of the box.\n##### macOS\nInstall the Xcode command-line tools first.\n###### Apple Silicon\nUse the arm64 build.")
    return "\n".join(out) + "\n"


DRIFT_TYPES = ["length", "structure", "content", "vocabulary", "formatting"]


def attrs_json(attrs):
    return json.dumps(attrs, sort_keys=True)
