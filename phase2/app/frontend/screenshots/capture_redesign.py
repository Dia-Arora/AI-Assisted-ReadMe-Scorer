"""Screenshots of the redesigned frontend (public analyzer + MLOps Control Centre).

Drives headless Google Chrome against RUNNING servers; every number in the pictures comes
from the real API. Tokens are read from environment variables and never written to disk.

    PROJECT_URL=http://127.0.0.1:8020  PROJECT_TOKEN=<auditor token>
    DEMO_URL=http://127.0.0.1:8012     DEMO_ADMIN_TOKEN=<admin>  DEMO_AUDITOR_TOKEN=<auditor>
    uv run --with websocket-client python phase2/app/frontend/screenshots/capture_redesign.py

DEMO_* is optional: it must point at a rollback demo server (phase3/scripts/rollback_demo.command)
whose @production is version 2; the script performs a dry run and a real rollback there.
Output: docs/screenshots/frontend_redesign/*.jpg (old files are removed first)
"""
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "docs" / "screenshots" / "frontend_redesign"
EXAMPLES = ROOT / "phase2" / "app" / "backend" / "examples"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PORT = 9334
SECTIONS = ["problem", "data", "features", "models", "risk", "cicd", "docker", "deployment",
            "drift", "metrics", "reproducibility", "auditing", "traceability", "rollback"]


class Page:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=120)
        self.i = 0
        self.width = 1440

    def call(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.i:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        return r.get("result", {}).get("value")

    def wait_for(self, expr, timeout=40):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(expr):
                return
            time.sleep(0.25)
        raise TimeoutError(expr)

    def viewport(self, width, height=900, mobile=False):
        self.width = width
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                  deviceScaleFactor=1 if not mobile else 2, mobile=mobile)

    def go(self, url, ready="!!document.querySelector('#root > *')"):
        self.call("Page.navigate", url=url)
        time.sleep(0.5)
        self.wait_for(ready)

    def settle(self):
        """Wait until no loading indicator is left (and figures have loaded)."""
        self.wait_for("document.querySelectorAll('.loading-line').length === 0 && "
                      "[...document.querySelectorAll('figure.fig .ph')].every(e => "
                      "e.textContent.includes('unavailable'))", timeout=60)
        time.sleep(0.6)

    def shot(self, name, full=True, max_height=7000):
        mobile = self.width < 600
        if full:
            h = min(int(self.js("document.documentElement.scrollHeight")), max_height)
            self.call("Emulation.setDeviceMetricsOverride", width=self.width, height=h,
                      deviceScaleFactor=2 if mobile else 1, mobile=mobile)
            time.sleep(0.5)
        data = self.call("Page.captureScreenshot", format="jpeg", quality=82)["data"]
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{name}.jpg").write_bytes(base64.b64decode(data))
        self.viewport(self.width, 900 if not mobile else 844, mobile)
        print("saved", name)

    def sign_in(self, base, token, section="problem"):
        self.call("Page.navigate", url="about:blank")   # fresh page: token lives in memory only
        time.sleep(0.3)
        self.go(f"{base}/ui/#/admin/{section}", "!!document.querySelector('#tok')")
        self.js("""(() => { const i = document.querySelector('#tok');
          const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
          set.call(i, %s); i.dispatchEvent(new Event('input', {bubbles: true}));
          i.form.requestSubmit(); })()""" % json.dumps(token))
        self.wait_for("!!document.querySelector('.cc-side')")
        self.settle()

    def section(self, base, sid):
        self.js(f"location.hash = '#/admin/{sid}'")
        time.sleep(0.4)
        self.wait_for("!!document.querySelector('.cc-head')")
        self.settle()


def example(name):
    return json.loads((EXAMPLES / f"{name}.request.json").read_text())["text"]


def main():
    base = os.environ.get("PROJECT_URL", "http://127.0.0.1:8020")
    token = os.environ["PROJECT_TOKEN"]
    urllib.request.urlopen(base + "/health", timeout=10)
    profile = tempfile.mkdtemp()
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}",
                               f"--user-data-dir={profile}", "--no-first-run",
                               "--hide-scrollbars", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                ws = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)
        for old in OUT.glob("*.jpg"):
            old.unlink()
        p = Page(ws)
        p.call("Page.enable")
        p.viewport(1440)

        # ---------------------------------------------------------------- public site
        p.go(base + "/ui/#/")
        p.settle()
        p.shot("01_public_landing")
        p.go(base + "/ui/#/analyze", "!!document.querySelector('#readme')")
        p.js("""(() => { const t = document.querySelector('#readme');
          const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
          set.call(t, %s); t.dispatchEvent(new Event('input', {bubbles: true})); })()"""
             % json.dumps(example("good_val_readme")))
        p.js("[...document.querySelectorAll('button')].find(b => /Analyse README/.test(b.textContent)).click()")
        p.wait_for("!!document.querySelector('.result-sheet')")
        time.sleep(2.5)                         # optional /explain list
        p.js("window.scrollTo(0, 0)")
        p.shot("02_public_result")
        p.go(base + "/ui/#/method")
        p.shot("03_public_how_it_works")

        # ---------------------------------------------------------------- control centre
        p.go(base + "/ui/#/admin/problem", "!!document.querySelector('#tok')")
        p.shot("04_admin_sign_in", full=False)
        p.sign_in(base, token)
        click = "[...document.querySelectorAll('button')].find(b => b.textContent.trim() === %s).click()"
        for i, sid in enumerate(SECTIONS, start=1):
            p.section(base, sid)
            if sid in ("features", "reproducibility", "traceability"):
                p.js(click % json.dumps("Use an example"))
                time.sleep(0.3)
                p.js(click % json.dumps({"features": "Show the features", "reproducibility": "Run A and Run B",
                                         "traceability": "Score and trace"}[sid]))
                p.wait_for({"features": "!!document.querySelector('.feat-grid')",
                            "reproducibility": "!!document.querySelector('.verdict-banner')",
                            "traceability": "!!document.querySelector('tr.trace-hl')"}[sid], timeout=60)
            if sid == "risk":
                for label in ("Empty README", "Only symbols", "One line", "Our example README"):
                    p.js(click % json.dumps(label))
                    time.sleep(1.2)
            if sid == "deployment":
                p.js(click % json.dumps("Check it now"))
                p.wait_for("/Running|Not answering|Error/.test(document.querySelector('.plain-card').innerText)"
                           " && !/Asking Render/.test(document.body.innerText)", timeout=240)
            if sid == "auditing":
                p.js("document.querySelector('button.event-row').click()")
            time.sleep(0.8)
            p.js("window.scrollTo(0, 0)")
            p.shot(f"{4 + i:02d}_cc_{sid}")
        p.section(base, "auditing")
        p.js(click % json.dumps("Record checks (ALCOA+)"))
        p.wait_for("!!document.querySelector('.question')")
        p.js("document.querySelectorAll('.question button.link')[3].click()")
        time.sleep(0.6)
        p.shot("19_cc_auditing_record_checks")

        # ---------------------------------------------------------------- mobile
        p.viewport(390, 844, mobile=True)
        p.go(base + "/ui/#/analyze", "!!document.querySelector('#readme')")
        p.shot("20_mobile_analyzer", full=False)
        p.sign_in(base, token, "problem")
        p.shot("21_mobile_control_centre", full=False)
        p.viewport(1440)

        # ---------------------------------------------------------------- rollback demo
        demo = os.environ.get("DEMO_URL")
        if demo:
            p.sign_in(demo, os.environ["DEMO_AUDITOR_TOKEN"], "rollback")
            p.js("document.querySelector('.notice:not(.demo)') && document.querySelectorAll('.notice')[1].scrollIntoView({block: 'center'})")
            p.shot("22_demo_rollback_auditor", full=False)
            p.sign_in(demo, os.environ["DEMO_ADMIN_TOKEN"], "rollback")
            p.shot("23_demo_rollback_before")
            p.js("document.querySelector('#rb-reason').scrollIntoView({block: 'center'})")
            p.js("""(() => { const t = document.querySelector('#rb-reason');
              const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
              set.call(t, 'DEMO: version 2 gives unexpected scores; roll back to version 1');
              t.dispatchEvent(new Event('input', {bubbles: true})); })()""")
            p.js("[...document.querySelectorAll('button')].find(b => /Run the dry run/.test(b.textContent)).click()")
            p.wait_for("/Safe to roll back/.test(document.body.innerText)", timeout=60)
            time.sleep(1)
            p.shot("24_demo_dry_run_smoke_test", full=False)
            p.js("window.confirm = () => true; [...document.querySelectorAll('button')]"
                 ".find(b => /^Roll back to version/.test(b.textContent.trim())).click()")
            p.wait_for("/Verified/.test(document.body.innerText) && /Record number/.test(document.body.innerText)", timeout=90)
            time.sleep(1.5)
            p.js("[...document.querySelectorAll('.step-t')].find(x => /Verification/.test(x.textContent)).scrollIntoView({block: 'start'})")
            p.shot("25_demo_verified_audit_entry", full=False)
            p.js("document.querySelectorAll('details.more').forEach(d => { if (/lifecycle/.test(d.innerText)) d.open = true; })")
            p.js("window.scrollTo(0, 0)")
            time.sleep(0.8)
            p.shot("26_demo_rollback_after")
            p.section(demo, "auditing")
            p.shot("27_demo_auditing")
    finally:
        chrome.terminate()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
