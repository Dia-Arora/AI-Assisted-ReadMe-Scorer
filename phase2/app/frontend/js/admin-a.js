/* Control Centre sections 1-4: Problem Statement; Data Collection, Cleaning, Processing and
   EDA; Feature Engineering; Model Comparisons, Selection and Evaluation (incl. MLflow).
   Short sentences on top; technical tables sit behind "More details". */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Panel, Stats, Table, Async, Bars, KV, Markdown, Figure, Empty, More, Status, when } = RQA;

  const Head = RQA.Head;

  // ================================================================== 1 Problem Statement
  S.problem = function Problem({ meta }) {
    const q = RQA.useAdmin("/admin/overview");
    return html`
      <${Head} meta=${meta} />
      <div class="intro">
        <p class="intro-big">People decide whether to use a software project by reading its <strong>README</strong>, the front page of the project.
          Many READMEs are unclear or incomplete. <em>We built a tool that reads a README and says how good it is.</em></p>
        <a class="btn primary" href="#/analyze">Try the analyzer</a>
      </div>

      <${Async} q=${q} what="Project numbers">${(d) => {
        const tm = d.test_metrics || {}, c = tm.classification || {}, r = tm.regression || {}, cnt = d.counts || {};
        return html`
          <${Stats} items=${[
            { k: "READMEs it learned from", v: fmt.int(d.split_rows ? d.split_rows.train + d.split_rows.val + d.split_rows.test : null) },
            { k: "Good or bad: right", v: fmt.pct(c.accuracy, 0), n: `on ${fmt.int(tm.n_test)} READMEs it had never seen` },
            { k: "Score: off by", v: fmt.n(r.mae, 1) + " pts", n: "on average, out of 100" },
            { k: "Pass mark", v: d.threshold, n: `unsure between ${d.borderline_band[0]} and ${d.borderline_band[1]}` },
            { k: "Actions recorded", v: fmt.int(cnt.audit_events), n: "see 12. Auditing" },
          ]} />`;
      }}<//>

      <h3 class="h-plain">What the labels mean</h3>
      <div class="label-grid">
        <div><${RQA.Source} kind="deployed" /><br />Runs online now: the public app on Render (main branch), or GitHub Actions.</div>
        <div><${RQA.Source} kind="local" /><br />Runs only on this computer, like this Control Centre.</div>
        <div><${RQA.Source} kind="simulated" /><br />Made-up READMEs or traffic. Never real users.</div>
        <div><${RQA.Source} kind="demo" /><br />A separate copy of the model registry, made to show rollback.</div>
      </div>
      <${More} label="What runs where">
        <p class="small">The public app on Render runs the <strong>main</strong> branch. That already includes the Phase 3 code: it scores READMEs,
          records each score, and answers <code>/metrics</code> and <code>/model/active</code>. Its admin pages are switched off (no access codes are set there),
          and its records are wiped on every update. So everything in this Control Centre is read from this computer.</p>
        <p class="small">The real model registry has only version 1 of each model, not approved. Versions 1, 2 and 3 exist only in the DEMO registry.</p>
      <//>

      <h3 class="h-plain">How it fits together</h3>
      <div class="flow simple">
        <div class="step"><b>1. Collect</b>READMEs from GitHub projects</div>
        <div class="step"><b>2. Clean</b>remove copies and empty files</div>
        <div class="step"><b>3. Learn</b>try models, keep the best</div>
        <div class="step"><b>4. Publish</b>a website anyone can use</div>
        <div class="step"><b>5. Look after</b>watch it, explain it, fix it safely</div>
      </div>

      <h3 class="h-plain">Our three phases</h3>
      <${Async} q=${q} what="Phases">${(d) => html`<div class="phases">${d.phases.map((p, i) => {
        const have = p.items.filter((x) => x.exists).length;
        return html`<div class="phase" key=${p.phase}>
          <div class="eyebrow">${p.phase}</div>
          <h4>${["Build the model", "Put it online", "Look after it"][i] || p.title}</h4>
          <p class="small muted">${p.title}</p>
          <${Status} s=${have === p.items.length ? "done" : "progress"} />
          <${More} label="Files that prove it">${p.items.map((x) => html`<div key=${x.path} class="tiny">${x.exists ? "✓" : "✕"} <code>${x.path}</code></div>`)}<//>
        </div>`;
      })}</div>`}<//>

      <h3 class="h-plain">The model in use now</h3>
      <${Async} q=${q} what="Model status">${(d) => {
        const s = d.serving || {}, sv = s.serving || {}, p = s.production_alias || {};
        return html`<div class="hero-card">
          <div><div class="eyebrow">Model A</div>
            <div class="big">Version ${sv.classifier_version || "–"}</div>
            <p class="small" style=${{ margin: "6px 0 0" }}>${p.version != null && p.approved ? "Approved and officially in use." : "Ready, but not approved by a person yet."}</p></div>
          <a class="btn secondary small" href="#/admin/models">See all versions →</a>
        </div>
        <${More}><${KV} items=${[["Exact version", sv.model_version], ["Loaded", when(sv.loaded_at)],
          ["Comes from", sv.source === "registry" ? "the MLflow model store, label @" + sv.alias : "model files on disk"]]} />
          <div class="sub-h">Tools we used</div>
          ${["Python", "pandas", "scikit-learn", "LightGBM", "DVC", "MLflow", "FastAPI", "React", "Docker", "GitHub Actions", "Render",
            "SQLite", "Prometheus", "Grafana", "NannyML", "Streamlit", "SHAP"].map((x) => html`<span class="chip" key=${x}>${x}</span>`)}<//>`;
      }}<//>`;
  };

  // ================================================================== 02 the data
  S.data = function Data({ meta }) {
    const q = RQA.useAdmin("/admin/data");
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="The data">${(d) => {
        const log = d.cleaning_log || [], sp = d.split_summary || {};
        const raw = log[0], clean = log[log.length - 1];
        return html`
          <div class="hero-card">
            <div><div class="eyebrow">Where it comes from</div>
              <div class="big" style=${{ fontSize: "24px" }}>${d.dataset.name}</div>
              <p class="small" style=${{ margin: "6px 0 0" }}>A public dataset of GitHub project files, each with a quality score.</p></div>
            <a class="btn secondary small" href=${d.dataset.url} target="_blank" rel="noopener">Open on Kaggle ↗</a>
          </div>

          <h3 class="h-plain">How we cleaned it</h3>
          <p class="small muted">From ${fmt.int(raw && raw.rows)} files down to ${fmt.int(clean && clean.rows)} usable READMEs, one per project.</p>
          <div class="funnel">${log.map((s, i) => html`<div class="funnel-row" key=${i}>
            <span class="funnel-bar" style=${{ width: Math.max(4, (s.rows / raw.rows) * 100) + "%" }}></span>
            <span class="funnel-n">${fmt.int(s.rows)}</span>
            <span class="funnel-t">${plainStep(s)}</span></div>`)}</div>

          <h3 class="h-plain">How we split it</h3>
          <p class="small muted">Copies of the same project always stay in the same group, so the test is fair.</p>
          <div class="split-bar">${[["Learn", "train"], ["Tune", "val"], ["Final test", "test"]].map(([l, k]) => sp.rows && html`
            <div key=${k} style=${{ flex: sp.rows[k] }}><strong>${fmt.int(sp.rows[k])}</strong> ${l}</div>`)}</div>

          <h3 class="h-plain">What we found</h3>
          <div class="grid-3">
            ${["eda/score_distribution.png", "eda/structure_vs_score.png", "eda/length_distribution.png"].filter((f) => d.figures.includes(f)).map((f) =>
              html`<${Figure} key=${f} name=${f} caption=${{ "eda/score_distribution.png": "How scores are spread", "eda/structure_vs_score.png": "Longer, better-structured READMEs score higher",
                "eda/length_distribution.png": "How long READMEs are" }[f]} />`)}
          </div>
          <${More} label="Full analysis notes"><div class="grid-2">${Object.entries(d.eda || {}).map(([h, body]) => html`
            <div key=${h}><div class="sub-h">${h}</div><${Markdown} text=${body} /></div>`)}</div><//>

          <h3 class="h-plain">We save every version of the data</h3>
          <p class="small">We use <strong>DVC</strong>, which works like “track changes” for data files. Anyone can download exactly the data we used.</p>
          ${d.dvc && d.dvc.history && d.dvc.history.length > 0 && html`<div class="timeline-mini">${d.dvc.history.slice(0, 6).map((h) => html`
            <div key=${h.commit}><span class="tiny muted">${h.date}</span> ${h.subject}</div>`)}</div>`}
          <${More}><${DvcDetails} dvc=${d.dvc} checks=${d.pipeline_checks} /><//>

          ${d.synthetic && html`<div class="notice sim" style=${{ marginTop: "24px" }}><strong>SIMULATED data.</strong> We also made ${fmt.int(d.synthetic.n_rows)} READMEs
            ourselves to test drift detection (section 9). They are SIMULATED, and they are never used to train the model.</div>`}`;
      }}<//>`;
  };

  function plainStep(s) {
    const t = String(s.step || "");
    const map = { "raw documentation.csv": "files in the dataset", "keep README files": "kept only README files",
      "drop empty / whitespace-only content": "removed empty READMEs", "drop exact duplicate texts": "removed exact copies",
      "one README per repository": "kept one README per project" };
    return map[t] || t.replace(/^drop /, "removed ");
  }

  function DvcDetails({ dvc, checks }) {
    if (!dvc) return html`<${Empty}>No DVC information.<//>`;
    return html`
      <div class="sub-h">Where the data is stored</div>
      <${Table} columns=${[{ key: "name", label: "Remote", strong: true }, { label: "Address", render: (r) => html`<span class="small">${r.url}</span>` }]} rows=${dvc.remotes} />
      <div class="sub-h">Tracked folders</div>
      <${Table} columns=${[{ key: "file", label: "File", strong: true }, { label: "Files", right: true, render: (r) => fmt.int(r.nfiles) },
        { label: "Size", right: true, render: (r) => fmt.bytes(r.size) }, { label: "Fingerprint (MD5)", render: (r) => html`<code>${fmt.short(r.md5, 12)}</code>` }]} rows=${dvc.tracked} />
      <div class="sub-h">Pipeline steps</div>
      <${Table} columns=${[{ key: "stage", label: "Step", strong: true }, { label: "Command", render: (r) => html`<code>${r.cmd}</code>` }]} rows=${dvc.stages} />
      ${checks && html`<div class="sub-h">Checks</div><ul class="check-grid">${checks.map((c) => html`<li key=${c.check} class=${c.passed ? "present" : "missing"}>
        <span class="mark">${c.passed ? "✓" : "✕"}</span>${fmt.words(c.check)}</li>`)}</ul>`}`;
  }

  // ================================================================== 4 Model Comparisons, Selection and Evaluation
  function bestPer(rows, metric, higher) {
    const by = {};
    (rows || []).forEach((r) => {
      const v = r[metric]; if (v == null) return;
      if (!by[r.algorithm] || (higher ? v > by[r.algorithm][metric] : v < by[r.algorithm][metric])) by[r.algorithm] = r;
    });
    return Object.values(by).sort((a, b) => (higher ? b[metric] - a[metric] : a[metric] - b[metric]));
  }
  const NICE = { majority_baseline: "Always guess the most common", mean_baseline: "Always guess the average",
    tfidf_logreg: "Logistic Regression (words)", tfidf_linear_svm: "Linear SVM (words)", tfidf_multinomial_nb: "Naive Bayes (words)",
    tfidf_ridge: "Ridge (words)", structure_ridge: "Ridge (layout)", structure_hist_gb: "Gradient boosting (layout)",
    structure_lightgbm: "LightGBM (layout)", tfidf_structure_lightgbm: "LightGBM (words + layout)",
    tfidf_structure_logreg: "Logistic Regression (words + layout)", tfidf_structure_ridge: "Ridge (words + layout)" };
  const nice = (a) => NICE[a] || a;

  function Comparison() {
    const q = RQA.useAdmin("/admin/development");
    return html`
      <${Async} q=${q} what="Models">${(d) => {
        const cls = bestPer(d.classification_candidates, "val_f1_macro", true);
        const reg = bestPer(d.regression_candidates, "val_mae", false);
        const sel = d.selection || {};
        const tm = d.test_metrics || {};
        const cm = tm.classification && tm.classification["confusion_matrix [[TN, FP], [FN, TP]] (good=positive)"];
        const right = cm ? cm[0][0] + cm[1][1] : null, total = cm ? right + cm[0][1] + cm[1][0] : null;
        return html`
          <div class="hero-card">
            <div><div class="eyebrow">The winner</div><div class="big">Model A</div>
              <p class="small" style=${{ margin: "6px 0 0" }}>Two parts: <strong>${nice((sel.classification || {}).algorithm)}</strong> decides Good or Bad,
                and <strong>${nice((sel.regression || {}).algorithm)}</strong> gives the score out of 100.</p></div>
            ${cm && html`<div class="hero-card-side"><div><span class="big">${right}/${total}</span><br /><span class="tiny muted">final-test READMEs labelled correctly</span></div></div>`}
          </div>

          <h3 class="h-plain">What it looks at</h3>
          <div class="grid-2">
            <div class="plain-card"><h4>The words</h4><p class="small">Which words and short phrases appear, like “install”, “usage” or “example”.</p></div>
            <div class="plain-card"><h4>The layout</h4><p class="small">How the README is built: its length, headings, code examples, links and sections.</p></div>
          </div>

          <h3 class="h-plain">Good or bad: which model was best?</h3>
          <p class="small muted">Score from 0 to 1, higher is better. Burgundy is the one we chose.</p>
          <${Bars} digits=${3} max=${1} items=${cls.map((r) => ({ label: nice(r.algorithm), value: r.val_f1_macro, hl: r.algorithm === (sel.classification || {}).algorithm }))} />

          <h3 class="h-plain">Score out of 100: which model was best?</h3>
          <p class="small muted">Average mistake in points, lower is better.</p>
          <${Bars} digits=${2} items=${reg.map((r) => ({ label: nice(r.algorithm), value: r.val_mae, hl: r.algorithm === (sel.regression || {}).algorithm }))} />
          <${More} label="Why these two were chosen"><div class="grid-2">${["classification", "regression"].map((t) => sel[t] && html`<div key=${t}>
            <div class="sub-h">${t}</div><p class="small">${sel[t].reason}</p><p class="tiny muted">Rule: ${sel[t].selected_by} · settings ${JSON.stringify(sel[t].params)}</p></div>`)}</div><//>

          <h3 class="h-plain">The pass mark: 61</h3>
          <div class="scale-demo">
            <div class="scale"><span class="band" style=${{ left: "56%", width: "10%" }}></span><span class="thr" style=${{ left: "61%" }}></span></div>
            <div class="scale-legend"><span>0 · Bad</span><span>56–66 · unsure zone</span><span>Good · 100</span></div>
          </div>
          <p class="small">61 is the middle score of the READMEs we learned from. Scores between 56 and 66 are marked as <em>borderline</em>, because a small change could flip them.</p>

          ${d.other_experiments[0] && html`<h3 class="h-plain">Model A vs Model B</h3>
            <p class="small muted">Model B is Model A plus facts about the GitHub project (stars, language…). Same final-test READMEs.</p>
            <${ABTable} rows=${d.other_experiments[0].rows} />`}

          <h3 class="h-plain">Other experiments</h3>
          <div class="idea-list">${d.other_experiments.slice(1).map((e) => html`<div key=${e.experiment} class="idea">
            <strong>${e.experiment}</strong><${Status} s="no">Not better<//>
            <${More} label="See the numbers"><${Table} columns=${[{ key: "task", label: "Task" }, { key: "model", label: "Model", strong: true },
              { label: "Good/bad score (F1)", right: true, render: (r) => fmt.n(r.test_f1_macro, 3) }, { label: "Average mistake (MAE)", right: true, render: (r) => fmt.n(r.test_mae, 2) }]}
              rows=${e.rows} rowClass=${(r) => (r.model === "Model A" ? "hl" : "")} /><//>
          </div>`)}</div>
          <p class="small muted">Each idea was compared on the same test READMEs. None was clearly better, so we kept the simpler Model A.</p>

          <${More} label="All final results and charts">
            <${Table} columns=${[{ key: "task", label: "Task", strong: true }, { key: "split", label: "Data" },
              { label: "Macro-F1", right: true, render: (r) => fmt.n(r.f1_macro, 4) }, { label: "Accuracy", right: true, render: (r) => fmt.n(r.accuracy, 4) },
              { label: "MAE", right: true, render: (r) => fmt.n(r.mae, 3) }, { label: "RMSE", right: true, render: (r) => fmt.n(r.rmse, 3) },
              { label: "R²", right: true, render: (r) => fmt.n(r.r2, 4) }]} rows=${d.final_results} />
            ${d.figures.length > 0 && html`<div class="grid-3" style=${{ marginTop: "16px" }}>${d.figures.map((f) => html`<${Figure} key=${f} name=${f} caption=${fmt.title(f.split("/")[1].replace(".png", ""))} />`)}</div>`}
          <//>`;
      }}<//>`;
  }

  function ABTable({ rows }) {
    const pick = (task, a) => rows.filter((r) => r.task === task && (a ? r.model === "Model A" : r.model !== "Model A"))[0] || {};
    const cA = pick("classification", true), cB = pick("classification", false), rA = pick("regression", true), rB = pick("regression", false);
    const better = (x, y, higher) => (x == null || y == null ? null : higher ? x >= y : x <= y);
    const cell = (v, d, win) => html`<td class=${win ? "same" : ""} style=${{ textAlign: "right" }}>${fmt.n(v, d)}${win ? " ✓" : ""}</td>`;
    return html`<div class="table-wrap"><table class="cmp-table"><thead><tr><th></th><th style=${{ textAlign: "right" }}>Model A</th><th style=${{ textAlign: "right" }}>Model B</th></tr></thead><tbody>
      <tr><td>Good or Bad: F1 (higher is better)</td>${cell(cA.test_f1_macro, 3, better(cA.test_f1_macro, cB.test_f1_macro, true))}${cell(cB.test_f1_macro, 3, better(cB.test_f1_macro, cA.test_f1_macro, true))}</tr>
      <tr><td>Score: average mistake, MAE (lower is better)</td>${cell(rA.test_mae, 2, better(rA.test_mae, rB.test_mae, false))}${cell(rB.test_mae, 2, better(rB.test_mae, rA.test_mae, false))}</tr>
      <tr><td class="small muted">Extra input used by Model B</td><td></td><td class="small muted" style=${{ textAlign: "right" }}>${[cB.model, rB.model].filter(Boolean).join(" · ")}</td></tr>
    </tbody></table></div>
    <p class="small">Decision: <strong>keep Model A</strong>. Model B needs extra project facts that a pasted README does not have, and it was not clearly better.</p>`;
  }

  S.models = function Models({ meta }) {
    return html`
      <${Head} meta=${meta} />
      <${Comparison} />
      <h3 class="h-plain" id="registry">MLflow model registry</h3>
      <p class="small">MLflow keeps every saved version of our two models: the <strong>classifier</strong> (Good or Bad) and the <strong>regressor</strong> (score out of 100).
        An <em>alias</em> is a name tag on a version, like <span class="alias">@candidate</span> or <span class="alias production">@production</span>.</p>
      <${Registries} />
      <h3 class="h-plain">MLflow experiment runs</h3>
      <${Runs} />`;
  };

  // Both registries side by side: this server's, and the other one (project <-> DEMO).
  function Registries() {
    const q = RQA.useAdmin("/admin/registries");
    return html`<${Async} q=${q} what="Model registries">${(d) => html`${d.registries.map((r) => html`
      <section class="panel" key=${r.role}>
        <div class="panel-head"><div class="titles"><h3>${r.kind === "demo" ? "DEMO registry" : "Real project registry"}</h3>
          <div class="sub">${r.role === "this_server" ? "Used by this server now" : "Not used by this server. Read-only."} · <code>${r.file}</code></div></div>
          <div class="tools"><${RQA.Source} kind=${r.kind === "demo" ? "demo" : "local"} /></div></div>
        <div class="panel-body">${!r.available ? html`<${Empty}>Not found on this computer.<//>` : html`
          <div class="reg-grid">${r.models.map((m) => html`<div class="reg-model" key=${m.name}>
            <h4>${/classifier/.test(m.name) ? "Classifier (Good or Bad)" : "Regressor (score)"}</h4>
            <div class="tiny muted" style=${{ marginBottom: "6px" }}><code>${m.name}</code></div>
            ${m.versions.map((v) => html`<div class="vrow" key=${v.version}>
              <span class="v">v${v.version}</span>
              <span>${v.aliases.map((a) => html`<span key=${a} class=${"alias " + a}>@${a}</span>`)}
                <div class="tiny muted">created ${when(v.created_at)}${v.approved_at ? " · approved " + when(v.approved_at) : ""}${v.approved_by ? " by " + v.approved_by : ""}</div></span>
              <span>${v.approval_status === "approved" ? html`<${Status} s="yes">Approved<//>` : v.approval_status === "rejected" ? html`<${Status} s="problem">Rejected<//>` : html`<${Status} s="waiting">Not approved<//>`}</span>
            </div>`)}
          </div>`)}</div>
          <${More} label="Version history and tags"><${Table} columns=${[
            { label: "Model", render: (v) => (/classifier/.test(v.name) ? "Classifier" : "Regressor") }, { label: "Version", render: (v) => "v" + v.version },
            { label: "Created", render: (v) => when(v.created_at) }, { label: "Aliases", render: (v) => v.aliases.map((a) => "@" + a).join(", ") || "–" },
            { label: "Approval", render: (v) => v.approval_status || "not approved" }, { label: "Reason", render: (v) => html`<span class="tiny">${v.approval_reason || v.demo_note || "–"}</span>` },
            { label: "Test result", render: (v) => v.phase1_test_f1_macro ? "F1 " + v.phase1_test_f1_macro : v.phase1_test_mae ? "MAE " + v.phase1_test_mae : "–" },
            { label: "File MD5", render: (v) => html`<code class="tiny">${fmt.short(v.model_file_md5, 10)}</code>` }]}
            rows=${r.models.flatMap((m) => m.versions.map((v) => ({ ...v, name: m.name })))} /><//>`}
        </div>
      </section>`)}
      <p class="small muted">Approving a version is done on purpose outside the website, by a named person with a written reason (see 14. Rollback, More details).</p>`}<//>`;
  }

  // MLflow experiment runs (was section "Experiment results")
  function Runs() {
    const q = RQA.useAdmin("/admin/mlflow");
    const ctx = RQA.useAuth().env || {};
    const [exp, setExp] = useState(null);
    return html`
      <p class="small">Every training run saved its settings and results in MLflow, like a lab notebook. These are the real entries.</p>
      <${Async} q=${q} what="Experiment results">${(d) => {
        const cur = d.experiments.find((e) => e.experiment_id === exp) || d.experiments[d.experiments.length - 1];
        const metricKeys = cur ? [...new Set(cur.runs.flatMap((r) => Object.keys(r.metrics)))].filter((k) => /^(val|test)_(f1_macro|mae|accuracy)$/.test(k)).slice(0, 3) : [];
        const runs = d.experiments.reduce((a, e) => a + e.n_runs_shown, 0);
        return html`
          <${Stats} items=${[{ k: "Experiments", v: d.experiments.length }, { k: "Training runs", v: fmt.int(runs) },
            { k: "Registered models", v: d.registered_models.length, n: "classifier + regressor" }]} />
          <div class="exp-pick">${d.experiments.map((e) => html`<button key=${e.experiment_id} class=${"chip-btn" + (cur && cur.experiment_id === e.experiment_id ? " on" : "")}
            onClick=${() => setExp(e.experiment_id)}>${e.name} <span class="muted">(${e.n_runs_shown})</span></button>`)}</div>
          ${cur ? html`<${Table} max=${40} columns=${[
            { label: "Run", render: (r) => html`<span class="strong">${r.name || fmt.short(r.run_id, 8)}</span>` },
            { label: "Date", render: (r) => fmt.date(r.start_time) },
            ...metricKeys.map((k) => ({ label: k.replace("val_", "tuning ").replace("test_", "test ").replace("f1_macro", "F1").replace("mae", "mistake (MAE)"), right: true, render: (r) => fmt.n(r.metrics[k], 3) }))]}
            rows=${cur.runs} />` : html`<${Empty}>No experiments.<//>`}
          <${More}>
            <p class="small">Model store: <code>${d.tracking_uri}</code>${ctx.mode === "demo" ? " (DEMO registry)" : ""}</p>
            ${d.registered_models.map((m) => html`<p class="small" key=${m.name}><strong>${m.name}</strong>: ${m.versions.length} version(s); labels
              ${Object.entries(m.aliases).map(([a, v]) => `@${a} → v${v}`).join(", ") || "none"}</p>`)}
            ${d.excluded_experiments.length > 0 && html`<p class="tiny muted">Not shown: ${d.excluded_experiments.map((e) => `${e.name} (${e.why})`).join("; ")}.</p>`}
            <p class="small">To open the full MLflow screen on this computer, run <code>mlflow ui --backend-store-uri sqlite:///mlflow.db</code> and visit
              <a href=${(ctx.links || {}).mlflow_local} target="_blank" rel="noopener">${(ctx.links || {}).mlflow_local}</a>.</p>
          <//>`;
      }}<//>`;
  }

  // ================================================================== 3 Feature Engineering
  S.features = function Features({ meta }) {
    const q = RQA.useAdmin("/admin/features");
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="Features">${(d) => {
        const share = d.group_share || {};
        const imp = (d.importance.regressor || []).slice(0, 10);
        return html`
          <${Stats} items=${[
            { k: "Word features", v: fmt.int(d.tfidf.vocabulary_size.classifier), n: "words and 2-word phrases (TF-IDF)" },
            { k: "Layout features", v: d.structure_features.length, n: "counts like headings and code blocks" },
            { k: "Score decided by layout", v: fmt.pct((share.regressor || {}).structure, 0), n: `words ${fmt.pct((share.regressor || {}).words_and_phrases, 0)}` },
            { k: "Good/Bad decided by layout", v: fmt.pct((share.classifier || {}).structure, 0), n: `words ${fmt.pct((share.classifier || {}).words_and_phrases, 0)}` },
          ]} />
          <div class="flow simple">${d.steps.map((t, i) => html`<div class="step" key=${i}><b>${i + 1}</b>${t}</div>`)}</div>
          <${TryFeatures} />
          <h3 class="h-plain">Which features matter most for the score</h3>
          <p class="small muted">Average effect on the score, in points (SHAP on the validation READMEs).</p>
          <${Bars} digits=${2} unit=" pts" items=${imp.map((r) => ({ label: r.name, value: r.mean_abs_shap, hl: r.group === "structure", alt: r.group !== "structure" }))} />
          <p class="tiny muted">Burgundy: layout features. Blue: words.</p>
          <${More}>
            <${KV} items=${[["Word settings (TF-IDF)", `1- and 2-word phrases, seen in at least ${d.tfidf.min_df} READMEs, top ${fmt.int(d.tfidf.max_features)}, lower case, sublinear counts`],
              ["Layout settings", "14 counts, log(1 + x), then standardised (StandardScaler)"],
              ["Fitted on", "training READMEs only (checked: no leakage)"], ["Code", html`<code>${d.code}</code>`]]} />
            <div class="sub-h">The 14 layout features</div>
            <div class="term-cloud">${d.structure_features.map((f) => html`<span key=${f.key} title=${f.key}>${f.name}</span>`)}</div>
          <//>`;
      }}<//>`;
  };

  function TryFeatures() {
    const auth = RQA.useAuth();
    const [text, setText] = useState("");
    const [res, setRes] = useState(null);
    const [err, setErr] = useState(null);
    const [busy, setBusy] = useState(false);
    async function run() {
      setBusy(true); setErr(null); setRes(null);
      try {
        setRes(await RQA.api("/admin/features/try", { method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Token": auth.token }, body: JSON.stringify({ text }) }));
      } catch (e) { setErr(e.message); } finally { setBusy(false); }
    }
    return html`<div class="try">
      <h3 class="h-plain" style=${{ marginTop: 0 }}>Try it: see the features of a README</h3>
      <textarea class="code" style=${{ minHeight: "110px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README here"></textarea>
      <div class="toolbar" style=${{ marginTop: "10px" }}>
        <button class="btn primary small" disabled=${!text.trim() || busy} onClick=${run}>${busy ? "Working…" : "Show the features"}</button>
        <button class="btn quiet small" onClick=${() => setText(RQA.SAMPLE_README || "")}>Use an example</button>
        <span class="tiny muted">Nothing is saved.</span></div>
      ${err && html`<div class="notice error">${err}</div>`}
      ${res && html`
        <div class="sub-h">Layout features (14)</div>
        <div class="feat-grid">${res.structure.map((f) => html`<div key=${f.key}><span>${f.name}</span><b>${f.key.startsWith("has_") ? (f.value ? "Yes" : "No") : fmt.int(f.value)}</b></div>`)}</div>
        <div class="sub-h">Strongest word features (${fmt.int(res.tfidf_nonzero)} of ${fmt.int(res.vocabulary_size)} used)</div>
        <div class="term-cloud">${res.tfidf_terms.map((t) => html`<span key=${t.term}>${t.term} <span class="tiny muted">${fmt.n(t.weight, 2)}</span></span>`)}</div>`}
    </div>`;
  }

})();
