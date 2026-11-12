"""Tests for the rule-based README improvement suggestions.

Run from the project root:  pytest phase2/app/backend/tests/test_improvement_suggestions.py

The first part tests the analyser on its own (no models needed). The second part tests
the API: suggestions are returned, and the model prediction is exactly the same as
before (safe_predict is called with the same text, the suggestions are not fed back).
"""
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2]          # phase2/app
sys.path.insert(0, str(APP_DIR))

from improvement_suggestions import CHECKS, analyse_readme  # noqa: E402

ALL_IDS = set(CHECKS)

FULL = """# WeatherNow

WeatherNow is a small web app that shows the current weather and a five-day forecast
for any city, so travellers can plan their trips quickly.

![Screenshot of the dashboard](docs/screenshot.png)

## Features

- Search any city worldwide
- Five-day forecast with charts
- Dark mode

## Tech Stack

- Python 3.12 and FastAPI
- React 18
- PostgreSQL

## Installation

```bash
git clone https://github.com/example/weathernow.git
cd weathernow
pip install -r requirements.txt
```

## Usage

```bash
uvicorn app.main:app --reload
```

Then open http://localhost:8000 in your browser.

## License

This project is licensed under the MIT License - see the LICENSE file for details.
"""


def ids(result, status=None):
    return {s["id"] for s in result["suggestions"]
            if status is None or s["status"] == status}


def drop_section(text, heading):
    """Remove one '## heading' section (up to the next '## ')."""
    out, skip = [], False
    for line in text.split("\n"):
        if line.startswith("## "):
            skip = line[3:].strip() == heading
        if not skip:
            out.append(line)
    return "\n".join(out)


# ------------------------------------------------------------------ complete READMEs
def test_readme_with_all_sections():
    r = analyse_readme(FULL)
    assert r["status"] == "ok"
    assert r["suggestions"] == []
    assert r["missing_sections"] == []
    assert all(c["present"] for c in r["checks"])
    assert {c["id"] for c in r["checks"]} == ALL_IDS


def test_comprehensive_readme_gets_positive_message_only():
    r = analyse_readme(FULL)
    assert r["comprehensive"] is True
    assert r["summary"].startswith("Great job")
    assert "improve" not in r["summary"].lower()


def test_only_low_priority_left_is_still_comprehensive():
    text = drop_section(drop_section(FULL, "License"), "Usage")
    text = text.replace("![Screenshot of the dashboard](docs/screenshot.png)", "")
    text += "\n## Usage\n\nRun `uvicorn app.main:app` and open the browser.\n"
    r = analyse_readme(text)
    assert ids(r) == {"screenshots", "license"}
    assert r["comprehensive"] is True
    assert "optional" in r["summary"]


# ------------------------------------------------------------------ missing sections
def test_missing_installation():
    r = analyse_readme(drop_section(FULL, "Installation"))
    assert ids(r) == {"installation"}
    s = r["suggestions"][0]
    assert s["priority"] == "high" and s["status"] == "missing"
    assert "how another developer can set it up" in s["suggestion"]
    assert s["why"]


def test_missing_usage():
    r = analyse_readme(drop_section(FULL, "Usage"))
    assert ids(r) == {"usage"}
    assert r["suggestions"][0]["priority"] == "high"
    assert r["comprehensive"] is False


def test_missing_multiple_sections_sorted_by_priority():
    text = FULL
    for h in ("Installation", "Features", "License", "Tech Stack"):
        text = drop_section(text, h)
    text = text.replace("![Screenshot of the dashboard](docs/screenshot.png)", "")
    r = analyse_readme(text)
    assert ids(r) == {"installation", "features", "technologies", "screenshots", "license"}
    prios = [s["priority"] for s in r["suggestions"]]
    assert prios == sorted(prios, key=["high", "medium", "low"].index)
    assert prios[0] == "high"
    assert set(r["missing_sections"]) == {CHECKS[i]["label"] for i in ids(r)}


def test_priorities_match_the_spec():
    expected = {"installation": "high", "usage": "high", "features": "medium",
                "description": "medium", "technologies": "medium",
                "screenshots": "low", "license": "low"}
    for key, prio in expected.items():
        assert CHECKS[key]["priority"] == prio


# ------------------------------------------------------------------ heading variations
@pytest.mark.parametrize("heading", [
    "## Installation", "## Setup", "## Getting Started", "### Installing",
    "## Set up", "## Quick Start", "## 1. Installation", "## 🚀 Installation",
    "Installation\n------------", "**Installation**", "<h2>Setup</h2>",
    "## Build from source", "## Local Development"])
def test_installation_heading_variations(heading):
    text = ("# Tool\n\nA command line tool that converts CSV files to JSON quickly.\n\n"
            f"{heading}\n\nDownload the release, unpack it and add the folder to your PATH "
            "so the tool can be found.\n")
    assert "installation" not in ids(analyse_readme(text)), heading


@pytest.mark.parametrize("heading", [
    "## Usage", "## How to Run", "## Running the Project", "## How to use",
    "## Examples", "## Example", "### Basic usage", "## Running locally", "## Tutorial",
    "Usage\n=====", "## CLI"])
def test_usage_heading_variations(heading):
    text = ("# Tool\n\nA command line tool that converts CSV files to JSON quickly.\n\n"
            f"{heading}\n\n```\ncsv2json input.csv > out.json\n```\n")
    assert "usage" not in ids(analyse_readme(text)), heading


@pytest.mark.parametrize("heading", [
    "## Technologies", "## Tech Stack", "## Built With", "## Technologies Used",
    "## Made with", "## Tools"])
def test_technology_heading_variations(heading):
    text = f"# Tool\n\n{heading}\n\n- Python\n- FastAPI\n"
    assert "technologies" not in ids(analyse_readme(text)), heading


def test_features_heading_variations():
    for heading in ("## Features", "## Key Features", "## ✨ Highlights", "## What it does"):
        text = f"# Tool\n\n{heading}\n\n- Fast\n- Small\n"
        assert "features" not in ids(analyse_readme(text)), heading


def test_getting_started_with_only_install_commands_is_not_usage():
    text = ("# Tool\n\nA tool that converts CSV files to JSON quickly and safely.\n\n"
            "## Getting Started\n\n```bash\npip install csv2json\n```\n")
    r = analyse_readme(text)
    assert "installation" not in ids(r)
    assert "usage" in ids(r)


def test_getting_started_with_a_run_command_counts_as_usage():
    text = ("# Tool\n\nA tool that converts CSV files to JSON quickly and safely.\n\n"
            "## Getting Started\n\n```bash\npip install csv2json\ncsv2json data.csv\n```\n")
    r = analyse_readme(text)
    assert not {"installation", "usage"} & ids(r)


def test_logo_image_counts_as_title():
    text = ('<p align="center"><img src="docs/logo.png" alt="WeatherNow"></p>\n\n'
            "A web app that shows the weather for any city in the world.\n")
    assert "title" not in ids(analyse_readme(text))


def test_license_sentence_without_heading():
    text = "# Tool\n\nSome tool.\n\nReleased under the Apache 2.0 License.\n"
    assert "license" not in ids(analyse_readme(text))


def test_license_heading_with_one_word():
    assert "license" not in ids(analyse_readme("# Tool\n\n## License\n\nMIT\n"))


# ------------------------------------------------------------------ false positives
def test_headings_inside_code_blocks_are_ignored():
    text = ("# Tool\n\nA command line tool that converts CSV files to JSON.\n\n"
            "## Notes\n\n```bash\n# Installation\n# Usage\n## Features\n## License\n"
            "echo hello\n```\n\n~~~\n## Tech Stack\n~~~\n")
    r = analyse_readme(text)
    assert {"installation", "usage", "features", "license", "technologies"} <= ids(r)


def test_irrelevant_keyword_mentions_do_not_count():
    text = ("# Tool\n\nThe installation of this tool is a matter of taste, and usage "
            "statistics show that our features and technologies are loved. The license "
            "question and screenshots will be discussed later.\n")
    r = analyse_readme(text)
    assert {"installation", "usage", "features", "technologies", "screenshots",
            "license"} <= ids(r)


def test_keyword_in_long_sentence_heading_does_not_count():
    text = ("# Tool\n\nA command line tool that converts CSV files to JSON.\n\n"
            "## We will write the installation guide and usage examples one day soon\n\n"
            "Nothing here yet, but stay tuned for more news about it.\n")
    assert {"installation", "usage"} <= ids(analyse_readme(text))


def test_badges_are_not_screenshots():
    text = ("# Tool\n\n[![Build](https://img.shields.io/badge/build-passing-green.svg)]"
            "(https://ci.example.org) ![CI](https://github.com/a/b/actions/workflows/ci.yml/badge.svg)\n"
            "\nA tool.\n")
    assert "screenshots" in ids(analyse_readme(text))


def test_empty_section_is_reported_as_empty():
    text = ("# Tool\n\nA command line tool that converts CSV files to JSON.\n\n"
            "## Installation\n\nTODO\n\n## Usage\n\n```\ncsv2json a.csv\n```\n")
    r = analyse_readme(text)
    assert ids(r, "empty") == {"installation"}
    s = next(s for s in r["suggestions"] if s["id"] == "installation")
    assert "Installation" in s["suggestion"] and "no real content" in s["suggestion"]


def test_install_command_in_code_without_heading_counts():
    text = ("# Tool\n\nA command line tool that converts CSV files to JSON.\n\n"
            "```\npip install csv2json\n```\n")
    assert "installation" not in ids(analyse_readme(text))


# ------------------------------------------------------------------ edge cases
@pytest.mark.parametrize("text", ["", "   \n\n  ", None, 42, b""])
def test_empty_or_invalid_readme(text):
    r = analyse_readme(text)
    assert r["status"] == "empty"
    assert r["suggestions"] == [] and r["checks"] == []
    assert r["comprehensive"] is False


def test_very_short_readme():
    r = analyse_readme("# foo")
    assert r["status"] == "ok"
    assert "title" not in ids(r)
    assert {"description", "installation", "usage", "features", "technologies",
            "screenshots", "license"} == ids(r)
    assert r["comprehensive"] is False
    assert "high-priority" in r["summary"]


def test_bytes_and_windows_newlines():
    r = analyse_readme(FULL.replace("\n", "\r\n").encode("utf-8"))
    assert r["suggestions"] == []


def test_unclosed_code_block_runs_to_end():
    text = "# Tool\n\nSome tool that does something useful.\n\n```\n## Installation\npip install x"
    r = analyse_readme(text)
    assert "installation" not in ids(r)       # the pip install command counts...
    assert "usage" in ids(r)                  # ...but the heading inside code does not


def test_output_contains_no_readme_text():
    secret = "SUPERSECRETTOKEN123"
    r = analyse_readme(FULL.replace("WeatherNow is", f"{secret} is"))
    assert secret not in repr(r)


def test_input_is_not_modified_and_result_is_deterministic():
    text = drop_section(FULL, "Usage")
    copy = str(text)
    assert analyse_readme(text) == analyse_readme(text)
    assert text == copy


# ------------------------------------------------------------------ API
def test_api_returns_suggestions(client):
    text = drop_section(FULL, "Installation")
    b = client.post("/predict", json={"text": text}).json()
    sug = b["improvement_suggestions"]
    assert sug["status"] == "ok"
    assert [s["id"] for s in sug["suggestions"]] == ["installation"]
    assert sug["suggestions"][0]["priority"] == "high"


def test_api_comprehensive_readme(client):
    b = client.post("/predict", json={"text": FULL}).json()
    assert b["improvement_suggestions"]["comprehensive"] is True
    assert b["improvement_suggestions"]["suggestions"] == []


def test_api_file_upload_returns_suggestions(client):
    files = {"file": ("README.md", ("﻿" + FULL).encode("utf-8"), "text/markdown")}
    b = client.post("/predict/file", files=files).json()
    assert b["improvement_suggestions"]["suggestions"] == []


def test_api_empty_input_still_rejected(client):
    r = client.post("/predict", json={"text": "   "})
    assert r.status_code == 422
    assert "improvement_suggestions" not in r.json()


def test_api_prediction_unchanged_by_suggestions(client, val_texts):
    """Score / label / probability equal safe_predict (Model A), with suggestions present."""
    import safe_predict
    for text in val_texts[:25] + [FULL, "# foo"]:
        b = client.post("/predict", json={"text": text}).json()
        ref = safe_predict.predict_readme(text)
        assert b["score"] == ref["score"]
        assert b["classifier"]["label"] == ref["label"]
        assert b["classifier"]["probability_good"] == ref["prob_good"]
        assert b["improvement_suggestions"] is not None


def test_api_survives_analyser_crash(client, monkeypatch):
    import service
    before = client.post("/predict", json={"text": FULL}).json()

    def boom(text):
        raise RuntimeError("analyser bug")
    monkeypatch.setattr(service.improvement_suggestions, "analyse_readme", boom)
    after = client.post("/predict", json={"text": FULL}).json()
    assert after["improvement_suggestions"] is None
    before.pop("improvement_suggestions")
    after.pop("improvement_suggestions")
    assert before == after


def test_openapi_documents_the_new_field(client):
    schema = client.get("/openapi.json").json()["components"]["schemas"]
    assert "improvement_suggestions" in schema["PredictResponse"]["properties"]
    assert "ImprovementSuggestions" in schema
