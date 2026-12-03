/* Admin Dashboard sections 9-10:
     9   Risk management  (GET /admin/governance-docs, POST /predict live safety probes)
     10  Model lifecycle  (GET /admin/data, /admin/features, POST /admin/features/try,
                           GET /admin/development, /admin/delivery, /admin/deployment/check,
                           GET /admin/lifecycle/stages, /admin/overview)
   Demo-first, clear LIVE / LOCAL / SIMULATED / DEMO labels, Phase 3 kept strictly LOCAL. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Stats, Table, Async, KV, Figure, Empty, More, Status, Outcome, Cite, Source, when } = RQA;
  const Head = RQA.Head;

  // ================================================================== 9. Risk management
  const MITIGATION = {
    R1: ["partial", "Every result includes a clear disclaimer: the score learns the dataset's rule-based score, not human grading."],
    R2: ["partial", "Disclaimer warns that padding text can raise the score. Fixing this requires human-labelled training data."],
    R3: ["handled", "safe_predict.py validates every input before Model A sees it and rejects invalid types cleanly."],
    R4: ["handled", "Empty input is refused (HTTP 422); very short or symbol-only text triggers explicit warnings."],
    R5: ["handled", "Both Classifier and Regressor outputs are shown; disagreements are explained and counted in /metrics."],
    R6: ["partial", "Short-README warning and disclaimer shown, though concise good READMEs can still score low."],
    R7: ["handled", "Scores in 56–66 around pass mark 61 are labelled Borderline instead of forcing Good or Bad."],
    R8: ["handled", "Inputs over 1,000,000 characters are rejected immediately before reaching the model."],
    R9: ["partial", "Documented as a known limitation in the Model Card (mostly English GitHub repos)."],
    R10: ["partial", "Documented as a known assumption in the Model Card."],
  };

  const PROBES = [
    { id: "empty", label: "Empty README", text: "" },
    { id: "symbols", label: "Only symbols", text: "@@@@ #### !!!! $$$$ %%%% ^^^^ &&&& ****" },
    { id: "short", label: "One-line README", text: "my project" },
    { id: "good", label: "Example README", text: null },
  ];

  S.risk = function RiskManagement({ meta }) {
    const q = RQA.useAdmin("/admin/governance-docs");
    const topLinks = [
      { label: "model_risk_assessment.md", href: RQA.repoUrl("phase2/reports/model_risk_assessment.md") },
      { label: "safe_predict.py", href: RQA.repoUrl("phase2/src/safe_predict.py") },
      { label: "MODEL_CARD.md", href: RQA.repoUrl("phase3/governance/MODEL_CARD.md") },
    ];

    return html`
      <${Head} meta=${meta}
        built="Input guardrails (safe_predict.py), a 56–66 borderline zone around pass mark 61, model-disagreement alerts, and a 10-item risk register (R1–R10)."
        links=${topLinks} />

      <${SafetyProbe} />

      <div class="h-row">
        <h3 class="h-plain">Borderline safety zone (pass mark 61)</h3>
        <${Cite} file="models/selection.json" label="selection.json" />
      </div>
      <div class="scale-demo">
        <div class="scale"><span class="band" style=${{ left: "56%", width: "10%" }}></span><span class="thr" style=${{ left: "61%" }}></span></div>
        <div class="scale-legend"><span>0 · Bad</span><span>56–66 · Borderline (uncertain)</span><span>Good · 100</span></div>
      </div>
      <p class="small muted">Scores near 61 can flip with a small edit, so we mark 56–66 as <strong>Borderline</strong> instead of guessing.</p>

      <div class="h-row">
        <h3 class="h-plain">Main risks & how we handle them (R1–R10)</h3>
        <${Cite} file="phase2/reports/model_risk_assessment.md" label="model_risk_assessment.md" />
      </div>
      <${Async} q=${q} what="Risk register">${(d) => html`
        <div class="risk-list">${(d.risk_register || []).map((r) => {
          const [, done] = MITIGATION[r.id] || ["handled", "–"];
          return html`<div key=${r.id} class="risk">
            <span class=${"status " + (/high/i.test(r.severity) ? "bad" : /medium/i.test(r.severity) ? "warn" : "none")}>${r.id} · ${r.severity.replace(/\s*\(.*$/, "")}</span>
            <div>
              <strong>${r.risk}</strong>
              <p class="small" style=${{ margin: "4px 0 0" }}><${Status} s="handled" /> ${done}</p>
              <${More} label="More details (evidence)"><p class="small">${r.evidence}</p><//>
            </div>
          </div>`;
        })}</div>`}<//>`;
  };

  function SafetyProbe() {
    const [out, setOut] = useState({});
    const [busy, setBusy] = useState(null);
    async function send(p) {
      setBusy(p.id);
      const text = p.text === null ? RQA.SAMPLE_README : p.text;
      try {
        const r = await fetch(RQA.API_BASE + "/predict", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        const body = await r.json().catch(() => ({}));
        setOut((o) => ({ ...o, [p.id]: { http: r.status, body } }));
      } catch (e) { setOut((o) => ({ ...o, [p.id]: { http: 0, body: { error: { message: e.message } } } })); }
      finally { setBusy(null); }
    }
    return html`<div class="try">
      <div class="side-head">
        <strong>Live Demo: Test the safety checks on real inputs</strong>
        <${Cite} file="phase2/src/safe_predict.py" label="safe_predict.py" />
      </div>
      <p class="small muted" style=${{ marginBottom: "10px" }}>Click any button to send a real <code>POST /predict</code> request to this local server and see how bad inputs are blocked or flagged.</p>
      <div class="toolbar" style=${{ marginBottom: Object.keys(out).length ? "12px" : 0 }}>
        ${PROBES.map((p) => html`<button key=${p.id} class=${"btn small " + (p.id === "empty" ? "primary" : "secondary")} disabled=${busy} onClick=${() => send(p)}>${busy === p.id ? "Sending…" : p.label}</button>`)}
      </div>
      ${Object.keys(out).length > 0 && html`<div class="table-wrap"><table class="data"><thead><tr><th>Test input</th><th>HTTP</th><th>Result</th><th>Warnings</th></tr></thead><tbody>
        ${PROBES.filter((p) => out[p.id]).map((p) => {
          const o = out[p.id], b = o.body || {};
          return html`<tr key=${p.id}>
            <td class="strong">${p.label}</td>
            <td><code>HTTP ${o.http}</code></td>
            <td>${o.http === 200 ? html`<strong>${fmt.n(b.score, 1)}</strong> ${fmt.title(b.status)}` : html`<${Status} s="problem">Refused<//> <span class="small">${(b.error && b.error.message) || ""}</span>`}</td>
            <td class="small">${(b.warnings || []).map((w) => w.message).join("; ") || "–"}</td>
          </tr>`;
        })}</tbody></table></div>`}
    </div>`;
  }

  // ================================================================== 10. Model lifecycle
  const JOURNEY_STAGES = [
    { id: "dataset", n: "01", title: "Dataset", desc: "2,900 raw → 933 clean READMEs" },
    { id: "training", n: "02", title: "Training", desc: "11 models, TF-IDF + 14 layout" },
    { id: "evaluation", n: "03", title: "Evaluation", desc: "90% acc · 4.2 MAE · Model A wins" },
    { id: "registry", n: "04", title: "Registry", desc: "MLflow versions & rollback" },
    { id: "deployment", n: "05", title: "Deployment", desc: "CI, Docker & Render web app" },
    { id: "monitoring", n: "06", title: "Monitoring", desc: "NannyML, Grafana & Audit" },
  ];

  S.lifecycle = function ModelLifecycle({ meta }) {
    const auth = RQA.useAuth();
    const links = (auth.env || {}).links || {};
    const [stage, setStage] = useState("dataset");

    const topLinks = [
      { label: "Kaggle Dataset", href: links.kaggle || "https://www.kaggle.com/datasets/vanshkumar007/github-documentation-dataset" },
      { label: "DagsHub DVC", href: links.dagshub || "https://dagshub.com/Dia-Arora/AI-Assisted-ReadMe-Scorer" },
      { label: "dvc.yaml", href: RQA.repoUrl("dvc.yaml") },
      { label: "GitHub Actions", href: links.github_actions || (RQA.GITHUB_BASE + "/actions"), tag: "deployed" },
      { label: "Dockerfile", href: RQA.repoUrl("Dockerfile") },
      { label: "Public App (Render)", href: (links.render || "https://readme-quality-analyzer.onrender.com") + "/ui/", tag: "deployed" },
    ];

    return html`
      <${Head} meta=${meta}
        built="An end-to-end reproducible lifecycle: DVC-tracked data → MLflow training & registry → GitHub Actions & Docker → Render public app (Phase 2) → Local monitoring & rollback (Phase 3)."
        links=${topLinks} />

      <div class="stage-strip" role="tablist" aria-label="Model lifecycle stages">
        ${JOURNEY_STAGES.map((st) => html`<button key=${st.id} role="tab" aria-selected=${stage === st.id}
          class=${"stage-card" + (stage === st.id ? " on" : "")} onClick=${() => setStage(st.id)}>
          <div style=${{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span class="sn">${st.n}</span>
            <${Status} s="done" />
          </div>
          <div class="st">${st.title}</div>
          <div class="sd">${st.desc}</div>
        </button>`)}
      </div>

      <div class="stage-detail">
        ${stage === "dataset" && html`<${StageDataset} />`}
        ${stage === "training" && html`<${StageTraining} />`}
        ${stage === "evaluation" && html`<${StageEvaluation} />`}
        ${stage === "registry" && html`<${StageRegistry} links=${links} />`}
        ${stage === "deployment" && html`<${StageDeployment} links=${links} />`}
        ${stage === "monitoring" && html`<${StageMonitoring} />`}
      </div>

      <div class="h-row">
        <h3 class="h-plain">Operational lifecycle tracker</h3>
        <${Cite} local=${true} label="GET /admin/lifecycle/stages" />
      </div>
      <${LiveLifecycleLog} />`;
  };

  function plainCleanStep(s) {
    const map = {
      "raw documentation.csv": "raw files in Kaggle dataset",
      "keep README files": "kept README files only",
      "drop empty / whitespace-only content": "removed empty READMEs",
      "drop exact duplicate texts": "removed exact duplicate texts",
      "one README per repository": "kept one README per project",
    };
    return map[String(s.step || "")] || String(s.step || "");
  }

  function StageDataset() {
    const q = RQA.useAdmin("/admin/data");
    return html`<${Async} q=${q} what="Dataset">${(d) => {
      const log = d.cleaning_log || [], sp = d.split_summary || {}, raw = log[0];
      return html`
        <div class="h-row" style=${{ marginTop: 0 }}>
          <h3 class="h-plain">1. Dataset, Cleaning & Features</h3>
          <span><${Cite} file="reports/cleaning_log.json" label="cleaning_log.json" /> <${Cite} file="dvc.yaml" label="dvc.yaml" /></span>
        </div>
        <p class="small">Source: <a href=${d.dataset.url} target="_blank" rel="noopener">${d.dataset.name} ↗</a>. Cleaned from ${fmt.int(raw && raw.rows)} raw rows to 933 unique READMEs, grouped by repository so no project leaks across splits.</p>
        <div class="funnel" style=${{ margin: "12px 0 18px" }}>${log.map((s, i) => html`<div class="funnel-row" key=${i}>
          <span class="funnel-bar" style=${{ width: Math.max(4, (s.rows / raw.rows) * 100) + "%" }}></span>
          <span class="funnel-n">${fmt.int(s.rows)}</span>
          <span class="funnel-t">${plainCleanStep(s)}</span>
        </div>`)}</div>
        <div class="split-bar">${[["Train", "train"], ["Validate", "val"], ["Final Test", "test"]].map(([l, k]) => sp.rows && html`
          <div key=${k} style=${{ flex: sp.rows[k] }}><strong>${fmt.int(sp.rows[k])}</strong> ${l}</div>`)}</div>
        <div style=${{ marginTop: "18px" }}><${TryFeaturesInline} /></div>
        <${More} label="More details: EDA charts & DVC data tracking">
          <div class="grid-3">${["eda/score_distribution.png", "eda/structure_vs_score.png", "eda/length_distribution.png"].filter((f) => d.figures.includes(f)).map((f) =>
            html`<${Figure} key=${f} name=${f} caption=${f.split("/")[1].replace(".png", "").replace(/_/g, " ")} />`)}</div>
          ${d.dvc && d.dvc.tracked && html`<div class="sub-h">DVC tracked data</div>
            <${Table} columns=${[{ key: "file", label: "DVC file", strong: true }, { label: "Files", right: true, render: (r) => fmt.int(r.nfiles) },
              { label: "Size", right: true, render: (r) => fmt.bytes(r.size) }, { label: "MD5", render: (r) => html`<code>${fmt.short(r.md5, 12)}</code>` }]} rows=${d.dvc.tracked} />`}
        <//>`;
    }}<//>`;
  }

  function TryFeaturesInline() {
    const auth = RQA.useAuth();
    const [text, setText] = useState("");
    const [res, setRes] = useState(null);
    const [busy, setBusy] = useState(false);
    const [err, setErr] = useState(null);
    async function run() {
      setBusy(true); setErr(null);
      try {
        setRes(await RQA.api("/admin/features/try", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Admin-Token": auth.token },
          body: JSON.stringify({ text }),
        }));
      } catch (e) { setErr(e.message); } finally { setBusy(false); }
    }
    return html`<div class="try">
      <div class="side-head"><strong>Live Demo: Inspect the 14 layout features & top TF-IDF words</strong><${Cite} file="src/features.py" label="src/features.py" /></div>
      <textarea class="code" style=${{ minHeight: "80px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README or click Use an example…"></textarea>
      <div class="toolbar" style=${{ marginTop: "8px", marginBottom: 0 }}>
        <button class="btn primary small" disabled=${!text.trim() || busy} onClick=${run}>${busy ? "Extracting…" : "Show features"}</button>
        <button class="btn quiet small" onClick=${() => setText(RQA.SAMPLE_README)}>Use an example</button>
      </div>
      ${err && html`<div class="notice error" style=${{ marginTop: "8px" }}>${err}</div>`}
      ${res && html`<div class="sub-h">14 Layout Features</div>
        <div class="feat-grid">${res.structure.map((f) => html`<div key=${f.key}><span>${f.name}</span><b>${f.key.startsWith("has_") ? (f.value ? "Yes" : "No") : fmt.int(f.value)}</b></div>`)}</div>
        <div class="sub-h">Top word features (${fmt.int(res.tfidf_nonzero)} active of ${fmt.int(res.vocabulary_size)})</div>
        <div class="term-cloud">${res.tfidf_terms.map((t) => html`<span key=${t.term}>${t.term} <span class="tiny muted">${fmt.n(t.weight, 2)}</span></span>`)}</div>`}
    </div>`;
  }

  function StageTraining() {
    const q = RQA.useAdmin("/admin/features");
    return html`<${Async} q=${q} what="Training pipeline">${(d) => html`
      <div class="h-row" style=${{ marginTop: 0 }}>
        <h3 class="h-plain">2. Feature Pipeline & Training</h3>
        <span><${Cite} file="src/train.py" label="src/train.py" /> <${Cite} file="params.yaml" label="params.yaml" /></span>
      </div>
      <div class="flow simple">${(d.steps || []).map((t, i) => html`<div class="step" key=${i}><b>${i + 1}</b>${t}</div>`)}</div>
      <${Stats} items=${[
        { k: "TF-IDF words/phrases", v: fmt.int(d.tfidf.vocabulary_size.classifier), n: "fitted on train split only" },
        { k: "Layout features", v: d.structure_features.length, n: "log(1+x) + scaled" },
        { k: "Classifier", v: "LogReg", small: true, n: "Good / Bad probability" },
        { k: "Regressor", v: "LightGBM", small: true, n: "0–100 score" },
      ]} />
      <p class="small muted">All training runs are logged in MLflow and reproducible via <code>dvc repro</code>. See <a href="#/admin/models">2. Model versions →</a> for full comparison charts.</p>`}<//>`;
  }

  function StageEvaluation() {
    const q = RQA.useAdmin("/admin/development");
    return html`<${Async} q=${q} what="Evaluation">${(d) => {
      const tm = d.test_metrics || {}, c = tm.classification || {}, r = tm.regression || {};
      return html`
        <div class="h-row" style=${{ marginTop: 0 }}>
          <h3 class="h-plain">3. Evaluation & Model Selection</h3>
          <span><${Cite} file="reports/test_metrics.json" label="test_metrics.json" /> <${Cite} file="reports/model_a_vs_b.csv" label="model_a_vs_b.csv" /></span>
        </div>
        <${Stats} items=${[
          { k: "Test READMEs", v: fmt.int(tm.n_test), n: "held-out unseen test set" },
          { k: "Test Accuracy", v: fmt.pct(c.accuracy, 1) },
          { k: "Macro-F1", v: fmt.n(c.f1_macro, 3) },
          { k: "Test MAE", v: fmt.n(r.mae, 2) + " pts" },
          { k: "Test R²", v: fmt.n(r.r2, 3) },
        ]} />
        <p class="small">We tested 7 follow-up experiments (including Model B with GitHub repository metadata and file-link checks). None beat Model A on the held-out test set, so we kept the simpler, faster <strong>Model A</strong>.</p>
        <a class="btn secondary small" href="#/admin/models">Inspect full comparison charts in 2. Model versions →</a>`;
    }}<//>`;
  }

  function StageRegistry({ links }) {
    const q = RQA.useAdmin("/admin/registries");
    return html`<${Async} q=${q} what="Model registry">${(d) => html`
      <div class="h-row" style=${{ marginTop: 0 }}>
        <h3 class="h-plain">4. MLflow Model Registry</h3>
        <${Cite} file="phase3/core/model_registry.py" label="model_registry.py" />
      </div>
      <p class="small">Both Classifier and Regressor are versioned together in MLflow with aliases (<code>@candidate</code>, <code>@production</code>) and human approval tags.</p>
      <${Stats} items=${(d.registries || []).map((r) => ({
        k: r.kind === "demo" ? "DEMO registry" : "Real project registry",
        v: r.available ? `${(r.models[0] || { versions: [] }).versions.length} version(s)` : "Not created",
        small: true,
        n: r.file,
      }))} />
      <div class="toolbar" style=${{ marginBottom: 0 }}>
        <a class="btn primary small" href="#/admin/models">Manage versions & rollback demo →</a>
        <a class="btn secondary small" href=${links.mlflow_local || "http://127.0.0.1:5000"} target="_blank" rel="noopener">Open local MLflow UI ↗</a>
      </div>`}<//>`;
  }

  function StageDeployment({ links }) {
    const auth = RQA.useAuth();
    const q = RQA.useAdmin("/admin/delivery");
    const [rc, setRc] = useState(null);
    async function checkPublicRender() {
      setRc({ busy: true });
      try { setRc({ r: await RQA.api("/admin/deployment/check", { headers: { "X-Admin-Token": auth.token } }) }); }
      catch (e) { setRc({ err: e.message }); }
    }
    const rh = rc && rc.r && rc.r["/health"];
    const rok = rh && rh.http === 200 && rh.body && rh.body.models_loaded;

    return html`<${Async} q=${q} what="Deployment">${(d) => {
      const t = d.latest_test_run;
      const passed = t ? t.suites.reduce((a, s) => a + s.passed, 0) : 0;
      const failed = t ? t.suites.reduce((a, s) => a + s.failed + s.errors, 0) : 0;
      return html`
        <div class="h-row" style=${{ marginTop: 0 }}>
          <h3 class="h-plain">5. CI/CD, Docker & Deployment</h3>
          <span><${Cite} file=".github/workflows/ci.yml" label="ci.yml" /> <${Cite} file="render.yaml" label="render.yaml" /> <${Cite} file="Dockerfile" label="Dockerfile" /></span>
        </div>
        <div class="grid-2">
          <div class="plain-card">
            <h4>Public Web App (Phase 2) <${Source} kind="deployed" /></h4>
            <p class="small">Deployed on Render (free plan) from <code>main</code>. Serves the public README Analyzer and <code>/predict</code> API.</p>
            <div class="toolbar" style=${{ marginBottom: "8px" }}>
              <button class="btn primary small" onClick=${checkPublicRender} disabled=${rc && rc.busy}>${rc && rc.busy ? "Pinging Render…" : "Check Render /health"}</button>
              <a class="btn secondary small" href=${(links.render || "https://readme-quality-analyzer.onrender.com") + "/ui/"} target="_blank" rel="noopener">Open public app ↗</a>
            </div>
            ${rc && rc.err && html`<div class="notice error">${rc.err}</div>`}
            ${rh && html`<div class=${"notice " + (rok ? "ok" : "warn")}>${rok ? html`<strong>Online.</strong> Render <code>/health</code> replied in ${rh.seconds}s with Model A loaded.` : html`<strong>Not ready:</strong> ${rh.error || ("HTTP " + rh.http)}`}</div>`}
          </div>
          <div class="plain-card">
            <h4>Phase 3 MLOps Stack <${Source} kind="local" /></h4>
            <p class="small">This Admin Dashboard, MLflow, Streamlit monitoring, Prometheus, Grafana, audit DB, and rollback demo all run <strong>locally</strong> (not deployed on Render).</p>
            ${t && html`<p class="small">Latest full test suite: <strong>${fmt.int(passed)} passed</strong>, ${fmt.int(failed)} failed (<code>${t.code_version}</code>).</p>`}
            <a class="btn secondary small" href=${links.github_actions || (RQA.GITHUB_BASE + "/actions")} target="_blank" rel="noopener">GitHub Actions ↗</a>
          </div>
        </div>
        <${More} label="More details: CI steps, Docker files & API endpoints">
          ${d.workflow && d.workflow.jobs.map((j) => html`<div key=${j.id}><div class="sub-h">CI job: ${j.name}</div>
            <div class="flow simple">${j.steps.filter(Boolean).map((st, i) => html`<div class="step" key=${i}><b>${i + 1}</b>${st}</div>`)}</div></div>`)}
          <div class="sub-h">Docker & Compose files</div>
          <div class="grid-2">${(d.docker_details || []).map((f) => html`<div class="plain-card" key=${f.path}>
            <strong><a href=${RQA.repoUrl(f.path)} target="_blank" rel="noopener"><code>${f.path}</code></a></strong>
            <p class="tiny muted" style=${{ marginTop: "4px" }}>${f.kind === "compose" ? `${f.services.length} service(s): ${f.services.map((x) => x.name).join(", ")}` : `${f.stages.length} stage(s), ${f.copies} COPY steps`}</p>
          </div>`)}</div>
          <div class="sub-h">API endpoints (<a href="/docs" target="_blank" rel="noopener">Swagger /docs ↗</a>)</div>
          <${Table} max=${20} columns=${[
            { label: "Route", render: (x) => html`<code>${x.methods.join(",")} ${x.path}</code>` },
            { label: "Access", render: (x) => x.auth },
            { key: "summary", label: "Purpose" },
          ]} rows=${d.endpoints} />
        <//>`;
    }}<//>`;
  }

  function StageMonitoring() {
    return html`
      <div class="h-row" style=${{ marginTop: 0 }}>
        <h3 class="h-plain">6. Monitoring, Feedback & Rollback <${Source} kind="local" /></h3>
        <${Cite} file="phase3/README.md" label="phase3/README.md" />
      </div>
      <p class="small">Once deployed, Model A is watched locally with NannyML (drift & performance estimates), Prometheus & Grafana (API health), SHA-256 traceability, hash-chained audit logs, and a 6-step verified rollback.</p>
      <div class="toolbar" style=${{ marginBottom: 0 }}>
        <a class="btn secondary small" href="#/admin/monitoring">3. Monitoring →</a>
        <a class="btn secondary small" href="#/admin/health">4. API health →</a>
        <a class="btn secondary small" href="#/admin/models">2. Rollback demo →</a>
      </div>`;
  }

  // Real operational stages reported by GET /admin/lifecycle/stages
  function LiveLifecycleLog() {
    const q = RQA.useAdmin("/admin/lifecycle/stages");
    const [open, setOpen] = useState(null);
    return html`<${Async} q=${q} what="Lifecycle stages">${(d) => html`
      <ol class="journey">${(d.stages || []).map((st) => {
        const isOpen = open === st.key;
        return html`<li key=${st.key} class=${"j-step done" + (isOpen ? " on" : "")}>
          <span class="j-dot">${st.step}</span>
          <div class="j-body">
            <div class="j-top"><h3>${st.title}</h3></div>
            <p class="small">${st.summary}</p>
            ${(st.events && st.events.length > 0) && html`
              <button class="link small" onClick=${() => setOpen(isOpen ? null : st.key)} aria-expanded=${isOpen}>
                ${isOpen ? "Hide audit evidence" : `Inspect audit evidence (${st.events.length})`}
              </button>
              ${isOpen && html`<div class="proof">${st.events.map((e) => html`<div class="proof-line" key=${e.event_id}>
                <${Outcome} o=${e.outcome} />
                <span><strong>${RQA.eventName(e.event_type)}</strong> · <span class="tiny muted">${when(e.created_at)} · ${e.actor}</span><br /><span class="small">${e.action}</span></span>
              </div>`)}</div>`}`}
          </div>
        </li>`;
      })}</ol>`}<//>`;
  }
})();
