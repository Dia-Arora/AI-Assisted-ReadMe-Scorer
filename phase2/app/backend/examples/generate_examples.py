"""Write example request/response pairs by calling the real API in-process.

Every response file is produced by the running app (FastAPI TestClient), not typed by
hand. Inputs: the hand-written Phase 2 READMEs (phase2/src/samples.py), two validation
READMEs that show the borderline band and a classifier/regressor disagreement, and
invalid inputs.

Usage (project root, venv active):  python phase2/app/backend/examples/generate_examples.py
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402
import p2common  # noqa: E402  (path set up by service.py)
from samples import NEW_READMES  # noqa: E402

OUT = HERE


def main():
    val = p2common.load_split("val")
    cases = {
        "long_well_written": {"text": NEW_READMES["long_well_written"]["text"]},
        "good_val_readme": {"text": val["content"].iloc[19]},
        "bad_minimal_placeholder": {"text": NEW_READMES["minimal_placeholder"]["text"]},
        "short_but_well_written": {"text": NEW_READMES["short_but_well_written"]["text"]},
        "non_english": {"text": NEW_READMES["non_english_good"]["text"]},
        # validation READMEs chosen to show the borderline band and a disagreement
        "borderline_val_readme": {"text": val["content"].iloc[93]},
        "disagreement_val_readme": {"text": val["content"].iloc[89]},
        "error_empty": {"text": "   \n  "},
        "error_not_a_string": {"text": 12345},
        "error_missing_field": {"readme": "# wrong field name"},
        "error_too_large": {"text": "word " * 250_001},
    }
    index = []
    with TestClient(app) as client:
        for name, body in cases.items():
            r = client.post("/predict", json=body)
            req = body if name != "error_too_large" else {
                "text": "<'word ' repeated 250,001 times = 1,250,005 characters>"}
            (OUT / f"{name}.request.json").write_text(json.dumps(req, indent=2, ensure_ascii=False))
            (OUT / f"{name}.response.json").write_text(
                json.dumps({"http_status": r.status_code, "body": r.json()}, indent=2,
                           ensure_ascii=False))
            b = r.json()
            index.append({"case": name, "endpoint": "POST /predict", "http_status": r.status_code,
                          "status": b.get("status"), "score": b.get("score"),
                          "classifier": (b.get("classifier") or {}).get("label"),
                          "warnings": [w["code"] for w in b.get("warnings", [])],
                          "error": (b.get("error") or {}).get("code")})
        uploads = {
            "file_upload_readme_md": ("README.md",
                                      NEW_READMES["long_well_written"]["text"].encode()),
            "file_upload_wrong_type": ("logo.png", b"\x89PNG\r\n"),
            "file_upload_empty": ("README.md", b""),
            "file_upload_not_utf8": ("README.md", b"\xff\xfe\x00\x00 bad bytes"),
        }
        for name, (fname, data) in uploads.items():
            r = client.post("/predict/file", files={"file": (fname, data, "text/markdown")})
            (OUT / f"{name}.response.json").write_text(json.dumps(
                {"request": f"multipart file '{fname}' ({len(data)} bytes)",
                 "http_status": r.status_code, "body": r.json()}, indent=2, ensure_ascii=False))
            b = r.json()
            index.append({"case": name, "endpoint": "POST /predict/file",
                          "http_status": r.status_code, "status": b.get("status"),
                          "score": b.get("score"),
                          "classifier": (b.get("classifier") or {}).get("label"),
                          "warnings": [w["code"] for w in b.get("warnings", [])],
                          "error": (b.get("error") or {}).get("code")})
        for path in ("/", "/health"):
            r = client.get(path)
            (OUT / f"get_{path.strip('/') or 'root'}.response.json").write_text(
                json.dumps({"http_status": r.status_code, "body": r.json()}, indent=2))
    (OUT / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False))
    for row in index:
        print(row)


if __name__ == "__main__":
    main()
