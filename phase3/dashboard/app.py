"""Streamlit ML-monitoring dashboard for the README Quality Analyzer (Phase 3).

Shows NannyML results, the prediction log, feedback, SHAP and the audit trail.
Every number is tagged MEASURED, ESTIMATED or UNAVAILABLE. Nothing is generated to fill
empty pages.

Run (project root):
    .venv-monitoring/bin/streamlit run phase3/dashboard/app.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import json  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from phase3.dashboard import data  # noqa: E402

st.set_page_config(page_title="README Quality Analyzer - ML monitoring", layout="wide")

BADGE = {data.MEASURED: ":green-background[MEASURED]",
         data.ESTIMATED: ":orange-background[ESTIMATED]",
         data.SIMULATED: ":violet-background[SIMULATED]",
         data.UNAVAILABLE: ":gray-background[UNAVAILABLE]"}


def badge(kind):
    return BADGE.get(kind, kind)


st.title("README Quality Analyzer: ML monitoring")
st.caption("Model A (TF-IDF + structure features; Logistic Regression classifier, LightGBM "
           "regressor). Threshold 61, borderline band 56-66. "
           f"{badge(data.MEASURED)} = computed from real data/labels · "
           f"{badge(data.ESTIMATED)} = NannyML estimate without labels · "
           f"{badge(data.SIMULATED)} = synthetic data / simulated labels (not production "
           f"evidence) · {badge(data.UNAVAILABLE)} = not enough data")

runs = data.list_runs()
page = st.sidebar.radio("Page", ["Overview", "Data drift", "Prediction distribution",
                                 "Performance", "Explainability (SHAP)",
                                 "Drift experiment (SIMULATED)", "History & audit"])
if not st.sidebar.checkbox("Include SIMULATED experiment runs", value=True):
    runs = [r for r in runs if not r["_simulated"]]
run = None
if runs:
    labels = [f"{'[SIMULATED] ' if r['_simulated'] else ''}{r['created_at'][:19]}  ·  "
              f"{r['run_label']}  ·  {r['status']}" for r in runs]
    idx = st.sidebar.selectbox("Monitoring run", range(len(runs)),
                               format_func=lambda i: labels[i])
    run = runs[idx]
    results = data.load_results(run)
else:
    results = pd.DataFrame()


def run_banner():
    if run is None:
        st.info("No NannyML monitoring run yet. Run "
                "`.venv-monitoring/bin/python -m phase3.monitoring.nannyml_job production`.")
        return False
    text = data.run_label_text(run["run_label"])
    if run["_simulated"]:
        st.error(f"{badge(data.SIMULATED)} {text}")
    else:
        (st.success if run["run_label"] == "production" else st.warning)(text)
    st.caption(f"Run {run['run_id'][:8]} · model {run.get('model_version')} · reference "
               f"{run['n_reference']} rows · analysis {run['n_analysis']} rows · chunk size "
               f"{run['chunk_size']} · labels: {run.get('label_source')}")
    if run["status"] != "completed":
        st.error(run.get("message", run["status"]))
        return False
    return True


# ---------------------------------------------------------------- pages
if page == "Overview":
    c1, c2, c3 = st.columns(3)
    log = data.prediction_log_summary()
    with c1:
        st.subheader("Production predictions")
        st.caption("Only traffic_type=production. Test and synthetic-experiment traffic "
                   "is stored with its own traffic type and never counted here.")
        if log:
            st.metric("Logged requests", log["n"])
            st.write(log["by_status"])
            st.caption(f"{log['first'][:19]} → {log['last'][:19]}")
        else:
            st.write(badge(data.UNAVAILABLE), "No production predictions logged yet.")
    with c2:
        st.subheader("Model version")
        if log:
            st.write(log["by_model_version"])
        ref = data.reference_meta()
        if ref:
            st.caption(f"Reference: {ref['n_rows']} READMEs from {', '.join(ref['splits'])} "
                       f"(labels: {ref['label_source']})")
            st.json(ref["models_md5"], expanded=False)
    with c3:
        st.subheader("Feedback")
        fb = data.feedback_summary()
        if fb:
            st.metric("Feedback records", fb["n"])
            st.dataframe(fb["by_status_and_source"], hide_index=True)
        else:
            st.write(badge(data.UNAVAILABLE), "No feedback yet: actual production "
                     "performance cannot be measured.")
    st.subheader("Warnings and alerts")
    if run_banner():
        for m in data.alerts(run, results):
            st.write("•", m)

elif page == "Data drift":
    if run_banner():
        st.markdown(f"{badge(data.MEASURED)} Univariate drift per monitored feature and chunk "
                    "(KS statistic for counts, chi2 for yes/no features). An alert means the "
                    "chunk's distribution differs from the reference beyond the threshold.")
        uni = data.drift_table(results)
        feats = run["feature_columns"]
        uni_f = uni[uni.column.isin(feats)]
        pivot = uni_f.pivot_table(index="column", columns="chunk_index", values="alert",
                                  aggfunc="max").astype(int)
        st.dataframe(pivot.style.background_gradient(cmap="Reds", vmin=0, vmax=1),
                     width="stretch")
        col = st.selectbox("Feature", feats)
        sel = uni_f[uni_f.column == col]
        for method, g in sel.groupby("method"):
            st.caption(f"{col} · {method}")
            st.line_chart(g.set_index("chunk_index")[["value", "upper_threshold"]])
        st.markdown(f"{badge(data.MEASURED)} Multivariate drift (PCA reconstruction error)")
        mv = data.drift_table(results, "multivariate_drift")
        if len(mv):
            st.line_chart(mv.set_index("chunk_index")[["value", "upper_threshold"]])
            st.dataframe(mv, hide_index=True)

elif page == "Prediction distribution":
    if run_banner():
        st.markdown(f"{badge(data.MEASURED)} Drift of the model OUTPUTS against the reference "
                    "(probability of 'good', score, predicted class).")
        uni = data.drift_table(results)
        pred = uni[uni.column.isin(["prob_good", "score", "y_pred"])]
        st.dataframe(pred, hide_index=True, width="stretch")
    log = data.prediction_log_summary()
    st.subheader("Logged production scores")
    if log and len(log["scores"]):
        st.bar_chart(pd.cut(log["scores"], bins=range(0, 101, 10)).value_counts().sort_index()
                     .rename(lambda i: str(i)))
        st.write(log["by_label"])
        st.line_chart(log["per_day"])
    else:
        st.write(badge(data.UNAVAILABLE), "No production predictions logged yet.")

elif page == "Performance":
    if run_banner():
        st.markdown(f"### {badge(data.ESTIMATED)} Estimated performance (no labels needed)")
        st.caption("CBPE estimates the classifier's metrics from its probabilities; DLE "
                   "estimates the regressor's error from the structure features. These are "
                   "estimates, not measurements. 'realized' appears only where labels exist.")
        for comp, title in (("estimated_performance_classifier", "Classifier (CBPE)"),
                            ("estimated_performance_regressor", "Regressor (DLE)")):
            t = data.performance_table(results, comp)
            if len(t):
                st.markdown(f"**{title}**")
                for metric, g in t.groupby("metric"):
                    cols = [c for c in ["value", "realized", "lower_threshold",
                                        "upper_threshold"] if g[c].notna().any()]
                    st.caption(metric)
                    st.line_chart(g[g.period == "analysis"].set_index("chunk_index")[cols])
                st.dataframe(t, hide_index=True, width="stretch")
        kind, act = data.actual_performance_status(run)
        st.markdown(f"### {badge(kind)} Actual performance")
        if kind == data.SIMULATED:
            st.caption("Computed against SIMULATED labels (synthetic_simulated, rubric "
                       "'original-pattern-v1'). Real arithmetic, but not human-validated and "
                       "not evidence of real-world performance.")
        if kind in (data.MEASURED, data.SIMULATED):
            st.caption(f"Labels: {run.get('label_source')}")
            st.json(act)
            for comp in ("actual_performance_classifier", "actual_performance_regressor"):
                t = data.performance_table(results, comp)
                if len(t):
                    st.dataframe(t, hide_index=True, width="stretch")
        else:
            st.write(act)

elif page == "Explainability (SHAP)":
    sh = data.shap_global()
    if not sh:
        st.info("No SHAP results yet. Run (main venv): "
                "`python -m phase3.explain.shap_explainer global --split val`")
    else:
        s = sh["summary"]
        st.caption(f"Global importance = mean |SHAP value| over {s['n_rows']} READMEs of the "
                   f"'{s['split']}' split. SHAP explains the model, not README quality.")
        for task, info in s["tasks"].items():
            st.subheader(f"{task.title()} ({info['unit']})")
            st.write("Share of total importance:", info["group_share_of_mean_abs_shap"])
            if task in sh["images"]:
                st.image(sh["images"][task])
            if task in sh["tables"]:
                st.dataframe(sh["tables"][task].head(30), hide_index=True)

elif page == "Drift experiment (SIMULATED)":
    exps = data.list_experiments()
    if not exps:
        st.info("No drift experiment yet. See phase3/pipeline/drift_experiment.py.")
    else:
        name = st.selectbox("Experiment", exps)
        exp = data.load_experiment(name)
        st.error(f"{badge(data.SIMULATED)} Everything on this page comes from the SYNTHETIC "
                 "production dataset. Labels are simulated (rubric 'original-pattern-v1', "
                 "which copies the original score's length/structure pattern). Data drift, "
                 "prediction drift, simulated actual performance and NannyML estimates are "
                 "shown separately. Nothing here is production evidence.")
        md = data.dataset_summary_markdown()
        if md:
            with st.expander("Dataset summary (counts, labels, lengths, features)"):
                st.markdown(md)
        ov = data.experiment_overview(exp)
        order = ["phase1", "normal", "normal_half"]
        refs = sorted(ov.reference.unique(), key=lambda r: order.index(r) if r in order else 9) \
            if len(ov) else []
        ref_text = {"phase1": "Phase 1 val+test (real READMEs, original labels)",
                    "normal": "synthetic NORMAL data (isolates the injected drift)",
                    "normal_half": "first half of synthetic normal (no-drift control)"}
        ref = st.radio("Reference", refs, format_func=lambda r: ref_text.get(r, r), horizontal=True)
        part = ov[ov.reference == ref].set_index("group")
        meta = exp["analysis"]["references"][ref]
        st.caption(f"Reference: {meta['reference_rows']} rows · labels: {meta['reference_label_source']}")
        st.subheader("1. Data drift (inputs)")
        st.dataframe(part[[c for c in part.columns if "shifted" in c or "NannyML" in c]], width="stretch")
        grp = st.selectbox("Feature shift details for group", list(part.index))
        from phase3.dashboard.data import EXP_DIR
        fs_path = EXP_DIR / name / f"feature_shift_{ref}_{grp}.csv"
        if fs_path.exists():
            st.dataframe(pd.read_csv(fs_path).round(4), hide_index=True, width="stretch")
        st.subheader("2. Prediction drift (Model A outputs)")
        shares = pd.DataFrame({"reference": meta["reference_prediction_shares"]}).T
        st.dataframe(pd.concat([shares.rename(columns={"share_good_classifier": "predicted good share [MEASURED]",
                                                       "mean_score": "mean predicted score [MEASURED]"})
                                [["predicted good share [MEASURED]", "mean predicted score [MEASURED]"]],
                                part[["predicted good share [MEASURED]", "mean predicted score [MEASURED]",
                                      "prediction columns alerting [MEASURED]"]]]), width="stretch")
        st.bar_chart(part["predicted good share [MEASURED]"])
        st.subheader("3. Performance: simulated actual vs NannyML estimate")
        st.caption(f"{badge(data.SIMULATED)} = against simulated labels · {badge(data.ESTIMATED)} "
                   "= NannyML CBPE/DLE without labels. Classification and regression are separate.")
        cls_cols = ["accuracy [SIMULATED]", "accuracy [ESTIMATED, CBPE]", "F1 good [SIMULATED]",
                    "F1 good [ESTIMATED, CBPE]", "macro-F1 [SIMULATED]"]
        reg_cols = ["MAE [SIMULATED]", "MAE [ESTIMATED, DLE]", "RMSE [SIMULATED]"]
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Classifier**")
            st.dataframe(part[cls_cols].round(3), width="stretch")
            st.bar_chart(part[["F1 good [SIMULATED]", "F1 good [ESTIMATED, CBPE]"]], stack=False)
        with c2:
            st.markdown("**Regressor**")
            st.dataframe(part[reg_cols].round(2), width="stretch")
            st.bar_chart(part[["MAE [SIMULATED]", "MAE [ESTIMATED, DLE]"]], stack=False)
        ra = meta.get("reference_actual_performance") or {}
        st.caption("Reference performance on its own labels: "
                   f"{json.dumps({k: round(v, 3) for k, v in (ra.get('classification') or {}).items() if isinstance(v, float)})} "
                   f"{json.dumps({k: round(v, 2) for k, v in (ra.get('regression') or {}).items() if isinstance(v, float)})}")
        st.subheader("4. Retraining-trigger evaluation (SIMULATED, thresholds not validated)")
        tdf, cool = data.experiment_triggers(exp)
        if len(tdf):
            st.dataframe(tdf, hide_index=True, width="stretch")
            if cool:
                st.caption(f"Cooldown check (run {cool['group']}, simulated clock):")
                st.dataframe(pd.DataFrame(cool["sequence"]).astype(str), hide_index=True)
        else:
            st.write(badge(data.UNAVAILABLE), "Triggers not evaluated for this experiment.")
        st.subheader("5. SHAP on synthetic READMEs")
        sh = exp.get("shap")
        if sh:
            st.caption(sh["note"])
            gs = pd.DataFrame({g: {"classifier: structure share": v["classifier"]["group_share"].get("structure"),
                                   "regressor: structure share": v["regressor"]["group_share"].get("structure")}
                               for g, v in sh["global_by_group"].items()}).T
            st.dataframe(gs.round(3), width="stretch")
            g = st.selectbox("Examples for group", list(sh["examples"]))
            for ex in sh["examples"][g]:
                with st.expander(f"{ex['sample_id']} · {ex['why_selected']} · simulated {ex['simulated_label']} "
                                 f"({ex['simulated_score']}) · predicted {ex['predicted_label']} "
                                 f"(P(good) {ex['prob_good']}, score {ex['predicted_score']})"):
                    st.write(ex["plain_language_summary"])
                    st.json({k: ex[k] for k in ("classifier_top_towards_good", "classifier_top_towards_bad",
                                                "regressor_top_raising", "regressor_top_lowering")},
                            expanded=False)
        else:
            st.write(badge(data.UNAVAILABLE), "No SHAP results for this experiment.")

else:
    st.subheader("Monitoring history")
    hist = data.monitoring_history()
    if len(hist):
        st.dataframe(hist, hide_index=True, width="stretch")
    else:
        st.write(badge(data.UNAVAILABLE), "No monitoring runs recorded.")
    st.subheader("Audit trail")
    aud = data.audit_log()
    if len(aud):
        st.dataframe(aud.astype(str), hide_index=True, width="stretch")
    else:
        st.write("No audit events yet.")
