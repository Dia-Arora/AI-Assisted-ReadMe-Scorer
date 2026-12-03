"""Send the synthetic READMEs to a running API instance (SIMULATED traffic for Grafana).

Run the API as a SEPARATE instance that is tagged as synthetic traffic and writes to its
own database, so nothing mixes with production records or production metrics:

    PHASE3_TRAFFIC_TYPE=synthetic_experiment \
    PHASE3_DB_URL=sqlite:///phase3/outputs/experiments/synthetic_v1/api_traffic.db \
    uvicorn main:app --app-dir phase2/app/backend --port 8011

then (MAIN venv):

    python -m phase3.synthetic.send_traffic --base-url http://127.0.0.1:8011

Order: the normal READMEs first, then the drifted ones (time order of the dataset), so the
Grafana score distribution changes half-way. About 5 % of requests are deliberately
invalid (empty text, unsupported or empty file) to show client errors. Nothing is sent
to any other host.
"""
import argparse
import json
import random
import time

import httpx

from phase3.pipeline.dataset_interface import load_dataset


def invalid_request(client, base, rng):
    kind = rng.choice(["empty_text", "unsupported_file", "empty_file"])
    if kind == "empty_text":
        r = client.post(f"{base}/predict", json={"text": "   "})
    elif kind == "unsupported_file":
        r = client.post(f"{base}/predict/file", files={"file": ("logo.png", b"\x89PNG....", "image/png")})
    else:
        r = client.post(f"{base}/predict/file", files={"file": ("README.md", b"", "text/markdown")})
    return kind, r.status_code


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--base-url", default="http://127.0.0.1:8011")
    ap.add_argument("--rate", type=float, default=3.0, help="requests per second")
    ap.add_argument("--invalid-share", type=float, default=0.05)
    ap.add_argument("--limit", type=int, help="send only the first N READMEs")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)
    if not args.base_url.startswith(("http://127.0.0.1", "http://localhost")):
        raise SystemExit("refusing to send synthetic traffic to a non-local API")
    df = load_dataset().frame.sort_values("timestamp")
    if args.limit:
        df = df.head(args.limit)
    rng = random.Random(args.seed)
    stats = {"sent": 0, "by_status": {}, "invalid_by_kind": {}, "by_scenario": {}}
    with httpx.Client(timeout=30) as client:
        h = client.get(f"{args.base_url}/health").json()
        if not h.get("models_loaded"):
            raise SystemExit(f"API not ready: {h}")
        for _, row in df.iterrows():
            t0 = time.time()
            if rng.random() < args.invalid_share:
                kind, code = invalid_request(client, args.base_url, rng)
                stats["invalid_by_kind"][kind] = stats["invalid_by_kind"].get(kind, 0) + 1
            else:
                if rng.random() < 0.2:      # some uploads, most JSON
                    r = client.post(f"{args.base_url}/predict/file",
                                    files={"file": ("README.md", row.readme_text.encode(), "text/markdown")})
                else:
                    r = client.post(f"{args.base_url}/predict", json={"text": row.readme_text})
                code = r.status_code
                stats["by_scenario"][row.scenario] = stats["by_scenario"].get(row.scenario, 0) + 1
            stats["sent"] += 1
            stats["by_status"][str(code)] = stats["by_status"].get(str(code), 0) + 1
            time.sleep(max(0.0, 1 / args.rate - (time.time() - t0)))
    print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    main()
