/* Admin Dashboard sections 1-2:
     1  Overview        (GET /admin/overview, /admin/delivery, /health)
     2  Model versions  (GET /model/active, /admin/models, /admin/registries,
                         /admin/rollbacks, POST /admin/rollback,
                         GET /admin/development, /admin/mlflow)
   Demo-first, plain English, small citations beside results, technical details hidden. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useEffect, useRef } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Stats, Table, Async, Bars, KV, Figure, Empty, More, Status, Outcome, Cite, Source, when } = RQA;
  const Head = RQA.Head;

  // ================================================================== 1. Overview
  S.overview = function Overview({ meta }) {
    const auth = RQA.useAuth();
    const links = (auth.env || {}).links || {};
    const ov = RQA.useAdmin("/admin/overview");
    const deliv = RQA.useAdmin("/admin/delivery");
    const health = RQA.usePublic("/health");
    const apiOk = health.data && health.data.status === "ok" && health.data.models_loaded;

    const topLinks = [
      { label: "Try README Analyzer", href: "#/analyze", primary: true },
      { label: "Public App (Render)", href: (links.render || "https://readme-quality-analyzer.onrender.com") + "/ui/", tag: "deployed", title: "Phase 2 public web app live on Render" },
      { label: "Swagger API", href: "/docs", tag: "local", title: "Interactive OpenAPI docs on this local server" },
      { label: "MLflow", href: links.mlflow_local || "http://127.0.0.1:5000", tag: "local", title: "Start locally: mlflow ui --backend-store-uri sqlite:///mlflow.db" },
      { label: "Streamlit", href: links.streamlit_local || "http://127.0.0.1:8501", tag: "local", title: "Start locally: streamlit run phase3/dashboard/app.py" },
      { label: "Grafana", href: links.grafana_local || "http://127.0.0.1:3000", tag: "local", title: "Start locally: docker compose -f phase3/monitoring/docker-compose.monitoring.yml up -d" },
      { label: "Prometheus", href: links.prometheus_local || "http://127.0.0.1:9090", tag: "local", title: "Prometheus local UI" },
      { label: "GitHub Actions", href: links.github_actions || (RQA.GITHUB_BASE + "/actions"), tag: "deployed", title: "Automated CI workflow runs" },
    ];

    return html`
      <${Head} meta=${meta}
        built="An AI tool (Model A) that scores GitHub READMEs from 0 to 100, flags weak or borderline docs, and tracks every model version, drift check, and audit event."
        links=${topLinks} />

      <${Async} q=${ov} what="Overview">${(d) => {
        const tm = d.test_metrics || {}, c = tm.classification || {}, r = tm.regression || {}, cnt = d.counts || {};
        const sv = (d.serving || {}).serving || {};
        const prod = (d.serving || {}).production_alias || {};
        const totalRows = d.split_rows ? d.split_rows.train + d.split_rows.val + d.split_rows.test : null;
        const totalPreds = Object.values(cnt.predictions_by_traffic_type || {}).reduce((a, b) => a + b, 0);
        const tr = deliv.data && deliv.data.latest_test_run;
        const passed = tr ? tr.suites.reduce((a, s) => a + s.passed, 0) : null;
        const failed = tr ? tr.suites.reduce((a, s) => a + s.failed + s.errors, 0) : null;

        return html`
          <${Stats} items=${[
            { k: "Clean READMEs", v: fmt.int(totalRows), n: "train + val + test", cite: html`<${Cite} file="reports/split_summary.json" label="split_summary.json" />` },
            { k: "Good/Bad Accuracy", v: fmt.pct(c.accuracy, 0), n: `on ${fmt.int(tm.n_test)} unseen READMEs`, cite: html`<${Cite} file="reports/test_metrics.json" label="test_metrics.json" />` },
            { k: "Avg Score Error", v: fmt.n(r.mae, 1) + " pts", n: "out of 100 (MAE)", cite: html`<${Cite} file="reports/test_metrics.json" label="test_metrics.json" />` },
            { k: "Pass Mark", v: d.threshold, n: `unsure ${d.borderline_band[0]}–${d.borderline_band[1]}`, cite: html`<${Cite} file="models/selection.json" label="selection.json" />` },
            { k: "Audit Events", v: fmt.int(cnt.audit_events), n: `${fmt.int(totalPreds)} scored locally`, cite: html`<${Cite} href="/admin/audit" label="local DB" local=${true} />` },
          ]} />

          <div class="h-row"><h3 class="h-plain">What is working right now</h3></div>
          <div class="quick-grid">
            <div class="quick-card">
              <div class="qc-head"><h4>Local API & Model A</h4><${Status} s=${health.loading ? "waiting" : apiOk ? "working" : "down"} /></div>
              <p>Serving <strong>Model A · v${sv.classifier_version || "1"}</strong> (${prod.version != null && prod.approved ? "Approved" : "Candidate active"}). Models loaded and responding.</p>
              <div class="qc-foot">
                <button class="link tiny" onClick=${health.reload}>Re-check</button>
                <${Cite} href="/health" label="/health" />
                <a class="tiny" href="#/admin/models">Model versions →</a>
              </div>
            </div>

            <div class="quick-card">
              <div class="qc-head"><h4>Automated Tests</h4><${Status} s=${passed == null ? "waiting" : failed ? "problem" : "done"} /></div>
              <p>${passed != null ? html`<strong>${fmt.int(passed)} passed</strong>, ${fmt.int(failed)} failed on the latest full run.` : "Checking test summary…"}</p>
              <div class="qc-foot">
                <${Cite} file=".github/workflows/ci.yml" label="ci.yml" />
                <a class="tiny" href=${links.github_actions || (RQA.GITHUB_BASE + "/actions")} target="_blank" rel="noopener">Actions ↗</a>
              </div>
            </div>

            <div class="quick-card">
              <div class="qc-head"><h4>Public Web App (Phase 2)</h4><${Status} s="working" /></div>
              <p>Public README Analyzer deployed on Render from <code>main</code>. Admin tools and Phase 3 records run on this machine.</p>
              <div class="qc-foot">
                <${Cite} file="render.yaml" label="render.yaml" />
                <a class="tiny" href=${(links.render || "https://readme-quality-analyzer.onrender.com") + "/ui/"} target="_blank" rel="noopener">Open site ↗</a>
              </div>
            </div>

            <div class="quick-card">
              <div class="qc-head"><h4>Phase 3 Governance</h4><${Status} s="done" /></div>
              <p>Hash-chained audit log, SHA-256 prediction traceability, ALCOA+ live checks, and safe rollback.</p>
              <div class="qc-foot">
                <a class="tiny" href="#/admin/audit">Audit log →</a>
                <a class="tiny" href="#/admin/governance">ALCOA+ →</a>
              </div>
            </div>
          </div>

          <div class="h-row"><h3 class="h-plain">Project phases</h3></div>
          <div class="phases">${(d.phases || []).map((p, i) => {
            const have = p.items.filter((x) => x.exists).length;
            const envTag = i === 1 ? "deployed" : "local";
            return html`<div class="phase" key=${p.phase}>
              <span class="eyebrow">${p.phase}</span>
              <h4>${["Build Model A", "Web App, API & CI", "Monitoring & Governance"][i] || p.title}</h4>
              <p class="small muted">${p.title}</p>
              <${Status} s="done" />
              <${More} label=${`Proof files (${have}/${p.items.length})`}>${p.items.map((x) => html`<div key=${x.path} class="tiny">
                ${x.exists ? "✓" : "✕"} <a href=${RQA.repoUrl(x.path)} target="_blank" rel="noopener"><code>${x.path}</code></a></div>`)}<//>
            </div>`;
          })}</div>`;
      }}<//>`;
  };

  // ================================================================== 2. Model versions
  S.models = function Models({ meta, focusHint }) {
    const auth = RQA.useAuth();
    const links = (auth.env || {}).links || {};
    const env = auth.env || {};
    const [tick, setTick] = useState(0);
    const active = RQA.usePublicTick("/model/active", tick);
    const models = RQA.useAdmin("/admin/models", [tick]);
    const regs = RQA.useAdmin("/admin/registries", [tick]);
    const rbs = RQA.useAdmin("/admin/rollbacks", [tick]);
    const rbRef = useRef(null);
    const refresh = () => setTick((t) => t + 1);

    useEffect(() => {
      if (focusHint === "rollback" && rbRef.current) {
        rbRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }, [focusHint, models.data]);

    const topLinks = [
      { label: "MLflow UI", href: links.mlflow_local || "http://127.0.0.1:5000", tag: "local", title: "Start locally: mlflow ui --backend-store-uri sqlite:///mlflow.db" },
      { label: "GET /model/active", href: "/model/active", tag: "local" },
      { label: "selection.json", href: RQA.repoUrl("models/selection.json") },
      { label: "model_registry.py", href: RQA.repoUrl("phase3/core/model_registry.py") },
      { label: "rollback_demo.command", href: RQA.repoUrl("phase3/scripts/rollback_demo.command") },
    ];

    return html`
      <${Head} meta=${meta}
        built="MLflow model registry tracking Classifier + Regressor pairs, human approval gates, and a 6-step verified rollback flow."
        links=${topLinks} />

      <${Async} q=${models} what="Active model and versions">${(m) => {
        const s = (active.data && active.data.serving) || {};
        const prod = m.active && m.active.version != null;
        const servedV = String(s.classifier_version || "");
        return html`
          <div class="hero-card">
            <div>
              <div class="eyebrow">Active on this server</div>
              <div class="big">Model A · Version ${prod ? m.active.version : (servedV || "1")}</div>
              <p class="small" style=${{ margin: "6px 0 0" }}>
                ${prod
                  ? html`<${Status} s="done">Approved & Active<//> Serving <code>@production</code> (Classifier + Regressor).`
                  : html`<${Status} s="active">Active<//> Serving <code>@${s.alias || "candidate"}</code>. Pass mark <strong>61</strong> (borderline 56–66).`}
                ${" "}<${Cite} href="/model/active" label="/model/active" />
              </p>
            </div>
            <div class="hero-card-side">
              <div><span class="tiny muted">Approved</span><br /><strong>${m.versions.filter((v) => v.production_approved).map((v) => "v" + v.version).join(", ") || "None"}</strong></div>
              <div><span class="tiny muted">Rollback targets</span><br /><strong>${m.versions.filter((v) => v.eligible_for_rollback).map((v) => "v" + v.version).join(", ") || "None"}</strong></div>
            </div>
          </div>

          <div class="h-row">
            <h3 class="h-plain">Available models & versions (${env.mode === "demo" ? "DEMO" : "Real project"} registry)</h3>
            <${Cite} local=${true} label=${env.mode === "demo" ? "phase3/outputs/rollback_demo/mlflow.db" : "mlflow.db"} />
          </div>
          <${Table} columns=${[
            { label: "Version", strong: true, render: (v) => "v" + v.version },
            { label: "Models", render: () => "Classifier (LogReg) + Regressor (LightGBM)" },
            { label: "Alias", render: (v) => v.aliases.length ? v.aliases.map((a) => html`<span key=${a} class=${"alias " + a}>@${a}</span>`) : "–" },
            { label: "Active?", render: (v) => v.is_active ? html`<${Status} s="yes">Active<//>`
                : !prod && servedV === String(v.version) ? html`<${Status} s="active">Active<//>` : html`<span class="small muted">–</span>` },
            { label: "Approval", render: (v) => v.approval_status === "approved"
                ? html`<${Status} s="done">Approved<//>${v.approved_by ? html` <span class="tiny muted">by ${v.approved_by}</span>` : ""}`
                : v.approval_status === "rejected" ? html`<${Status} s="problem">Rejected<//>` : html`<span class="small muted">Candidate</span>` },
            { label: "Can roll back?", render: (v) => v.eligible_for_rollback ? html`<${Status} s="yes" />`
                : html`<span class="small muted" title=${(v.not_eligible_because || []).join("; ")}>–</span>` },
          ]} rows=${m.versions.slice().reverse()} />

          <div ref=${rbRef} id="rollback-demo" style=${{ scrollMarginTop: "70px" }}>
            ${auth.who.role === "admin"
              ? html`<${RollbackWorkflow} m=${m} active=${active.data} onDone=${refresh} />`
              : html`<div class="notice" style=${{ marginTop: "20px" }}><strong>Read-only (Auditor role).</strong> Only administrators can run a rollback. Unauthorized attempts return HTTP 403 and are logged in <a href="#/admin/audit">6. Audit log</a>.</div>`}
          </div>`;
      }}<//>

      ${env.mode !== "demo" && html`<${OtherRegistryPanel} q=${regs} />`}

      <div class="h-row">
        <h3 class="h-plain">Rollback history</h3>
        <${Cite} local=${true} label="GET /admin/rollbacks" />
      </div>
      <${Async} q=${rbs} what="Rollback history">${(d) => d.rollbacks.length === 0
        ? html`<${Empty} title="No rollbacks recorded here">Run the safe rollback demo with <code>phase3/scripts/rollback_demo.command</code>.<//>`
        : html`<div class="event-list">
            <div class="event-row head plain"><span>Change</span><span>Who</span><span>When</span><span>Result</span></div>
            ${d.rollbacks.map((r) => html`<div class="event-row plain" key=${r.event_id}>
              <span><strong>v${r.previous_version ?? "?"} → v${r.selected_version ?? "?"}</strong><div class="tiny muted">${r.reason || ""}</div></span>
              <span>${r.actor}</span><span class="small muted">${when(r.created_at)}</span>
              <span><${Outcome} o=${r.outcome} />${r.verified ? html`<div class="tiny muted">Verified ✓</div>` : ""}${r.refused_because ? html`<div class="tiny muted">${r.refused_because}</div>` : ""}</span>
            </div>`)}</div>`}<//>

      <${More} label="More details: all MLflow registries, model comparisons (Model A vs B), and experiment runs">
        <${RegistriesDetail} q=${regs} />
        <${ComparisonDetails} />
        <${MlflowRunsDetail} />
        <div class="sub-h">CLI approval & promotion (intentionally outside the browser)</div>
        <pre>python -m phase3.pipeline.governance review --candidate ID --decision approve --by "Name" --reason "…"
python -m phase3.pipeline.governance promote --candidate ID --by "Name" --execute</pre>
      <//>`;
  };

  function OtherRegistryPanel({ q }) {
    return html`<${Async} q=${q} what="DEMO registry">${(d) => {
      const r = (d.registries || []).find((x) => x.kind === "demo");
      if (!r || !r.available) {
        return html`<div class="notice warn" style=${{ marginTop: "18px" }}>The DEMO registry is not created yet. Double-click <code>phase3/scripts/rollback_demo.command</code> to start a fresh demo (v2 active, ready to roll back to v1).</div>`;
      }
      const m = r.models.find((x) => /classifier/.test(x.name)) || r.models[0];
      const prod = (m.aliases || {}).production;
      return html`<section class="panel" style=${{ marginTop: "20px" }}>
        <div class="panel-head">
          <div class="titles"><h3>DEMO Registry Preview (v1, v2, v3)</h3>
            <div class="sub">Read-only preview from the separate rollback demo copy · <${Cite} local=${true} label=${r.file} /></div></div>
          <div class="tools"><${Source} kind="demo" /></div>
        </div>
        <div class="panel-body">
          <div class="version-list">${m.versions.slice().reverse().map((v) => html`<div key=${v.version} class=${"version" + (v.version === prod ? " on" : "")}>
            <div class="vn">v${v.version}</div>
            <div><span class="tiny muted">Aliases</span><br />${v.aliases.length ? v.aliases.map((a) => html`<span key=${a} class=${"alias " + a}>@${a}</span>`) : "–"}</div>
            <div><span class="tiny muted">Approved?</span><br />${v.approval_status === "approved" ? html`<${Status} s="done">Approved<//>` : html`<span class="small muted">Candidate</span>`}</div>
            <div><span class="tiny muted">Active?</span><br />${v.version === prod ? html`<${Status} s="yes">Active<//>` : html`<span class="small muted">–</span>`}</div>
            <div class="small muted">${v.demo_note || v.approval_reason || ""}</div>
          </div>`)}</div>
          <p class="small" style=${{ marginTop: "12px", marginBottom: 0 }}><strong>Run the live rollback demo:</strong> double-click <code>phase3/scripts/rollback_demo.command</code> (starts on port <code>8012</code> with v2 active so you can dry-run and roll back to v1 safely).</p>
        </div>
      </section>`;
    }}<//>`;
  }

  // Preserved 6-step controlled rollback workflow: choose, reason, dry run + smoke test, roll back, verification, audit entry.
  function RollbackWorkflow({ m, active, onDone }) {
    const auth = RQA.useAuth();
    const eligible = m.versions.filter((v) => v.eligible_for_rollback);
    const [target, setTarget] = useState(eligible.length ? String(eligible[0].version) : "");
    const [reason, setReason] = useState("");
    const [checked, setChecked] = useState(null);
    const [done, setDone] = useState(null);
    const [err, setErr] = useState(null);
    const [busy, setBusy] = useState(false);

    useEffect(() => {
      if (eligible.length && !eligible.some((v) => String(v.version) === target)) {
        setTarget(String(eligible[0].version));
      }
    }, [m]);

    const available = active && active.rollback_available;
    const checkOk = checked && checked.ok && checked.target === target && checked.reason === reason;

    async function call(dryRun) {
      setErr(null); setBusy(true);
      if (dryRun) setChecked(null);
      try {
        const r = await RQA.api("/admin/rollback", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Admin-Token": auth.token },
          body: JSON.stringify({ target_version: Number(target), reason, dry_run: dryRun }),
        });
        if (dryRun) setChecked({ target, reason, ok: true, scores: (r.smoke_test && r.smoke_test.scores) || [] });
        else { setDone(r); setChecked(null); setReason(""); }
      } catch (e) {
        if (dryRun) setChecked({ target, reason, ok: false, text: e.message }); else setErr(e.message);
      } finally { setBusy(false); onDone(); }
    }

    function restore() {
      if (!window.confirm(`Roll back from v${m.active.version} to v${target}?\n\nReason: ${reason}\n\nThis change will be recorded in the audit log.`)) return;
      call(false);
    }

    if (!available) {
      return html`<section class="panel" style=${{ marginTop: "20px" }}>
        <div class="panel-head">
          <div class="titles">
            <h3>Interactive Rollback Demo</h3>
            <div class="sub">Runs on the isolated DEMO registry (v2 → v1) so the real project registry (v1 only) stays untouched.</div>
          </div>
          <div class="tools"><${Source} kind="demo" /></div>
        </div>
        <div class="panel-body">
          <p class="small" style=${{ marginTop: 0 }}>The real registry currently holds only <strong>v1 (@candidate)</strong>, so there is no older approved version here to roll back to. Use the DEMO server (with v1 & v2 approved, v2 active, and v3 unapproved) to run the full 6-step rollback live:</p>
          <div class="toolbar" style=${{ marginBottom: 0 }}>
            <a class="btn primary small" href="http://127.0.0.1:8012/ui/#/admin/models" target="_blank" rel="noopener">Open Rollback Demo Server (port 8012) ↗</a>
            <span class="tiny muted">Or double-click <code>phase3/scripts/rollback_demo.command</code></span>
          </div>
        </div>
      </section>`;
    }

    return html`<section class="panel steps-panel" style=${{ marginTop: "20px" }}>
      <div class="panel-head">
        <div class="titles"><h3>Live Demo: Roll back to an earlier approved version</h3>
          <div class="sub">Dry run + smoke test runs before anything changes. Both Classifier and Regressor switch together.</div></div>
        <div class="tools"><${Source} kind=${(auth.env || {}).mode === "demo" ? "demo" : "live"} /></div>
      </div>
      <div class="panel-body">
        ${eligible.length === 0 ? html`<${Empty} title="No earlier approved version">Nothing eligible to roll back to.<//>` : html`
        <ol class="steps">
          <li><div class="step-t">Choose target version</div>
            <div class="choices">${eligible.map((v) => html`<label key=${v.version} class=${"choice" + (target === String(v.version) ? " on" : "")}>
              <input type="radio" name="rb-target" value=${v.version} checked=${target === String(v.version)} onChange=${() => setTarget(String(v.version))} disabled=${busy} />
              Version ${v.version}<span class="tiny muted"> · approved by ${v.approved_by || "?"}</span></label>`)}</div></li>
          <li><div class="step-t">Give a reason</div>
            <textarea id="rb-reason" rows="2" value=${reason} disabled=${busy} placeholder=${`e.g. Version ${m.active.version} shows score regressions on test READMEs`} onChange=${(e) => setReason(e.target.value)}></textarea>
            <div class="tiny muted">At least 10 characters. Saved permanently in the audit log.</div></li>
          <li><div class="step-t">Dry run & smoke test</div>
            <button class="btn secondary" onClick=${() => call(true)} disabled=${busy || !target || reason.trim().length < 10}>${busy && !checkOk ? "Checking…" : "Run dry run"}</button>
            ${checked && checked.target === target && html`<div class=${"notice " + (checked.ok ? "ok" : "error")} style=${{ marginTop: "10px" }} role="status">
              ${checked.ok ? html`<strong>Safe to roll back.</strong> v${target} is approved and keeps threshold 61. Nothing changed yet.
                  <div class="small" style=${{ marginTop: "4px" }}>Smoke test scored ${checked.scores.length} test README(s) cleanly${checked.scores.length ? ": " + checked.scores.map((x) => fmt.n(typeof x === "object" ? x.score : x, 1)).join(", ") : ""}.</div>`
                : html`<strong>Blocked.</strong> ${checked.text}`}</div>`}</li>
          <li><div class="step-t">Execute rollback</div>
            <button class="btn primary" onClick=${restore} disabled=${busy || !checkOk}>${busy && checkOk ? html`<span class="spinner"></span> Rolling back…` : "Roll back to v" + target}</button>
            ${!checkOk && html`<div class="tiny muted">Pass the dry run first.</div>`}</li>
          <li><div class="step-t">Post-switch verification</div>
            ${done ? html`<div class="notice ok" role="status"><strong>Verified.</strong> Switched v${done.previous_version} → v${done.selected_version} and scored a test README to confirm.
                Active version: <code>${(done.serving_now || {}).model_version || "–"}</code>.</div>`
              : err ? html`<div class="notice error" role="alert"><strong>Failed.</strong> ${err}</div>`
              : html`<span class="small muted">Verification result appears here after rollback.</span>`}</li>
          <li><div class="step-t">Audit entry</div>
            ${done ? html`<${RollbackAuditEntry} id=${done.audit_event_id} />` : html`<span class="small muted">The recorded audit entry appears here.</span>`}</li>
        </ol>`}
      </div>
    </section>`;
  }

  function RollbackAuditEntry({ id }) {
    const q = RQA.useAdmin("/admin/audit?event_type=rollback&limit=20", [id]);
    return html`<${Async} q=${q} what="Audit entry">${(d) => {
      const e = (d.events || []).find((x) => x.event_id === id) || (d.events || [])[0];
      if (!e) return html`<span class="small muted">Not found.</span>`;
      return html`<div class="event-detail" style=${{ margin: 0 }}>
        <${KV} items=${[["Action", e.action], ["Who", e.actor], ["When", when(e.created_at)], ["Result", html`<${Outcome} o=${e.outcome} />`],
          ["Model version", e.model_version], ["Reason", e.reason], ["Record #", e.seq != null ? "#" + e.seq : "–"],
          ["SHA-256 hash", html`<code class="tiny">${fmt.short(e.record_hash, 20)}</code>`]]} />
        <a class="small" href="#/admin/audit">View in 6. Audit log →</a></div>`;
    }}<//>`;
  }

  // ---- Expanded technical details inside "More details" on section 2
  function RegistriesDetail({ q }) {
    return html`<${Async} q=${q} what="Registries">${(d) => html`
      ${(d.registries || []).map((r) => html`<div key=${r.role} style=${{ marginBottom: "16px" }}>
        <div class="sub-h">${r.kind === "demo" ? "DEMO Registry" : "Real Project Registry"} <${Source} kind=${r.kind === "demo" ? "demo" : "local"} /> <${Cite} local=${true} label=${r.file} /></div>
        ${!r.available ? html`<p class="small muted">Not found on this computer.</p>` : html`
          <${Table} columns=${[
            { label: "Model", render: (v) => (/classifier/.test(v.name) ? "Classifier" : "Regressor") },
            { label: "Version", render: (v) => "v" + v.version },
            { label: "Aliases", render: (v) => v.aliases.map((a) => "@" + a).join(", ") || "–" },
            { label: "Approval", render: (v) => v.approval_status || "not approved" },
            { label: "Test metric", render: (v) => v.phase1_test_f1_macro ? "F1 " + v.phase1_test_f1_macro : v.phase1_test_mae ? "MAE " + v.phase1_test_mae : "–" },
            { label: "File MD5", render: (v) => html`<code class="tiny">${fmt.short(v.model_file_md5, 10)}</code>` }]}
            rows=${r.models.flatMap((m) => m.versions.map((v) => ({ ...v, name: m.name })))} />`}
      </div>`)}`}<//>`;
  }

  function bestPer(rows, metric, higher) {
    const by = {};
    (rows || []).forEach((r) => {
      const v = r[metric]; if (v == null) return;
      if (!by[r.algorithm] || (higher ? v > by[r.algorithm][metric] : v < by[r.algorithm][metric])) by[r.algorithm] = r;
    });
    return Object.values(by).sort((a, b) => (higher ? b[metric] - a[metric] : a[metric] - b[metric]));
  }
  const NICE = { majority_baseline: "Majority baseline", mean_baseline: "Mean baseline",
    tfidf_logreg: "Logistic Regression (words)", tfidf_linear_svm: "Linear SVM (words)", tfidf_multinomial_nb: "Naive Bayes (words)",
    tfidf_ridge: "Ridge (words)", structure_ridge: "Ridge (layout)", structure_hist_gb: "HistGB (layout)",
    structure_lightgbm: "LightGBM (layout)", tfidf_structure_lightgbm: "LightGBM (words + layout)",
    tfidf_structure_logreg: "Logistic Regression (words + layout)", tfidf_structure_ridge: "Ridge (words + layout)" };
  const nice = (a) => NICE[a] || a;

  function ComparisonDetails() {
    const q = RQA.useAdmin("/admin/development");
    return html`<${Async} q=${q} what="Model comparison">${(d) => {
      const cls = bestPer(d.classification_candidates, "val_f1_macro", true);
      const reg = bestPer(d.regression_candidates, "val_mae", false);
      const sel = d.selection || {};
      return html`
        <div class="sub-h">Why Model A won <${Cite} file="reports/classification_comparison.csv" label="classification_comparison.csv" /> <${Cite} file="reports/regression_comparison.csv" label="regression_comparison.csv" /></div>
        <div class="grid-2">
          <div><p class="tiny muted">Classifier (Macro-F1, higher is better)</p>
            <${Bars} digits=${3} max=${1} items=${cls.map((r) => ({ label: nice(r.algorithm), value: r.val_f1_macro, hl: r.algorithm === (sel.classification || {}).algorithm }))} /></div>
          <div><p class="tiny muted">Regressor (MAE error, lower is better)</p>
            <${Bars} digits=${2} items=${reg.map((r) => ({ label: nice(r.algorithm), value: r.val_mae, hl: r.algorithm === (sel.regression || {}).algorithm }))} /></div>
        </div>
        ${d.other_experiments && d.other_experiments[0] && html`
          <div class="sub-h">Model A vs Model B <${Cite} file="reports/model_a_vs_b.csv" label="model_a_vs_b.csv" /></div>
          <${Table} columns=${[{ key: "task", label: "Task" }, { key: "model", label: "Model", strong: true },
            { label: "Test F1", right: true, render: (r) => fmt.n(r.test_f1_macro, 3) },
            { label: "Test MAE", right: true, render: (r) => fmt.n(r.test_mae, 2) }]}
            rows=${d.other_experiments[0].rows} rowClass=${(r) => (r.model === "Model A" ? "hl" : "")} />
          <p class="tiny muted">Model B adds GitHub repo metadata and did not clearly beat Model A, so we kept the simpler Model A.</p>`}
        <div class="sub-h">Final test results <${Cite} file="reports/final_test_results.csv" label="final_test_results.csv" /></div>
        <${Table} columns=${[{ key: "task", label: "Task", strong: true }, { key: "split", label: "Split" },
          { label: "Macro-F1", right: true, render: (r) => fmt.n(r.f1_macro, 4) },
          { label: "Accuracy", right: true, render: (r) => fmt.n(r.accuracy, 4) },
          { label: "MAE", right: true, render: (r) => fmt.n(r.mae, 3) },
          { label: "R²", right: true, render: (r) => fmt.n(r.r2, 4) }]} rows=${d.final_results} />`;
    }}<//>`;
  }

  function MlflowRunsDetail() {
    const q = RQA.useAdmin("/admin/mlflow");
    const [exp, setExp] = useState(null);
    return html`<${Async} q=${q} what="MLflow runs">${(d) => {
      const cur = d.experiments.find((e) => e.experiment_id === exp) || d.experiments[d.experiments.length - 1];
      const metricKeys = cur ? [...new Set(cur.runs.flatMap((r) => Object.keys(r.metrics)))].filter((k) => /^(val|test)_(f1_macro|mae|accuracy)$/.test(k)).slice(0, 3) : [];
      return html`
        <div class="sub-h">MLflow experiment runs <${Cite} local=${true} label=${d.tracking_uri} /></div>
        <div class="exp-pick">${d.experiments.map((e) => html`<button key=${e.experiment_id} class=${"chip-btn" + (cur && cur.experiment_id === e.experiment_id ? " on" : "")}
          onClick=${() => setExp(e.experiment_id)}>${e.name} <span class="muted">(${e.n_runs_shown})</span></button>`)}</div>
        ${cur ? html`<${Table} max=${20} columns=${[
          { label: "Run", render: (r) => html`<span class="strong">${r.name || fmt.short(r.run_id, 8)}</span>` },
          { label: "Date", render: (r) => fmt.date(r.start_time) },
          ...metricKeys.map((k) => ({ label: k, right: true, render: (r) => fmt.n(r.metrics[k], 3) }))]} rows=${cur.runs} />` : html`<${Empty}>No runs.<//>`}
        <p class="tiny muted" style=${{ marginTop: "8px" }}>Open MLflow locally: <code>mlflow ui --backend-store-uri sqlite:///mlflow.db</code></p>`;
    }}<//>`;
  }
})();
