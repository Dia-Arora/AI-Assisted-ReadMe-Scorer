/* Control Centre sections 01-05: overview, data, development, tracking, delivery. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Panel, Stats, Table, Async, Source, Bars, KV, Markdown, Figure, Empty } = RQA;

  // ================================================================== 01 overview
  S.overview = function Overview({ meta }) {
    const q = RQA.useAdmin("/admin/overview");
    const life = RQA.useAdmin("/admin/lifecycle/stages");
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["live", "project_record", "documentation"]}
        lede="An AI assistant that estimates the quality of a software project's README, built and operated as a complete MLOps system over three phases." />

      <div class="grid-2">
        <${Panel} title="Problem and purpose" source="documentation">
          <div class="prose small">
            <p><strong>Problem.</strong> README files are the first documentation most users read, yet their quality
              varies widely and reviewing them by hand does not scale.</p>
            <p><strong>Purpose.</strong> Estimate a README's quality score (0–100) and a Good/Bad label from its text,
              explain the result, and suggest improvements, inside a reproducible, monitored and governed ML system.</p>
            <p style=${{ marginBottom: 0 }}><strong>Objectives.</strong> versioned data and experiments · a selected,
              registered model · a tested API and web app · monitoring, explainability and feedback · human-approved
              model changes with rollback and an integrity-checked audit trail.</p>
          </div>
        <//>
        <${Panel} title="Current model" source="live" sub="What the running API serves right now">
          <${Async} q=${q} what="Model status">${(d) => {
            const s = d.serving || {}, p = s.production_alias || {}, sv = s.serving || {};
            return html`<${KV} items=${[
              ["Serving", html`<strong>${sv.model_version || "–"}</strong>`],
              ["Source", sv.source === "registry" ? "MLflow registry, alias @" + sv.alias : "model files (models/*.joblib, MD5-checked)"],
              ["Loaded at", fmt.time(sv.loaded_at)],
              ["@production alias", p.version != null ? `version ${p.version} (${p.approved ? "approved" : "NOT approved"})` : "no version carries it"],
              ["Approved for production", s.serving_approved_for_production ? RQA.statusPill("approved") : RQA.statusPill("not_approved")],
              ["Threshold / band", `${d.threshold} · borderline ${d.borderline_band[0]}–${d.borderline_band[1]}`],
            ]} />`;
          }}<//>
        <//>
      </div>

      <${Async} q=${q} what="Project metrics">${(d) => {
        const tm = d.test_metrics || {}, c = tm.classification || {}, r = tm.regression || {}, cnt = d.counts || {};
        const byT = cnt.predictions_by_traffic_type || {};
        return html`
          <div class="panel-head" style=${{ padding: "0 0 10px", border: 0 }}><div class="titles"><h3>Model A on the held-out test set</h3>
            <div class="sub">Phase 1 test split, ${fmt.int(tm.n_test)} READMEs, evaluated once after selection on validation data</div></div><${Source} kind="project_record" /></div>
          <${Stats} items=${[
            { k: "Macro-F1", v: fmt.n(c.f1_macro, 4), n: "Logistic Regression" },
            { k: "Accuracy", v: fmt.n(c.accuracy, 4) },
            { k: "MAE", v: fmt.n(r.mae, 2), n: "LightGBM, score points" },
            { k: "RMSE", v: fmt.n(r.rmse, 2) },
            { k: "R²", v: fmt.n(r.r2, 3) },
            { k: "Splits", v: d.split_rows ? `${d.split_rows.train}/${d.split_rows.val}/${d.split_rows.test}` : "–", small: true, n: "train / val / test" },
          ]} />
          <div class="panel-head" style=${{ padding: "0 0 10px", border: 0 }}><div class="titles"><h3>System activity</h3>
            <div class="sub">Records in this server's store</div></div><${Source} kind="live" /></div>
          <${Stats} items=${[
            { k: "Production predictions", v: fmt.int(byT.production || 0) },
            { k: "Other predictions", v: fmt.int(Object.entries(byT).filter(([k]) => k !== "production").reduce((a, [, v]) => a + v, 0)),
              n: Object.keys(byT).filter((k) => k !== "production").join(", ") || "test / demo / synthetic" },
            { k: "Feedback labels", v: fmt.int(cnt.feedback) },
            { k: "Monitoring runs", v: fmt.int(cnt.monitoring_runs) },
            { k: "Audit events", v: fmt.int(cnt.audit_events) },
          ]} />`;
      }}<//>

      <${Panel} title="Architecture" source="documentation" sub="How the pieces connect, from raw data to a governed model in production">
        <div class="arch">
          <div class="col"><div class="stage">Data</div><h4>Versioned data</h4>
            <div class="item">Kaggle GitHub Documentation Dataset</div><div class="item">Cleaning, splitting, EDA (DVC pipeline)</div><div class="item">DVC remote on DagsHub</div></div>
          <div class="col"><div class="stage">Training</div><h4>Experiments</h4>
            <div class="item">TF-IDF + structure features</div><div class="item">Baselines, LR, LightGBM, Model B</div><div class="item">MLflow tracking</div></div>
          <div class="col"><div class="stage">Registry</div><h4>Model A</h4>
            <div class="item">MLflow Model Registry</div><div class="item">Aliases @candidate / @production</div><div class="item">Approval tags + model card</div></div>
          <div class="col"><div class="stage">Serving</div><h4>FastAPI + React</h4>
            <div class="item">/predict, /predict/file, /explain</div><div class="item">Docker, GitHub Actions CI</div><div class="item">Render deployment</div></div>
          <div class="col"><div class="stage">Operations</div><h4>Monitor &amp; govern</h4>
            <div class="item">Prometheus, Grafana, NannyML, Streamlit</div><div class="item">Feedback → retraining candidates</div><div class="item">Approval, rollback, ALCOA+ audit</div></div>
        </div>
      <//>

      <${Panel} title="Model lifecycle at a glance" source="live" sub="Colour shows what has really happened; open the lifecycle page for the evidence"
        tools=${html`<a class="btn secondary small" href="#/admin/lifecycle">Open lifecycle</a>`}>
        <${Async} q=${life} what="Lifecycle">${(d) => html`
          <div class="life-strip">${d.stages.map((s) => html`<a key=${s.key} href="#/admin/lifecycle" class=${s.state} title=${s.summary}>
            <span class="mono tiny muted">${String(s.step).padStart(2, "0")}</span><br />${s.title}</a>`)}</div>
          <div class="legend" style=${{ marginTop: "12px" }}>
            <span><span class="st-state done">done</span></span><span><span class="st-state partial">partial</span></span>
            <span><span class="st-state simulated">simulated only</span></span><span><span class="st-state demo">demo registry only</span></span>
            <span><span class="st-state not_yet">not yet</span></span></div>`}<//>
      <//>

      <div class="grid-2">
        <${Panel} title="Phase progress" source="project_record" sub="Key deliverables, checked on disk now">
          <${Async} q=${q} what="Phase evidence">${(d) => html`${d.phases.map((p) => html`
            <div key=${p.phase} style=${{ marginBottom: "14px" }}>
              <div style=${{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                <span class="serif" style=${{ fontSize: "17px" }}>${p.phase}</span>
                <span class="tiny muted">${p.items.filter((i) => i.exists).length}/${p.items.length} files present</span></div>
              <div class="small muted" style=${{ marginBottom: "4px" }}>${p.title}</div>
              <div>${p.items.map((i) => html`<span key=${i.path} class="chip" title=${i.exists ? "present" : "missing"}>${i.exists ? "✓" : "✕"} ${i.path}</span>`)}</div>
            </div>`)}`}<//>
        <//>
        <${Panel} title="Technologies" source="documentation">
          ${[["Data & experiments", ["Python 3.12", "pandas", "scikit-learn 1.7.2", "LightGBM 4.7.0", "DVC + DagsHub", "MLflow"]],
             ["Serving", ["FastAPI", "Uvicorn", "React 18 (CDN, no build)", "Docker", "GitHub Actions", "Render"]],
             ["Operations", ["SQLite / SQLAlchemy", "Prometheus", "Grafana", "NannyML", "Streamlit", "SHAP"]]].map(([g, xs]) => html`
            <div key=${g} style=${{ marginBottom: "10px" }}><div class="eyebrow" style=${{ marginBottom: "6px" }}>${g}</div>${xs.map((x) => html`<span class="chip" key=${x}>${x}</span>`)}</div>`)}
        <//>
      </div>`;
  };

  // ================================================================== 02 data
  S.data = function Data({ meta }) {
    const q = RQA.useAdmin("/admin/data");
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["project_record", "simulated"]}
        lede="Where the data comes from, how it was cleaned and split, what the exploratory analysis found, and how every version is tracked with DVC." />
      <${Async} q=${q} what="Data management">${(d) => {
        const log = d.cleaning_log || [], sp = d.split_summary || {};
        const raw = log[0], readmes = log.find((s) => s.step === "keep README files"), clean = log[log.length - 1];
        return html`
          <${Panel} title="Source dataset" source="project_record">
            <div class="grid-2">
              <div>
                <p class="serif" style=${{ fontSize: "19px", marginBottom: "6px" }}>${d.dataset.name}</p>
                <p class="small"><a href=${d.dataset.url} target="_blank" rel="noopener">${d.dataset.url}</a></p>
                <p class="small muted">Files: ${d.dataset.files.join(", ")}. Only <code>README.md</code> rows carry a quality score;
                  every other file type has score 0 and is removed.</p>
              </div>
              <${Stats} items=${[
                { k: "Raw rows", v: fmt.int(raw && raw.rows), n: "documentation.csv" },
                { k: "README files", v: fmt.int(readmes && readmes.rows) },
                { k: "After cleaning", v: fmt.int(clean && clean.rows), n: "one per repository" },
                { k: "Near-dup pairs", v: fmt.int(sp.near_duplicate_pairs), n: "grouped, never split" },
              ]} />
            </div>
          <//>

          <div class="grid-2">
            <${Panel} title="Cleaning pipeline" source="project_record" sub="reports/cleaning_log.json">
              <${Bars} digits=${0} items=${log.map((s) => ({ label: s.step, value: s.rows, hl: s === clean }))} />
              <div style=${{ marginTop: "16px" }}><${Table} columns=${[
                { key: "step", label: "Step", strong: true }, { key: "removed", label: "Removed", right: true },
                { key: "reason", label: "Reason" }]} rows=${log} /></div>
            <//>
            <${Panel} title="Train / validation / test split" source="project_record" sub="Grouped by repository and near-duplicate cluster; seed 42">
              <${Stats} items=${[{ k: "Train", v: fmt.int(sp.rows && sp.rows.train), n: "mean score " + fmt.n(sp.mean_score && sp.mean_score.train, 1) },
                { k: "Validation", v: fmt.int(sp.rows && sp.rows.val), n: "mean " + fmt.n(sp.mean_score && sp.mean_score.val, 1) },
                { k: "Test", v: fmt.int(sp.rows && sp.rows.test), n: "mean " + fmt.n(sp.mean_score && sp.mean_score.test, 1) }]} />
              <div class="sub-h">Leakage and reproducibility checks</div>
              ${d.pipeline_checks ? html`<ul class="check-grid">${d.pipeline_checks.map((c) => html`<li key=${c.check} class=${c.passed ? "present" : "missing"}>
                <span class="mark">${c.passed ? "✓" : "✕"}</span>${fmt.words(c.check)}</li>`)}</ul>` : html`<${Empty}>reports/pipeline_checks.json not found<//>`}
            <//>
          </div>

          <${Panel} title="Exploratory data analysis" source="project_record" sub="reports/eda_report.md, generated by src/eda.py">
            <div class="grid-2">${Object.entries(d.eda || {}).map(([h, body]) => html`
              <div key=${h}><div class="sub-h">${h}</div><${Markdown} text=${body} /></div>`)}</div>
            <div class="grid-3" style=${{ marginTop: "20px" }}>
              ${["eda/score_distribution.png", "eda/length_distribution.png", "eda/structure_vs_score.png", "eda/class_balance.png", "eda/missing_values.png", "eda/raw_file_types.png"]
                .filter((f) => d.figures.includes(f)).map((f) => html`<${Figure} key=${f} name=${f} caption=${fmt.title(f.split("/")[1].replace(".png", ""))} />`)}
            </div>
          <//>

          <${DvcPanel} dvc=${d.dvc} />

          <${Panel} title="Synthetic production dataset" source="simulated" sub="Phase 3: generated READMEs for drift experiments, also DVC-tracked">
            ${d.synthetic ? html`<div class="grid-2"><${KV} items=${[
              ["File", html`<code>${d.synthetic.file}</code>`], ["Rows", fmt.int(d.synthetic.n_rows)],
              ["Scenarios", Object.entries(d.synthetic.scenarios || {}).map(([k, v]) => `${k} ${v}`).join(" · ")],
              ["Drift types", Object.entries(d.synthetic.drift_types || {}).filter(([k]) => k !== "none").map(([k, v]) => `${k} ${v}`).join(" · ")],
              ["Labels", html`<code>${d.synthetic.label_source}</code> (rubric ${d.synthetic.rubric_version})`],
              ["Seed / generator", `${d.synthetic.generation_seed} / v${d.synthetic.generator_version}`], ["MD5", html`<code>${d.synthetic.md5}</code>`]]} />
              <div class="notice sim"><strong>Simulated, not production data.</strong> Generated from templates (no real READMEs, no LLM).
                Labels copy the original score's length-weighted pattern and are never used as feedback or retraining data.</div></div>`
              : html`<${Empty}>data/synthetic/generation_manifest.json not found<//>`}
          <//>`;
      }}<//>`;
  };

  function DvcPanel({ dvc }) {
    return html`<${Panel} title="Data versioning with DVC" source="project_record" sub="dvc.lock, data/*.dvc, .dvc/config and the git history of those files">
      <div class="grid-2">
        <div>
          <div class="sub-h">Remotes</div>
          <${Table} columns=${[{ key: "name", label: "Remote", strong: true }, { label: "URL", render: (r) => html`<span class="small">${r.url}</span>` },
            { label: "Default", render: (r) => (r.default ? RQA.statusPill("true") : "") }]} rows=${dvc.remotes} />
          <div class="sub-h">Tracked data directories</div>
          <${Table} columns=${[{ key: "file", label: ".dvc file", strong: true }, { label: "Files", right: true, render: (r) => fmt.int(r.nfiles) },
            { label: "Size", right: true, render: (r) => fmt.bytes(r.size) }, { label: "MD5", render: (r) => html`<code>${fmt.short(r.md5, 12)}</code>` }]} rows=${dvc.tracked} />
        </div>
        <div>
          <div class="sub-h">Version history</div>
          ${dvc.git_available ? html`<${Table} columns=${[{ key: "date", label: "Date" }, { label: "Commit", render: (r) => html`<code>${r.commit}</code>` },
            { key: "subject", label: "Change" }]} rows=${dvc.history} max=${10} />` : html`<${Empty}>git is not available on this server<//>`}
        </div>
      </div>
      <div class="sub-h">Pipeline stages (dvc.lock)</div>
      <${Table} columns=${[{ key: "stage", label: "Stage", strong: true }, { label: "Command", render: (r) => html`<code>${r.cmd}</code>` },
        { label: "Inputs", right: true, render: (r) => r.n_deps }, { label: "Outputs", render: (r) => html`<span class="small">${r.outs.map((o) => o.path).join(", ") || "–"}</span>` }]}
        rows=${dvc.stages} />
    <//>`;
  }

  // ================================================================== 03 development
  function bestPer(rows, metric, higher) {
    const by = {};
    (rows || []).forEach((r) => {
      const v = r[metric]; if (v == null) return;
      if (!by[r.algorithm] || (higher ? v > by[r.algorithm][metric] : v < by[r.algorithm][metric])) by[r.algorithm] = r;
    });
    return Object.values(by).sort((a, b) => (higher ? b[metric] - a[metric] : a[metric] - b[metric]));
  }

  S.development = function Development({ meta }) {
    const q = RQA.useAdmin("/admin/development");
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["project_record", "documentation"]}
        lede="Every experiment from Phase 1: baselines, TF-IDF and README-structure features, the Logistic Regression classifier and LightGBM regressor of Model A, and the later experiments that did not beat it." />
      <${Panel} title="Approach" source="documentation">
        <div class="flow">
          <div class="step"><b>Baselines</b>majority class; mean score</div>
          <div class="step"><b>TF-IDF</b>1–2-grams, 20k features, fitted on train only</div>
          <div class="step"><b>+ Structure</b>14 README features: length, headings, code, links, sections…</div>
          <div class="step"><b>Models</b>LR, SVM, NB, Ridge, HistGB, LightGBM</div>
          <div class="step gate"><b>Select on validation</b>best score; simpler model within tolerance</div>
          <div class="step"><b>Test once</b>141 held-out READMEs</div>
        </div>
      <//>
      <${Async} q=${q} what="Model development">${(d) => {
        const cls = bestPer(d.classification_candidates, "val_f1_macro", true);
        const reg = bestPer(d.regression_candidates, "val_mae", false);
        const sel = d.selection || {};
        const tm = d.test_metrics || {};
        const cm = tm.classification && tm.classification["confusion_matrix [[TN, FP], [FN, TP]] (good=positive)"];
        return html`
          <div class="grid-2">
            <${Panel} title="Classification: best validation macro-F1 per algorithm" source="project_record" sub="reports/classification_comparison.csv">
              <${Bars} digits=${4} max=${1} items=${cls.map((r) => ({ label: r.algorithm, value: r.val_f1_macro, hl: r.algorithm === (sel.classification || {}).algorithm }))} />
              <p class="tiny muted" style=${{ marginTop: "10px" }}>Burgundy: selected for Model A. ${d.classification_candidates.length} runs in total.</p>
            <//>
            <${Panel} title="Regression: best validation MAE per algorithm" source="project_record" sub="reports/regression_comparison.csv · lower is better">
              <${Bars} digits=${3} items=${reg.map((r) => ({ label: r.algorithm, value: r.val_mae, hl: r.algorithm === (sel.regression || {}).algorithm }))} />
              <p class="tiny muted" style=${{ marginTop: "10px" }}>Burgundy: selected for Model A. ${d.regression_candidates.length} runs in total.</p>
            <//>
          </div>

          <${Panel} title="Why Model A" source="project_record" sub="models/selection.json">
            <div class="grid-2">${["classification", "regression"].map((t) => sel[t] && html`<div key=${t}>
              <div class="eyebrow">${t}</div>
              <p class="serif" style=${{ fontSize: "18px", margin: "4px 0" }}>${sel[t].algorithm} <span class="small muted">${JSON.stringify(sel[t].params)}</span></p>
              <p class="small muted">Rule: ${sel[t].selected_by}</p><p class="small">${sel[t].reason}</p></div>`)}</div>
          <//>

          <div class="grid-2">
            <${Panel} title="Final results (validation and test)" source="project_record" sub="reports/final_test_results.csv">
              <${Table} columns=${[{ key: "task", label: "Task", strong: true }, { key: "split", label: "Split" },
                { label: "Macro-F1", right: true, render: (r) => fmt.n(r.f1_macro, 4) }, { label: "Accuracy", right: true, render: (r) => fmt.n(r.accuracy, 4) },
                { label: "MAE", right: true, render: (r) => fmt.n(r.mae, 3) }, { label: "RMSE", right: true, render: (r) => fmt.n(r.rmse, 3) },
                { label: "R²", right: true, render: (r) => fmt.n(r.r2, 4) }]} rows=${d.final_results} />
              ${cm && html`<div class="sub-h">Test confusion matrix (classifier, good = positive)</div>
                <div class="cm"><div class="h"></div><div class="h">Predicted bad</div><div class="h">Predicted good</div>
                  <div class="h">Actual bad</div><div class="c ok">${cm[0][0]}</div><div class="c err">${cm[0][1]}</div>
                  <div class="h">Actual good</div><div class="c err">${cm[1][0]}</div><div class="c ok">${cm[1][1]}</div></div>`}
            <//>
            <${Panel} title="Threshold 61 and borderline band 56–66" source="project_record">
              <div class="prose small">
                <p><strong>61</strong> is the median of the training scores (<code>params.yaml: threshold: train_median</code>), so Good means
                  “top half of this dataset”. It is a relative cut, not a validated quality standard, and it is kept provisional.</p>
                <p><strong>56–66</strong> is the band of ±5 points where small edits or model error can flip the label. The Phase 2 risk
                  assessment found 18% of validation READMEs inside it, so results there are shown as <em>borderline</em>.</p>
                <p style=${{ marginBottom: 0 }}>Both values are enforced: registry tags must say <code>good_threshold=61.0</code> and
                  <code>borderline_band=56-66</code>, and rollback refuses any version that changes them.</p>
              </div>
              ${d.threshold.decision && html`<div style=${{ marginTop: "12px" }}><${RQA.Raw} data=${d.threshold.decision} label="Threshold analysis (phase2/reports/threshold_val.json)" /></div>`}
            <//>
          </div>

          <${Panel} title="Experiments that did not outperform Model A" source="project_record" sub="Test-set comparison; Δ is candidate minus Model A">
            ${d.other_experiments.map((e) => {
              const base = {}; e.rows.forEach((r) => { if (r.model === "Model A") base[r.task] = r; });
              return html`<div key=${e.experiment} style=${{ marginBottom: "18px" }}>
                <div class="sub-h">${e.experiment} <span class="tiny muted">· ${e.file}</span></div>
                <${Table} columns=${[{ key: "task", label: "Task" }, { key: "model", label: "Model", strong: true },
                  { label: "Macro-F1", right: true, render: (r) => fmt.n(r.test_f1_macro, 4) },
                  { label: "Δ F1", right: true, render: (r) => r.test_f1_macro == null || r.model === "Model A" ? "" : fmt.n(r.test_f1_macro - base[r.task].test_f1_macro, 4) },
                  { label: "MAE", right: true, render: (r) => fmt.n(r.test_mae, 4) },
                  { label: "Δ MAE", right: true, render: (r) => r.test_mae == null || r.model === "Model A" ? "" : fmt.n(r.test_mae - base[r.task].test_mae, 4) },
                  { label: "R²", right: true, render: (r) => fmt.n(r.test_r2, 4) }]} rows=${e.rows} rowClass=${(r) => (r.model === "Model A" ? "hl" : "")} />
              </div>`;
            })}
            <p class="small muted" style=${{ margin: 0 }}>Selection was made on validation data. On the test set, too, no change beat Model A by more than the
              selection tolerances (0.01 macro-F1, 0.1 MAE), so the simpler Model A was kept. Details in each report.</p>
          <//>

          <div class="grid-2">
            <${Panel} title="Classifier: largest coefficients" source="project_record" sub="Logistic Regression; burgundy pushes towards Good">
              <${Bars} digits=${2} items=${(d.importance.classification || []).map((r) => ({ label: r.feature, value: r.value, hl: r.value > 0, neg: r.value < 0 }))} />
            <//>
            <${Panel} title="Regressor: largest total gain" source="project_record" sub="LightGBM">
              <${Bars} digits=${0} items=${(d.importance.regression || []).map((r) => ({ label: r.feature, value: r.importance, alt: true }))} />
            <//>
          </div>
          ${d.figures.length > 0 && html`<div class="grid-3">${d.figures.map((f) => html`<${Figure} key=${f} name=${f} caption=${fmt.title(f.split("/")[1].replace(".png", ""))} />`)}</div>`}`;
      }}<//>`;
  };

  // ================================================================== 04 tracking
  S.tracking = function Tracking({ meta }) {
    const q = RQA.useAdmin("/admin/mlflow");
    const ctx = RQA.useAuth().env || {};
    const [exp, setExp] = useState(null);
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["live"]}
        lede="Experiment runs, parameters and metrics, and the Model Registry, read directly from the MLflow tracking store this server uses." />
      <${Async} q=${q} what="MLflow">${(d) => {
        const runs = d.experiments.reduce((a, e) => a + e.n_runs_shown, 0);
        const versions = d.registered_models.reduce((a, m) => a + m.versions.length, 0);
        const prod = d.registered_models.some((m) => m.aliases.production != null);
        const cur = d.experiments.find((e) => e.experiment_id === exp) || d.experiments[d.experiments.length - 1];
        const metricKeys = cur ? [...new Set(cur.runs.flatMap((r) => Object.keys(r.metrics)))].filter((k) => /^(val|test)_/.test(k)).slice(0, 6) : [];
        return html`
          <${Stats} items=${[{ k: "Experiments", v: d.experiments.length }, { k: "Runs shown", v: fmt.int(runs), n: "newest 60 per experiment" },
            { k: "Registered models", v: d.registered_models.length }, { k: "Model versions", v: versions },
            { k: "@production", v: prod ? "set" : "none", small: true, n: prod ? "" : "no version promoted" }]} />

          <${Panel} title="Model Registry" source=${ctx.mode === "demo" ? ["live", "demo"] : "live"} sub=${"Tracking store: " + d.tracking_uri}>
            ${!prod && html`<div class="notice warn" style=${{ marginBottom: "16px" }}><strong>No production model.</strong> No version carries the
              <code>@production</code> alias and none is approved. Model A is registered as a <em>candidate</em> awaiting a human decision.</div>`}
            ${d.registered_models.map((m) => html`<div key=${m.name} style=${{ marginBottom: "20px" }}>
              <div class="sub-h">${m.name} <span class="small muted">· aliases: ${Object.entries(m.aliases).map(([a, v]) => `@${a} → v${v}`).join(", ") || "none"}</span></div>
              <${Table} columns=${[{ label: "Version", render: (v) => html`<strong>v${v.version}</strong>` },
                { label: "Aliases", render: (v) => Object.entries(m.aliases).filter(([, x]) => x === v.version).map(([a]) => html`<code key=${a}>@${a}</code> `) },
                { label: "Deployment status", render: (v) => v.tags.deployment_status || "–" },
                { label: "Approved", render: (v) => RQA.statusPill(v.tags.approval_status || (v.tags.production_approved === "true" ? "approved" : "not_approved")) },
                { label: "Threshold / band", render: (v) => `${v.tags.good_threshold || "–"} / ${v.tags.borderline_band || "–"}` },
                { label: "Registered", render: (v) => fmt.time(v.created_at) },
                { label: "Run", render: (v) => html`<code>${fmt.short(v.run_id, 8)}</code>` }]} rows=${m.versions} />
              ${m.description && html`<p class="tiny muted" style=${{ marginTop: "8px" }}>${m.description}</p>`}
            </div>`)}
          <//>

          <${Panel} title="Experiment runs" source="live"
            tools=${html`<select aria-label="Experiment" value=${cur ? cur.experiment_id : ""} onChange=${(e) => setExp(e.target.value)}>
              ${d.experiments.map((e) => html`<option key=${e.experiment_id} value=${e.experiment_id}>${e.name} (${e.n_runs_shown})</option>`)}</select>`}>
            ${cur ? html`<${Table} max=${60} columns=${[
              { label: "Run", render: (r) => html`<span class="strong">${r.name || fmt.short(r.run_id, 8)}</span>` },
              { label: "Status", render: (r) => RQA.statusPill(String(r.status).toLowerCase() === "finished" ? "completed" : String(r.status).toLowerCase()) },
              { label: "Started", render: (r) => fmt.date(r.start_time) },
              ...metricKeys.map((k) => ({ label: k, right: true, render: (r) => fmt.n(r.metrics[k], 4) })),
              { label: "Parameters", render: (r) => html`<span class="tiny">${Object.entries(r.params).slice(0, 4).map(([k, v]) => `${k}=${v}`).join(" · ")}</span>` }]}
              rows=${cur.runs} />` : html`<${Empty}>No experiments in this tracking store.<//>`}
            ${d.excluded_experiments.length > 0 && html`<p class="tiny muted" style=${{ marginTop: "10px" }}>Not shown: ${d.excluded_experiments.map((e) => `${e.name} (${e.why})`).join("; ")}.</p>`}
          <//>
          <${Panel} title="MLflow UI" source="documentation">
            <p class="small">The full MLflow interface runs locally only. Start it from the project folder, then open
              <a href=${(ctx.links || {}).mlflow_local} target="_blank" rel="noopener">${(ctx.links || {}).mlflow_local}</a>:</p>
            <pre>mlflow ui --backend-store-uri sqlite:///mlflow.db</pre>
          <//>`;
      }}<//>`;
  };

  // ================================================================== 05 delivery
  S.delivery = function Delivery({ meta }) {
    const q = RQA.useAdmin("/admin/delivery");
    const health = RQA.usePublic("/health");
    const ctx = RQA.useAuth().env || {};
    const links = ctx.links || {};
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} sources=${["live", "project_record"]}
        lede="How Model A is served: the FastAPI backend, the React frontend, Docker images, the GitHub Actions pipeline, tests and the Render deployment." />
      <div class="grid-2">
        <${Panel} title="API health" source="live" sub="GET /health on this server" tools=${html`<button class="btn quiet small" onClick=${health.reload}>Refresh</button>`}>
          ${health.loading ? html`<${RQA.Loading} />` : health.error ? html`<${RQA.ErrorState} error=${health.error} what="Health" />` : html`<${KV} items=${[
            ["Status", RQA.statusPill(health.data.status === "ok" ? "success" : health.data.status)],
            ["Models loaded", health.data.models_loaded ? "yes" : "no"], ["Model source", health.data.model.source],
            ["Model MD5", html`<span class="tiny mono">${Object.entries(health.data.model.md5 || {}).map(([k, v]) => `${k} ${fmt.short(v, 8)}`).join(" · ") || "–"}</span>`]]} />`}
        <//>
        <${Panel} title="Deployment" source="project_record" sub="render.yaml (Render Blueprint)">
          <${Async} q=${q} what="Deployment">${(d) => d.render ? html`<${KV} items=${[
            ["Public URL", html`<a href=${links.render} target="_blank" rel="noopener">${links.render}</a>`],
            ["Service", `${d.render.name} · ${d.render.runtime} · ${d.render.plan} plan · ${d.render.region}`],
            ["Branch", html`<code>${d.render.branch}</code> (auto-deploy: ${String(d.render.autoDeploy)})`],
            ["Dockerfile", html`<code>${d.render.dockerfilePath}</code>`], ["Health check", html`<code>${d.render.healthCheckPath}</code>`],
            ["Environment keys", d.render.env_keys.join(", ")]]} />` : html`<${Empty}>render.yaml not found<//>`}<//>
          <p class="tiny muted" style=${{ marginTop: "10px", marginBottom: 0 }}>The free plan sleeps after 15 minutes idle; the first visit then takes about a minute.
            Render's disk is temporary, so its SQLite audit store does not survive a redeploy.</p>
        <//>
      </div>
      <${Panel} title="Serving path" source="documentation">
        <div class="flow">
          <div class="step"><b>Browser</b>React 18 + htm from a CDN, no build step; served at <code>/ui/</code></div>
          <div class="step"><b>FastAPI</b>validation, size limits, JSON errors</div>
          <div class="step"><b>safe_predict</b>Phase 2 wrapper: rejects empty / binary / oversized input, adds warnings</div>
          <div class="step"><b>Model A</b>files (MD5-checked) or registry alias</div>
          <div class="step"><b>Phase 3 hooks</b>prediction record, Prometheus metrics, audit events</div>
        </div>
      <//>
      <${Async} q=${q} what="CI/CD">${(d) => html`
        <${Panel} title="API endpoints" source="live" sub="Read from the running application's routes">
          <${Table} columns=${[{ label: "Method", render: (r) => html`<code>${r.methods.join(", ")}</code>` }, { label: "Path", render: (r) => html`<code>${r.path}</code>` },
            { label: "Access", render: (r) => html`<${RQA.Pill} kind=${r.auth === "public" ? "" : r.auth === "admin token" ? "bad" : "warn"}>${r.auth}<//>` },
            { key: "summary", label: "Purpose" }]} rows=${d.endpoints} />
          <p class="tiny muted" style=${{ marginTop: "8px", marginBottom: 0 }}>Interactive documentation: <a href="/docs" target="_blank" rel="noopener">Swagger UI</a>.</p>
        <//>
        <div class="grid-2">
          <${Panel} title="GitHub Actions" source="project_record" sub=${d.workflow ? d.workflow.file : ""}
            tools=${html`<a class="btn secondary small" href=${links.github_actions} target="_blank" rel="noopener">Runs on GitHub</a>`}>
            ${d.workflow ? html`<p class="small muted">Workflow <strong>${d.workflow.name}</strong>, triggered on ${[].concat(d.workflow.triggers).join(", ")}.
              It never retrains, never pushes images and never deploys.</p>
              ${d.workflow.jobs.map((j) => html`<div key=${j.id}><div class="sub-h">${j.name}</div>
                <ol class="small" style=${{ paddingLeft: "20px", margin: 0, color: "var(--ink-2)" }}>${j.steps.map((s, i) => html`<li key=${i}>${s}</li>`)}</ol></div>`)}`
              : html`<${Empty}>.github/workflows/ci.yml not found<//>`}
          <//>
          <${Panel} title="Tests" source="project_record">
            ${d.latest_test_run ? html`<p class="small muted">Last full local run: ${fmt.time(d.latest_test_run.finished_at)} on commit <code>${d.latest_test_run.code_version}</code></p>
              <${Table} columns=${[{ key: "suite", label: "Suite", strong: true }, { label: "Passed", right: true, render: (r) => r.passed },
                { label: "Failed", right: true, render: (r) => r.failed }, { label: "Skipped", right: true, render: (r) => r.skipped },
                { label: "xfail", right: true, render: (r) => r.xfailed }, { label: "Result", render: (r) => RQA.statusPill(r.failed || r.errors ? "failed" : "success") }]}
                rows=${d.latest_test_run.suites} />`
              : html`<${Empty} title="No recorded full test run">Run <code>python scripts/run_all_tests.py</code> to record one.<//>`}
            <div class="sub-h">Earlier recorded results</div>
            ${d.recorded_results.filter((r) => r.exists).map((r) => html`<div key=${r.path} style=${{ marginBottom: "8px" }}>
              <code class="tiny">${r.path}</code><div class="tiny muted">${r.summary.join(" · ")}</div></div>`)}
          <//>
        </div>
        <${Panel} title="Docker" source="project_record">
          <${Table} columns=${[{ label: "File", render: (r) => html`<code>${r.path}</code>` }, { label: "Present", render: (r) => RQA.statusPill(r.exists ? "true" : "false") },
            { label: "Size", right: true, render: (r) => fmt.bytes(r.bytes) }]} rows=${d.docker} />
        <//>`}<//>`;
  };
})();
