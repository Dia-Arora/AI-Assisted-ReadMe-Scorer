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


def evaluate(store=None, now=None, cfg=None, run=None, actuals=None, actual_kind="ACTUAL"):
    """Apply the trigger rules.

    By default: the latest completed PRODUCTION monitoring run and human-validated feedback.
    `run` / `actuals` let the drift experiment evaluate the SAME rules on an experiment run
    and on simulated labels (actual_kind="SIMULATED actual"); that never changes production.
    """
    store = store or Store()
    cfg = cfg or load_config()["triggers"]
    now = now or datetime.now(timezone.utc)
    reasons, checks = [], {}
    run = run if run is not None else latest_production_run(store)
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
    act = actuals if actuals is not None else feedback_actuals(store)
    checks["actual_from_feedback" if actuals is None else "actual_from_simulated_labels"] = act
    if act["n_labels"] >= cfg["min_validated_labels"]:
        base = baseline_metrics()
        checks["actual_baseline"] = base
        if "macro_f1" in act and base["macro_f1"] - act["macro_f1"] > cfg["max_actual_macro_f1_drop"]:
            reasons.append(f"{actual_kind} macro-F1 {act['macro_f1']:.3f} vs baseline "
                           f"{base['macro_f1']:.4f} on {act['n_labels']} labels")
        if "mae" in act and act["mae"] - base["mae"] > cfg["max_actual_mae_increase"]:
            reasons.append(f"{actual_kind} MAE {act['mae']:.2f} vs baseline {base['mae']:.4f}")
    else:
        checks["actual_performance"] = (f"not evaluated: {act['n_labels']} labels "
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


def evaluate_experiment(name, group, store, now=None, cfg=None):
    """Trigger rules on one drift-experiment run (SIMULATED labels).

    Records the decision as "retrain_trigger_simulated" in `store`, which should be the
    experiment's own database, so it never affects the production cooldown. Synthetic
    labels are never eligible training data, so `new_eligible_samples` stays 0.
    """
    from pathlib import Path
    from phase3.core.settings import OUTPUTS_DIR
    from phase3.pipeline.drift_experiment import actual_performance
    d = OUTPUTS_DIR / "experiments" / name
    runs = json.loads((d / "monitoring_runs.json").read_text())
    meta = json.loads((Path(runs[group]) / "run.json").read_text())
    scored = pd.read_csv(d / "scored.csv")
    part = scored if group.endswith("timeline") else scored[
        scored.scenario.eq(group.split("->")[1].split(".")[0])]
    if "." in group:
        part = part[part.drift_type == group.split(".", 1)[1]]
    ap = actual_performance(part, "synthetic_simulated") or {}
    actuals = {"n_labels": int(ap.get("n_labelled", 0)), "macro_f1": ap.get("macro_f1"),
               "mae": ap.get("mae"), "label_source": "synthetic_simulated"}
    actuals = {k: v for k, v in actuals.items() if v is not None}
    d_ = evaluate(store, now=now, cfg=cfg, run={"run_id": meta["run_id"],
                                                "summary": meta.get("components")},
                  actuals=actuals, actual_kind="SIMULATED actual")
    d_["experiment"] = {"name": name, "group": group, "run_label": meta["run_label"],
                        "labels": "synthetic_simulated (not human-validated)"}
    eid = record_event("retrain_trigger_simulated", "trigger_job", store=store,
                       run_id=meta["run_id"], record_ref=meta["run_id"], details=d_,
                       action=f"SIMULATED trigger check for experiment {name}/{group}: "
                              f"{'retraining recommended' if d_['triggered'] else 'no trigger'}")
    # A simulated trigger counts for the experiment's own cooldown (same rule, own store).
    if d_["triggered"]:
        record_event("retrain_trigger_evaluated", "trigger_job (experiment store)", store=store,
                     run_id=meta["run_id"], record_ref=eid, details={"triggered": True, "simulated": True,
                                                     "source_event": eid})
    return d_


def experiment_study(name, now=None):
    """Evaluate every experiment run, then check the cooldown with a simulated clock.

    Each run is evaluated in its own fresh in-memory store (independent decisions). The
    cooldown check replays one triggering run three times in one store: at T, T+1 day and
    T+cooldown_days+1. Results: phase3/outputs/experiments/<name>/trigger_results.json and
    the experiment's own database experiment.db (never the production store).
    """
    from phase3.core.settings import OUTPUTS_DIR
    d = OUTPUTS_DIR / "experiments" / name
    runs = json.loads((d / "monitoring_runs.json").read_text())
    now = now or datetime.now(timezone.utc)
    cfg = load_config()["triggers"]
    results = {}
    for group in runs:
        results[group] = evaluate_experiment(name, group, Store("sqlite:///:memory:"), now=now)
    first = next((g for g, r in results.items() if r["triggered"]), None)
    cooldown = None
    if first:
        db = d / "experiment.db"
        if db.exists():
            db.unlink()
        st = Store(f"sqlite:///{db}")
        seq = []
        for label, t in (("T", now), ("T+1 day", now + timedelta(days=1)),
                         (f"T+{cfg['cooldown_days'] + 1} days", now + timedelta(days=cfg["cooldown_days"] + 1))):
            r = evaluate_experiment(name, first, st, now=t)
            seq.append({"when": label, "triggered": r["triggered"],
                        "retrain_recommended": r["retrain_recommended"], "blocked_by": r["blocked_by"]})
        cooldown = {"group": first, "sequence": seq}
    out = {"experiment": name, "evaluated_at": now.isoformat(), "thresholds": cfg,
           "validated_thresholds": False, "labels": "synthetic_simulated",
           "runs": results, "cooldown_check": cooldown}
    (d / "trigger_results.json").write_text(json.dumps(out, indent=2, default=str))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--execute", action="store_true",
                    help="run the retraining pipeline if retraining is recommended")
    ap.add_argument("--experiment", help="evaluate a drift-experiment run instead (simulated)")
    ap.add_argument("--group", help="experiment run key, e.g. 'phase1->drifted'")
    args = ap.parse_args(argv)
    if args.experiment and not args.group:
        out = experiment_study(args.experiment)
        print(json.dumps({g: {k: r[k] for k in ("triggered", "retrain_recommended", "reasons",
                                                 "blocked_by")} for g, r in out["runs"].items()},
                         indent=2))
        print(json.dumps(out["cooldown_check"], indent=2))
        return
    if args.experiment:
        from phase3.core.settings import OUTPUTS_DIR
        db = OUTPUTS_DIR / "experiments" / args.experiment / "experiment.db"
        d = evaluate_experiment(args.experiment, args.group, Store(f"sqlite:///{db}"))
        print(json.dumps(d, indent=2, default=str))
        return
    store = Store()
    d = evaluate(store)
    eid = record_event("retrain_trigger_evaluated", "trigger_job", store=store, details=d,
                       action="Retraining trigger evaluated (recommendation only): "
                              + ("retraining recommended" if d.get("retrain_recommended")
                                 else "no retraining"))
    print(json.dumps(d, indent=2, default=str))
    if args.execute and d["retrain_recommended"]:
        from phase3.pipeline import retrain
        res = retrain.run(purpose="triggered", trigger_event_id=eid, store=store)
        print(f"candidate {res['candidate_id']} created (pending human review)")


if __name__ == "__main__":
    main()
