"""README improvement suggestions: a small, rule-based checker (no ML, no LLM).

What it does
------------
`analyse_readme(text)` looks at the *structure* of a README and reports which of eight
common parts are present, and gives a short, practical suggestion for each part that is
missing or empty:

    part            priority if missing
    -------------   -------------------
    installation    HIGH
    usage           HIGH
    title           MEDIUM
    description     MEDIUM
    features        MEDIUM
    technologies    MEDIUM
    screenshots     LOW
    license         LOW

How it decides (in order)
-------------------------
1. Fenced code blocks (``` and ~~~) and HTML comments are removed from the "prose" before
   headings are read, so a `# comment` inside a shell example is never taken as a heading.
2. Headings are read in four forms: Markdown `# Heading`, underlined headings
   (`Heading` + `====` / `----`, also used by reStructuredText), HTML `<h1>`-`<h6>`, and a
   line that is only bold text (`**Installation**`).
3. Each heading is matched against a list of flexible names for each part, for example
   Installation / Setup / Getting Started, or Tech Stack / Built With / Technologies.
   A section owns every line up to the next heading of the same or a higher level, so
   sub-sections count towards their parent.
4. A matching heading only counts if the section has real content (a code block, inline
   code, a list, or at least a sentence of text). A heading with nothing or only "TODO"
   under it is reported as "empty" and still gets a suggestion.
5. Only strong evidence outside headings is accepted, never a lone keyword. Examples:
   a code block with `pip install` / `npm install` / `git clone` counts as installation;
   "licensed under the MIT License" counts as a license; "the installation is easy" in a
   paragraph does NOT count as installation instructions.

This module is independent of Model A. It does not import or call the models and its
output is never fed back into a prediction. It keeps no copy of the README: it returns
only booleans, short labels and fixed suggestion texts.
"""
import bisect
import re

__all__ = ["analyse_readme", "CHECKS", "PRIORITY_ORDER"]

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
MAX_ANALYSE_CHARS = 500_000            # longest real README in the data set: ~483k characters

# ---------------------------------------------------------------------- the eight checks
# heading: regex matched (search) against the lower-cased, cleaned heading text
CHECKS = {
    "title": {
        "label": "Project title",
        "priority": "medium",
        "why": "A clear title tells readers straight away which project they are looking at.",
        "missing": "Start the README with the project name as a top-level heading, "
                   "for example `# My Project`.",
    },
    "description": {
        "label": "Project description",
        "priority": "medium",
        "why": "Readers decide in a few seconds whether a project is useful to them; "
               "a short description answers 'what is this and who is it for?'.",
        "missing": "Add one or two sentences under the title explaining what the project "
                   "does, the problem it solves and who it is for.",
        "heading": r"\b(about|overview|description|introduction|intro|summary|"
                   r"what is|what's|motivation|background|purpose)\b",
    },
    "installation": {
        "label": "Installation / setup instructions",
        "priority": "high",
        "why": "Without setup steps, another developer cannot get the project running "
               "on their machine.",
        "missing": "Your README explains the project, but it doesn't explain how another "
                   "developer can set it up. Consider adding an Installation section with "
                   "the required commands (for example cloning the repository and "
                   "installing dependencies).",
        "heading": r"\b(install(ation|ing)?|set ?up|setting up|getting started|get started|"
                   r"quick ?start|build(ing)? from source|local development|"
                   r"development (setup|environment))\b",
        "min_words": 8,
    },
    "usage": {
        "label": "Usage instructions or examples",
        "priority": "high",
        "why": "Showing how to run or use the project is what turns a reader into a user.",
        "missing": "Add commands or a short example showing how to run the application "
                   "and what output to expect.",
        # "Getting Started" / "Quick Start" are NOT listed here: they often contain only
        # install steps. A run command in their code blocks still counts (see RUN_CMD).
        "heading": r"\b(usage|how to (use|run)|running(?! (the )?tests?)|run (it|the|locally)|"
                   r"examples?|demos?|tutorials?|walkthroughs?|commands?|cli|api reference|"
                   r"basic use)\b",
        "min_words": 8,
    },
    "features": {
        "label": "Features section",
        "priority": "medium",
        "why": "A features list gives readers a quick overview of what the project can do.",
        "missing": "Add a short Features section listing the main functionalities, "
                   "for example as 3-6 bullet points.",
        "heading": r"\b(features?|key features|highlights|capabilities|functionalit(y|ies)|"
                   r"what (it|this \w+) (does|can do)|what can)\b",
    },
    "technologies": {
        "label": "Technologies / tech stack",
        "priority": "medium",
        "why": "Listing the technologies helps developers judge whether they can work "
               "with the project and what they need to install.",
        "missing": "Add a Tech Stack (or Built With) section listing the programming "
                   "languages, frameworks and tools the project uses.",
        "heading": r"\b(tech(nolog(y|ies))?( stack)?|stack|built with|made with|powered by|"
                   r"tools( used)?|frameworks?( used)?|languages?( used)?|dependencies|"
                   r"libraries( used)?)\b",
        "min_words": 1,
    },
    "screenshots": {
        "label": "Screenshots or images",
        "priority": "low",
        "why": "A picture of the application helps readers understand it before "
               "installing anything.",
        "missing": "Consider adding a screenshot, diagram or GIF of the application "
                   "(for example `![Screenshot](docs/screenshot.png)`).",
    },
    "license": {
        "label": "License information",
        "priority": "low",
        "why": "Without a license, others do not know whether they may use, change or "
               "share the code.",
        "missing": "Add a License section that names the project's license (for example "
                   "MIT or Apache-2.0) and links to the LICENSE file.",
        "heading": r"\b(licen[cs](e|es|ing)|copying|copyright)\b",
        "min_words": 1,
    },
}
EMPTY_TEXT = ("Your README has a {heading!r} heading, but the section has no real content "
              "yet. {missing}")

# ---------------------------------------------------------------------- regexes
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*#*[ \t]*$")
SETEXT = re.compile(r"^ {0,3}(=+|-+|~{3,}|\^{3,}|\"{3,})[ \t]*$")
HTML_HEADING = re.compile(r"<h([1-6])\b[^>\n]{0,300}>(.{0,500}?)</h\1\s*>", re.I | re.S)
BOLD_LINE = re.compile(r"^ {0,3}(\*\*|__)([^*_\n]{2,60})\1:?[ \t]*$")
INDENTED = re.compile(r"^( {4,}|\t)\S")
LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s+\S")
INLINE_CODE = re.compile(r"`[^`\n]+`")
IMAGE_MD = re.compile(r"!\[[^\]\n]{0,300}\]\(\s*<?([^)\s>]+)")
IMAGE_REF = re.compile(r"!\[[^\]\n]{0,300}\]\[[^\]\n]{0,100}\]")
IMAGE_HTML = re.compile(r"<img\b[^>]{0,500}?\bsrc\s*=\s*[\"']?([^\"'\s>]+)", re.I)
LINK_TARGET = re.compile(r"\]\(\s*<?([^)\s>]{1,500})")
MEDIA_EXT = re.compile(r"\.(png|jpe?g|gif|webp|svg|mp4|webm|mov)(\?|#|$)", re.I)
VIDEO_LINK = re.compile(r"\]\(\s*<?https?://(www\.)?(youtube\.com|youtu\.be|vimeo\.com|"
                        r"loom\.com|asciinema\.org)", re.I)
BADGE = re.compile(r"shields\.io|badgen\.net|badge|/workflows/|travis-ci|circleci|codecov|"
                   r"coveralls|appveyor|readthedocs\.org/projects|pepy\.tech|"
                   r"img\.shields|forthebadge|github\.com/[^)\s]+/actions", re.I)
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
QUICKSTART = r"\b(quick ?start|getting started|get started|first steps)\b"
SCREENSHOT_HEADING = (r"^((app|application|ui|live|project) )?(screenshots?|screen shots?|"
                      r"demo|preview|gallery|images?|look|how it looks)$")
LOGO = re.compile(r"logo|icon|favicon|avatar", re.I)
PLACEHOLDER = re.compile(r"^\W*(todo|tbd|tba|coming soon|wip|work in progress|"
                         r"to be (added|done|written)|n/?a|\.\.\.)\W*$", re.I)

INSTALL_CMD = re.compile(
    r"\b(pip3? install|python3? -m pip install|uv (pip install|sync|add)|poetry install|"
    r"pipenv install|conda (install|env create|create)|npm (install|i|ci)\b|yarn( install| add|$)|"
    r"pnpm (install|add|i)\b|bun install|git clone|brew install|apt(-get)? install|"
    r"yum install|dnf install|cargo (install|build)|go (get|install|mod download)|"
    r"gem install|bundle install|composer (install|require)|mvn (install|package)|"
    r"gradle build|dotnet (restore|add)|docker (pull|build)|docker compose (up|build)|"
    r"docker-compose (up|build)|make install|setup\.py install|"
    r"python3? -m venv|virtualenv)", re.I | re.M)
RUN_CMD = re.compile(
    r"(\b(python3? (?!setup\.py)\S+\.py|python3? -m (?!pip\b|venv\b)\w+|npm (start|run \w+)|"
    r"yarn (start|dev|run \w+)|pnpm (start|dev|run \w+)|node \S+\.js|npx \S+|"
    r"java -jar|docker run|docker compose up|docker-compose up|cargo run|go run|"
    r"uvicorn |flask run|streamlit run|gunicorn |rails (s|server)|php artisan|"
    r"dotnet run|deno run|bun run|jupyter (notebook|lab)|mvn exec)|"
    r"(^|\s)\./(?!configure|install|setup)[\w.-]+)", re.I | re.M)
LICENSE_TEXT = re.compile(
    r"licen[cs]ed under|released under the|distributed under the|"
    r"under the (terms of the )?[\w .-]{0,40}licen[cs]e|"
    r"\b(mit|apache|gpl|lgpl|agpl|bsd|mpl|isc|unlicense|cc[- ]by|eclipse public)"
    r"[\w .-]{0,20}licen[cs]e\b|"
    r"see (the )?\[?licen[cs]e(\.md|\.txt)?\]?( file)?\b|"
    r"\]\(\s*<?[^)\s>]{0,300}licen[cs]e[^)\s>]{0,100}\)|"
    r"(shields\.io|badgen\.net)/[^)\s]{0,300}licen[cs]e|"
    r"spdx-license-identifier|!\[licen[cs]e\]", re.I)
TECH_TEXT = re.compile(
    r"\b(built with|made with|written in|developed (with|using|in)|powered by|"
    r"implemented (in|with|using)|tech stack)\b[:\s]+\S", re.I)


# ---------------------------------------------------------------------- parsing helpers
def _strip_comments(text):
    """Remove <!-- HTML comments --> (keeping their line breaks). Linear time."""
    out, pos = [], 0
    while True:
        start = text.find("<!--", pos)
        if start < 0:
            break
        end = text.find("-->", start + 4)
        if end < 0:
            break                                  # unclosed comment: keep the rest as is
        out.append(text[pos:start])
        out.append("\n" * text.count("\n", start, end))
        pos = end + 3
    out.append(text[pos:])
    return "".join(out)


def _clean_heading(text):
    """Heading text without Markdown/HTML markup, emoji and numbering, lower-cased."""
    text = re.sub(r"<[^<>\n]{1,500}>", " ", text or "")
    text = re.sub(r"!\[[^\]\n]{0,300}\]\([^)\n]{0,500}\)", " ", text)            # images
    text = re.sub(r"\[([^\]\n]{0,300})\]\([^)\n]{0,500}\)", r"\1", text)          # links -> their text
    text = re.sub(r"[*_`~]", "", text)
    text = re.sub(r":[a-z0-9_+-]+:", " ", text)                   # :rocket: shortcodes
    text = re.sub(r"^\s*(\d+(\.\d+)*\.?|[ivx]+\.)\s+", "", text, flags=re.I)  # "1. Setup"
    text = re.sub(r"[^\w\s'/&+.-]", " ", text)                    # emoji and symbols
    return re.sub(r"\s+", " ", text).strip().lower()


def _split_code(text):
    """Return (prose_lines, code_blocks). Code lines are replaced by '' in prose_lines so
    line numbers stay aligned; each code block remembers the prose line it started at."""
    lines = text.split("\n")
    prose, blocks = [], []
    fence, current = None, None
    for i, line in enumerate(lines):
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
            current = {"line": i, "text": []}
            prose.append("")
            continue
        if fence is not None:
            closing = line.strip()
            if closing.startswith(fence[0] * len(fence)) and set(closing) <= {fence[0]}:
                blocks.append({"line": current["line"], "text": "\n".join(current["text"])})
                fence, current = None, None
            else:
                current["text"].append(line)
            prose.append("")
            continue
        prose.append(line)
    if current is not None:                       # unterminated fence: runs to the end
        blocks.append({"line": current["line"], "text": "\n".join(current["text"])})
    # indented code blocks (4 spaces / tab after a blank line). They stay in the prose
    # (they are hard to tell apart from nested list content) but their commands count.
    i = 0
    while i < len(prose):
        if INDENTED.match(prose[i]) and (i == 0 or not prose[i - 1].strip()) \
                and not LIST_ITEM.match(prose[i]):
            start, chunk = i, []
            while i < len(prose) and (INDENTED.match(prose[i]) or not prose[i].strip()):
                chunk.append(prose[i].strip())
                i += 1
            blocks.append({"line": start, "text": "\n".join(chunk), "indented": True})
        else:
            i += 1
    blocks.sort(key=lambda b: b["line"])
    return prose, blocks


def _find_headings(prose):
    """List of headings: dicts with line, level, raw text, cleaned text."""
    heads = []
    for i, line in enumerate(prose):
        m = ATX.match(line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2) or ""))
            continue
        m = SETEXT.match(line)
        if (m and i > 0 and prose[i - 1].strip() and not ATX.match(prose[i - 1])
                and not LIST_ITEM.match(prose[i - 1]) and "|" not in prose[i - 1]
                and not (heads and heads[-1][0] == i - 1)):
            level = 1 if m.group(1)[0] == "=" else 2
            if m.group(1)[0] in "~^\"":
                level = 3
            heads.append((i - 1, level, prose[i - 1].strip()))
            continue
        m = BOLD_LINE.match(line)
        if m and (i == 0 or not prose[i - 1].strip()):         # "**Installation**" alone
            heads.append((i, 4, m.group(2)))
    # HTML headings (may span several lines; keep the line where they start)
    joined = "\n".join(prose)
    offsets, pos = [], 0
    for ln in prose:
        offsets.append(pos)
        pos += len(ln) + 1
    for m in HTML_HEADING.finditer(joined):
        line_no = bisect.bisect_right(offsets, m.start()) - 1
        heads.append((line_no, int(m.group(1)), m.group(2)))
    heads.sort(key=lambda h: (h[0], h[1]))
    out, seen = [], set()
    for line_no, level, raw in heads:
        if line_no in seen:
            continue
        seen.add(line_no)
        out.append({"line": line_no, "level": level, "raw": raw.strip(),
                    "text": _clean_heading(raw)})
    return out


def _is_heading_line(line):
    return bool(ATX.match(line) or SETEXT.match(line) or HTML_HEADING.search(line))


def _prose_words(lines):
    """Words of real prose: skips headings, tables, badge/image-only and HTML-only lines."""
    words = []
    for ln in lines:
        s = ln.strip()
        if not s or _is_heading_line(ln) or s.startswith("|"):
            continue
        s = re.sub(r"\[!\[[^\]\n]{0,300}\]\([^)\n]{0,500}\)\]\([^)\n]{0,500}\)", " ", s)   # linked badges
        s = re.sub(r"!\[[^\]\n]{0,300}\]\([^)\n]{0,500}\)", " ", s)                 # images
        s = re.sub(r"<[^<>\n]{1,500}>", " ", s)                                # HTML tags
        s = re.sub(r"\[([^\]\n]{0,300})\]\([^)\n]{0,500}\)", r"\1", s)                # links -> text
        s = re.sub(r"^([-*+]|\d+[.)])\s+", "", s)
        words.extend(w for w in s.split() if re.search(r"[^\W\d_]", w))
        # Chinese/Japanese/Korean text has no spaces: count every 2 characters as a word
        cjk = len(CJK.findall(s))
        words.extend(["\u4e00"] * (cjk // 2))
    return words


def _paragraphs(lines):
    """Word counts of prose paragraphs (blocks separated by blank lines), lists excluded."""
    paras, block = [], []
    for ln in lines + [""]:
        if ln.strip() and not LIST_ITEM.match(ln) and not _is_heading_line(ln):
            block.append(ln)
        else:
            if block:
                paras.append(len(_prose_words(block)))
            block = []
    return paras


# ---------------------------------------------------------------------- sections
def _sections(prose, blocks, heads):
    """Each heading's section: its own lines plus sub-sections, and its code blocks."""
    secs = []
    starts = [blk["line"] for blk in blocks]          # sorted; bisect keeps this fast
    # end of each section = line of the next heading with the same or a higher level
    # (one pass with a stack, so thousands of headings stay fast)
    ends, stack = [len(prose)] * len(heads), []
    for k, h in enumerate(heads):
        while stack and heads[stack[-1]]["level"] >= h["level"]:
            ends[stack.pop()] = h["line"]
        stack.append(k)
    for k, h in enumerate(heads):
        end = ends[k]
        # HTML headings may share a line with content; skip just the heading line
        body = prose[h["line"] + 1:end]
        if body and SETEXT.match(body[0]):
            body = body[1:]
        lo = bisect.bisect_right(starts, h["line"])
        hi = bisect.bisect_left(starts, end)
        code = [blk["text"] for blk in blocks[lo:hi]]
        secs.append({**h, "body": body, "code": code})
    return secs


def _has_content(sec, min_words=3):
    """'ok', 'empty' (heading only / placeholder) for one section."""
    if any(c.strip() for c in sec["code"]):
        return "ok"
    body = [ln for ln in sec["body"] if ln.strip()]
    text = " ".join(ln.strip() for ln in body)
    if not body or PLACEHOLDER.match(text):
        return "empty"
    if INLINE_CODE.search(text) or sum(bool(LIST_ITEM.match(ln)) for ln in body) >= 1:
        return "ok"
    if IMAGE_MD.search(text) or IMAGE_HTML.search(text) or "](" in text \
            or re.search(r"<https?://", text):
        return "ok"
    if sum(ln.strip().startswith("|") for ln in body) >= 2:          # a table
        return "ok"
    return "ok" if len(_prose_words(body)) >= min_words else "empty"


def _match_sections(secs, pattern, min_words=3):
    """Sections whose heading matches the pattern; best status wins."""
    # a "heading" of more than 8 words is really a sentence: do not match keywords in it
    found = [s for s in secs if s["text"] and len(s["text"].split()) <= 8
             and re.search(pattern, s["text"])]
    if not found:
        return None, None
    for s in found:
        if _has_content(s, min_words) == "ok":
            return "present", s
    return "empty", found[0]


# ---------------------------------------------------------------------- individual checks
def _check_title(prose, heads):
    for h in heads:
        if h["level"] == 1 and h["text"]:
            return "present"
    before = prose[:heads[0]["line"]] if heads else prose
    # no H1: accept a first heading that comes before any real prose
    if heads and heads[0]["text"] and heads[0]["level"] <= 2:
        if len(_prose_words(before)) == 0:
            return "present"
    # many READMEs open with a logo image instead of a text title: accept a non-badge
    # image with alt text among the first lines (e.g. ![htmx](logo.png), <img alt="Gogs">)
    top = "\n".join(ln for ln in before if ln.strip())
    top = "\n".join(top.split("\n")[:12])
    for m in re.finditer(r"!\[([^\]\n]{1,300})\]\(\s*<?([^)\s>]+)|<img\b[^>]{0,500}>", top, re.I):
        tag = m.group(0)
        url = m.group(2) or (re.search(r"src\s*=\s*[\"']?([^\"'\s>]+)", tag, re.I) or [None, ""])[1]
        alt = m.group(1) or (re.search(r"alt\s*=\s*[\"']([^\"']+)", tag, re.I) or [None, ""])[1]
        if alt.strip() and not BADGE.search(url or ""):
            return "present"
    return "missing"


def _check_description(prose, heads, secs):
    status, _ = _match_sections(secs, CHECKS["description"]["heading"])
    if status == "present":
        return "present"
    # intro text: from the title (or the start) to the next heading
    first_h1 = next((h for h in heads if h["level"] == 1), None)
    start = first_h1["line"] + 1 if first_h1 else 0
    nxt = next((h["line"] for h in heads if h["line"] >= start
                and (first_h1 is None or h is not first_h1)), len(prose))
    intro = prose[start:nxt]
    paras = _paragraphs(intro)
    if (paras and max(paras) >= 5) or sum(paras) >= 10:
        return "present"
    # some READMEs put the description under the first H2 ("## my-tool") or as a
    # long first paragraph after a badge block - accept any early paragraph of 15+ words
    early = prose[:(heads[2]["line"] if len(heads) > 2 else len(prose))]
    if any(p >= 15 for p in _paragraphs(early)):
        return "present"
    return status or "missing"


def _code_beyond_install(code):
    """True when a code block contains more than install commands / comments / cd."""
    for ln in code.splitlines():
        s = ln.strip().lstrip("$> ").strip()
        if not s or s.startswith(("#", "//", "cd ")) or INSTALL_CMD.search(s):
            continue
        return True
    return False


def _check_with_commands(secs, blocks, prose, key, cmd_re):
    status, _ = _match_sections(secs, CHECKS[key]["heading"], CHECKS[key].get("min_words", 3))
    if status == "present":
        return "present"
    if key == "usage":
        # "Getting Started" / "Quick Start": counts as usage when its code shows more
        # than installing (e.g. a first command, a code example)
        for sec in secs:
            if re.search(QUICKSTART, sec["text"]) and any(map(_code_beyond_install, sec["code"])):
                return "present"
    # strong evidence without a matching heading: a code block or an indented / inline
    # command such as `pip install x`
    if any(cmd_re.search(b["text"]) for b in blocks):
        return "present"
    inline = " ".join(m.group(0) for m in INLINE_CODE.finditer("\n".join(prose)))
    if cmd_re.search(inline.replace("`", " ")):
        return "present"
    return status or "missing"


def _check_simple(secs, key):
    status, _ = _match_sections(secs, CHECKS[key]["heading"], CHECKS[key].get("min_words", 3))
    return status or "missing"


def _check_technologies(secs, prose):
    status, _ = _match_sections(secs, CHECKS["technologies"]["heading"], 1)
    if status == "present":
        return "present"
    if TECH_TEXT.search("\n".join(prose)):
        return "present"
    return status or "missing"


def _check_screenshots(prose, secs):
    text = "\n".join(prose)
    images = [u for u in IMAGE_MD.findall(text)] + IMAGE_HTML.findall(text)
    if any(not BADGE.search(u) and not LOGO.search(u) for u in images):
        return "present"
    if IMAGE_REF.search(text):                     # ![alt][ref] reference-style images
        return "present"
    if any(MEDIA_EXT.search(u) and not BADGE.search(u) and not LOGO.search(u)
           for u in LINK_TARGET.findall(text)) or VIDEO_LINK.search(text):
        return "present"
    status, _ = _match_sections(secs, SCREENSHOT_HEADING)
    return status or "missing"


def _check_license(prose, secs):
    status, _ = _match_sections(secs, CHECKS["license"]["heading"], 1)
    if status == "present":
        return "present"
    if LICENSE_TEXT.search("\n".join(prose)):
        return "present"
    return status or "missing"


# ---------------------------------------------------------------------- public API
def analyse_readme(text):
    """Analyse one README and return a JSON-friendly dict.

    {
      "status": "ok" | "empty",
      "comprehensive": bool,              # True when nothing HIGH/MEDIUM is missing
      "summary": str,                     # positive or encouraging one-liner
      "checks": [{"id", "label", "present", "status"}],   # status: present/empty/missing
      "missing_sections": [label, ...],
      "suggestions": [{"id", "section", "priority", "why", "suggestion"}],  # sorted
    }
    """
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    if not isinstance(text, str):
        text = ""
    text = text[:MAX_ANALYSE_CHARS].replace("\r\n", "\n").replace("\r", "\n")
    text = text.lstrip("﻿")

    if not text.strip():
        return {"status": "empty", "comprehensive": False,
                "summary": "The README is empty, so there is nothing to analyse yet.",
                "checks": [], "missing_sections": [], "suggestions": []}

    text = _strip_comments(text)
    prose, blocks = _split_code(text)
    heads = _find_headings(prose)
    secs = _sections(prose, blocks, heads)

    results = {
        "title": _check_title(prose, heads),
        "description": _check_description(prose, heads, secs),
        "installation": _check_with_commands(secs, blocks, prose, "installation", INSTALL_CMD),
        "usage": _check_with_commands(secs, blocks, prose, "usage", RUN_CMD),
        "features": _check_simple(secs, "features"),
        "technologies": _check_technologies(secs, prose),
        "screenshots": _check_screenshots(prose, secs),
        "license": _check_license(prose, secs),
    }

    checks, suggestions = [], []
    for key, status in results.items():
        spec = CHECKS[key]
        checks.append({"id": key, "label": spec["label"], "present": status == "present",
                       "status": status})
        if status == "present":
            continue
        if status == "empty":
            sec = None
            if "heading" in spec:
                _, sec = _match_sections(secs, spec["heading"])
            heading = sec["raw"] if sec else spec["label"]
            heading = _clean_heading(heading).title() or spec["label"]
            message = EMPTY_TEXT.format(heading=heading, missing=spec["missing"])
        else:
            message = spec["missing"]
        suggestions.append({"id": key, "section": spec["label"], "priority": spec["priority"],
                            "status": status, "why": spec["why"], "suggestion": message})
    suggestions.sort(key=lambda s: PRIORITY_ORDER[s["priority"]])

    important = [s for s in suggestions if s["priority"] in ("high", "medium")]
    if not suggestions:
        summary = ("Great job! Your README covers all the key sections: title, description, "
                   "installation, usage, features, technologies, screenshots and license.")
    elif not important:
        summary = ("Your README already covers the essentials. Only optional extras are "
                   "left, listed below.")
    elif any(s["priority"] == "high" for s in suggestions):
        summary = (f"We found {len(suggestions)} way{'s' if len(suggestions) != 1 else ''} to "
                   "improve your README. Start with the high-priority ones: they stop other "
                   "developers from setting up or using your project.")
    else:
        summary = (f"We found {len(suggestions)} way{'s' if len(suggestions) != 1 else ''} to "
                   "make your README clearer.")

    return {
        "status": "ok",
        "comprehensive": not important,
        "summary": summary,
        "checks": checks,
        "missing_sections": [s["section"] for s in suggestions],
        "suggestions": suggestions,
    }
