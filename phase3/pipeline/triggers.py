"""Retraining-trigger evaluation (prepared; thresholds NOT yet validated).

Reads the latest completed PRODUCTION NannyML run and the validated feedback, applies the
configurable thresholds in phase3.yaml (triggers:), and records the decision and its
reasons in the audit trail. A trigger only RECOMMENDS retraining; with --execute it runs
the retraining pipeline, which produces a candidate that still needs human review.
Nothing is ever promoted from here.

Guards against unnecessary retraining
  * cooldown_days since the last trigger or training run
  * at least min_new_eligible_samples new human-validated samples with text since the
    last training run (without new data, retraining would reproduce the same model)

The thresholds are provisional: they have not been checked against real drifted data
(the drift dataset has not arrived) and must not be presented as reliable until they are.

    python -m phase3.pipeline.triggers [--execute]
"""
import argparse
import json
from datetime import datetime, timedelta, timezone

import pandas as pd

from phase3.core.audit import record_event
from phase3.core.settings import PROJECT_ROOT, load_config
from phase3.core.storage import Store


def latest_production_run(store):
    runs = [r for r in store.query_monitoring_runs("production") if r["status"] == "completed"]
    return runs[-1] if runs else None


def baseline_metrics():
    m = json.loads((PROJECT_ROOT / "reports" / "test_metrics.json").read_text())
    return {"macro_f1": m["classification"]["f1_macro"], "mae": m["regression"]["mae"]}


def feedback_actuals(store):
    """Actual metrics from human-validated feedback joined to the original predictions."""
    from sklearn.metrics import f1_score, mean_absolute_error
    fb = [f for f in store.get_feedback(validation_status="validated",
                                        label_source="human_validated")]
    rows = []
    for f in fb:
        p = store.get_prediction(f["prediction_id"])
        if p:
            rows.append({"y_true": f["actual_label"], "y_true_score": f["actual_score"],
                         "y_pred": p["classifier_label"], "score": p["score"]})
    df = pd.DataFrame(rows)
    out = {"n_labels": int(len(df))}
    if len(df) and df.y_true.notna().any():
        lab = df.dropna(subset=["y_true"])
        out["macro_f1"] = float(f1_score(lab.y_true, lab.y_pred, average="macro",
                                         zero_division=0))
    if len(df) and df.y_true_score.notna().any():
        sc = df.dropna(subset=["y_true_score"])
        out["mae"] = float(mean_absolute_error(sc.y_true_score, sc.score))
    return out


def _ts(value):
    t = pd.Timestamp(value)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _last_event_time(store, types, only_triggered=False):
    times = []
    for e in store.query_audit(event_type=types):
        if only_triggered and e["event_type"] == "retrain_trigger_evaluated" and \
                not (e["details"] or {}).get("triggered"):
            continue
        times.append(_ts(e["created_at"]))
    return max(times) if times else None


def new_eligible_samples(store, since):
    """Validated human feedback with consented text, validated after `since`."""
    rows = [f for f in store.get_feedback(validation_status="validated",
                                          label_source="human_validated")
            if f["readme_text"] and f["consent_to_store_text"]]
    if since is None:
        return len(rows)
    return sum(1 for f in rows if _ts(f["validated_at"] or f["created_at"]) > since)


def evaluate(store=None, now=None, cfg=None):
    store = store or Store()
    cfg = cfg or load_config()["triggers"]
    now = now or datetime.now(timezone.utc)
    reasons, checks = [], {}
    run = latest_production_run(store)
    if run is None:
        checks["monitoring"] = "no completed production monitoring run"
    else:
        s = run["summary"] or {}
        checks["monitoring_run"] = run["run_id"]
        drifted = (s.get("univariate_drift") or {}).get("features_alerting_latest_chunk", [])
        checks["drifted_features_latest_chunk"] = drifted
        if len(drifted) >= cfg["min_drifted_features"]:
            reasons.append(f"input drift: {len(drifted)} features alert in the latest chunk "
                           f"(>= {cfg['min_drifted_features']})")
        mv = (s.get("multivariate_drift") or {}).get("reconstruction_error") or {}
        if cfg.get("use_multivariate_alert") and mv.get("latest_chunk_alert"):
            reasons.append("multivariate drift alert in the latest chunk")
        f1 = (s.get("estimated_performance_classifier") or {}).get("f1") or {}
        if f1.get("reference_mean") is not None and f1.get("latest_chunk") is not None:
            drop = f1["reference_mean"] - f1["latest_chunk"]
            checks["estimated_f1_drop"] = drop
            if drop > cfg["max_estimated_f1_drop"]:
                reasons.append(f"ESTIMATED f1 dropped by {drop:.3f} "
                               f"(> {cfg['max_estimated_f1_drop']})")
        mae = (s.get("estimated_performance_regressor") or {}).get("mae") or {}
        if mae.get("reference_mean") is not None and mae.get("latest_chunk") is not None:
            inc = mae["latest_chunk"] - mae["reference_mean"]
            checks["estimated_mae_increase"] = inc
            if inc > cfg["max_estimated_mae_increase"]:
                reasons.append(f"ESTIMATED MAE rose by {inc:.2f} "
                               f"(> {cfg['max_estimated_mae_increase']})")
    act = feedback_actuals(store)
    checks["actual_from_feedback"] = act
    if act["n_labels"] >= cfg["min_validated_labels"]:
        base = baseline_metrics()
        if "macro_f1" in act and base["macro_f1"] - act["macro_f1"] > cfg["max_actual_macro_f1_drop"]:
            reasons.append(f"ACTUAL macro-F1 {act['macro_f1']:.3f} vs baseline "
                           f"{base['macro_f1']:.4f} on {act['n_labels']} validated labels")
        if "mae" in act and act["mae"] - base["mae"] > cfg["max_actual_mae_increase"]:
            reasons.append(f"ACTUAL MAE {act['mae']:.2f} vs baseline {base['mae']:.4f}")
    else:
        checks["actual_performance"] = (f"not evaluated: {act['n_labels']} validated labels "
                                        f"< {cfg['min_validated_labels']}")

    blocked = []
    last = _last_event_time(store, ["retrain_trigger_evaluated", "training_run"],
                            only_triggered=True)
    if last is not None and _ts(now) - last < timedelta(days=cfg["cooldown_days"]):
        blocked.append(f"cooldown: last trigger/training at {last} (< {cfg['cooldown_days']} days)")
    last_train = _last_event_time(store, ["training_run"])
    n_new = new_eligible_samples(store, last_train)
    checks["new_eligible_samples"] = n_new
    if n_new < cfg["min_new_eligible_samples"]:
        blocked.append(f"only {n_new} new eligible validated samples "
                       f"(< {cfg['min_new_eligible_samples']}); retraining would not add data")
    decision = {"triggered": bool(reasons), "retrain_recommended": bool(reasons) and not blocked,
                "reasons": reasons, "blocked_by": blocked if reasons else [],
                "checks": checks, "thresholds": cfg, "validated_thresholds": False,
                "evaluated_at": now.isoformat()}
    return decision


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--execute", action="store_true",
                    help="run the retraining pipeline if retraining is recommended")
    args = ap.parse_args(argv)
    store = Store()
    d = evaluate(store)
    eid = record_event("retrain_trigger_evaluated", "trigger_job", store=store, details=d)
    print(json.dumps(d, indent=2, default=str))
    if args.execute and d["retrain_recommended"]:
        from phase3.pipeline import retrain
        res = retrain.run(purpose="triggered", trigger_event_id=eid, store=store)
        print(f"candidate {res['candidate_id']} created (pending human review)")


if __name__ == "__main__":
    main()
