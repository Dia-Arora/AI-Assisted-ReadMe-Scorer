/* Control Centre sections 01-05 in plain English: about, data, models, experiments, app status.
   Short sentences on top; technical tables sit behind "More details". */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Panel, Stats, Table, Async, Bars, KV, Markdown, Figure, Empty, More, Status, when } = RQA;

  const Head = ({ meta }) => html`<${RQA.SectionHead} n=${meta.n} title=${meta.title} lede=${meta.lede} />`;

  // ================================================================== 01 about the project
  S.overview = function Overview({ meta }) {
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
            { k: "Things recorded", v: fmt.int(cnt.audit_events), n: "see “What happened?”" },
          ]} />`;
      }}<//>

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
          <a class="btn secondary small" href="#/admin/governance/versions">See all versions →</a>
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

          ${d.synthetic && html`<div class="notice sim" style=${{ marginTop: "24px" }}><strong>Practice data.</strong> We also made ${fmt.int(d.synthetic.n_rows)} READMEs
            ourselves to test our health checks (section 06). They are not real, and they are never used to teach the model.</div>`}`;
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

  // ================================================================== 03 models we tried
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

  S.development = function Development({ meta }) {
    const q = RQA.useAdmin("/admin/development");
    return html`
      <${Head} meta=${meta} />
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

          <h3 class="h-plain">Ideas that did not beat Model A</h3>
          <div class="idea-list">${d.other_experiments.map((e) => html`<div key=${e.experiment} class="idea">
            <strong>${e.experiment}</strong><${Status} s="no">Not better<//>
            <${More} label="See the numbers"><${Table} columns=${[{ key: "task", label: "Task" }, { key: "model", label: "Model", strong: true },
              { label: "Good/bad score (F1)", right: true, render: (r) => fmt.n(r.test_f1_macro, 3) }, { label: "Average mistake (MAE)", right: true, render: (r) => fmt.n(r.test_mae, 2) }]}
              rows=${e.rows} rowClass=${(r) => (r.model === "Model A" ? "hl" : "")} /><//>
          </div>`)}</div>
          <p class="small muted">Each change was compared on the same test READMEs. None was clearly better, so we kept the simpler Model A.</p>

          <${More} label="All final results and charts">
            <${Table} columns=${[{ key: "task", label: "Task", strong: true }, { key: "split", label: "Data" },
              { label: "Macro-F1", right: true, render: (r) => fmt.n(r.f1_macro, 4) }, { label: "Accuracy", right: true, render: (r) => fmt.n(r.accuracy, 4) },
              { label: "MAE", right: true, render: (r) => fmt.n(r.mae, 3) }, { label: "RMSE", right: true, render: (r) => fmt.n(r.rmse, 3) },
              { label: "R²", right: true, render: (r) => fmt.n(r.r2, 4) }]} rows=${d.final_results} />
            ${d.figures.length > 0 && html`<div class="grid-3" style=${{ marginTop: "16px" }}>${d.figures.map((f) => html`<${Figure} key=${f} name=${f} caption=${fmt.title(f.split("/")[1].replace(".png", ""))} />`)}</div>`}
          <//>`;
      }}<//>`;
  };

  // ================================================================== 04 experiment results
  S.tracking = function Tracking({ meta }) {
    const q = RQA.useAdmin("/admin/mlflow");
    const ctx = RQA.useAuth().env || {};
    const [exp, setExp] = useState(null);
    return html`
      <${Head} meta=${meta} />
      <p class="small">Every time we trained a model, <strong>MLflow</strong> saved its settings and results, like a lab notebook. These are the real entries.</p>
      <${Async} q=${q} what="Experiment results">${(d) => {
        const cur = d.experiments.find((e) => e.experiment_id === exp) || d.experiments[d.experiments.length - 1];
        const metricKeys = cur ? [...new Set(cur.runs.flatMap((r) => Object.keys(r.metrics)))].filter((k) => /^(val|test)_(f1_macro|mae|accuracy)$/.test(k)).slice(0, 3) : [];
        const runs = d.experiments.reduce((a, e) => a + e.n_runs_shown, 0);
        return html`
          <${Stats} items=${[{ k: "Experiments", v: d.experiments.length }, { k: "Training runs", v: fmt.int(runs) },
            { k: "Saved model versions", v: d.registered_models.reduce((a, m) => a + m.versions.length, 0) / Math.max(1, d.registered_models.length), n: "each has a Good/Bad part and a score part" }]} />
          <div class="exp-pick">${d.experiments.map((e) => html`<button key=${e.experiment_id} class=${"chip-btn" + (cur && cur.experiment_id === e.experiment_id ? " on" : "")}
            onClick=${() => setExp(e.experiment_id)}>${e.name} <span class="muted">(${e.n_runs_shown})</span></button>`)}</div>
          ${cur ? html`<${Table} max=${40} columns=${[
            { label: "Run", render: (r) => html`<span class="strong">${r.name || fmt.short(r.run_id, 8)}</span>` },
            { label: "Date", render: (r) => fmt.date(r.start_time) },
            ...metricKeys.map((k) => ({ label: k.replace("val_", "tuning ").replace("test_", "test ").replace("f1_macro", "F1").replace("mae", "mistake (MAE)"), right: true, render: (r) => fmt.n(r.metrics[k], 3) }))]}
            rows=${cur.runs} />` : html`<${Empty}>No experiments.<//>`}
          <${More}>
            <p class="small">Model store: <code>${d.tracking_uri}</code>${ctx.mode === "demo" ? " (demo copy)" : ""}</p>
            ${d.registered_models.map((m) => html`<p class="small" key=${m.name}><strong>${m.name}</strong>: ${m.versions.length} version(s); labels
              ${Object.entries(m.aliases).map(([a, v]) => `@${a} → v${v}`).join(", ") || "none"}</p>`)}
            ${d.excluded_experiments.length > 0 && html`<p class="tiny muted">Not shown: ${d.excluded_experiments.map((e) => `${e.name} (${e.why})`).join("; ")}.</p>`}
            <p class="small">To open the full MLflow screen on this computer, run <code>mlflow ui --backend-store-uri sqlite:///mlflow.db</code> and visit
              <a href=${(ctx.links || {}).mlflow_local} target="_blank" rel="noopener">${(ctx.links || {}).mlflow_local}</a>.</p>
          <//>`;
      }}<//>`;
  };

  // ================================================================== 05 is the app running?
  S.delivery = function Delivery({ meta }) {
    const q = RQA.useAdmin("/admin/delivery");
    const health = RQA.usePublic("/health");
    const links = (RQA.useAuth().env || {}).links || {};
    const ok = health.data && health.data.status === "ok" && health.data.models_loaded;
    return html`
      <${Head} meta=${meta} />
      <div class=${"big-status " + (health.loading ? "" : ok ? "good" : "bad")}>
        <span class="dot"></span>
        <div><div class="big">${health.loading ? "Checking…" : ok ? "Yes, it is running" : "No, there is a problem"}</div>
          <div class="small muted">${health.error ? health.error.message : ok ? "The app answered just now and the model is loaded." : ""}</div></div>
        <button class="btn quiet small" onClick=${health.reload}>Check again</button>
      </div>

      <h3 class="h-plain">Where it lives</h3>
      <div class="grid-2">
        <div class="plain-card"><h4>Online</h4><p class="small">Anyone can use it here (it may take a minute to wake up):</p>
          <a class="btn secondary small" href=${links.render} target="_blank" rel="noopener">Open the online app ↗</a></div>
        <div class="plain-card"><h4>The code</h4><p class="small">All code is on GitHub. Every change is tested automatically.</p>
          <a class="btn secondary small" href=${links.github_actions} target="_blank" rel="noopener">See the automatic checks ↗</a></div>
      </div>

      <h3 class="h-plain">Our tests</h3>
      <${Async} q=${q} what="Tests">${(d) => {
        const t = d.latest_test_run;
        if (!t) return html`<${Empty} title="No recorded test run">Run <code>python scripts/run_all_tests.py</code>.<//>`;
        const passed = t.suites.reduce((a, s) => a + s.passed, 0), failed = t.suites.reduce((a, s) => a + s.failed + s.errors, 0);
        return html`
          <div class=${"big-status " + (failed ? "bad" : "good")}><span class="dot"></span>
            <div><div class="big">${fmt.int(passed)} tests passed${failed ? `, ${failed} failed` : ""}</div>
              <div class="small muted">Last full run ${when(t.finished_at)}</div></div></div>
          <${More}><${Table} columns=${[{ key: "suite", label: "Part", strong: true }, { label: "Passed", right: true, render: (r) => r.passed },
            { label: "Failed", right: true, render: (r) => r.failed }, { label: "Expected to fail", right: true, render: (r) => r.xfailed }]} rows=${t.suites} />
            <p class="tiny muted">Version <code>${t.code_version}</code>. ${t.note || ""}</p><//>`;
      }}<//>

      <h3 class="h-plain">How a request travels</h3>
      <div class="flow simple">
        <div class="step"><b>Website</b>you paste a README</div>
        <div class="step"><b>Server</b>checks it is valid text</div>
        <div class="step"><b>Model A</b>scores it</div>
        <div class="step"><b>Records</b>saves the score, never the text</div>
      </div>
      <${Async} q=${q} what="Technical details">${(d) => html`<${More}>
        <div class="sub-h">Server addresses (API)</div>
        <${Table} columns=${[{ label: "Address", render: (r) => html`<code>${r.methods.join(",")} ${r.path}</code>` },
          { label: "Who can use it", render: (r) => r.auth === "public" ? "Everyone" : r.auth === "admin token" ? "Administrators" : "Administrators and auditors" },
          { key: "summary", label: "What it does" }]} rows=${d.endpoints} />
        <div class="sub-h">Packaging (Docker)</div>
        ${d.docker.map((x) => html`<div class="small" key=${x.path}>${x.exists ? "✓" : "✕"} <code>${x.path}</code></div>`)}
        ${d.render && html`<div class="sub-h">Online hosting (Render)</div><${KV} items=${[["Service", `${d.render.name} · ${d.render.plan} plan · ${d.render.region}`],
          ["Updates from", "branch " + d.render.branch], ["Health address", d.render.healthCheckPath]]} />`}
        ${d.workflow && html`<div class="sub-h">Automatic checks (${d.workflow.name})</div>${d.workflow.jobs.map((j) => html`<p class="small" key=${j.id}><strong>${j.name}:</strong> ${j.steps.join(" → ")}</p>`)}`}
        <p class="small">Full API documentation: <a href="/docs" target="_blank" rel="noopener">/docs</a></p>
      <//>`}<//>`;
  };
})();
