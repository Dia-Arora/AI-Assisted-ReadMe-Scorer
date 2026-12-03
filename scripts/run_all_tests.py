"""Run every test suite the CI runs and record the counts in reports/latest_test_run.json.

    source .venv/bin/activate
    python scripts/run_all_tests.py

The MLOps Control Centre (section 05, "Tests") shows the recorded file. Only counts, the
commit and timestamps are written: no test output, paths of temporary files or secrets.
Exit code is non-zero when any suite fails.
"""
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "latest_test_run.json"
SUITES = [("Phase 1 (tests/)", "tests"),
          ("Phase 2 (phase2/tests)", "phase2/tests"),
          ("Phase 2 API (phase2/app/backend/tests)", "phase2/app/backend/tests"),
          ("Phase 3 (phase3/tests)", "phase3/tests")]


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def counts(xml_path):
    root = ET.parse(xml_path).getroot()
    c = {"passed": 0, "failed": 0, "skipped": 0, "xfailed": 0, "errors": 0}
    for case in root.iter("testcase"):
        kids = {k.tag: k for k in case}
        if "failure" in kids:
            c["failed"] += 1
        elif "error" in kids:
            c["errors"] += 1
        elif "skipped" in kids:
            msg = (kids["skipped"].get("type") or "") + (kids["skipped"].get("message") or "")
            c["xfailed" if "xfail" in msg.lower() else "skipped"] += 1
        else:
            c["passed"] += 1
    return c


def main():
    started = datetime.now(timezone.utc)
    suites, ok = [], True
    with tempfile.TemporaryDirectory() as tmp:
        for name, path in SUITES:
            xml = Path(tmp) / "r.xml"
            t0 = datetime.now(timezone.utc)
            print(f"== {name}", flush=True)
            r = subprocess.run([sys.executable, "-m", "pytest", path, "-q", "-p", "no:cacheprovider",
                                f"--junitxml={xml}"], cwd=ROOT)
            c = counts(xml) if xml.exists() else {"passed": 0, "failed": 0, "skipped": 0,
                                                    "xfailed": 0, "errors": 1}
            ok &= r.returncode == 0
            suites.append({"suite": name, "path": path, **c, "exit_code": r.returncode,
                           "seconds": round((datetime.now(timezone.utc) - t0).total_seconds(), 1)})
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    rec = {"started_at": started.isoformat(timespec="seconds"),
           "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "code_version": (git("rev-parse", "--short", "HEAD") or "unknown") + ("+dirty" if dirty else ""),
           "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
           "python": sys.version.split()[0], "all_passed": ok, "suites": suites,
           "note": "Phase 3 NannyML tests (test_monitoring_env.py) run separately in "
                   ".venv-monitoring and are not included."}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=2) + "\n")
    for s in suites:
        print(f"{s['suite']:42s} passed {s['passed']:4d}  failed {s['failed']}  "
              f"skipped {s['skipped']}  xfailed {s['xfailed']}  errors {s['errors']}")
    print("wrote", OUT.relative_to(ROOT))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
