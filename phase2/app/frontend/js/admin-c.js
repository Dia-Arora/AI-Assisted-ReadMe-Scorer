/* Control Centre sections 5-8: Risk Mitigation, CI/CD Pipeline, Dockerization, Deployment.
   Every number comes from the backend (GET /admin/governance-docs, /admin/delivery,
   /admin/deployment/check) or from a real request to this server's /predict. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Stats, Table, Async, KV, Empty, More, Status, when } = RQA;
  const Head = RQA.Head;

  // ================================================================== 5 Risk Mitigation
  // What we did about each risk in phase2/reports/model_risk_assessment.md (R1-R10).
  const MITIGATION = {
    R1: ["partly", "Every result carries a disclaimer: the score copies the dataset's rule-based score. Not yet checked against human ratings."],
    R2: ["partly", "The disclaimer warns that padding can raise the score. Fixing it needs a new model (out of scope)."],
    R3: ["yes", "An input checker (safe_predict) stands in front of the model and refuses invalid input with a clear message."],
    R4: ["yes", "Empty text is refused. Very short or mostly-symbol text gets a warning."],
    R5: ["yes", "Both results are shown, with a sentence explaining the disagreement. The disagreement rate is counted in /metrics."],
    R6: ["partly", "A warning for very short READMEs and a disclaimer. Short, clear READMEs can still score low."],
    R7: ["yes", "Scores from 56 to 66 are marked Borderline instead of Good or Bad."],
    R8: ["yes", "Inputs over 1,000,000 characters are refused."],
    R9: ["partly", "Stated as a limitation in the model card."],
    R10: ["partly", "Stated as an assumption in the model card."],
  };
  const PROBES = [
    { id: "empty", label: "Empty README", text: "" },
    { id: "symbols", label: "Only symbols", text: "@@@@ #### !!!! $$$$ %%%% ^^^^ &&&& ****" },
    { id: "short", label: "One line", text: "my project" },
    { id: "good", label: "Our example README", text: null },
  ];

  S.risk = function Risk({ meta }) {
    const q = RQA.useAdmin("/admin/governance-docs");
    return html`
      <${Head} meta=${meta} />
      <h3 class="h-plain" style=${{ marginTop: 0 }}>The borderline band</h3>
      <div class="scale-demo">
        <div class="scale"><span class="band" style=${{ left: "56%", width: "10%" }}></span><span class="thr" style=${{ left: "61%" }}></span></div>
        <div class="scale-legend"><span>0 · Bad</span><span>56–66 · Borderline</span><span>Good · 100</span></div>
      </div>
      <p class="small">The pass mark is 61. A score close to it could flip with a small change, so we say <strong>Borderline</strong> instead of guessing.</p>

      <${Probe} />

      <h3 class="h-plain">Known risks and what we did</h3>
      <${Async} q=${q} what="Risk register">${(d) => html`
        <div class="risk-list">${d.risk_register.map((r) => {
          const [st, done] = MITIGATION[r.id] || ["not_yet", "–"];
          return html`<div key=${r.id} class="risk">
            <span class=${"status " + (/high/i.test(r.severity) ? "bad" : /medium/i.test(r.severity) ? "warn" : "none")}>${r.id} · ${r.severity.replace(/\s*\(.*$/, "")}</span>
            <div><strong>${r.risk}</strong><p class="small" style=${{ margin: "4px 0 0" }}><${Status} s=${st}>${st === "yes" ? "Handled" : "Partly handled"}<//> ${done}</p>
              <${More} label="Evidence"><p class="small">${r.evidence}</p><//></div></div>`;
        })}</div>
        <p class="tiny muted">Source: <code>${d.risk_file}</code>. Drift and performance risks are watched in section 9.</p>`}<//>`;
  };

  // Sends real requests to this server's /predict (recorded as LOCAL traffic).
  function Probe() {
    const [out, setOut] = useState({});
    const [busy, setBusy] = useState(null);
    async function send(p) {
      setBusy(p.id);
      const text = p.text === null ? RQA.SAMPLE_README : p.text;
      try {
        const r = await fetch(RQA.API_BASE + "/predict", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
        const body = await r.json().catch(() => ({}));
        setOut((o) => ({ ...o, [p.id]: { http: r.status, body } }));
      } catch (e) { setOut((o) => ({ ...o, [p.id]: { http: 0, body: { error: { message: e.message } } } })); }
      finally { setBusy(null); }
    }
    return html`<div class="try">
      <h3 class="h-plain" style=${{ marginTop: 0 }}>Try the protections</h3>
      <p class="small muted">Each button sends a real request to this server. It is recorded as LOCAL use, never as a real user.</p>
      <div class="toolbar">${PROBES.map((p) => html`<button key=${p.id} class="btn secondary small" disabled=${busy} onClick=${() => send(p)}>${busy === p.id ? "Sending…" : p.label}</button>`)}</div>
      ${Object.keys(out).length > 0 && html`<div class="table-wrap"><table><thead><tr><th>Input</th><th>Answer</th><th>Result</th><th>Warnings</th></tr></thead><tbody>
        ${PROBES.filter((p) => out[p.id]).map((p) => {
          const o = out[p.id], b = o.body || {};
          return html`<tr key=${p.id}><td><strong>${p.label}</strong></td>
            <td><code>HTTP ${o.http}</code></td>
            <td>${o.http === 200 ? html`<strong>${fmt.n(b.score, 1)}</strong> ${fmt.title(b.status)}` : html`<${Status} s="no">Refused<//> <span class="small">${(b.error && b.error.message) || ""}</span>`}</td>
            <td class="small">${(b.warnings || []).map((w) => w.message).join("; ") || "–"}</td></tr>`;
        })}</tbody></table></div>`}
    </div>`;
  }

  // ================================================================== 6 CI/CD Pipeline
  S.cicd = function CICD({ meta }) {
    const q = RQA.useAdmin("/admin/delivery");
    const links = (RQA.useAuth().env || {}).links || {};
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="CI/CD">${(d) => {
        const w = d.workflow, t = d.latest_test_run;
        const passed = t ? t.suites.reduce((a, s) => a + s.passed, 0) : 0;
        const failed = t ? t.suites.reduce((a, s) => a + s.failed + s.errors, 0) : 0;
        return html`
          ${w && html`<h3 class="h-plain" style=${{ marginTop: 0 }}>What runs on every push</h3>
            <p class="small muted">GitHub Actions workflow <strong>${w.name}</strong>, started by: ${(Array.isArray(w.triggers) ? w.triggers : [w.triggers]).join(", ")}.</p>
            ${w.jobs.map((j) => html`<div key=${j.id}><div class="sub-h">${j.name}</div>
              <div class="flow simple">${j.steps.filter(Boolean).map((st, i) => html`<div class="step" key=${i}><b>${i + 1}</b>${st}</div>`)}</div></div>`)}
            <div class="toolbar"><a class="btn secondary small" href=${links.github_actions} target="_blank" rel="noopener">Open GitHub Actions ↗</a>
              <a class="btn quiet small" href=${links.ci_workflow} target="_blank" rel="noopener">See the workflow file ↗</a></div>`}

          <h3 class="h-plain">Latest full test run <${RQA.Source} kind="local" /></h3>
          ${!t ? html`<${Empty} title="No recorded test run">Run <code>python scripts/run_all_tests.py</code>.<//>` : html`
            <div class=${"big-status " + (failed ? "bad" : "good")}><span class="dot"></span>
              <div><div class="big">${fmt.int(passed)} tests passed${failed ? `, ${failed} failed` : ""}</div>
                <div class="small muted">Run on this computer ${when(t.finished_at)} · code <code>${t.code_version}</code></div></div></div>
            <${Table} columns=${[{ key: "suite", label: "Part", strong: true }, { label: "Passed", right: true, render: (r) => r.passed },
              { label: "Failed", right: true, render: (r) => r.failed + r.errors }, { label: "Expected to fail", right: true, render: (r) => r.xfailed }]} rows=${t.suites} />`}
          <${More}>
            <div class="sub-h">Recorded results</div>
            ${d.recorded_results.map((r) => html`<div key=${r.path} class="small"><code>${r.path}</code>${r.exists ? html`<pre>${r.summary.join("\n")}</pre>` : " (missing)"}</div>`)}
            <p class="small">Continuous delivery: Render rebuilds and redeploys the app automatically from the <strong>${(d.render || {}).branch || "main"}</strong> branch (see 8. Deployment).</p>
          <//>`;
      }}<//>`;
  };

  // ================================================================== 7 Dockerization
  S.docker = function Docker({ meta }) {
    const q = RQA.useAdmin("/admin/delivery");
    return html`
      <${Head} meta=${meta} />
      <div class="flow simple">
        <div class="step"><b>1. Base</b>python:3.12 slim image</div>
        <div class="step"><b>2. Install</b>pinned Python packages</div>
        <div class="step"><b>3. Copy</b>code, frontend and the two models</div>
        <div class="step"><b>4. Run</b>as a non-root user on port 8000</div>
        <div class="step"><b>5. Check</b>/health says the models are loaded</div>
      </div>
      <${Async} q=${q} what="Docker files">${(d) => html`
        <div class="grid-2">${(d.docker_details || []).map((f) => html`<div class="plain-card" key=${f.path}>
          <h4><code>${f.path}</code></h4>
          ${!f.exists ? html`<p class="small">Missing.</p>` : f.kind === "compose" ? html`
            <p class="small">Compose file with ${f.services.length} service(s):</p>
            ${f.services.map((sv) => html`<div class="small" key=${sv.name}><strong>${sv.name}</strong>: ${sv.image || (sv.build ? "built here" : "")} ${sv.ports.length ? "· ports " + sv.ports.join(", ") : ""}</div>`)}`
            : html`<p class="small">${f.stages.length > 1 ? `${f.stages.length} stages (${f.stages.join(" → ")})` : "Single stage: " + f.stages[0]} · ${f.copies} COPY steps</p>
              <${More} label="Key lines"><pre>${f.key_lines.join("\n")}</pre><//>`}
          <p class="tiny muted">${{ "Dockerfile": "Local image (docker compose up).", "phase2/deploy/render/Dockerfile": "Used by Render. Downloads the models with DVC during the build.",
            "docker-compose.yml": "Starts the app locally.", "phase3/monitoring/docker-compose.monitoring.yml": "Starts Prometheus and Grafana locally." }[f.path] || ""}</p>
        </div>`)}</div>
        <div class="notice ok" style=${{ marginTop: "18px" }}><strong>Fixed on this branch.</strong> Both Dockerfiles now copy the frontend's <code>js/</code> folder. They still
          copied the old <code>app.js</code>, which this branch removed, so a build would have failed.</div>`}<//>`;
  };

  // ================================================================== 8 Deployment
  S.deployment = function Deployment({ meta }) {
    const auth = RQA.useAuth();
    const q = RQA.useAdmin("/admin/delivery");
    const health = RQA.usePublic("/health");
    const links = (auth.env || {}).links || {};
    const [rc, setRc] = useState(null);
    async function checkRender() {
      setRc({ busy: true });
      try { setRc({ r: await RQA.api("/admin/deployment/check", { headers: { "X-Admin-Token": auth.token } }) }); }
      catch (e) { setRc({ err: e.message }); }
    }
    const ok = health.data && health.data.status === "ok" && health.data.models_loaded;
    const r = rc && rc.r, rh = r && r["/health"], ra = r && r["/model/active"], rm = r && r["/metrics"];
    const rok = rh && rh.http === 200 && rh.body && rh.body.models_loaded;
    return html`
      <${Head} meta=${meta} />
      <div class="grid-2">
        <div class="plain-card"><h4>Public app on Render <${RQA.Source} kind="deployed" /></h4>
          <p class="small">Free plan, rebuilt automatically from the <strong>main</strong> branch. It can take a minute to wake up.</p>
          <div class="toolbar"><button class="btn primary small" onClick=${checkRender} disabled=${rc && rc.busy}>${rc && rc.busy ? html`<span class="spinner"></span> Asking Render…` : "Check it now"}</button>
            <a class="btn secondary small" href=${links.render + "/ui/"} target="_blank" rel="noopener">Open ↗</a></div>
          ${rc && rc.err && html`<div class="notice error">${rc.err}</div>`}
          ${r && html`<div class=${"big-status " + (rok ? "good" : "bad")} style=${{ marginTop: "12px" }}><span class="dot"></span>
            <div><div class="big">${rok ? "Running" : "Not answering"}</div>
              <div class="small muted">${rok ? `/health answered in ${rh.seconds}s, models loaded.` : (rh && rh.error) || ""}</div></div></div>
            <${KV} items=${[
              ["Model served", ra && ra.body ? `${ra.body.serving.model_version} (@${ra.body.serving.alias}, ${ra.body.serving_approved_for_production ? "approved" : "not approved"})` : (ra && ra.error) || "–"],
              ["Phase 3 /metrics", rm ? (rm.phase3_metrics ? "Yes, answering" : rm.error || "No") : "–"],
              ["Admin pages there", "Switched off (no access codes are set on Render)"],
              ["Checked", when(r.checked_at)]]} />`}
        </div>
        <div class="plain-card"><h4>This server <${RQA.Source} kind="local" /></h4>
          <div class=${"big-status " + (health.loading ? "" : ok ? "good" : "bad")}><span class="dot"></span>
            <div><div class="big">${health.loading ? "Checking…" : ok ? "Running" : "Problem"}</div>
              <div class="small muted">${health.error ? health.error.message : ok ? "Models loaded." : ""}</div></div>
            <button class="btn quiet small" onClick=${health.reload}>Check again</button></div>
          ${health.data && html`<${KV} items=${[["Model source", health.data.model.source === "registry" ? "MLflow registry @" + health.data.model.alias : "model files"]]} />`}
        </div>
      </div>
      <div class="notice" style=${{ marginTop: "18px" }}><strong>Good to know.</strong> Render runs the main branch, which already includes the Phase 3 code
        (score records and <code>/metrics</code>). This redesigned Control Centre is on a separate branch and is not deployed.</div>
      <h3 class="h-plain">How a request travels</h3>
      <div class="flow simple">
        <div class="step"><b>Website</b>someone pastes a README</div>
        <div class="step"><b>Server</b>FastAPI checks the input</div>
        <div class="step"><b>Model A</b>scores it</div>
        <div class="step"><b>Records</b>saves the score and a fingerprint, never the text</div>
      </div>
      <${Async} q=${q} what="Deployment details">${(d) => html`<${More}>
        ${d.render && html`<${KV} items=${[["Service", `${d.render.name} · ${d.render.plan} plan · ${d.render.region}`], ["Runtime", d.render.runtime],
          ["Updates from", "branch " + d.render.branch + (d.render.autoDeploy === false ? " (manual)" : " (automatic)")], ["Dockerfile", d.render.dockerfilePath],
          ["Health address", d.render.healthCheckPath], ["Settings (names only)", (d.render.env_keys || []).join(", ")]]} />`}
        <div class="sub-h">Server addresses (API)</div>
        <${Table} columns=${[{ label: "Address", render: (x) => html`<code>${x.methods.join(",")} ${x.path}</code>` },
          { label: "Who can use it", render: (x) => x.auth === "public" ? "Everyone" : x.auth === "admin token" ? "Administrators" : x.auth === "feedback token" ? "Feedback code" : "Administrators and auditors" },
          { key: "summary", label: "What it does" }]} rows=${d.endpoints} />
        <p class="small">Full API documentation: <a href="/docs" target="_blank" rel="noopener">/docs</a></p>
      <//>`}<//>`;
  };
})();
