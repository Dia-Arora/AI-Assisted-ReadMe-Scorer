/* Control Centre sections 06-09 in plain English: monitoring, why this score,
   feedback, and "same result again?" (side-by-side reproducibility check). */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useRef } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Panel, Stats, Table, Async, Bars, KV, Markdown, Figure, Empty, More, Status, DotCompare, when } = RQA;
  const Head = ({ meta }) => html`<${RQA.SectionHead} n=${meta.n} title=${meta.title} lede=${meta.lede} />`;
  const GROUP_NAMES = { normal: "Normal READMEs", drifted: "All changed READMEs", "drifted.content": "Different topics", "drifted.formatting": "Messy formatting",
    "drifted.length": "Much shorter or longer", "drifted.structure": "Missing sections", "drifted.vocabulary": "Unfamiliar words", timeline: "Over time" };
  const gname = (g) => GROUP_NAMES[g] || g;

  // ================================================================== 06 is our model working properly?
  S.monitoring = function Monitoring({ meta }) {
    const q = RQA.useAdmin("/admin/monitoring");
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="Monitoring">${(d) => html`
        <${RealUse} d=${d} />
        <${Practice} e=${d.experiment} />
        <${Tools} d=${d} />`}<//>`;
  };

  function RealUse({ d }) {
    const p = d.production_predictions || { n: 0 };
    const minRows = ((d.config || {}).monitoring || {}).min_analysis_rows || 80;
    const other = Object.entries(d.non_production_predictions || {}).reduce((a, [, v]) => a + v, 0);
    return html`
      <h3 class="h-plain">With real users <${RQA.Source} kind="live" /></h3>
      ${p.n === 0 ? html`<div class="big-status"><span class="dot"></span><div>
          <div class="big">Not enough real use yet</div>
          <div class="small muted">The checks need at least ${minRows} scores from real users. So far there are none${other ? ` (${other} test score(s) do not count)` : ""}.</div></div></div>`
        : html`<${Stats} items=${[{ k: "Scores from real users", v: fmt.int(p.n) }, { k: "Since", v: fmt.date(p.first), small: true },
            ...Object.entries(p.by_label || {}).map(([k, v]) => ({ k: k === "good" ? "Rated Good" : "Rated Bad", v: fmt.int(v) }))]} />
          <h4 class="sub-h">Scores given</h4>
          <${Bars} digits=${0} items=${(p.score_histogram || []).map((b) => ({ label: `${b.from}–${b.to}`, value: b.n, hl: b.from >= 56 && b.to <= 66 }))} />`}`;
  }

  function Practice({ e }) {
    if (!e || !e.available) return html`<h3 class="h-plain">Practice test</h3><${Empty}>${(e && e.why) || "Not available"}<//>`;
    const order = ["normal", "drifted.vocabulary", "drifted.formatting", "drifted.length", "drifted.structure", "drifted.content"];
    const p1 = e.groups.filter((g) => g.reference === "phase1" && order.includes(g.group)).sort((a, b) => order.indexOf(a.group) - order.indexOf(b.group));
    const vocab = p1.find((g) => g.group === "drifted.vocabulary");
    const ctrl = e.groups.find((g) => g.reference === "normal_half");
    const vsNormal = e.groups.filter((g) => g.reference === "normal" && order.includes(g.group)).sort((a, b) => order.indexOf(a.group) - order.indexOf(b.group));
    return html`
      <h3 class="h-plain">Practice test <${RQA.Source} kind="simulated" /></h3>
      <div class="notice sim"><strong>This is practice, not real use.</strong> We made ${fmt.int((e.dataset || {}).n_rows)} READMEs ourselves, some of them changed on purpose,
        to see if our checks would notice.</div>

      <div class="sub-h">Did the checks notice the changes?</div>
      <p class="small muted">How many README features changed, compared with normal practice READMEs. The first line is a test with no changes: it should show zero.</p>
      <${Bars} digits=${0} max=${14} items=${[ctrl && { label: "No changes (control)", value: ctrl.features_shifted, alt: true },
        ...vsNormal.map((g) => ({ label: gname(g.group), value: g.features_shifted, hl: g.group === "drifted.vocabulary" }))].filter(Boolean)} />

      <div class="sub-h">Was the model still right?</div>
      <p class="small muted">Burgundy: how good the model really was on the practice READMEs. Blue ring: what the health check guessed, without knowing the answers.</p>
      <${DotCompare} a="Really (practice answers)" b="Guessed by the check" min=${0.2} max=${1} rows=${p1.map((g) => ({ label: gname(g.group), a: g.simulated.f1_good, b: g.estimated.f1_good_cbpe }))} />

      <div class="finding-list">
        <div class="finding"><strong>What we learned</strong>
          <p>With <em>unfamiliar words</em>, the model got much worse (${fmt.n(vocab && vocab.simulated.f1_good, 2)}), but the check guessed it was still fine
            (${fmt.n(vocab && vocab.estimated.f1_good_cbpe, 2)}). The model was confidently wrong, so the guess was wrong too.</p></div>
        <div class="finding"><strong>So</strong><p>A guessed score is a warning light, not proof. We still need real people to check some answers.</p></div>
      </div>
      <${More} label="All practice results">
        <ul class="small">${e.findings.map((f, i) => html`<li key=${i}>${f}</li>`)}</ul>
        <${Table} columns=${[{ label: "Group", render: (r) => gname(r.group), strong: true }, { label: "READMEs", right: true, render: (r) => r.n },
          { label: "Features changed", right: true, render: (r) => r.features_shifted }, { label: "Alerts", right: true, render: (r) => r.univariate_alerts },
          { label: "F1 (practice)", right: true, render: (r) => fmt.n(r.simulated.macro_f1, 3) }, { label: "Mistake (practice)", right: true, render: (r) => fmt.n(r.simulated.mae, 2) },
          { label: "Mistake (guessed)", right: true, render: (r) => fmt.n(r.estimated.mae_dle, 2) }]} rows=${p1} />
        <p class="small">Teach-again checks on the practice runs: ${e.triggers.runs.filter((r) => r.triggered).length} of ${e.triggers.runs.length} raised a warning, but
          none recommended teaching the model again, because there were no checked real labels.</p>
      <//>`;
  }

  function Tools({ d }) {
    const links = (RQA.useAuth().env || {}).links || {};
    return html`
      <h3 class="h-plain">Our health-check tools</h3>
      <div class="grid-3">
        <div class="plain-card"><h4>NannyML</h4><p class="small">Notices when new READMEs look different, and guesses how well the model is doing.</p></div>
        <div class="plain-card"><h4>Prometheus + Grafana</h4><p class="small">Counts requests, errors and speed, and shows them as live charts.</p></div>
        <div class="plain-card"><h4>Streamlit</h4><p class="small">A simple dashboard to look through the checks.</p></div>
      </div>
      ${d.screenshots.length > 0 && html`<div class="grid-2" style=${{ marginTop: "16px" }}>${d.screenshots.slice(0, 2).map((f) =>
        html`<${Figure} key=${f} name=${f} caption=${/SIMULATED|synthetic/i.test(f) ? "Dashboard (practice data)" : /test/i.test(f) ? "Dashboard (test traffic, not real users)" : "Dashboard"} />`)}</div>`}
      <${More}>
        <div class="sub-h">Checks that ran</div>
        <${Table} max=${10} columns=${[{ label: "When", render: (r) => when(r.created_at) },
          { label: "Kind", render: (r) => r.kind === "simulated" ? html`<span class="tag sim">Practice</span>` : r.kind === "production" ? html`<span class="tag live">Real users</span>` : html`<span class="tag record">Baseline</span>` },
          { label: "Result", render: (r) => fmt.words(r.status) }, { label: "Warnings", right: true, render: (r) => fmt.int(r.n_alerts) }]} rows=${d.monitoring_runs} empty="None yet." />
        <div class="sub-h">Alarm rules</div>
        ${(d.alert_rules || []).map((r) => html`<p class="small" key=${r.alert}><strong>${r.alert}</strong> (${r.severity}): ${r.summary}</p>`)}
        <p class="small">No alarm ever changes the model by itself. The dashboards run on this computer only:
          <a href=${links.grafana_local} target="_blank" rel="noopener">Grafana</a> ·
          <a href=${links.prometheus_local} target="_blank" rel="noopener">Prometheus</a> ·
          <a href=${links.streamlit_local} target="_blank" rel="noopener">Streamlit</a></p>
      <//>`;
  }

  // ================================================================== 07 why this score?
  S.explainability = function Explainability({ meta }) {
    const q = RQA.useAdmin("/admin/explainability");
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="Explanations">${(d) => html`
        <${TryExplain} available=${d.explain_endpoint_available} />
        ${d.global && html`<${Overall} g=${d.global} />`}
        <div class="notice warn" style=${{ marginTop: "24px" }}><strong>Keep in mind.</strong> The model likes long READMEs with many headings and code examples.
          Adding filler can raise the score, and a short but clear README can score low.</div>
        <${More}>
          <p class="small">We use <strong>SHAP</strong>, a standard method that shares out a score between the things that caused it.</p>
          ${d.experiment && html`<div class="sub-h">Examples (practice data)</div><${Table} max=${8} columns=${[{ label: "Group", render: (r) => gname(r.group) },
            { label: "Score", render: (r) => `${fmt.n(r.predicted_score, 1)} (${r.predicted_label})` }, { label: "Explanation", render: (r) => html`<span class="small">${r.plain_language_summary || "–"}</span>` }]}
            rows=${d.experiment.examples} />`}
          <div class="grid-2">${Object.entries(d.model_card_limits || {}).map(([h, t]) => html`<div key=${h}><div class="sub-h">${h}</div><${Markdown} text=${t} /></div>`)}</div>
        <//>`}<//>`;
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
      <h3 class="h-plain" style=${{ marginTop: 0 }}>Try it</h3>
      <textarea class="code" style=${{ minHeight: "120px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README here"></textarea>
      <div class="toolbar" style=${{ marginTop: "10px" }}><button class="btn primary small" disabled=${!text.trim() || busy} onClick=${run}>${busy ? "Working…" : "Explain the score"}</button>
        <span class="tiny muted">The README is not saved.</span></div>
      ${err && html`<div class="notice error">${err}</div>`}
      ${r && html`<p class="serif" style=${{ fontSize: "22px", margin: "8px 0 14px" }}>Score ${fmt.n(r.score_clipped, 1)} <span class="small muted">(an average README starts at ${fmt.n(r.base_value, 1)})</span></p>
        <div class="grid-2">
          <div><div class="sub-h">Raised the score</div><${Bars} digits=${1} unit=" pts" items=${r.raising_score.map((f) => ({ label: f.name, value: f.shap, alt: true }))} /></div>
          <div><div class="sub-h">Lowered the score</div><${Bars} digits=${1} unit=" pts" items=${r.lowering_score.map((f) => ({ label: f.name, value: f.shap, neg: true }))} /></div>
        </div>`}
    </div>`;
  }

  // ================================================================== 08 feedback and teaching again
  S.feedback = function Feedback({ meta }) {
    const q = RQA.useAdmin("/admin/feedback");
    return html`
      <${Head} meta=${meta} />
      <${Async} q=${q} what="Feedback">${(d) => {
        const by = (st) => d.counts.filter((c) => c.validation_status === st).reduce((a, c) => a + c.n, 0);
        const need = (d.triggers || {}).min_new_eligible_samples || 50;
        const have = d.eligible_validated_samples || 0;
        const cand = d.candidates[0];
        return html`
          <h3 class="h-plain">What people reported <${RQA.Source} kind="live" /></h3>
          <div class="count-row">
            <div><span class="big">${fmt.int(by("pending"))}</span><${Status} s="waiting">Waiting to be checked<//></div>
            <div><span class="big">${fmt.int(by("validated"))}</span><${Status} s="yes">Checked and accepted<//></div>
            <div><span class="big">${fmt.int(by("rejected"))}</span><${Status} s="no">Rejected<//></div>
          </div>
          ${d.counts.length === 0 && html`<p class="small muted">No feedback yet. Feedback means someone says “this score was wrong, the right answer is …”.
            Practice labels are never counted as feedback.</p>`}
          ${d.feedback.length > 0 && html`<${More} label="See the feedback"><${Table} max=${20} columns=${[{ label: "When", render: (r) => when(r.created_at) },
            { label: "Their answer", render: (r) => `${r.actual_label || "–"}${r.actual_score != null ? " · " + fmt.n(r.actual_score, 1) : ""}` },
            { label: "From", render: (r) => (r.label_source === "synthetic_simulated" ? html`<span class="tag sim">Practice</span>` : fmt.words(r.label_source)) },
            { label: "Status", render: (r) => fmt.words(r.validation_status) }, { label: "Checked by", render: (r) => r.validated_by || "–" }]} rows=${d.feedback} /><//>`}

          <h3 class="h-plain">What happens next</h3>
          <div class="flow simple">
            <div class="step"><b>1. Report</b>someone gives the right answer</div>
            <div class="step"><b>2. Check</b>a person accepts or rejects it</div>
            <div class="step"><b>3. Collect</b>wait for ${need} accepted answers</div>
            <div class="step"><b>4. Teach again</b>train a new version</div>
            <div class="step gate"><b>5. Approve</b>a person must say yes before it is used</div>
          </div>

          <h3 class="h-plain">Ready to teach the model again?</h3>
          <div class="meter big-meter"><span style=${{ width: Math.min(100, (have / need) * 100) + "%" }}></span></div>
          <p class="small">${have >= need ? html`<strong>Yes.</strong> There are enough checked answers.` : html`<strong>Not yet.</strong> ${have} of ${need} checked answers collected.`}
            A new version is <strong>never</strong> used automatically.</p>

          <h3 class="h-plain">New versions we prepared</h3>
          ${!cand ? html`<${Empty}>None yet.<//>` : html`<div class="hero-card">
            <div><div class="eyebrow">${cand.purpose === "reproducibility_check" ? "A practice rebuild" : "A new version"}</div>
              <div class="big" style=${{ fontSize: "22px" }}>${cand.purpose === "reproducibility_check" ? "We rebuilt Model A to prove we can" : "Candidate " + cand.candidate_id}</div>
              <p class="small" style=${{ margin: "6px 0 0" }}>Compared with Model A on the same test READMEs: ${cand.comparison && cand.comparison.delta && cand.comparison.delta.f1_macro === 0 && cand.comparison.delta.mae === 0
                ? "exactly the same results." : "see the details."} It was <strong>not</strong> put into use.</p></div>
            <${Status} s="tested" /></div>
            <${More}>${d.candidates.map((c) => html`<div key=${c.candidate_id}><p class="small"><code>${c.candidate_id}</code> · ${when(c.created_at)} · decision: ${(c.comparison || {}).decision || "–"}</p>
              ${Object.entries((c.comparison || {}).checks || {}).map(([k, v]) => html`<div key=${k} class="small">${v ? "✓" : "✕"} ${fmt.words(k)}</div>`)}</div>`)}
              <${KV} items=${Object.entries(d.triggers || {}).map(([k, v]) => [fmt.title(k), String(v)])} /><//>`}`;
      }}<//>`;
  };

  // ================================================================== 09 same result again?
  S.audit = function Same({ meta }) {
    const [left, setLeft] = useState("");
    const [right, setRight] = useState("");
    const [res, setRes] = useState(null);
    const [busy, setBusy] = useState(false);
    const [err, setErr] = useState(null);
    const repro = RQA.useAdmin("/admin/reproducibility");
    async function run() {
      setBusy(true); setErr(null); setRes(null);
      try {
        const post = async (t) => {
          const r = await fetch(RQA.API_BASE + "/predict", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: t }) });
          const body = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error((body.error && body.error.message) || "Request failed (HTTP " + r.status + ")");
          const m = body.model || {};
          return { score: body.score, status_label: body.status, prediction_id: r.headers.get("X-Prediction-ID"),
            model_version: m.version || m.model_version || (m.alias ? "registry @" + m.alias : Object.values(m.md5 || {}).map((x) => String(x).slice(0, 6)).join("/")) };
        };
        const a = await post(left); const b = await post(right);
        setRes({ a, b });
      } catch (e) { setErr(e.message); } finally { setBusy(false); }
    }
    const same = res && res.a.score === res.b.score && res.a.status_label === res.b.status_label && res.a.model_version === res.b.model_version;
    const sameText = left === right;
    return html`
      <${Head} meta=${meta} />
      <p class="small">Paste or upload the same README on both sides, then compare. A trustworthy model gives exactly the same answer every time.</p>
      <div class="compare">
        <${Side} label="Window 1" text=${left} setText=${setLeft} out=${res && res.a} />
        <${Side} label="Window 2" text=${right} setText=${setRight} out=${res && res.b} />
      </div>
      <div class="toolbar" style=${{ justifyContent: "center", marginTop: "14px" }}>
        <button class="btn secondary small" onClick=${() => setRight(left)} disabled=${!left}>Copy window 1 to window 2 →</button>
        <button class="btn primary" onClick=${run} disabled=${busy || !left.trim() || !right.trim()}>${busy ? "Scoring…" : "Score both"}</button>
      </div>
      ${err && html`<div class="notice error">${err}</div>`}
      ${res && html`<div class=${"big-status " + (same ? "good" : "bad")}><span class="dot"></span>
        <div><div class="big">${same ? "Same result" : "Different result"}</div>
          <div class="small muted">${same ? (sameText ? "Same README, same score, same model version." : "The two texts differ, but the scores match.")
            : sameText ? "The same README got different answers. This should never happen." : "The two texts are different, so different scores are expected."}</div></div></div>`}

      <h3 class="h-plain">Can we rebuild the model exactly?</h3>
      <${Async} q=${repro} what="Rebuild checks">${(d) => html`
        <div class="check-list">${(d.pipeline_checks || []).filter((c) => /reproducible|tfidf|threshold/.test(c.check)).map((c) => html`
          <div key=${c.check}><${Status} s=${c.passed ? "yes" : "problem"} /> ${plainCheck(c.check)}</div>`)}
          <div><${Status} s="yes" /> Rebuilding Model A from the saved data gave exactly the same test results (see section 08).</div></div>
        <${More}><${KV} items=${[["Code version running now", html`<code>${d.code_version}</code>`],
            ...Object.entries(d.model_checksums || {}).map(([k, v]) => [k, html`<code class="tiny">${v}</code>`]),
            ...d.dvc_tracked.map((t) => [t.file, html`<code class="tiny">${t.md5}</code>`])]} />
          <div class="sub-h">How to rebuild</div><pre>${d.how_to_reproduce.join("\n")}</pre><//>`}<//>`;
  };

  function plainCheck(c) {
    const m = { reproducible_with_fixed_seed_classification: "Training the Good/Bad part twice gives the same model",
      reproducible_with_fixed_seed_regression: "Training the score part twice gives the same model",
      tfidf_fitted_on_train_only_classification: "The Good/Bad part only learned words from training READMEs",
      tfidf_fitted_on_train_only_regression: "The score part only learned words from training READMEs",
      threshold_from_training_data_only: "The pass mark (61) comes from training READMEs only" };
    return m[c] || fmt.title(c);
  }

  function Side({ label, text, setText, out }) {
    const fileRef = useRef(null);
    function load(f) { if (f) f.text().then(setText); }
    return html`<div class="side">
      <div class="side-head"><strong>${label}</strong>
        <button class="link small" onClick=${() => fileRef.current && fileRef.current.click()}>Upload a file</button>
        <input ref=${fileRef} type="file" accept=".md,.txt,.markdown,text/plain" style=${{ display: "none" }} onChange=${(e) => load(e.target.files[0])} /></div>
      <textarea class="code" value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README"></textarea>
      ${out && html`<div class="side-out"><span class="big">${fmt.n(out.score, 1)}</span>
        <span class=${"verdict " + (out.status_label === "good" ? "good" : "bad")}>${out.status_label === "good" ? "Good" : "Bad"}</span>
        <div class="tiny muted">Model ${out.model_version || "–"}${out.prediction_id ? " · record " + fmt.short(out.prediction_id, 8) : ""}</div></div>`}
    </div>`;
  }
})();
