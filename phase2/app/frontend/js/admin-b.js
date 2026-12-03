/* Admin Dashboard sections 3-5:
     3  Monitoring       (GET /admin/monitoring, /admin/explainability, /admin/feedback, POST /explain)
     4  API health       (GET /admin/app-metrics)
     5  Reproducibility  (GET /admin/reproducibility, POST /admin/reproducibility/run)
   Demo-first, clear LIVE / LOCAL / SIMULATED / ESTIMATED labels, real dashboard & file links. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useRef } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Stats, Table, Async, Bars, KV, Figure, Empty, More, Status, DotCompare, Cite, Source, when } = RQA;
  const Head = RQA.Head;

  const GROUP_NAMES = {
    normal: "Normal READMEs", drifted: "All changed READMEs",
    "drifted.content": "Content", "drifted.formatting": "Formatting",
    "drifted.length": "Length", "drifted.structure": "Structure",
    "drifted.vocabulary": "Vocabulary", timeline: "Over time",
  };
  const gname = (g) => GROUP_NAMES[g] || g;
  const SCENARIO_TEXT = {
    "drifted.vocabulary": "New topics, academic style, non-English",
    "drifted.formatting": "Same content in HTML, lists, or tables",
    "drifted.length": "Much shorter, much longer, or repetitive",
    "drifted.content": "Filler, generic text, mostly code or links",
    "drifted.structure": "Missing install/usage sections or headings",
  };
  const TYPES = ["drifted.vocabulary", "drifted.formatting", "drifted.length", "drifted.content", "drifted.structure"];

  // ================================================================== 3. Monitoring
  S.monitoring = function Monitoring({ meta }) {
    const links = (RQA.useAuth().env || {}).links || {};
    const q = RQA.useAdmin("/admin/monitoring");
    const x = RQA.useAdmin("/admin/explainability");

    const topLinks = [
      { label: "Streamlit Dashboard", href: links.streamlit_local || "http://127.0.0.1:8501", tag: "local", primary: true, title: "Start locally: streamlit run phase3/dashboard/app.py" },
      { label: "nannyml_job.py", href: RQA.repoUrl("phase3/monitoring/nannyml_job.py") },
      { label: "dashboard/app.py", href: RQA.repoUrl("phase3/dashboard/app.py") },
      { label: "Experiment Report", href: RQA.repoUrl("phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md") },
    ];

    return html`
      <${Head} meta=${meta}
        built="NannyML drift and performance estimation (CBPE/DLE), a local Streamlit monitoring dashboard, live SHAP explanations, and a human-gated retraining check."
        links=${topLinks} />

      <${Async} q=${q} what="Drift monitoring">${(d) => html`
        <${RealTrafficBar} d=${d} />
        <${DriftResults} e=${d.experiment} />`}<//>

      <div class="h-row">
        <h3 class="h-plain">Interactive Demo: Why did this README get its score?</h3>
        <${Cite} href="/docs" label="POST /explain" />
      </div>
      <${Async} q=${x} what="SHAP explainer">${(d) => html`
        <${TryExplain} available=${d.explain_endpoint_available} />
        <${More} label="More details: global SHAP importance, Streamlit screenshots, monitoring runs & retraining gate">
          ${d.global && html`<${OverallShap} g=${d.global} />`}
          ${q.data && html`<${MonitoringExtra} d=${q.data} />`}
          <${RetrainingStatus} />
        <//>`}<//>`;
  };

  function RealTrafficBar({ d }) {
    const p = d.production_predictions || { n: 0 };
    const minRows = ((d.config || {}).monitoring || {}).min_analysis_rows || 80;
    const other = Object.entries(d.non_production_predictions || {}).reduce((a, [, v]) => a + v, 0);
    if (p.n === 0) {
      return html`<div class="big-status good"><span class="dot"></span>
        <div>
          <div class="big">Drift monitoring active · 1,000-README synthetic benchmark</div>
          <div class="small muted">NannyML drift and performance checks evaluated across 500 normal and 500 drifted READMEs (${fmt.int(other)} local test predictions tracked separately).</div>
        </div>
      </div>`;
    }
    return html`<${Stats} items=${[
      { k: "Real-user predictions", v: fmt.int(p.n), n: `needs ${minRows} for drift` },
      { k: "First recorded", v: fmt.date(p.first), small: true },
    ]} />`;
  }

  function DriftResults({ e }) {
    if (!e || !e.available) return html`<${Empty}>${(e && e.why) || "Synthetic drift experiment results not found."}<//>`;
    const vsN = Object.fromEntries(e.groups.filter((g) => g.reference === "normal").map((g) => [g.group, g]));
    const vsP = Object.fromEntries(e.groups.filter((g) => g.reference === "phase1").map((g) => [g.group, g]));
    const ctrl = e.groups.find((g) => g.reference === "normal_half");
    const base = vsP.normal || {};
    const confirmed = TYPES.filter((t) => (vsN[t] || {}).multivariate_alerts > 0);
    const f1 = (g) => (g && g.simulated.macro_f1);
    const mae = (g) => (g && g.simulated.mae);

    return html`
      <div class="h-row">
        <h3 class="h-plain">What changed? (${confirmed.length} of 5 drift types flagged by NannyML)</h3>
        <span><${Cite} file="phase3/docs/SYNTHETIC_EXPERIMENT_REPORT.md" label="Experiment Report" /> <${Cite} local=${true} label="analysis.json" /></span>
      </div>
      <div class="scenario-grid">${TYPES.map((t) => {
        const n = vsN[t] || {}, p = vsP[t] || {};
        const ok = n.multivariate_alerts > 0;
        const hurtsF1 = f1(p) != null && f1(base) - f1(p) > 0.05;
        const hurtsMae = mae(p) != null && mae(p) - mae(base) > 1.5;
        return html`<div class="scenario" key=${t}>
          <h4>${gname(t)}</h4>
          <p class="tiny muted" style=${{ margin: "0 0 8px" }}>${SCENARIO_TEXT[t]}</p>
          <div>${ok ? html`<${Status} s="done">Drift detected<//>` : html`<span class="tiny muted">Low drift signal</span>`}</div>
          <div class="small" style=${{ marginTop: "8px" }}><strong>${n.features_shifted}/14</strong> layout features shifted</div>
          <div class="small">F1 <strong>${fmt.n(f1(p), 2)}</strong> <span class="muted">(normal ${fmt.n(f1(base), 2)})</span></div>
          <div class="small">MAE <strong>${fmt.n(mae(p), 1)}</strong> <span class="muted">(normal ${fmt.n(mae(base), 1)})</span></div>
          <div class="tiny" style=${{ marginTop: "6px" }}>
            ${hurtsF1 ? html`<span class="status bad">Hurts Good/Bad</span>` : ""}
            ${hurtsMae ? html` <span class="status warn">Hurts score</span>` : ""}
          </div>
        </div>`;
      })}</div>

      <div class="grid-2" style=${{ marginTop: "22px" }}>
        <div>
          <h3 class="h-plain" style=${{ marginTop: 0 }}>Data drift: features shifted</h3>
          <p class="tiny muted">Out of 14 layout features vs normal READMEs (control = 0).</p>
          <${Bars} digits=${0} max=${14} items=${[
            ctrl && { label: "Control (no drift)", value: ctrl.features_shifted, alt: true },
            ...TYPES.map((t) => vsN[t] && ({ label: gname(t), value: vsN[t].features_shifted, hl: t === "drifted.vocabulary" })),
          ].filter(Boolean)} />
        </div>
        <div>
          <h3 class="h-plain" style=${{ marginTop: 0 }}>NannyML: Actual vs Estimated F1</h3>
          <p class="tiny muted">Burgundy = actual benchmark F1. Blue ring = NannyML CBPE estimate (no labels).</p>
          <${DotCompare} a="Actual F1" b="NannyML CBPE" min=${0.2} max=${1}
            rows=${["normal", ...TYPES].filter((t) => vsP[t]).map((t) => ({ label: gname(t), a: vsP[t].simulated.f1_good, b: vsP[t].estimated.f1_good_cbpe }))} />
        </div>
      </div>

      <div class="h-row">
        <h3 class="h-plain">NannyML results table</h3>
        <${Cite} file="phase3/monitoring/nannyml_job.py" label="nannyml_job.py" />
      </div>
      <${Table} columns=${[
        { label: "Drift Group", render: (r) => gname(r.group), strong: true },
        { label: "F1 (Actual)", right: true, render: (r) => fmt.n(r.simulated.f1_good, 3) },
        { label: "F1 (NannyML)", right: true, render: (r) => fmt.n(r.estimated.f1_good_cbpe, 3) },
        { label: "MAE (Actual)", right: true, render: (r) => fmt.n(r.simulated.mae, 2) },
        { label: "MAE (NannyML)", right: true, render: (r) => fmt.n(r.estimated.mae_dle, 2) },
        { label: "Pred. Good", right: true, render: (r) => fmt.pct(r.predicted_good_share, 0) },
      ]} rows=${["normal", ...TYPES].filter((t) => vsP[t]).map((t) => vsP[t])} rowClass=${(r) => (r.group === "drifted.vocabulary" ? "hl" : "")} />

      <div class="notice" style=${{ marginTop: "12px" }}>
        <strong>Key takeaway:</strong> Vocabulary drift hurt Good/Bad F1 most (dropped to ${fmt.n(f1(vsP["drifted.vocabulary"]), 2)}), while NannyML estimated ${fmt.n((vsP["drifted.vocabulary"] || { estimated: {} }).estimated.f1_good_cbpe, 2)}.
        Estimated metrics work as an early alarm, not proof — real human labels are still required before retraining.
      </div>`;
  }

  function TryExplain({ available }) {
    const [text, setText] = useState("");
    const [res, setRes] = useState(null);
    const [err, setErr] = useState(null);
    const [busy, setBusy] = useState(false);
    async function run() {
      setBusy(true); setErr(null); setRes(null);
      try {
        setRes(await RQA.api("/explain", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, top_k: 6 }) }));
      } catch (e) { setErr(e.message); } finally { setBusy(false); }
    }
    if (!available) return html`<${Empty} title="Explainer disabled">The /explain endpoint is not enabled on this server.<//>`;
    const r = res && res.regressor;
    return html`<div class="try">
      <textarea class="code" style=${{ minHeight: "100px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README here or click Use an example…"></textarea>
      <div class="toolbar" style=${{ marginTop: "10px", marginBottom: 0 }}>
        <button class="btn primary small" disabled=${!text.trim() || busy} onClick=${run}>${busy ? "Explaining…" : "Explain score (SHAP)"}</button>
        <button class="btn quiet small" onClick=${() => setText(RQA.SAMPLE_README)}>Use an example</button>
        <span class="tiny muted">Runs live via <code>POST /explain</code>. Text is never stored.</span>
      </div>
      ${err && html`<div class="notice error" style=${{ marginTop: "10px" }}>${err}</div>`}
      ${r && html`<p class="serif" style=${{ fontSize: "22px", margin: "14px 0 12px" }}>Predicted score: <strong>${fmt.n(r.score_clipped, 1)}</strong> <span class="small muted">(baseline average: ${fmt.n(r.base_value, 1)})</span></p>
        <div class="grid-2">
          <div><div class="sub-h">Pushed score UP</div><${Bars} digits=${1} unit=" pts" items=${r.raising_score.map((f) => ({ label: f.name, value: f.shap, alt: true }))} /></div>
          <div><div class="sub-h">Pushed score DOWN</div><${Bars} digits=${1} unit=" pts" items=${r.lowering_score.map((f) => ({ label: f.name, value: f.shap, neg: true }))} /></div>
        </div>`}
    </div>`;
  }

  function OverallShap({ g }) {
    const t = (g.tasks || {}).regressor || {};
    const share = t.group_share_of_mean_abs_shap || {};
    return html`<div style=${{ marginBottom: "18px" }}>
      <div class="sub-h">Global feature importance (SHAP on validation READMEs)</div>
      <div class="share-bar">
        <div style=${{ flex: share.structure || 0 }}>Layout <strong>${fmt.pct(share.structure, 0)}</strong></div>
        <div style=${{ flex: share.words_and_phrases || 0 }}>Words <strong>${fmt.pct(share.words_and_phrases, 0)}</strong></div>
      </div>
      <div style=${{ marginTop: "10px" }}>
        <${Bars} digits=${1} unit=" pts" items=${(g.tables.regressor || []).slice(0, 8).map((r) => ({ label: r.name, value: r.mean_abs_shap, hl: r.group === "structure", alt: r.group !== "structure" }))} />
      </div>
    </div>`;
  }

  function MonitoringExtra({ d }) {
    const shots = (d.screenshots || []).filter((f) => /streamlit/.test(f));
    return html`<div style=${{ marginBottom: "18px" }}>
      <div class="sub-h">Streamlit monitoring dashboard screenshots <${Source} kind="local" /> <${Source} kind="simulated" /></div>
      <p class="tiny muted">Run locally with: <code>streamlit run phase3/dashboard/app.py</code> → <a href="http://127.0.0.1:8501" target="_blank" rel="noopener">http://127.0.0.1:8501 ↗</a></p>
      ${shots.length > 0 && html`<div class="grid-2" style=${{ marginBottom: "14px" }}>${shots.slice(0, 2).map((f) =>
        html`<${Figure} key=${f} name=${f} caption=${"Streamlit dashboard" + (/SIMULATED/.test(f) ? " (SIMULATED)" : "")} />`)}</div>`}
      <div class="sub-h">Recorded monitoring runs</div>
      <${Table} max=${10} columns=${[
        { label: "When", render: (r) => when(r.created_at) },
        { label: "Kind", render: (r) => r.kind === "simulated" ? html`<${Source} kind="simulated" />` : r.kind === "production" ? html`<${Source} kind="live" />` : html`<${Source} kind="project_record" />` },
        { label: "Status", render: (r) => fmt.words(r.status) },
        { label: "Alerts", right: true, render: (r) => fmt.int(r.n_alerts) },
      ]} rows=${d.monitoring_runs} empty="None yet." />
    </div>`;
  }

  function RetrainingStatus() {
    const q = RQA.useAdmin("/admin/feedback");
    return html`<${Async} q=${q} what="Retraining gate">${(d) => {
      const need = (d.triggers || {}).min_new_eligible_samples || 50;
      const have = d.eligible_validated_samples || 0;
      return html`<div>
        <div class="sub-h">Retraining safety gate <${Cite} file="phase3/pipeline/retrain.py" label="retrain.py" /></div>
        <div class="meter big-meter"><span style=${{ width: Math.min(100, (have / need) * 100) + "%" }}></span></div>
        <p class="small" style=${{ marginTop: "6px" }}><strong>${have} / ${need}</strong> human-validated feedback samples collected. Retraining is <strong>never</strong> triggered automatically or from SIMULATED labels.</p>
      </div>`;
    }}<//>`;
  }

  // ================================================================== 4. API health
  S.health = function ApiHealth({ meta }) {
    const links = (RQA.useAuth().env || {}).links || {};
    const [tick, setTick] = useState(0);
    const q = RQA.useAdmin("/admin/app-metrics", [tick]);

    const topLinks = [
      { label: "Grafana", href: links.grafana_local || "http://127.0.0.1:3000", tag: "local", primary: true, title: "Start locally: docker compose -f phase3/monitoring/docker-compose.monitoring.yml up -d" },
      { label: "Prometheus", href: links.prometheus_local || "http://127.0.0.1:9090", tag: "local", title: "Prometheus local UI" },
      { label: "Raw /metrics", href: "/metrics", tag: "local" },
      { label: "GET /health", href: "/health", tag: "local" },
      { label: "Swagger /docs", href: "/docs", tag: "local" },
      { label: "alert_rules.yml", href: RQA.repoUrl("phase3/monitoring/prometheus/alert_rules.yml") },
    ];

    return html`
      <${Head} meta=${meta}
        built="Prometheus metrics at /metrics, local Grafana dashboard & alert rules, structured Python logging (never logs README text), and a 1,000-request benchmark."
        links=${topLinks} />

      <${Async} q=${q} what="API health">${(d) => html`
        <${LiveServerMetrics} m=${d.live} onRefresh=${() => setTick((t) => t + 1)} />
        <${SimBenchmark} t=${d.simulated} />

        <div class="h-row">
          <h3 class="h-plain">Grafana dashboard</h3>
          <${Cite} file="phase3/monitoring/grafana/dashboards/readme_quality_api.json" label="readme_quality_api.json" />
        </div>
        ${d.screenshots.includes("screens/grafana_synthetic_traffic_SIMULATED.jpg")
          ? html`<${Figure} name="screens/grafana_synthetic_traffic_SIMULATED.jpg" caption="Grafana dashboard during the 1,000-request benchmark run" />`
          : html`<${Empty}>Grafana screenshot not found.<//>`}

        <${LiveLogs} l=${d.logging} onRefresh=${() => setTick((t) => t + 1)} />

        <${More} label="More details: Grafana panels, Prometheus alert rules & how to start locally">
          ${d.grafana && html`<div class="sub-h">Dashboard panels (${d.grafana.panels.length})</div>
            <div class="term-cloud">${d.grafana.panels.map((p) => html`<span key=${p}>${p}</span>`)}</div>`}
          <div class="sub-h">Prometheus alert rules <${Cite} file="phase3/monitoring/prometheus/alert_rules.yml" label="alert_rules.yml" /></div>
          ${(d.alert_rules || []).map((r) => html`<p class="small" key=${r.alert}><strong>${r.alert}</strong> (${r.severity}, for ${r.for || "0m"}): ${r.summary}<br /><code class="tiny">${r.expr}</code></p>`)}
          <div class="sub-h">Start Prometheus & Grafana locally</div>
          <pre>docker compose -f phase3/monitoring/docker-compose.monitoring.yml up -d</pre>
          <p class="tiny muted" style=${{ marginTop: "8px" }}>Prometheus: http://127.0.0.1:9090 · Grafana: http://127.0.0.1:3000 · Phase 3 monitoring stays local (not deployed on Render).</p>
        <//>`}<//>`;
  };

  function LiveServerMetrics({ m, onRefresh }) {
    if (!m || !m.available) return html`<${Empty}>Prometheus metrics are disabled on this server.<//>`;
    const sv = m.series || {};
    const one = (k) => ((sv[k] || [])[0] || {}).value;
    const reqs = sv.requests || [];
    const byRoute = {};
    reqs.forEach((r) => {
      const k = r.labels.route;
      byRoute[k] = byRoute[k] || { route: k, ok: 0, err: 0 };
      byRoute[k][String(r.labels.status_code).startsWith("2") ? "ok" : "err"] += r.value;
    });
    const routes = Object.values(byRoute).sort((a, b) => b.ok + b.err - a.ok - a.err);
    const total = routes.reduce((a, r) => a + r.ok + r.err, 0);
    const errs = routes.reduce((a, r) => a + r.err, 0);
    const preds = (sv.predictions || []).reduce((a, r) => a + r.value, 0);
    const lat = m.latency_ms || {};
    const predLat = lat["/predict"] && lat["/predict"].mean != null ? fmt.n(lat["/predict"].mean, 1) + " ms" : "–";

    return html`
      <div class="toolbar" style=${{ justifyContent: "space-between", marginBottom: "10px" }}>
        <h3 class="h-plain" style=${{ margin: 0 }}>Server metrics (since startup)</h3>
        <span><button class="btn primary small" onClick=${onRefresh}>Refresh now</button> <${Cite} href="/metrics" label="/metrics" /></span>
      </div>
      <${Stats} items=${[
        { k: "Requests", v: fmt.int(total) },
        { k: "Errors (non-2xx)", v: fmt.int(errs) },
        { k: "Predictions", v: fmt.int(preds) },
        { k: "Avg /predict time", v: predLat },
        { k: "Models / DB", v: (one("models_loaded") === 1 ? "OK" : "Down") + " / " + (one("store_available") === 1 ? "Up" : "Down"), small: true },
      ]} />
      <${Table} max=${10} columns=${[
        { key: "route", label: "Endpoint", render: (r) => (r.route === "unmatched" ? html`<span class="small">404 (unknown route)</span>` : html`<code>${r.route}</code>`) },
        { label: "OK (2xx)", right: true, render: (r) => fmt.int(r.ok) },
        { label: "Errors", right: true, render: (r) => fmt.int(r.err) },
        { label: "Avg Response", right: true, render: (r) => (lat[r.route] && lat[r.route].mean != null ? fmt.n(lat[r.route].mean, 1) + " ms" : "–") },
      ]} rows=${routes} />`;
  }

  function SimBenchmark({ t }) {
    if (!t || !t.available) return null;
    const ok = (t.request_status || {}).success || 0;
    const lat = t.latency_ms || {};
    return html`
      <div class="h-row">
        <h3 class="h-plain">Load benchmark: 1,000 requests</h3>
        <${Cite} local=${true} label=${t.file} />
      </div>
      <${Stats} items=${[
        { k: "Total requests", v: fmt.int(t.n) },
        { k: "Succeeded (200)", v: fmt.int(ok) },
        { k: "Refused on purpose", v: fmt.int(t.n - ok), n: "invalid inputs tested" },
        ...Object.entries(lat).map(([ep, v]) => ({ k: ep + " latency", v: fmt.n(v.mean, 1) + " ms", n: `p50 ${fmt.n(v.p50, 1)} · p95 ${fmt.n(v.p95, 1)} ms` })),
      ]} />
      <div class="grid-2">
        <div><div class="sub-h">HTTP status codes</div>
          <${Bars} digits=${0} items=${Object.entries(t.http_status).map(([k, v]) => ({ label: "HTTP " + k, value: v, hl: k === "200", alt: k !== "200" }))} /></div>
        <div><div class="sub-h">Prediction outcomes</div>
          <${Bars} digits=${0} items=${["good", "borderline", "bad", "rejected"].filter((k) => t.prediction[k]).map((k) => ({ label: fmt.title(k), value: t.prediction[k], hl: k === "borderline" }))} /></div>
      </div>`;
  }

  function LiveLogs({ l, onRefresh }) {
    return html`
      <div class="h-row">
        <h3 class="h-plain">Recent Python logs</h3>
        <span><button class="btn secondary small" onClick=${onRefresh}>Refresh logs</button> <${Cite} file="phase3/core/logging_setup.py" label="logging_setup.py" /></span>
      </div>
      <p class="tiny muted" style=${{ marginTop: 0 }}>Logger <code>${l.logger}</code> (${l.level}). Newest first. README text is never logged.</p>
      <div class="log-box">${l.recent.length === 0 ? "No log lines yet. Score a README on the public site, then click Refresh logs." : l.recent.map((x, i) => html`<div key=${i}><span class=${"lv-" + x.level}>${x.time.replace("T", " ").slice(0, 19)} ${x.level.padEnd(7)}</span> ${x.logger}  ${x.message}</div>`)}</div>`;
  }

  // ================================================================== 5. Reproducibility
  S.reproducibility = function Reproducibility({ meta }) {
    const auth = RQA.useAuth();
    const repro = RQA.useAdmin("/admin/reproducibility");
    const [text, setText] = useState("");
    const [fileName, setFileName] = useState(null);
    const [res, setRes] = useState(null);
    const [busy, setBusy] = useState(false);
    const [err, setErr] = useState(null);
    const fileRef = useRef(null);

    async function run() {
      setBusy(true); setErr(null); setRes(null);
      try {
        setRes(await RQA.api("/admin/reproducibility/run", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Admin-Token": auth.token },
          body: JSON.stringify({ text }),
        }));
      } catch (e) { setErr(e.message); } finally { setBusy(false); }
    }

    function onFile(e) {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      setFileName(f.name);
      f.text().then(setText);
    }

    const topLinks = [
      { label: "registry_verification.json", href: RQA.repoUrl("phase2/app/registry/registry_verification.json") },
      { label: "dvc.yaml", href: RQA.repoUrl("dvc.yaml") },
      { label: "params.yaml", href: RQA.repoUrl("params.yaml") },
      { label: "Swagger /docs", href: "/docs", tag: "local" },
    ];

    return html`
      <${Head} meta=${meta}
        built="Live Run A vs Run B check (loads two separate copies of Model A in memory), fixed-seed training, DVC data hashes, and MD5 model checksums."
        links=${topLinks} />

      <div class="try">
        <div class="side-head">
          <strong>Live Demo: Upload or paste one README (Run A vs Run B)</strong>
          <span>${fileName ? html`<span class="pill good">${fileName}</span> ` : ""}</span>
        </div>
        <div class="toolbar" style=${{ marginBottom: "10px" }}>
          <button class="btn secondary small" onClick=${() => fileRef.current && fileRef.current.click()}>Upload README file</button>
          <button class="btn quiet small" onClick=${() => { setFileName("example_tinycsv.md"); setText(RQA.SAMPLE_README); }}>Use an example</button>
          <input ref=${fileRef} type="file" accept=".md,.txt,.markdown,.rst,text/plain" style=${{ display: "none" }} onChange=${onFile} />
          <span class="tiny muted">Server loads Model A twice independently, scores both, and checks exact equality.</span>
        </div>
        <textarea class="code" style=${{ minHeight: "115px" }} value=${text} onChange=${(e) => { setFileName(null); setText(e.target.value); }} placeholder="Upload a README file above, click Use an example, or paste Markdown here…"></textarea>
        <div class="toolbar" style=${{ marginTop: "10px", marginBottom: 0 }}>
          <button class="btn primary" onClick=${run} disabled=${busy || !text.trim()}>
            ${busy ? html`<span class="spinner"></span> Loading Model A twice…` : "Compare Run A vs Run B"}
          </button>
          <span class="tiny muted">Text is never stored. Check is logged in <a href="#/admin/audit">6. Audit log</a> (SHA-256 hash only).</span>
        </div>
      </div>

      ${err && html`<div class="notice error" style=${{ marginTop: "14px" }}>${err}</div>`}
      ${res && html`
        <div class=${"verdict-banner " + (res.match ? "match" : "mismatch")} role="status">${res.match ? "MATCH — IDENTICAL RESULTS" : "MISMATCH FOUND"}</div>
        <p class="small muted" style=${{ textAlign: "center" }}>
          ${res.match ? "Both independently loaded copies of Model A returned identical predictions to the last decimal." : "Differences found between Run A and Run B."}
          ${res.audit_event_id ? html` · <a href="#/admin/audit">View audit log →</a>` : ""}
        </p>
        <div class="runs">${res.runs.map((r) => html`<div class="run-card" key=${r.run}>
          <div class="eyebrow">Run ${r.run} (independent load)</div>
          <div class="score">${fmt.n(r.score, 2)}</div>
          <div><span class=${"verdict " + (r.label === "good" ? "good" : "bad")}>${r.label === "good" ? "Good" : "Bad"}</span> <span class="small muted">P(Good) ${fmt.n(r.prob_good, 4)}</span></div>
          <${KV} items=${[
            ["Model", Object.entries(r.versions).map(([k, v]) => (/classifier/.test(k) ? "Classifier " : /regressor/.test(k) ? "Regressor " : k + " ") + v).join(" · ")],
            ["Loaded from", r.model_source],
            ["Load time", `${r.load_seconds}s at ${when(r.loaded_at)}`],
            ["Input SHA-256", html`<code title=${r.input_sha256}>${fmt.short(r.input_sha256, 16)}</code>`],
            ["Memory IDs", html`<code class="tiny">${r.object_ids.join(" ")}</code>`],
          ]} />
        </div>`)}</div>

        <div class="h-row"><h3 class="h-plain">Field-by-field comparison</h3>
          <span class="tiny muted">Separate objects in memory: <strong>${res.independent_objects ? "Yes ✓" : "No"}</strong></span></div>
        <div class="table-wrap"><table class="data cmp-table"><thead><tr><th>Field</th><th>Run A</th><th>Run B</th><th>Match?</th></tr></thead><tbody>
          ${res.compared.map((c) => html`<tr key=${c.field}><td>${c.field}</td>
            <td><code class="tiny">${typeof c.a === "object" ? JSON.stringify(c.a) : String(c.a)}</code></td>
            <td><code class="tiny">${typeof c.b === "object" ? JSON.stringify(c.b) : String(c.b)}</code></td>
            <td class=${c.same ? "same" : "diff"}>${c.same ? "MATCH" : "MISMATCH"}</td></tr>`)}
        </tbody></table></div>`}

      <div class="h-row">
        <h3 class="h-plain">Historical verification: 145 of 145 identical</h3>
        <${Cite} file="phase2/app/registry/registry_verification.json" label="registry_verification.json" />
      </div>
      <${Async} q=${repro} what="Reproducibility proof">${(d) => {
        const h = d.historical;
        return html`
          ${h ? html`<div class=${"big-status " + (h.identical ? "good" : "bad")}><span class="dot"></span>
            <div><div class="big">${h.identical ? `${h.n_texts} of ${h.n_texts} predictions identical` : "Differences found"}</div>
              <div class="small muted">MLflow registry models vs saved disk files on ${h.texts} (recorded ${h.recorded || ""}).</div></div></div>`
            : html`<${Empty}>Saved verification file not found.<//>`}

          <${More} label="More details: training reproducibility checks, checksums & rebuild commands">
            <div class="check-list" style=${{ marginBottom: "14px" }}>
              ${(d.pipeline_checks || []).filter((c) => /reproducible|tfidf|threshold/.test(c.check)).map((c) => html`
                <div key=${c.check}><${Status} s=${c.passed ? "done" : "problem"} /> ${fmt.title(c.check)}</div>`)}
            </div>
            <${KV} items=${[
              ["Running code commit", html`<code>${d.code_version}</code>`],
              ...Object.entries(d.model_checksums || {}).map(([k, v]) => [k, html`<code class="tiny">${v}</code>`]),
              ...(d.dvc_tracked || []).map((t) => [t.file, html`<code class="tiny">${t.md5}</code>`]),
            ]} />
            <div class="sub-h">Rebuild from scratch</div>
            <pre>${(d.how_to_reproduce || []).join("\n")}</pre>
          <//>`;
      }}<//>`;
  };
})();
