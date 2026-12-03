/* Control Centre sections 06-10 and the model lifecycle page. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useEffect } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Panel, Stats, Table, Async, Source, Bars, KV, Markdown, Figure, Empty, DotCompare } = RQA;
  const OUTCOME = { success: "good", dry_run: "", rejected: "warn", denied: "bad", failed: "bad" };
  const outcomePill = (o) => (o ? html`<${RQA.Pill} kind=${OUTCOME[o]}>${fmt.words(o)}<//>` : "–");

  // ================================================================== 06 monitoring
  S.monitoring = function Monitoring({ meta }) {
    const q = RQA.useAdmin("/admin/monitoring");
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["live", "simulated", "estimated", "project_record"]}
        lede="Production monitoring of real API traffic, kept strictly apart from the Phase 3 drift experiment on synthetic data." />
      <div class="notice" style=${{ marginBottom: "24px" }}><strong>Two different things on this page.</strong>
        The upper part is <em>real</em>: logged API predictions, Prometheus metrics and monitoring runs of this server.
        The lower part is <span class="tag sim">Simulated</span> a drift experiment on 1,000 generated READMEs whose labels copy the
        original score's length-weighted pattern. Simulated results show how the monitoring <em>behaves</em>; they are not evidence of
        real-world performance.</div>
      <${Async} q=${q} what="Monitoring">${(d) => html`
        <${ProductionMonitoring} d=${d} />
        <${SimulatedExperiment} e=${d.experiment} />
        <${Tooling} d=${d} />`}<//>`;
  };

  function ProductionMonitoring({ d }) {
    const p = d.production_predictions || { n: 0 };
    const prom = d.prometheus || {};
    const series = (k) => (prom.series || {})[k] || [];
    const reqTotal = series("requests").reduce((a, s) => a + s.value, 0);
    const minRows = ((d.config || {}).monitoring || {}).min_analysis_rows;
    return html`
      <${Panel} title="Production traffic" source="live" sub="Prediction records with traffic type 'production' in this server's store">
        ${p.n === 0 ? html`<${Empty} title="No production predictions recorded yet">
            This store holds no real user traffic. ${Object.keys(d.non_production_predictions || {}).length
              ? "It does hold " + Object.entries(d.non_production_predictions).map(([k, v]) => `${v} ${k}`).join(", ") + " prediction(s), which are not production traffic."
              : ""} NannyML needs at least ${minRows || 80} production predictions before it will estimate drift or performance.<//>`
          : html`<${Stats} items=${[{ k: "Predictions", v: fmt.int(p.n) }, { k: "First", v: fmt.date(p.first), small: true }, { k: "Last", v: fmt.date(p.last), small: true },
              ...Object.entries(p.by_label || {}).map(([k, v]) => ({ k: "Label " + k, v: fmt.int(v) }))]} />
            <div class="grid-2"><div><div class="sub-h">Score distribution</div>
              <${Bars} digits=${0} items=${(p.score_histogram || []).map((b) => ({ label: `${b.from}–${b.to}`, value: b.n, hl: b.from >= 56 && b.to <= 66 }))} /></div>
              <div><div class="sub-h">By request status / model version</div><${KV} items=${[...Object.entries(p.by_status || {}), ...Object.entries(p.by_model_version || {})]} /></div></div>`}
      <//>
      <div class="grid-2">
        <${Panel} title="Monitoring runs" source="live" sub="monitoring_runs table: every NannyML run, labelled by kind">
          <${Table} max=${8} columns=${[{ label: "When", render: (r) => fmt.date(r.created_at) },
            { label: "Kind", render: (r) => r.kind === "simulated" ? html`<span class="tag sim">Simulated</span>` : r.kind === "production" ? html`<span class="tag live">Production</span>` : html`<span class="tag record">Baseline</span>` },
            { label: "Run", render: (r) => html`<span class="tiny">${r.run_label.replace("experiment:", "")}</span>` },
            { label: "Status", render: (r) => RQA.statusPill(r.status) }, { label: "Alerts", right: true, render: (r) => fmt.int(r.n_alerts) }]}
            rows=${d.monitoring_runs} empty="No monitoring run recorded." />
        <//>
        <${Panel} title="Prometheus metrics (this process)" source="live" sub="Counters since the API started; full series at /metrics">
          ${prom.available ? html`<${KV} items=${[
            ["HTTP requests", fmt.int(reqTotal)],
            ["Predictions by result", series("predictions").map((s) => `${s.labels.result} ${fmt.int(s.value)}`).join(" · ") || "none yet"],
            ["Model A loaded", series("models_loaded").map((s) => (s.value === 1 ? "yes" : "no")).join("") || "–"],
            ["Prediction store", series("store_available").map((s) => (s.value === 1 ? "available" : "unavailable")).join("") || "–"],
            ["Classifier/regressor disagreements", fmt.int(series("models_disagree").reduce((a, s) => a + s.value, 0))],
            ["Log write failures", fmt.int(series("log_failures").reduce((a, s) => a + s.value, 0))]]} />`
            : html`<${Empty}>${prom.why || "Metrics unavailable"}<//>`}
        <//>
      </div>
      ${d.baseline_run && html`<${Panel} title="Baseline validation run" source="project_record"
          sub="NannyML on Phase 1 held-out data (validation → test). Real labels, but not production traffic.">
        <p class="small">${d.baseline_run.notes}</p>
        <${KV} items=${[["Reference / analysis rows", `${d.baseline_run.n_reference} / ${d.baseline_run.n_analysis}`], ["Chunk size", d.baseline_run.chunk_size],
          ["Univariate drift alerts", fmt.int(((d.baseline_run.components || {}).univariate_drift || {}).n_alerts)],
          ["Features alerting", (((d.baseline_run.components || {}).univariate_drift || {}).features_alerting_any_chunk || []).join(", ") || "none"]]} />
        <p class="tiny muted" style=${{ marginTop: "10px", marginBottom: 0 }}>Alerts here appear on data from the same distribution, which is why the project uses a
          KS critical-value threshold (α = 0.01) instead of NannyML's default rule (see phase3/docs/NANNYML_COMPATIBILITY.md).</p>
      <//>`}`;
  }

  function SimulatedExperiment({ e }) {
    if (!e || !e.available) return html`<${Panel} title="Synthetic drift experiment" source="simulated"><${Empty}>${(e && e.why) || "Not available"}<//><//>`;
    const p1 = e.groups.filter((g) => g.reference === "phase1");
    const order = ["normal", "drifted", "drifted.content", "drifted.formatting", "drifted.length", "drifted.structure", "drifted.vocabulary", "timeline"];
    p1.sort((a, b) => order.indexOf(a.group) - order.indexOf(b.group));
    const ctrl = e.groups.find((g) => g.reference === "normal_half");
    const ref = (e.references.phase1 || {}).performance || {};
    return html`
      <div class="rule"><span class="eyebrow" style=${{ color: "var(--burgundy)" }}>Simulated experiment</span></div>
      <${Panel} title="Drift experiment on the synthetic dataset" source="simulated"
        sub=${`${(e.dataset || {}).name || e.name} · ${fmt.int((e.dataset || {}).n_rows)} generated READMEs · labels ${e.triggers.labels || "synthetic_simulated"}`}>
        <div class="notice sim" style=${{ marginBottom: "16px" }}><strong>SIMULATED.</strong> Generated READMEs and simulated labels. The reference is the
          Phase 1 validation + test data (${fmt.int((e.references.phase1 || {}).rows)} real READMEs; macro-F1 ${fmt.n((ref.classification || {}).macro_f1, 3)},
          MAE ${fmt.n((ref.regression || {}).mae, 2)}).</div>
        <div class="sub-h">Findings (phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md)</div>
        <ul class="small" style=${{ paddingLeft: "18px", color: "var(--ink-2)" }}>${e.findings.map((f, i) => html`<li key=${i} style=${{ marginBottom: "4px" }}>${f}</li>`)}</ul>
        <div class="sub-h">Per drift type, against the Phase 1 reference</div>
        <${Table} columns=${[{ key: "group", label: "Group", strong: true }, { label: "n", right: true, render: (r) => r.n },
          { label: "Features shifted", right: true, render: (r) => r.features_shifted }, { label: "Univariate alerts", right: true, render: (r) => r.univariate_alerts },
          { label: "Pred. good share", right: true, render: (r) => fmt.n(r.predicted_good_share, 3) },
          { label: "True good share [SIM]", right: true, render: (r) => fmt.n(r.simulated.true_good_share, 3) },
          { label: "Macro-F1 [SIM]", right: true, render: (r) => fmt.n(r.simulated.macro_f1, 3) },
          { label: "MAE [SIM]", right: true, render: (r) => fmt.n(r.simulated.mae, 2) }]}
          rows=${p1} rowClass=${(r) => (r.group === "drifted.vocabulary" ? "hl" : "")} />
        ${ctrl && html`<p class="tiny muted" style=${{ marginTop: "8px" }}>No-drift control (synthetic normal, first half → second half): ${ctrl.features_shifted} features shifted,
          ${ctrl.univariate_alerts} univariate alerts.</p>`}
      <//>
      <div class="grid-2">
        <${Panel} title="Estimated vs simulated: classifier F1 (good)" source=${["estimated", "simulated"]} sub="NannyML CBPE estimate without labels vs F1 against simulated labels">
          <${DotCompare} a="Simulated F1" b="CBPE estimate" min=${0.2} max=${1} rows=${p1.map((g) => ({ label: g.group.replace("drifted.", ""), a: g.simulated.f1_good, b: g.estimated.f1_good_cbpe }))} />
          <p class="tiny muted" style=${{ marginTop: "10px", marginBottom: 0 }}>Vocabulary drift: CBPE estimated 0.72, while F1 against the simulated labels was 0.33
            (0.34 when averaged over NannyML chunks, as in the report).
            CBPE trusts the model's own probabilities, and Model A is confidently wrong on unfamiliar vocabulary.</p>
        <//>
        <${Panel} title="Estimated vs simulated: regressor MAE" source=${["estimated", "simulated"]} sub="NannyML DLE estimate vs MAE against simulated scores">
          <${DotCompare} a="Simulated MAE" b="DLE estimate" min=${2} max=${7} rows=${p1.map((g) => ({ label: g.group.replace("drifted.", ""), a: g.simulated.mae, b: g.estimated.mae_dle }))} />
          <p class="tiny muted" style=${{ marginTop: "10px", marginBottom: 0 }}>DLE missed the regression degradation from formatting and length drift
            (estimated about 3.1, simulated 5.3–5.6). Estimated performance is an alarm, not a measurement.</p>
        <//>
      </div>
      <${Panel} title="Retraining triggers on the simulated runs" source="simulated" sub=${"Evaluated " + fmt.time(e.triggers.evaluated_at) + " · thresholds provisional (not validated on real drift)"}>
        <${Table} columns=${[{ key: "run", label: "Run", strong: true }, { label: "Triggered", render: (r) => (r.triggered ? RQA.statusPill("true") : "no") },
          { label: "Retraining recommended", render: (r) => (r.retrain_recommended ? "yes" : html`<strong>no</strong>`) },
          { label: "Reasons", render: (r) => html`<span class="tiny">${(r.reasons || []).join("; ") || "–"}</span>` },
          { label: "Blocked by", render: (r) => html`<span class="tiny">${(r.blocked_by || []).join("; ") || "–"}</span>` }]} rows=${e.triggers.runs} />
      <//>`;
  }

  function Tooling({ d }) {
    const links = (RQA.useAuth().env || {}).links || {};
    return html`
      <div class="rule"><span class="eyebrow">Monitoring tools</span></div>
      <div class="grid-2">
        <${Panel} title="Prometheus alert rules" source="project_record" sub="phase3/monitoring/prometheus/alert_rules.yml">
          <${Table} columns=${[{ key: "alert", label: "Alert", strong: true }, { label: "Severity", render: (r) => html`<${RQA.Pill} kind=${r.severity === "critical" ? "bad" : "warn"}>${r.severity}<//>` },
            { key: "for", label: "For" }, { key: "summary", label: "Meaning" }]} rows=${d.alert_rules || []} />
          <p class="tiny muted" style=${{ marginTop: "8px", marginBottom: 0 }}>Model-level drift alerts come from NannyML runs, not Prometheus. No alert ever rolls back or retrains a model automatically.</p>
        <//>
        <${Panel} title="Dashboards" source="documentation" sub="Run locally with Docker / the monitoring environment">
          <${KV} items=${[["Grafana", html`<a href=${links.grafana_local} target="_blank" rel="noopener">${links.grafana_local}</a>`],
            ["Prometheus", html`<a href=${links.prometheus_local} target="_blank" rel="noopener">${links.prometheus_local}</a>`],
            ["Streamlit (NannyML)", html`<a href=${links.streamlit_local} target="_blank" rel="noopener">${links.streamlit_local}</a>`]]} />
          ${d.grafana && html`<div class="sub-h">Grafana panels (${d.grafana.title})</div><div>${d.grafana.panels.map((p) => html`<span class="chip" key=${p}>${p}</span>`)}</div>`}
          <p class="tiny muted" style=${{ marginBottom: 0 }}>Start: <code>docker compose -f phase3/monitoring/docker-compose.monitoring.yml up</code> and
            <code>.venv-monitoring/bin/streamlit run phase3/dashboard/app.py</code>.</p>
        <//>
      </div>
      ${d.screenshots.length > 0 && html`<${Panel} title="Dashboard screenshots" source="project_record" sub="Captured during Phase 3; file names marked SIMULATED show synthetic traffic">
        <div class="grid-2">${d.screenshots.map((f) => html`<${Figure} key=${f} name=${f} caption=${fmt.title(f.split("/")[1].replace(/\.(jpg|png)$/, ""))} />`)}</div><//>`}`;
  }

  // ================================================================== 07 explainability
  S.explainability = function Explainability({ meta }) {
    const q = RQA.useAdmin("/admin/explainability");
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["project_record", "live", "simulated", "documentation"]}
        lede="SHAP values show how much each feature moved a prediction. They explain the model, not what makes documentation good." />
      <${Panel} title="Method" source="documentation">
        <div class="grid-3 small">
          <div><div class="sub-h">Classifier</div><p class="muted">Exact <strong>LinearExplainer</strong> on the Logistic Regression, in log-odds of Good.
            Contributions add up exactly to the model output.</p></div>
          <div><div class="sub-h">Regressor</div><p class="muted">Exact <strong>TreeExplainer</strong> on LightGBM, in score points. The base value is the mean
            training score; contributions add up to the raw prediction.</p></div>
          <div><div class="sub-h">Groups</div><p class="muted">The 20,000 TF-IDF columns are summed as “words and phrases” and compared with the 14
            structure features, to show which kind of evidence the model uses.</p></div>
        </div>
      <//>
      <${Async} q=${q} what="Explainability">${(d) => {
        const g = d.global;
        return html`
          ${g ? html`
            <${Panel} title="What drives Model A overall" source="project_record" sub=${`Mean |SHAP| on the ${g.split} split (${g.n_rows} READMEs) · code ${g.code_version}`}>
              <div class="grid-2">${["classifier", "regressor"].map((t) => {
                const task = (g.tasks || {})[t] || {};
                const share = task.group_share_of_mean_abs_shap || {};
                return html`<div key=${t}>
                  <div class="sub-h">${t === "classifier" ? "Classifier (log-odds)" : "Regressor (score points)"}</div>
                  <${Stats} items=${[{ k: "Structure features", v: fmt.pct(share.structure, 0) }, { k: "Words and phrases", v: fmt.pct(share.words_and_phrases, 0) }]} />
                  <${Bars} digits=${3} items=${(g.tables[t] || []).slice(0, 12).map((r) => ({ label: r.name, value: r.mean_abs_shap, hl: r.group === "structure", alt: r.group !== "structure" }))} />
                </div>`;
              })}</div>
              <p class="small" style=${{ marginTop: "14px", marginBottom: 0 }}><strong>Structure-feature dependence.</strong> Most of the explanation weight sits on
                structure (length, code blocks, headings, sections). This matches the EDA: the target score correlates 0.77–0.80 with length and headings, so the
                model rewards length and structure, and padding can raise the score.</p>
            <//>
            <div class="grid-2">${d.figures.map((f) => html`<${Figure} key=${f} name=${f} caption=${"Global SHAP importance: " + (f.includes("classifier") ? "classifier" : "regressor")} />`)}</div>`
            : html`<${Panel} title="Global importance" source="project_record"><${Empty}>phase3/outputs/shap/global_importance_summary.json not found. Run <code>python -m phase3.explain.shap_explainer</code>.<//><//>`}

          <${TryExplain} available=${d.explain_endpoint_available} />

          ${d.experiment && html`<${Panel} title="Example explanations" source="simulated" sub=${d.experiment.note}>
            <${Table} columns=${[{ label: "Group", render: (r) => html`<span class="strong">${r.group}</span>` }, { key: "why_selected", label: "Why selected" },
              { label: "Sim. label", render: (r) => r.simulated_label }, { label: "Predicted", render: (r) => `${r.predicted_label} (${fmt.n(r.predicted_score, 1)})` },
              { label: "Explanation", render: (r) => html`<span class="tiny">${r.plain_language_summary || "–"}</span>` }]} rows=${d.experiment.examples} max=${12} />
          <//>`}

          <${Panel} title="Limitations" source="project_record" sub="phase3/governance/MODEL_CARD.md">
            <div class="grid-2">${Object.entries(d.model_card_limits || {}).map(([h, t]) => html`<div key=${h}><div class="sub-h">${h}</div><${Markdown} text=${t} /></div>`)}</div>
          <//>`;
      }}<//>`;
  };

  function TryExplain({ available }) {
    const [text, setText] = useState("");
    const [res, setRes] = useState(null);
    const [err, setErr] = useState(null);
    const [busy, setBusy] = useState(false);
    async function run() {
      setBusy(true); setErr(null); setRes(null);
      try { setRes(await RQA.api("/explain", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, top_k: 8 }) })); }
      catch (e) { setErr(e.message); } finally { setBusy(false); }
    }
    return html`<${Panel} title="Explain a README now" source="live" sub="POST /explain on this server (the README is not stored)">
      ${!available ? html`<${Empty} title="Not available on this server">The <code>shap</code> package is not installed, so <code>/explain</code> is switched off.<//>` : html`
        <textarea class="code" style=${{ minHeight: "140px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README to explain"></textarea>
        <div class="toolbar" style=${{ marginTop: "10px" }}><button class="btn primary small" disabled=${!text.trim() || busy} onClick=${run}>${busy ? "Explaining…" : "Explain"}</button></div>
        ${err && html`<div class="notice error">${err}</div>`}
        ${res && html`<div class="grid-2">
          <div><div class="sub-h">Classifier: P(good) ${fmt.pct(res.classifier.probability_good, 1)}</div>
            <${Bars} digits=${2} items=${[...res.classifier.towards_good.map((f) => ({ label: f.name, value: f.shap, alt: true })), ...res.classifier.towards_bad.map((f) => ({ label: f.name, value: f.shap, neg: true }))]} /></div>
          <div><div class="sub-h">Regressor: ${fmt.n(res.regressor.score_clipped, 1)} (base ${fmt.n(res.regressor.base_value, 1)})</div>
            <${Bars} digits=${2} items=${[...res.regressor.raising_score.map((f) => ({ label: f.name, value: f.shap, alt: true })), ...res.regressor.lowering_score.map((f) => ({ label: f.name, value: f.shap, neg: true }))]} /></div>
        </div>`}`}
    <//>`;
  }

  // ================================================================== 08 feedback & retraining
  S.feedback = function Feedback({ meta }) {
    const q = RQA.useAdmin("/admin/feedback");
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["live", "project_record", "documentation"]}
        lede="How labelled feedback is collected and reviewed, when retraining may be considered, and how a candidate model is evaluated. A candidate is never promoted automatically." />
      <${Panel} title="Workflow" source="documentation">
        <div class="flow">
          <div class="step"><b>Submit</b>POST /feedback links a label to a prediction ID (token required)</div>
          <div class="step"><b>Pending</b>stored separately; the prediction is never changed</div>
          <div class="step gate"><b>Human review</b>validated or rejected; every change kept in feedback_reviews</div>
          <div class="step"><b>Trigger check</b>drift / performance + enough new validated labels + cooldown</div>
          <div class="step"><b>Candidate</b>same recipe, approved data + validated feedback</div>
          <div class="step gate"><b>Compare &amp; approve</b>frozen test set, then a named human decides</div>
        </div>
      <//>
      <${Async} q=${q} what="Feedback">${(d) => {
        const tr = d.triggers || {}, gov = d.governance || {};
        const by = (st) => d.counts.filter((c) => c.validation_status === st).reduce((a, c) => a + c.n, 0);
        const need = tr.min_new_eligible_samples || 50;
        return html`
          <${Stats} items=${[{ k: "Pending", v: fmt.int(by("pending")) }, { k: "Validated", v: fmt.int(by("validated")) }, { k: "Rejected", v: fmt.int(by("rejected")) },
            { k: "Eligible for retraining", v: `${fmt.int(d.eligible_validated_samples)} / ${need}`, n: "validated + " + (d.retraining.eligible_label_sources || []).join(", ") },
            { k: "Feedback endpoint", v: d.feedback_enabled ? "enabled" : "disabled", small: true, n: d.feedback_enabled ? "" : "PHASE3_FEEDBACK_TOKEN not set" }]} />
          <${Panel} title="Feedback by status and label source" source="live">
            ${d.counts.length === 0 ? html`<${Empty} title="No feedback has been submitted">Real feedback needs people to label predictions through <code>POST /feedback</code>.
              Simulated labels from the synthetic dataset are never stored here and never count as feedback.<//>`
              : html`<${Table} columns=${[{ label: "Status", render: (r) => RQA.statusPill(r.validation_status) },
                { label: "Label source", render: (r) => (r.label_source === "synthetic_simulated" ? html`<span class="tag sim">Simulated</span>` : html`<code>${r.label_source}</code>`) },
                { label: "Count", right: true, render: (r) => r.n }]} rows=${d.counts} />
              <div class="sub-h">Latest feedback (no README text shown)</div>
              <${Table} max=${20} columns=${[{ label: "When", render: (r) => fmt.time(r.created_at) }, { label: "Prediction", render: (r) => html`<code>${fmt.short(r.prediction_id, 8)}</code>` },
                { label: "Label", render: (r) => `${r.actual_label || "–"}${r.actual_score != null ? " / " + fmt.n(r.actual_score, 1) : ""}` }, { key: "label_source", label: "Source" },
                { label: "Status", render: (r) => RQA.statusPill(r.validation_status) }, { label: "Reviewed by", render: (r) => r.validated_by || "–" }]} rows=${d.feedback} />`}
          <//>
          <div class="grid-2">
            <${Panel} title="Retraining trigger conditions" source="project_record" sub="phase3/config/phase3.yaml → triggers (provisional thresholds)">
              <${KV} items=${[["Drifted features in latest chunk", "≥ " + tr.min_drifted_features], ["Multivariate drift alert", tr.use_multivariate_alert ? "counts" : "ignored"],
                ["Estimated F1 drop", "> " + tr.max_estimated_f1_drop], ["Estimated MAE increase", "> " + tr.max_estimated_mae_increase],
                ["Actual macro-F1 drop (validated labels)", `> ${tr.max_actual_macro_f1_drop} with ≥ ${tr.min_validated_labels} labels`],
                ["Cooldown", tr.cooldown_days + " days"], ["New eligible samples needed", "≥ " + tr.min_new_eligible_samples]]} />
              <div class="sub-h">Eligible data collected</div>
              <div class="meter"><span style=${{ width: Math.min(100, (d.eligible_validated_samples / need) * 100) + "%" }}></span></div>
              <p class="tiny muted" style=${{ marginTop: "6px" }}>${d.eligible_validated_samples} of ${need} new human-validated samples. Until this is met, a trigger can fire but
                retraining is never recommended.</p>
            <//>
            <${Panel} title="Promotion criteria" source="project_record" sub="phase3/config/phase3.yaml → governance">
              <${KV} items=${[["Macro-F1 may drop by at most", gov.max_macro_f1_drop], ["MAE may rise by at most", gov.max_mae_increase],
                ["Threshold must stay", gov.required_threshold], ["Borderline band must stay", (gov.required_borderline_band || []).join("–")],
                ["Evaluation split", d.retraining.evaluation_split + " (frozen)"], ["Seed", d.retraining.seed]]} />
              <div class="notice" style=${{ marginTop: "14px" }}><strong>Human approval is required.</strong> Meeting the criteria only makes a candidate
                <em>eligible for review</em>. A named person must approve it (<code>python -m phase3.pipeline.governance review</code>) before it can be promoted.</div>
            <//>
          </div>
          <${Panel} title="Candidate models" source="project_record" sub="phase3/outputs/candidates/">
            ${d.candidates.length === 0 ? html`<${Empty}>No candidate has been created.<//>` : d.candidates.map((c) => {
              const cmp = c.comparison || {};
              const row = (name, m) => ({ key: name, model: name, f1: (m.classification || {}).f1_macro, acc: (m.classification || {}).accuracy, mae: (m.regression || {}).mae, rmse: (m.regression || {}).rmse, n: m.n });
              return html`<div key=${c.candidate_id} style=${{ marginBottom: "16px" }}>
                <div class="sub-h">${c.candidate_id} <span class="small muted">· purpose: ${fmt.words(c.purpose)} · ${fmt.time(c.created_at)}</span></div>
                ${c.purpose === "reproducibility_check" && html`<p class="small muted">A reproducibility check: Model A retrained with the same recipe and data to prove
                  the pipeline is deterministic. It is not a response to drift.</p>`}
                <div class="grid-2">
                  <${Table} columns=${[{ key: "model", label: "Model", strong: true }, { label: "Macro-F1", right: true, render: (r) => fmt.n(r.f1, 4) },
                    { label: "MAE", right: true, render: (r) => fmt.n(r.mae, 4) }, { label: "Test rows", right: true, render: (r) => r.n }]}
                    rows=${[cmp.candidate && row("Candidate", cmp.candidate), cmp.production && row("Production (Model A)", cmp.production)].filter(Boolean)} />
                  <div>${Object.entries(cmp.checks || {}).map(([k, v]) => html`<div key=${k} class="small">${v ? "✓" : "✕"} ${fmt.words(k)}</div>`)}
                    <p class="small" style=${{ marginTop: "8px" }}>Decision: <strong>${cmp.decision || "–"}</strong> · status ${RQA.statusPill((c.status || {}).status || "unknown")}
                      ${(c.status || {}).promoted === false && html` · <strong>not promoted</strong>`}</p></div>
                </div></div>`;
            })}
          <//>`;
      }}<//>`;
  };

  // ================================================================== 09 audit & reproducibility
  const EVENT_TYPES = ["", "deployment", "approval", "rejection", "promotion", "rollback", "admin_access_denied", "data_export", "feedback_added",
    "feedback_validated", "monitoring_run", "retrain_trigger_evaluated", "training_run", "candidate_created", "evaluation"];

  S.audit = function Audit({ meta }) {
    const auth = RQA.useAuth();
    const [traffic, setTraffic] = useState("");
    const [etype, setEtype] = useState("");
    const [open, setOpen] = useState(null);
    const [msg, setMsg] = useState(null);
    const preds = RQA.useAdmin("/admin/predictions?limit=100" + (traffic ? "&traffic_type=" + encodeURIComponent(traffic) : ""));
    const audit = RQA.useAdmin("/admin/audit?limit=200" + (etype ? "&event_type=" + encodeURIComponent(etype) : ""));
    const repro = RQA.useAdmin("/admin/reproducibility");
    async function exp(kind, format) {
      setMsg(null);
      try { await RQA.download(`/admin/export/${kind}?format=${format}`, auth.token, `readme_quality_${kind}.${format}`); setMsg({ ok: true, t: `Exported ${kind} as ${format.toUpperCase()}. The export itself was recorded in the audit trail.` }); audit.reload(); }
      catch (e) { setMsg({ ok: false, t: e.message }); }
    }
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["live", "project_record"]}
        lede="Every prediction, monitoring run, retraining step and administrative action leaves a record. README text, tokens and secrets are never shown or exported." />
      <${Panel} title="Export records" source="live" sub="CSV or JSON, for inspection outside the app">
        <div class="toolbar" style=${{ marginBottom: 0 }}>
          <button class="btn secondary small" onClick=${() => exp("audit", "csv")}>Audit trail · CSV</button>
          <button class="btn secondary small" onClick=${() => exp("audit", "json")}>Audit trail · JSON</button>
          <button class="btn secondary small" onClick=${() => exp("predictions", "csv")}>Predictions · CSV</button>
          <button class="btn secondary small" onClick=${() => exp("predictions", "json")}>Predictions · JSON</button>
        </div>
        ${msg && html`<div class=${"notice " + (msg.ok ? "ok" : "error")} style=${{ marginTop: "12px" }}>${msg.t}</div>`}
      <//>
      <${Panel} title="Prediction history" source="live" sub="Newest first · input stored only as a SHA-256 hash"
        tools=${html`<select aria-label="Traffic type" value=${traffic} onChange=${(e) => setTraffic(e.target.value)}>
          ${["", "production", "test", "demo", "synthetic"].map((t) => html`<option key=${t} value=${t}>${t || "all traffic types"}</option>`)}</select>`}>
        <${Async} q=${preds} what="Predictions">${(d) => html`
          <p class="tiny muted">${fmt.int(d.total)} prediction records in this store.</p>
          <${Table} columns=${[{ label: "When", render: (r) => html`<span class="tiny">${fmt.time(r.created_at)}</span>` },
            { label: "Prediction ID", render: (r) => html`<code>${fmt.short(r.prediction_id, 8)}</code>` }, { key: "traffic_type", label: "Traffic" },
            { label: "Result", render: (r) => (r.request_status === "success" ? `${r.status_label} · ${fmt.n(r.score, 1)}` : RQA.statusPill(r.request_status)) },
            { label: "Model version", render: (r) => html`<span class="tiny">${r.model_version || "–"}</span>` },
            { label: "Input hash", render: (r) => html`<code>${fmt.short(r.input_sha256, 10)}</code>` },
            { label: "Code", render: (r) => html`<code>${fmt.short(r.code_version, 12)}</code>` }]}
            rows=${d.predictions} empty="No predictions recorded in this store." />`}<//>
      <//>
      <${Panel} title="Audit trail" source="live" sub="Append-only and hash-chained · click a row for the full record"
        tools=${html`<select aria-label="Event type" value=${etype} onChange=${(e) => setEtype(e.target.value)}>
          ${EVENT_TYPES.map((t) => html`<option key=${t} value=${t}>${t ? fmt.words(t) : "all event types"}</option>`)}</select>`}>
        <${Async} q=${audit} what="Audit trail">${(d) => html`
          <p class="tiny muted">Chain head: event #${d.head && d.head.last_seq} · hash <code>${fmt.short(d.head && d.head.last_hash, 16)}</code>. Monitoring events, retraining records and
            administrative actions all appear here; use the filter to isolate them.</p>
          <${Table} onRow=${(r) => setOpen(open === r.event_id ? null : r.event_id)} columns=${[
            { label: "#", render: (r) => (r.seq != null ? r.seq : html`<span class="muted" title="written before the hash chain existed">legacy</span>`) },
            { label: "When", render: (r) => html`<span class="tiny">${fmt.time(r.created_at)}</span>` }, { label: "Event", render: (r) => html`<code>${r.event_type}</code>` },
            { label: "Who", render: (r) => html`${r.actor}<div class="tiny muted">${r.actor_type || ""}</div>` }, { label: "Outcome", render: (r) => outcomePill(r.outcome) },
            { label: "What happened", render: (r) => html`<span class="small">${r.action}</span>${r.reason && html`<div class="tiny muted">Reason: ${r.reason}</div>`}
              ${open === r.event_id && html`<pre style=${{ marginTop: "8px" }}>${JSON.stringify(r, null, 2)}</pre>`}` }]}
            rows=${d.events} empty="No audit events of this type." />`}<//>
      <//>
      <${Panel} title="Reproducibility" source="project_record" sub="What is needed to rebuild Model A exactly">
        <${Async} q=${repro} what="Reproducibility">${(d) => html`<div class="grid-2">
          <div><${KV} items=${[["Running code version", html`<code>${d.code_version}</code>`],
            ...Object.entries(d.model_checksums || {}).map(([k, v]) => [k, html`<code class="tiny">${v}</code>`]),
            ...d.dvc_tracked.map((t) => [t.file, html`<code class="tiny">${t.md5}</code>`])]} />
            <div class="sub-h">Rebuild</div><pre>${d.how_to_reproduce.join("\n")}</pre></div>
          <div><div class="sub-h">Determinism checks</div>
            ${(d.pipeline_checks || []).filter((c) => /reproducible|tfidf|threshold/.test(c.check)).map((c) => html`<div key=${c.check} class="small">${c.passed ? "✓" : "✕"} ${fmt.words(c.check)}</div>`)}
            <div class="sub-h">Training parameters (params.yaml)</div><pre>${JSON.stringify(d.params, null, 1)}</pre></div>
        </div>`}<//>
      <//>`;
  };

  // ================================================================== 10 governance
  S.governance = function Governance({ meta }) {
    const auth = RQA.useAuth();
    const [tick, setTick] = useState(0);
    const active = RQA.usePublicTick("/model/active", tick);
    const models = RQA.useAdmin("/admin/models", [tick]);
    const rbs = RQA.useAdmin("/admin/rollbacks", [tick]);
    const life = RQA.useAdmin("/admin/lifecycle", [tick]);
    const integ = RQA.useAdmin("/admin/integrity", [tick]);
    const docs = RQA.useAdmin("/admin/governance-docs");
    const refresh = () => setTick((t) => t + 1);
    const env = auth.env || {};
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${env.mode === "demo" ? ["live", "demo", "project_record"] : ["live", "project_record"]}
        lede="Approval status, version history, controlled rollback through the existing backend, and live ALCOA+ data-integrity evidence." />
      <div class="toolbar"><button class="btn secondary small" onClick=${refresh}>Refresh all</button>
        <span class="tiny muted">${auth.who.role === "admin" ? "You are an administrator: rollback controls are available." : "You are an auditor: read-only. Rollback is reserved for administrators."}</span></div>

      <div class="grid-2">
        <${Panel} title="Production approval status" source="live" sub="GET /model/active">
          ${active.loading && !active.data ? html`<${RQA.Loading} />` : active.error ? html`<${RQA.ErrorState} error=${active.error} />` : html`${(() => {
            const a = active.data, s = a.serving || {}, p = a.production_alias || {};
            return html`<${KV} items=${[["Served now", html`<strong>${s.model_version}</strong>`], ["Source", s.source + (s.alias ? " · @" + s.alias : "")],
              ["@production", p.version != null ? `v${p.version} · ${p.approved ? "approved" : "NOT approved"}` : "not set"],
              ["Matches registry", a.consistent_with_registry == null ? "not applicable" : a.consistent_with_registry ? "yes" : "NO"],
              ["Approved for production", a.serving_approved_for_production ? RQA.statusPill("approved") : RQA.statusPill("not_approved")],
              ["Rollback possible here", a.rollback_available ? "yes" : "no"]]} />
              ${a.note && html`<p class="tiny muted" style=${{ marginTop: "10px", marginBottom: 0 }}>${a.note}</p>`}`;
          })()}`}
        <//>
        <${Panel} title="How approval works" source="documentation">
          <div class="prose small"><p>A candidate becomes eligible for review only if it meets the promotion criteria on the frozen test set. A named person then
            approves or rejects it with a written reason; this sets registry tags and writes an <code>approval</code> or <code>rejection</code> audit event.
            Promotion moves the <code>@production</code> alias and is recorded too.</p>
            <pre>python -m phase3.pipeline.governance review --candidate ID --decision approve --by "Name" --reason "…"
python -m phase3.pipeline.governance promote --candidate ID --by "Name" --execute</pre>
            <p class="tiny muted" style=${{ marginTop: "8px", marginBottom: 0 }}>Approval is deliberately not a button in the web app: it stays a recorded, named command-line decision.</p></div>
        <//>
      </div>

      <${Panel} title="Model versions" source=${env.mode === "demo" ? ["live", "demo"] : "live"} sub="GET /admin/models · approval, aliases and rollback eligibility per registered version">
        <${Async} q=${models} what="Registry">${(m) => html`<${Table} rowClass=${(v) => (v.is_active ? "hl" : "")} columns=${[
          { label: "Version", render: (v) => html`<strong>v${v.version}</strong>${v.is_active ? html` <${RQA.Pill} kind="good">active<//>` : ""}` },
          { label: "Aliases", render: (v) => v.aliases.map((a) => html`<code key=${a}>@${a}</code> `) },
          { label: "Approval", render: (v) => RQA.statusPill(v.approval_status) },
          { label: "Approved by / at", render: (v) => html`<span class="small">${v.approved_by || "–"}</span><div class="tiny muted">${fmt.time(v.approved_at)}</div>` },
          { label: "Threshold / band", render: (v) => `${v.threshold || "–"} / ${v.borderline_band || "–"}` },
          { label: "Rollback target", render: (v) => (v.eligible_for_rollback ? RQA.statusPill("true") : html`<span class="tiny muted">${v.not_eligible_because.join("; ")}</span>`) }]}
          rows=${m.versions} empty="No registered versions." />`}<//>
      <//>

      ${auth.who.role === "admin"
        ? html`<${Async} q=${models} what="Rollback">${(m) => html`<${RollbackForm} m=${m} active=${active.data} onDone=${refresh} />`}<//>`
        : html`<${Panel} title="Rollback management" source="live"><div class="notice">Rollback controls are shown only to administrators. As an auditor you can inspect
            the rollback history below; an attempt with an auditor token is refused by the server (HTTP 403) and recorded as <code>admin_access_denied</code>.</div><//>`}

      <div class="grid-2">
        <${Panel} title="Rollback history" source="live" sub="Every attempt, including refused ones">
          <${Async} q=${rbs} what="Rollbacks">${(d) => html`<${Table} columns=${[{ label: "When", render: (r) => html`<span class="tiny">${fmt.time(r.created_at)}</span>` },
            { key: "actor", label: "Who" }, { label: "From → to", render: (r) => `v${r.previous_version ?? "?"} → v${r.selected_version ?? "?"}` },
            { label: "Outcome", render: (r) => html`${outcomePill(r.outcome)}${r.refused_because && html`<div class="tiny muted">${r.refused_because}</div>`}` },
            { label: "Verified", render: (r) => (r.verified == null ? "–" : r.verified ? "✓ prediction check passed" : "✕ failed") },
            { label: "Reason", render: (r) => html`<span class="tiny">${r.reason || "–"}</span>` }]} rows=${d.rollbacks} empty="No rollback has been attempted." />`}<//>
        <//>
        <${Panel} title="Approval and lifecycle history" source="live" sub="Approvals, rejections, promotions, rollbacks and deployments">
          <${Async} q=${life} what="History">${(d) => html`<${Table} max=${12} columns=${[{ label: "When", render: (r) => html`<span class="tiny">${fmt.time(r.created_at)}</span>` },
            { label: "Event", render: (r) => html`<code>${r.event_type}</code>` }, { label: "Outcome", render: (r) => outcomePill(r.outcome) },
            { label: "What", render: (r) => html`<span class="small">${r.action}</span><div class="tiny muted">${r.actor}</div>` }]} rows=${d.events} empty="No lifecycle events recorded." />`}<//>
        <//>
      </div>

      <${Integrity} q=${integ} />
      <${GovDocs} q=${docs} />`;
  };

  // public GET that re-runs when `tick` changes
  RQA.usePublicTick = function usePublicTick(path, tick) {
    const [st, setSt] = useState({ data: null, error: null, loading: true });
    useEffect(() => {
      let alive = true;
      setSt((s) => ({ ...s, loading: true }));
      RQA.api(path).then((d) => alive && setSt({ data: d, error: null, loading: false }))
        .catch((e) => alive && setSt({ data: null, error: e, loading: false }));
      return () => { alive = false; };
    }, [path, tick]);
    return st;
  };

  function RollbackForm({ m, active, onDone }) {
    const auth = RQA.useAuth();
    const eligible = m.versions.filter((v) => v.eligible_for_rollback);
    const [target, setTarget] = useState(eligible.length ? String(eligible[0].version) : "");
    const [reason, setReason] = useState("");
    const [busy, setBusy] = useState(false);
    const [msg, setMsg] = useState(null);
    useEffect(() => { if (eligible.length && !eligible.some((v) => String(v.version) === target)) setTarget(String(eligible[0].version)); }, [m]);
    const available = active && active.rollback_available;

    async function run(dryRun) {
      setMsg(null);
      if (!dryRun && !window.confirm(`Roll the production model back from version ${m.active.version} to version ${target}?\n\nReason: ${reason}\n\nThis moves the @production alias and is recorded in the audit trail.`)) return;
      setBusy(true);
      try {
        const r = await RQA.api("/admin/rollback", { method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Token": auth.token },
          body: JSON.stringify({ target_version: Number(target), reason, dry_run: dryRun }) });
        setMsg({ ok: true, text: dryRun
          ? `Dry run passed: version ${target} is approved, keeps threshold 61 and band 56–66, loads and predicts (scores ${(r.smoke_test && r.smoke_test.scores || []).join(", ")}). Nothing was changed.`
          : `Rolled back from version ${r.previous_version} to version ${r.selected_version}. The API now serves ${r.serving_now.model_version}, verified with a test prediction. Audit event ${r.audit_event_id}.` });
        if (!dryRun) setReason("");
      } catch (e) {
        setMsg({ ok: false, text: e.message });
      } finally { setBusy(false); onDone(); }
    }

    return html`<${Panel} title="Roll back the production model" source="live" sub="POST /admin/rollback · administrators only">
      <div class="grid-2">
        <div>
          <${KV} items=${[["Active @production", m.active.version != null ? "version " + m.active.version : "none"],
            ["Approved versions", m.versions.filter((v) => v.production_approved).map((v) => "v" + v.version).join(", ") || "none"],
            ["Eligible targets", eligible.map((v) => "v" + v.version).join(", ") || "none"]]} />
          <p class="tiny muted" style=${{ marginTop: "12px" }}>Eligible means: another version, approved for production, not rejected, with threshold 61 and band 56–66, that
            passes a load-and-predict check. After the switch the API reloads and a prediction must report the new version, otherwise the alias is moved back.
            Monitoring alerts never roll back automatically.</p>
        </div>
        <div>
          ${!available ? html`<div class="notice warn"><strong>Rollback is not available on this server.</strong> It needs the API to serve the registry's
              <code>@production</code> alias (<code>MODEL_SOURCE=registry MODEL_REGISTRY_ALIAS=production</code>). To demonstrate it safely, double-click
              <code>phase3/scripts/rollback_demo.command</code>, which uses a copy of the registry.</div>`
            : eligible.length === 0 ? html`<${Empty} title="No eligible version">There is no earlier approved version to restore.<//>` : html`
            <label class="field" for="rb-target">Restore version</label>
            <select id="rb-target" value=${target} onChange=${(e) => setTarget(e.target.value)} disabled=${busy} style=${{ width: "100%", marginBottom: "12px" }}>
              ${eligible.map((v) => html`<option key=${v.version} value=${v.version}>Version ${v.version} (approved by ${v.approved_by || "?"})</option>`)}</select>
            <label class="field" for="rb-reason">Reason (required, at least 10 characters)</label>
            <textarea id="rb-reason" rows="3" value=${reason} disabled=${busy} placeholder="e.g. Version 2 gives unexpected scores for short READMEs" onChange=${(e) => setReason(e.target.value)}></textarea>
            <div class="toolbar" style=${{ marginTop: "12px", marginBottom: 0 }}>
              <button class="btn secondary" onClick=${() => run(true)} disabled=${busy || !target}>Dry run (check only)</button>
              <button class="btn primary" onClick=${() => run(false)} disabled=${busy || !target || reason.trim().length < 10}>${busy ? html`<span class="spinner"></span> Working…` : "Roll back"}</button>
            </div>`}
          ${msg && html`<div class=${"notice " + (msg.ok ? "ok" : "error")} style=${{ marginTop: "12px" }} role="status">${msg.text}</div>`}
        </div>
      </div>
    <//>`;
  }

  function Integrity({ q }) {
    return html`<${Panel} title="ALCOA+ data integrity" source="live" sub="GET /admin/integrity · live checks of the stored records against each principle">
      <${Async} q=${q} what="ALCOA+ evidence">${(r) => {
        const impl = r.principles.filter((p) => p.status === "implemented").length;
        const part = r.principles.filter((p) => p.status === "partial").length;
        const failing = r.principles.filter((p) => !p.checks_passed).length;
        return html`
          <${Stats} items=${[{ k: "Implemented", v: impl }, { k: "Partial", v: part, n: "limits stated below" },
            { k: "Principles with a failing check", v: failing }, { k: "Hash chain", v: r.audit_chain.ok ? "intact" : "BROKEN", small: true,
              n: `${r.audit_chain.chained_events} chained · ${r.audit_chain.legacy_events} legacy` }, { k: "Checked", v: fmt.time(r.generated_at), small: true }]} />
          <p class="tiny muted">${r.disclaimer} “Partial” means the principle is only partly supported; the limits say why.</p>
          <${Table} columns=${[{ label: "Principle", render: (p) => html`<span class="serif" style=${{ fontSize: "16px", color: "var(--ink)" }}>${p.principle}</span>` },
            { label: "Status", render: (p) => RQA.statusPill(p.status) },
            { label: "Live checks", render: (p) => html`${p.checks.map((c) => html`<div key=${c.name} class="small"><span style=${{ color: c.passed ? "var(--good)" : "var(--bad)" }}>${c.passed ? "✓" : "✕"}</span> ${c.name}
              <div class="tiny muted">${c.detail}</div></div>`)}` },
            { label: "Controls", render: (p) => html`<ul class="tiny" style=${{ paddingLeft: "16px", margin: 0 }}>${p.controls.map((c, i) => html`<li key=${i}>${c}</li>`)}</ul>` },
            { label: "Limits", render: (p) => html`<span class="tiny">${p.limits || "–"}</span>` }]} rows=${r.principles} />`;
      }}<//>
    <//>`;
  }

  function GovDocs({ q }) {
    const [tab, setTab] = useState("risk");
    return html`<${Panel} title="Model card and risk register" source="project_record"
      tools=${html`<div class="input-tabs" style=${{ margin: 0, border: 0 }}>${[["risk", "Risk register"], ["card", "Model card"], ["gov", "Governance procedure"]].map(([k, l]) =>
        html`<button key=${k} class=${tab === k ? "on" : ""} onClick=${() => setTab(k)}>${l}</button>`)}</div>`}>
      <${Async} q=${q} what="Governance documents">${(d) => tab === "risk" ? html`
        <p class="tiny muted">${d.risk_file}, section 5</p>
        <${Table} columns=${[{ key: "id", label: "ID", strong: true }, { key: "risk", label: "Risk" }, { label: "Evidence", render: (r) => html`<span class="small">${r.evidence}</span>` },
          { label: "Severity", render: (r) => html`<${RQA.Pill} kind=${/high/i.test(r.severity) ? "bad" : /medium/i.test(r.severity) ? "warn" : ""}>${r.severity}<//>` }]} rows=${d.risk_register} />`
        : html`<div class="grid-2">${Object.entries((tab === "card" ? d.model_card : d.governance) || {}).map(([h, t]) => html`<div key=${h}><div class="sub-h">${h}</div><${Markdown} text=${t} /></div>`)}</div>`}<//>
    <//>`;
  }

  // ================================================================== lifecycle
  S.lifecycle = function Lifecycle() {
    const q = RQA.useAdmin("/admin/lifecycle/stages");
    const [sel, setSel] = useState(null);
    return html`
      <${RQA.SectionHead} title="Model Lifecycle" sources=${["live", "simulated"]}
        lede="The ten stages of the model lifecycle and what has really happened at each one in this project. Select a stage to inspect its evidence." />
      <${Async} q=${q} what="Lifecycle">${(d) => {
        const cur = d.stages.find((s) => s.key === sel) || d.stages[0];
        return html`
          <div class="legend" style=${{ marginBottom: "14px" }}>
            <span><span class="st-state done">done</span> happened with real records</span>
            <span><span class="st-state partial">partial</span> set up, not complete</span>
            <span><span class="st-state simulated">simulated</span> shown only on synthetic data</span>
            <span><span class="st-state demo">demo</span> only in the demo registry</span>
            <span><span class="st-state not_yet">not yet</span></span></div>
          <div class="life" role="list">${d.stages.map((s) => html`
            <button key=${s.key} role="listitem" class=${"st" + (cur.key === s.key ? " on" : "")} onClick=${() => setSel(s.key)} aria-pressed=${cur.key === s.key}>
              <span class="no">${String(s.step).padStart(2, "0")}</span>
              <span class="tt">${s.title}</span>
              <span class=${"st-state " + s.state}>${fmt.words(s.state)}</span>
            </button>`)}</div>
          <div style=${{ marginTop: "24px" }}>
            <${Panel} title=${`${String(cur.step).padStart(2, "0")} · ${cur.title}`} source=${cur.state === "simulated" ? "simulated" : cur.state === "demo" ? "demo" : "live"}
              tools=${html`<span class=${"st-state " + cur.state}>${fmt.words(cur.state)}</span>`}>
              <p style=${{ fontSize: "16px", color: "var(--ink)" }}>${cur.summary}</p>
              ${Object.keys(cur.facts || {}).length > 0 && html`<${KV} items=${Object.entries(cur.facts).map(([k, v]) => [fmt.title(k), String(v)])} />`}
              <div class="sub-h">Evidence from the audit trail</div>
              <${Table} columns=${[{ label: "#", render: (r) => r.seq ?? "legacy" }, { label: "When", render: (r) => html`<span class="tiny">${fmt.time(r.created_at)}</span>` },
                { label: "Event", render: (r) => html`<code>${r.event_type}</code>` }, { key: "actor", label: "Who" }, { label: "Outcome", render: (r) => outcomePill(r.outcome) },
                { label: "What happened", render: (r) => html`<span class="small">${r.action}</span>${r.reason && html`<div class="tiny muted">Reason: ${r.reason}</div>`}` }]}
                rows=${cur.events} empty=${cur.state === "simulated" ? "No production events: this stage has only been demonstrated on the simulated dataset (see Model Monitoring)." : "No audit events for this stage."} />
            <//>
          </div>`;
      }}<//>`;
  };
})();
