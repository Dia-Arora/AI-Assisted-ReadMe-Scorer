"""Take screenshots of the real frontend talking to the real API (headless Chrome).

Needs: the backend running on http://127.0.0.1:8000, Google Chrome, websocket-client.
Inputs are the example request files in phase2/app/backend/examples/ (no fake results:
the page calls the API exactly as a user would).

    uv run --with websocket-client python phase2/app/frontend/screenshots/capture_screenshots.py
"""
import base64
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parents[1] / "backend" / "examples"
URL = "http://127.0.0.1:8000/ui/"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PORT = 9333
WIDTH = 900


class Page:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=60)
        self.i = 0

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

    def wait_for(self, expr, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(expr):
                return
            time.sleep(0.2)
        raise TimeoutError(expr)

    def load(self):
        self.call("Page.navigate", url=URL)
        self.wait_for("!!document.querySelector('textarea')")

    def set_text(self, text):
        self.js("""(() => { const t = document.querySelector('textarea');
          const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
          set.call(t, %s); t.dispatchEvent(new Event('input', {bubbles: true}));
          t.scrollTop = 0; })()""" % json.dumps(text))

    def analyse(self, wait_selector):
        self.js("document.querySelector('.btn.primary').click()")
        self.wait_for(f"!!document.querySelector('{wait_selector}')")
        time.sleep(0.3)

    def shot(self, name):
        h = self.js("document.documentElement.scrollHeight")
        self.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=int(h),
                  deviceScaleFactor=2, mobile=False)
        time.sleep(0.2)
        data = self.call("Page.captureScreenshot", format="png")["data"]
        (HERE / f"{name}.png").write_bytes(base64.b64decode(data))
        self.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=900,
                  deviceScaleFactor=2, mobile=False)
        print("saved", name)


def example_text(name):
    return json.loads((EXAMPLES / f"{name}.request.json").read_text())["text"]


def main():
    urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=5)   # backend must be up
    profile = tempfile.mkdtemp()
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}",
                               f"--user-data-dir={profile}", "--no-first-run",
                               "--hide-scrollbars", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                ws = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        p = Page(ws)
        p.call("Page.enable")
        p.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=900,
               deviceScaleFactor=2, mobile=False)

        p.load()
        p.shot("01_start")

        for i, (case, label) in enumerate([("good_val_readme", "02_result_good"),
                                           ("borderline_val_readme", "03_result_borderline"),
                                           ("disagreement_val_readme", "04_result_disagreement"),
                                           ("bad_minimal_placeholder", "05_result_bad")]):
            p.load()
            p.set_text(example_text(case))
            p.analyse(".result")
            p.shot(label)

        # server-side rejection: text over the 1,000,000-character limit
        p.load()
        p.js("""(() => { const t = document.querySelector('textarea');
          const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
          set.call(t, 'word '.repeat(250001)); t.dispatchEvent(new Event('input', {bubbles: true})); })()""")
        p.analyse(".alert.error")
        p.shot("06_error_too_large")

        # file upload of a README.md
        tmp = Path(profile) / "README.md"
        tmp.write_text(example_text("long_well_written"))
        doc = p.call("DOM.getDocument")
        node = p.call("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#file")
        p.call("DOM.setFileInputFiles", files=[str(tmp)], nodeId=node["nodeId"])
        p.wait_for("!!document.querySelector('.filename')")
        p.analyse(".result")
        p.shot("07_result_file_upload")
    finally:
        chrome.terminate()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
