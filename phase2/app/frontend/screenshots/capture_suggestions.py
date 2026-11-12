"""Screenshots of the "How can you improve your README?" section (real frontend + real API).

Needs the backend running (default http://127.0.0.1:8000), Google Chrome and
websocket-client. Reuses the helpers in capture_screenshots.py.

    uv run --with websocket-client python phase2/app/frontend/screenshots/capture_suggestions.py
    # other port:  ... capture_suggestions.py http://127.0.0.1:8010
"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

import capture_screenshots as cs

MISSING_SETUP = """# csv2json

A small command line tool that converts CSV files into JSON so they can be loaded by
web applications and scripts.

## Features

- Converts large CSV files quickly
- Detects number and date columns
- Streams output, so memory use stays low

## License

MIT
"""

COMPLETE = """# WeatherNow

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


def scroll_to_suggestions(p):
    p.js("document.querySelector('.improve').scrollIntoView()")


def main():
    base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
    cs.URL = base + "/ui/"
    urllib.request.urlopen(base + "/health", timeout=5)
    profile = tempfile.mkdtemp()
    chrome = subprocess.Popen([cs.CHROME, "--headless=new", f"--remote-debugging-port={cs.PORT}",
                               f"--user-data-dir={profile}", "--no-first-run",
                               "--hide-scrollbars", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{cs.PORT}/json"))
                ws = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        p = cs.Page(ws)
        p.call("Page.enable")

        for width, suffix in ((cs.WIDTH, ""), (390, "_mobile")):
            cs.WIDTH = width
            p.call("Emulation.setDeviceMetricsOverride", width=width, height=900,
                   deviceScaleFactor=2, mobile=width < 500)
            for text, name in ((MISSING_SETUP, "08_suggestions_missing_sections"),
                               (cs.example_text("bad_minimal_placeholder"), "09_suggestions_minimal"),
                               (COMPLETE, "10_suggestions_comprehensive")):
                if suffix and name.startswith("09"):
                    continue
                p.load()
                p.set_text(text)
                p.analyse(".improve")
                p.shot(name + suffix)
    finally:
        chrome.terminate()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
