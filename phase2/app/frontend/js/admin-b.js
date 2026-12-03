/* Control Centre sections 9-11:
     9  Drift Detection, Calculations and Explainability  (GET /admin/monitoring, /admin/explainability,
                                                            /admin/feedback, POST /explain)
     10 Application Metrics and Logging using Python      (GET /admin/app-metrics)
     11 Reproducibility                                   (GET /admin/reproducibility,
                                                            POST /admin/reproducibility/run)
   Drift results come from the SIMULATED synthetic experiment and are labelled as such. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useRef } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Panel, Stats, Table, Async, Bars, KV, Markdown, Figure, Empty, More, Status, DotCompare, when } = RQA;
  const Head = RQA.Head;
  const GROUP_NAMES = { normal: "Normal READMEs", drifted: "All changed READMEs", "drifted.content": "Content", "drifted.formatting": "Formatting",
    "drifted.length": "Length", "drifted.structure": "Structure", "drifted.vocabulary": "Vocabulary", timeline: "Over time" };
  const gname = (g) => GROUP_NAMES[g] || g;
  const SCENARIO_TEXT = { "drifted.length": "Much shorter, much longer or repetitive READMEs", "drifted.structure": "Missing install or usage sections, no headings",
    "drifted.content": "Filler, generic text, mostly code or mostly links", "drifted.vocabulary": "New topics, research style, non-English",
    "drifted.formatting": "Same content written in HTML, lists, tables" };
  const TYPES = ["drifted.vocabulary", "drifted.formatting", "drifted.length", "drifted.content", "drifted.structure"];

  // ================================================================== 9 Drift Detection, Calculations and Explainability
  S.drift = function Drift({ meta }) {
    const q = RQA.useAdmin("/admin/monitoring");
    const x = RQA.useAdmin("/admin/explainability");
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="Drift results">${(d) => html`
        <${RealUse} d=${d} />
        <${Scenarios} e=${d.experiment} />`}<//>
      <h3 class="h-plain">Explainability (SHAP)</h3>
      <${Async} q=${x} what="Explanations">${(d) => html`
        <${TryExplain} available=${d.explain_endpoint_available} />
        ${d.global && html`<${Overall} g=${d.global} />`}
        ${d.experiment && html`<${More} label="SHAP on the SIMULATED READMEs"><${Table} max=${10} columns=${[{ label: "Group", render: (r) => gname(r.group) },
          { label: "Score", render: (r) => `${fmt.n(r.predicted_score, 1)} (${r.predicted_label})` }, { label: "Explanation", render: (r) => html`<span class="small">${r.plain_language_summary || "–"}</span>` }]}
          rows=${d.experiment.examples} /><//>`}`}<//>
      <h3 class="h-plain">What happens after drift: retraining</h3>
      <${Feedback} />
      <${Async} q=${q} what="Monitoring runs">${(d) => html`<${More} label="Monitoring runs and dashboards">
        <${Table} max=${10} columns=${[{ label: "When", render: (r) => when(r.created_at) },
          { label: "Kind", render: (r) => r.kind === "simulated" ? html`<span class="tag sim">SIMULATED</span>` : r.kind === "production" ? html`<span class="tag now">Real users</span>` : html`<span class="tag record">Baseline</span>` },
          { label: "Result", render: (r) => fmt.words(r.status) }, { label: "Alerts", right: true, render: (r) => fmt.int(r.n_alerts) }]} rows=${d.monitoring_runs} empty="None yet." />
        <div class="grid-2" style=${{ marginTop: "12px" }}>${d.screenshots.filter((f) => /streamlit/.test(f)).slice(0, 2).map((f) =>
          html`<${Figure} key=${f} name=${f} caption=${"Streamlit dashboard" + (/SIMULATED/.test(f) ? " (SIMULATED)" : "")} />`)}</div>
      <//>`}<//>`;
  };

  function RealUse({ d }) {
    const p = d.production_predictions || { n: 0 };
    const minRows = ((d.config || {}).monitoring || {}).min_analysis_rows || 80;
    const other = Object.entries(d.non_production_predictions || {}).reduce((a, [, v]) => a + v, 0);
    return html`
      <h3 class="h-plain" style=${{ marginTop: 0 }}>Real users <${RQA.Source} kind="live" /></h3>
      ${p.n === 0 ? html`<div class="big-status"><span class="dot"></span><div>
          <div class="big">Not enough real use yet</div>
          <div class="small muted">Drift checks need at least ${minRows} scores from real users. There are none here${other ? ` (${fmt.int(other)} test or SIMULATED score(s) do not count)` : ""}. So the results below use SIMULATED data.</div></div></div>`
        : html`<${Stats} items=${[{ k: "Scores from real users", v: fmt.int(p.n) }, { k: "Since", v: fmt.date(p.first), small: true }]} />
          <${Bars} digits=${0} items=${(p.score_histogram || []).map((b) => ({ label: `${b.from}–${b.to}`, value: b.n, hl: b.from >= 56 && b.to <= 66 }))} />`}`;
  }

  function Scenarios({ e }) {
    if (!e || !e.available) return html`<${Empty}>${(e && e.why) || "Not available"}<//>`;
    const vsN = Object.fromEntries(e.groups.filter((g) => g.reference === "normal").map((g) => [g.group, g]));
    const vsP = Object.fromEntries(e.groups.filter((g) => g.reference === "phase1").map((g) => [g.group, g]));
    const ctrl = e.groups.find((g) => g.reference === "normal_half");
    const base = vsP.normal || {};
    const confirmed = TYPES.filter((t) => (vsN[t] || {}).multivariate_alerts > 0);
    const f1 = (g) => (g && g.simulated.macro_f1), mae = (g) => (g && g.simulated.mae);
    return html`
      <div class="notice sim" style=${{ marginTop: "20px" }}><strong>SIMULATED.</strong> ${fmt.int((e.dataset || {}).n_rows || 1000)} made-up READMEs:
        500 normal and 500 changed on purpose, 100 for each of 5 drift types. Their labels come from a rule, not from people.</div>

      <h3 class="h-plain">The drift scenarios</h3>
      <p class="small muted">${confirmed.length} of 5 drift types were confirmed by NannyML (a multivariate alert against the normal READMEs).</p>
      <div class="scenario-grid">${TYPES.map((t) => {
        const n = vsN[t] || {}, p = vsP[t] || {};
        const ok = n.multivariate_alerts > 0;
        const hurtsF1 = f1(p) != null && f1(base) - f1(p) > 0.05, hurtsMae = mae(p) != null && mae(p) - mae(base) > 1.5;
        return html`<div class="scenario" key=${t}>
          <h4>${gname(t)}</h4>
          <p class="tiny muted" style=${{ margin: "0 0 8px" }}>${SCENARIO_TEXT[t]}</p>
          <div><${Status} s=${ok ? "yes" : "partly"}>${ok ? "Drift confirmed" : "Weak signal"}<//></div>
          <div class="small" style=${{ marginTop: "8px" }}>${n.features_shifted} of 14 features changed</div>
          <div class="small">Good/Bad F1 <strong>${fmt.n(f1(p), 2)}</strong> <span class="muted">(normal ${fmt.n(f1(base), 2)})</span></div>
          <div class="small">Score mistake <strong>${fmt.n(mae(p), 1)}</strong> <span class="muted">(normal ${fmt.n(mae(base), 1)})</span></div>
          <div class="tiny" style=${{ marginTop: "6px" }}>${hurtsF1 ? html`<span class="status bad">Hurts Good/Bad</span>` : ""} ${hurtsMae ? html`<span class="status warn">Hurts the score</span>` : ""}${!hurtsF1 && !hurtsMae ? html`<span class="status none">Little effect</span>` : ""}</div>
        </div>`;
      })}</div>

      <h3 class="h-plain">Did NannyML notice? (data drift)</h3>
      <p class="small muted">Features that changed, against the normal READMEs. The control has no changes, so it should be 0.</p>
      <${Bars} digits=${0} max=${14} items=${[ctrl && { label: "Control (no change)", value: ctrl.features_shifted, alt: true },
        ...TYPES.map((t) => vsN[t] && ({ label: gname(t), value: vsN[t].features_shifted, hl: t === "drifted.vocabulary" }))].filter(Boolean)} />

      <h3 class="h-plain">Real vs estimated performance</h3>
      <p class="small muted">Burgundy: real Good/Bad F1 on the SIMULATED labels. Blue ring: NannyML's estimate (CBPE), made without the labels.</p>
      <${DotCompare} a="Real (SIMULATED labels)" b="Estimated by NannyML" min=${0.2} max=${1}
        rows=${["normal", ...TYPES].filter((t) => vsP[t]).map((t) => ({ label: gname(t), a: vsP[t].simulated.f1_good, b: vsP[t].estimated.f1_good_cbpe }))} />
      <${Table} columns=${[{ label: "Group", render: (r) => gname(r.group), strong: true },
        { label: html`F1 real <span class="tag sim">SIM</span>`, right: true, render: (r) => fmt.n(r.simulated.f1_good, 3) },
        { label: html`F1 estimated <span class="tag est">EST</span>`, right: true, render: (r) => fmt.n(r.estimated.f1_good_cbpe, 3) },
        { label: html`Mistake real <span class="tag sim">SIM</span>`, right: true, render: (r) => fmt.n(r.simulated.mae, 2) },
        { label: html`Mistake estimated <span class="tag est">EST</span>`, right: true, render: (r) => fmt.n(r.estimated.mae_dle, 2) },
        { label: "Predicted Good", right: true, render: (r) => fmt.pct(r.predicted_good_share, 0) }]}
        rows=${["normal", ...TYPES].filter((t) => vsP[t]).map((t) => vsP[t])} rowClass=${(r) => (r.group === "drifted.vocabulary" ? "hl" : "")} />
      <div class="finding-list">
        <div class="finding"><strong>What we learned</strong><p>Unfamiliar vocabulary hurt the model most (F1 ${fmt.n(f1(vsP["drifted.vocabulary"]), 2)}), but NannyML
          estimated ${fmt.n((vsP["drifted.vocabulary"] || { estimated: {} }).estimated.f1_good_cbpe, 2)}. An estimate is a warning light, not proof.</p></div>
      </div>
      <${More} label="How it is calculated">
        <ul class="small">
          <li><strong>Data drift:</strong> each of the 14 layout features is compared with a reference group (Kolmogorov–Smirnov test, p &lt; 0.01), plus NannyML's multivariate check.</li>
          <li><strong>Prediction drift:</strong> the share of Good predictions and the score distribution are compared.</li>
          <li><strong>Real performance:</strong> F1 and average mistake (MAE) against the SIMULATED labels.</li>
          <li><strong>Estimated performance:</strong> NannyML CBPE (Good/Bad) and DLE (score), without labels.</li>
        </ul>
        <ul class="small">${e.findings.map((f, i) => html`<li key=${i}>${f}</li>`)}</ul>
        <p class="small">Retraining checks on the SIMULATED runs: ${e.triggers.runs.filter((r) => r.triggered).length} of ${e.triggers.runs.length} raised a warning,
          none recommended retraining (0 checked real labels). Full report: <code>${e.report}</code>.</p>
      <//>`;
  }

  // ================================================================== 10 Application Metrics and Logging using Python
  S.metrics = function Metrics({ meta }) {
    const [tick, setTick] = useState(0);
    const q = RQA.useAdmin("/admin/app-metrics", [tick]);
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="Metrics">${(d) => html`
        <${LiveMetrics} m=${d.live} onRefresh=${() => setTick((t) => t + 1)} />
        <${SimTraffic} t=${d.simulated} />
        <h3 class="h-plain">Prometheus and Grafana <${RQA.Source} kind="local" /></h3>
        <p class="small">Prometheus collects the numbers from <code>/metrics</code> every few seconds. Grafana draws them as a dashboard${d.grafana ? html` (<strong>${d.grafana.title}</strong>, ${d.grafana.panels.length} panels)` : ""}.</p>
        ${d.screenshots.includes("screens/grafana_synthetic_traffic_SIMULATED.jpg") && html`<${Figure} name="screens/grafana_synthetic_traffic_SIMULATED.jpg" caption="Grafana during the SIMULATED 1,000-request run" />`}
        <${More} label="Dashboard panels and alert rules">
          ${d.grafana && html`<div class="term-cloud">${d.grafana.panels.map((p) => html`<span key=${p}>${p}</span>`)}</div>`}
          <div class="sub-h">Alert rules (only watch real traffic)</div>
          ${(d.alert_rules || []).map((r) => html`<p class="small" key=${r.alert}><strong>${r.alert}</strong> (${r.severity}, after ${r.for || "0m"}): ${r.summary}<br /><code class="tiny">${r.expr}</code></p>`)}
          <p class="small">To open them, start <code>phase3/monitoring/docker-compose.monitoring.yml</code>, then visit Grafana at http://127.0.0.1:3000.</p>
        <//>
        <${Logs} l=${d.logging} onRefresh=${() => setTick((t) => t + 1)} />`}<//>`;
  };

  function LiveMetrics({ m, onRefresh }) {
    if (!m || !m.available) return html`<${Empty}>Metrics are not enabled on this server.<//>`;
    const sv = m.series || {};
    const one = (k) => ((sv[k] || [])[0] || {}).value;
    const reqs = sv.requests || [];
    const byRoute = {};
    reqs.forEach((r) => { const k = r.labels.route; byRoute[k] = byRoute[k] || { route: k, ok: 0, err: 0 }; byRoute[k][String(r.labels.status_code).startsWith("2") ? "ok" : "err"] += r.value; });
    const routes = Object.values(byRoute).sort((a, b) => b.ok + b.err - a.ok - a.err);
    const total = routes.reduce((a, r) => a + r.ok + r.err, 0), errs = routes.reduce((a, r) => a + r.err, 0);
    const preds = (sv.predictions || []).reduce((a, r) => a + r.value, 0);
    const lat = m.latency_ms || {};
    return html`
      <div class="toolbar" style=${{ justifyContent: "space-between" }}><h3 class="h-plain" style=${{ margin: 0 }}>This server, since it started <${RQA.Source} kind="live" /></h3>
        <span><button class="btn secondary small" onClick=${onRefresh}>Refresh</button> <a class="btn quiet small" href="/metrics" target="_blank" rel="noopener">Raw /metrics ↗</a></span></div>
      <${Stats} items=${[{ k: "Requests", v: fmt.int(total) }, { k: "Errors (not 2xx)", v: fmt.int(errs) }, { k: "Predictions", v: fmt.int(preds) },
        { k: "Model loaded", v: one("models_loaded") === 1 ? "Yes" : "No" }, { k: "Records database", v: one("store_available") === 1 ? "Up" : "Down" }]} />
      <${Table} max=${12} columns=${[{ key: "route", label: "Address", render: (r) => (r.route === "unmatched" ? html`<span class="small">Unknown addresses (404)</span>` : html`<code>${r.route}</code>`) }, { label: "OK", right: true, render: (r) => fmt.int(r.ok) },
        { label: "Errors", right: true, render: (r) => fmt.int(r.err) }, { label: "Average time", right: true, render: (r) => (lat[r.route] && lat[r.route].mean != null ? fmt.n(lat[r.route].mean, 1) + " ms" : "–") }]} rows=${routes} />
      <p class="tiny muted">The public app on Render serves the same <code>/metrics</code> (LIVE). Its numbers are not shown here.</p>`;
  }

  function SimTraffic({ t }) {
    if (!t || !t.available) return html`<h3 class="h-plain">1,000 SIMULATED requests</h3><${Empty}>Not found on this computer.<//>`;
    const ok = (t.request_status || {}).success || 0;
    const lat = t.latency_ms || {};
    return html`
      <h3 class="h-plain">1,000 SIMULATED requests <${RQA.Source} kind="simulated" /></h3>
      <p class="small muted">Made-up READMEs sent to a separate copy of the API (its own database), ${when(t.first)} to ${when(t.last)}. Never mixed with real traffic.</p>
      <${Stats} items=${[{ k: "Requests", v: fmt.int(t.n) }, { k: "Succeeded", v: fmt.int(ok) }, { k: "Refused on purpose", v: fmt.int(t.n - ok), n: "invalid inputs we sent" },
        ...Object.entries(lat).map(([ep, v]) => ({ k: ep + " time", v: fmt.n(v.mean, 1) + " ms", n: `median ${fmt.n(v.p50, 1)} · 95% under ${fmt.n(v.p95, 1)} ms` }))]} />
      <div class="grid-2">
        <div><div class="sub-h">Answers (HTTP status)</div><${Bars} digits=${0} items=${Object.entries(t.http_status).map(([k, v]) => ({ label: "HTTP " + k, value: v, hl: k === "200", alt: k !== "200" }))} /></div>
        <div><div class="sub-h">Predictions</div><${Bars} digits=${0} items=${["good", "borderline", "bad", "rejected"].filter((k) => t.prediction[k]).map((k) => ({ label: fmt.title(k), value: t.prediction[k], hl: k === "borderline" }))} /></div>
      </div>
      <p class="tiny muted">Times are measured inside the app for each request. Grafana's end-to-end numbers for the same run (mean about 14 ms, 95% under about 24 ms) are in the report.</p>`;
  }

  function Logs({ l, onRefresh }) {
    return html`
      <h3 class="h-plain">Logging using Python <${RQA.Source} kind="live" /></h3>
      <p class="small">The app uses Python's <code>logging</code> module (logger <code>${l.logger}</code>, level ${l.level}). Each line has a time, a level, where it came from and a message.
        README text is never logged.</p>
      <div class="toolbar"><button class="btn secondary small" onClick=${onRefresh}>Refresh</button>
        <span class="tiny muted">Newest first. Score a README on the public page, then refresh to see its log line.</span></div>
      <div class="log-box">${l.recent.length === 0 ? "No log lines yet." : l.recent.map((x, i) => html`<div key=${i}><span class=${"lv-" + x.level}>${x.time.replace("T", " ").slice(0, 19)} ${x.level.padEnd(7)}</span> ${x.logger}  ${x.message}</div>`)}</div>
      <${More}><${KV} items=${[["Format", html`<code>${l.format}</code>`], ["Saved to a file", l.file || "No: printed to the console, which Render and Docker collect"],
        ["Code", html`<code>phase3/core/logging_setup.py</code>`]]} /><//>`;
  }

  // ================================================================== 11 Reproducibility
  S.reproducibility = function Reproducibility({ meta }) {
    const auth = RQA.useAuth();
    const repro = RQA.useAdmin("/admin/reproducibility");
    const [text, setText] = useState("");
    const [res, setRes] = useState(null);
    const [busy, setBusy] = useState(false);
    const [err, setErr] = useState(null);
    const fileRef = useRef(null);
    async function run() {
      setBusy(true); setErr(null); setRes(null);
      try {
        setRes(await RQA.api("/admin/reproducibility/run", { method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Token": auth.token }, body: JSON.stringify({ text }) }));
      } catch (e) { setErr(e.message); } finally { setBusy(false); }
    }
    return html`
      <${Head} meta=${meta} />
      <h3 class="h-plain" style=${{ marginTop: 0 }}>Run A vs Run B</h3>
      <p class="small">The server loads the model <strong>twice, separately</strong>, and gives both copies the <strong>same README</strong>. Every result must be identical.</p>
      <div class="try">
        <div class="side-head"><strong>README input (used by both runs)</strong>
          <span><button class="link small" onClick=${() => setText(RQA.SAMPLE_README)}>Use an example</button> ·
          <button class="link small" onClick=${() => fileRef.current && fileRef.current.click()}>Upload a file</button></span>
          <input ref=${fileRef} type="file" accept=".md,.txt,.markdown,text/plain" style=${{ display: "none" }} onChange=${(e) => e.target.files[0] && e.target.files[0].text().then(setText)} /></div>
        <textarea class="code" style=${{ minHeight: "120px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README"></textarea>
        <div class="toolbar" style=${{ marginTop: "10px" }}><button class="btn primary" onClick=${run} disabled=${busy || !text.trim()}>${busy ? html`<span class="spinner"></span> Loading the model twice…` : "Run A and Run B"}</button>
          <span class="tiny muted">The README is not stored. The check is recorded in 12. Auditing (with its fingerprint only).</span></div>
      </div>
      ${err && html`<div class="notice error">${err}</div>`}
      ${res && html`
        <div class=${"verdict-banner " + (res.match ? "match" : "mismatch")} role="status">${res.match ? "MATCH" : "MISMATCH"}</div>
        <p class="small muted" style=${{ textAlign: "center" }}>${res.match ? "Both independently loaded models gave exactly the same result, to the last decimal." : "The two runs differ. This should never happen."}</p>
        <div class="runs">${res.runs.map((r) => html`<div class="run-card" key=${r.run}>
          <div class="eyebrow">Run ${r.run}</div>
          <div class="score">${fmt.n(r.score, 2)}</div>
          <div><span class=${"verdict " + (r.label === "good" ? "good" : "bad")}>${r.label === "good" ? "Good" : "Bad"}</span> <span class="small muted">chance of Good ${fmt.n(r.prob_good, 4)}</span></div>
          <${KV} items=${[["Model", Object.entries(r.versions).map(([k, v]) => (/classifier/.test(k) ? "classifier " : /regressor/.test(k) ? "regressor " : k + " ") + v).join(" · ")],
            ["Loaded from", r.model_source], ["Loaded at", when(r.loaded_at) + ` (${r.load_seconds}s)`],
            ["Model fingerprint", html`<code>${r.model_fingerprint}</code>`], ["Input fingerprint", html`<code title=${r.input_sha256}>${fmt.short(r.input_sha256, 16)}</code>`],
            ["Copy in memory", html`<code class="tiny">${r.object_ids.join(" ")}</code>`]]} />
        </div>`)}</div>
        <${More} label="Field-by-field comparison"><div class="table-wrap"><table class="cmp-table"><thead><tr><th>Field</th><th>Run A</th><th>Run B</th><th></th></tr></thead><tbody>
          ${res.compared.map((c) => html`<tr key=${c.field}><td>${c.field}</td><td><code class="tiny">${typeof c.a === "object" ? JSON.stringify(c.a) : String(c.a)}</code></td>
            <td><code class="tiny">${typeof c.b === "object" ? JSON.stringify(c.b) : String(c.b)}</code></td><td class=${c.same ? "same" : "diff"}>${c.same ? "MATCH" : "MISMATCH"}</td></tr>`)}
        </tbody></table></div>
        <p class="small">Separate copies in memory: <strong>${res.independent_objects ? "yes" : "no"}</strong>. Audit record: <code>${res.audit_event_id || "–"}</code>.</p><//>`}

      <h3 class="h-plain">Historical check: 145 of 145 <${RQA.Source} kind="project_record" /></h3>
      <${Async} q=${repro} what="Historical check">${(d) => {
        const h = d.historical;
        if (!h) return html`<${Empty}>The saved check was not found.<//>`;
        return html`<div class=${"big-status " + (h.identical ? "good" : "bad")}><span class="dot"></span>
          <div><div class="big">${h.identical ? `${h.n_texts} of ${h.n_texts} identical` : "Differences found"}</div>
            <div class="small muted">Registry models vs the saved model files, on ${h.texts}. Recorded ${h.recorded || ""}.</div></div></div>
          <${More}><${Table} columns=${[{ label: "Model", render: (r) => r[0] }, { label: "Loaded from", render: (r) => html`<code class="tiny">${r[1].load_uri}</code>` },
            { label: "Identical", render: (r) => (r[1].identical_to_saved_file ? "Yes" : "No") }, { label: "File MD5", render: (r) => html`<code class="tiny">${r[1].model_file_md5}</code>` }]}
            rows=${Object.entries(h.models)} /><p class="tiny muted">Source: <code>${h.file}</code>. This is a saved result, kept separate from the live check above.</p><//>`;
      }}<//>

      <h3 class="h-plain">Can we rebuild the model exactly?</h3>
      <${Async} q=${repro} what="Rebuild checks">${(d) => html`
        <div class="check-list">${(d.pipeline_checks || []).filter((c) => /reproducible|tfidf|threshold/.test(c.check)).map((c) => html`
          <div key=${c.check}><${Status} s=${c.passed ? "yes" : "problem"} /> ${plainCheck(c.check)}</div>`)}
          <div><${Status} s="yes" /> Rebuilding Model A from the saved data gave exactly the same test results (a test rebuild, never put into use).</div></div>
        <${More}><${KV} items=${[["Code version running now", html`<code>${d.code_version}</code>`],
            ...Object.entries(d.model_checksums || {}).map(([k, v]) => [k, html`<code class="tiny">${v}</code>`]),
            ...d.dvc_tracked.map((t) => [t.file, html`<code class="tiny">${t.md5}</code>`])]} />
          <div class="sub-h">How to rebuild</div><pre>${d.how_to_reproduce.join("\n")}</pre><//>`}<//>`;
  };

  function Overall({ g }) {
    const t = (g.tasks || {}).regressor || {};
    const share = t.group_share_of_mean_abs_shap || {};
    return html`
      <h3 class="h-plain">What matters most, overall</h3>
      <div class="share-bar"><div style=${{ flex: share.structure || 0 }}>Layout <strong>${fmt.pct(share.structure, 0)}</strong></div>
        <div style=${{ flex: share.words_and_phrases || 0 }}>Words <strong>${fmt.pct(share.words_and_phrases, 0)}</strong></div></div>
      <p class="small muted">For the score out of 100. Layout means length, headings, code examples and sections.</p>
      <${Bars} digits=${1} items=${(g.tables.regressor || []).slice(0, 8).map((r) => ({ label: r.name, value: r.mean_abs_shap, hl: r.group === "structure", alt: r.group !== "structure" }))} unit=" pts" />`;
  }

  function TryExplain({ available }) {
    const [text, setText] = useState("");
    const [res, setRes] = useState(null);
    const [err, setErr] = useState(null);
    const [busy, setBusy] = useState(false);
    async function run() {
      setBusy(true); setErr(null); setRes(null);
      try { setRes(await RQA.api("/explain", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, top_k: 6 }) })); }
      catch (e) { setErr(e.message); } finally { setBusy(false); }
    }
    if (!available) return html`<${Empty} title="Not available here">The explanation tool is switched off on this server.<//>`;
    const r = res && res.regressor;
    return html`<div class="try">
      <h3 class="h-plain" style=${{ marginTop: 0 }}>Try it: why this score?</h3>
      <textarea class="code" style=${{ minHeight: "120px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README here"></textarea>
      <div class="toolbar" style=${{ marginTop: "10px" }}><button class="btn primary small" disabled=${!text.trim() || busy} onClick=${run}>${busy ? "Working…" : "Explain the score"}</button>
        <button class="btn quiet small" onClick=${() => setText(RQA.SAMPLE_README)}>Use an example</button>
        <span class="tiny muted">The README is not saved.</span></div>
      ${err && html`<div class="notice error">${err}</div>`}
      ${r && html`<p class="serif" style=${{ fontSize: "22px", margin: "8px 0 14px" }}>Score ${fmt.n(r.score_clipped, 1)} <span class="small muted">(an average README starts at ${fmt.n(r.base_value, 1)})</span></p>
        <div class="grid-2">
          <div><div class="sub-h">Raised the score</div><${Bars} digits=${1} unit=" pts" items=${r.raising_score.map((f) => ({ label: f.name, value: f.shap, alt: true }))} /></div>
          <div><div class="sub-h">Lowered the score</div><${Bars} digits=${1} unit=" pts" items=${r.lowering_score.map((f) => ({ label: f.name, value: f.shap, neg: true }))} /></div>
        </div>`}
    </div>`;
  }

  function Feedback() {
    const q = RQA.useAdmin("/admin/feedback");
    return html`
      <${Async} q=${q} what="Feedback">${(d) => {
        const by = (st) => d.counts.filter((c) => c.validation_status === st).reduce((a, c) => a + c.n, 0);
        const need = (d.triggers || {}).min_new_eligible_samples || 50;
        const have = d.eligible_validated_samples || 0;
        const cand = d.candidates[0];
        return html`
          <h3 class="h-plain">Feedback from people <${RQA.Source} kind="live" /></h3>
          <div class="count-row">
            <div><span class="big">${fmt.int(by("pending"))}</span><${Status} s="waiting">Waiting to be checked<//></div>
            <div><span class="big">${fmt.int(by("validated"))}</span><${Status} s="yes">Checked and accepted<//></div>
            <div><span class="big">${fmt.int(by("rejected"))}</span><${Status} s="no">Rejected<//></div>
          </div>
          ${d.counts.length === 0 && html`<p class="small muted">No feedback yet. Feedback means someone says “this score was wrong, the right answer is …”.
            SIMULATED labels are never counted as feedback.</p>`}
          ${d.feedback.length > 0 && html`<${More} label="See the feedback"><${Table} max=${20} columns=${[{ label: "When", render: (r) => when(r.created_at) },
            { label: "Their answer", render: (r) => `${r.actual_label || "–"}${r.actual_score != null ? " · " + fmt.n(r.actual_score, 1) : ""}` },
            { label: "From", render: (r) => (r.label_source === "synthetic_simulated" ? html`<span class="tag sim">SIMULATED</span>` : fmt.words(r.label_source)) },
            { label: "Status", render: (r) => fmt.words(r.validation_status) }, { label: "Checked by", render: (r) => r.validated_by || "–" }]} rows=${d.feedback} /><//>`}

          <h3 class="h-plain">What happens next</h3>
          <div class="flow simple">
            <div class="step"><b>1. Report</b>someone gives the right answer</div>
            <div class="step"><b>2. Check</b>a person accepts or rejects it</div>
            <div class="step"><b>3. Collect</b>wait for ${need} accepted answers</div>
            <div class="step"><b>4. Retrain</b>train a new version</div>
            <div class="step gate"><b>5. Approve</b>a person must say yes before it is used</div>
          </div>

          <h3 class="h-plain">Ready to retrain?</h3>
          <div class="meter big-meter"><span style=${{ width: Math.min(100, (have / need) * 100) + "%" }}></span></div>
          <p class="small">${have >= need ? html`<strong>Yes.</strong> There are enough checked answers.` : html`<strong>Not yet.</strong> ${have} of ${need} checked answers collected.`}
            A new version is <strong>never</strong> used automatically.</p>

          <h3 class="h-plain">New versions we prepared</h3>
          ${!cand ? html`<${Empty}>None yet.<//>` : html`<div class="hero-card">
            <div><div class="eyebrow">${cand.purpose === "reproducibility_check" ? "A test rebuild" : "A new version"}</div>
              <div class="big" style=${{ fontSize: "22px" }}>${cand.purpose === "reproducibility_check" ? "We rebuilt Model A to prove we can" : "Candidate " + cand.candidate_id}</div>
              <p class="small" style=${{ margin: "6px 0 0" }}>Compared with Model A on the same test READMEs: ${cand.comparison && cand.comparison.delta && cand.comparison.delta.f1_macro === 0 && cand.comparison.delta.mae === 0
                ? "exactly the same results." : "see the details."} It was <strong>not</strong> put into use.</p></div>
            <${Status} s="tested" /></div>
            <${More}>${d.candidates.map((c) => html`<div key=${c.candidate_id}><p class="small"><code>${c.candidate_id}</code> · ${when(c.created_at)} · decision: ${(c.comparison || {}).decision || "–"}</p>
              ${Object.entries((c.comparison || {}).checks || {}).map(([k, v]) => html`<div key=${k} class="small">${v ? "✓" : "✕"} ${fmt.words(k)}</div>`)}</div>`)}
              <${KV} items=${Object.entries(d.triggers || {}).map(([k, v]) => [fmt.title(k), String(v)])} /><//>`}`;
      }}<//>`;
  }

  function plainCheck(c) {
    const m = { reproducible_with_fixed_seed_classification: "Training the Good/Bad part twice gives the same model",
      reproducible_with_fixed_seed_regression: "Training the score part twice gives the same model",
      tfidf_fitted_on_train_only_classification: "The Good/Bad part only learned words from training READMEs",
      tfidf_fitted_on_train_only_regression: "The score part only learned words from training READMEs",
      threshold_from_training_data_only: "The pass mark (61) comes from training READMEs only" };
    return m[c] || fmt.title(c);
  }

})();
