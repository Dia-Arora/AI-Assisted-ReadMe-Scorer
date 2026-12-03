/* Public README Analyzer: landing page, analyzer + result, "how it works".
   Predictions come only from POST /predict and /predict/file (unchanged). The optional
   "what influenced the score" list comes from POST /explain (SHAP) when the server has it. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useRef, useEffect } = React;
  const MAX_FILE_BYTES = 4000000;
  const STATUS_TEXT = { good: "Good", bad: "Bad", borderline: "Borderline" };

  // ------------------------------------------------------------------ chrome
  RQA.SiteHeader = function SiteHeader({ page }) {
    const link = (href, key, label, cls = "") => html`<a href=${href} class=${(page === key ? "on " : "") + cls}>${label}</a>`;
    return html`
      <header class="site-header"><div class="inner">
        <a class="wordmark" href="#/">README Quality Analyzer<em>an academic MLOps project</em></a>
        <nav class="site-nav" aria-label="Main">
          ${link("#/", "home", "Overview")}
          ${link("#/analyze", "analyze", "Analyse a README")}
          ${link("#/method", "method", "How it works")}
          ${link("#/admin/overview", "admin", "MLOps Control Centre", "admin-link")}
        </nav>
      </div></header>`;
  };

  RQA.SiteFooter = function SiteFooter() {
    return html`
      <footer class="site-footer"><div class="inner">
        <div>
          <h4>About this score</h4>
          It predicts this dataset's rule-based README quality score, which mostly follows README length and
          structure. It has not been checked against human judgement of documentation quality. Padding can raise
          it, and short but clear READMEs or non-English READMEs can score low. The threshold of 61 is provisional.
          Treat the result as a hint, not a verdict.
        </div>
        <div>
          <h4>Project</h4>
          <div><a href="#/method">How the analyzer works</a></div>
          <div><a href="#/admin/overview">MLOps Control Centre</a> <span class="muted">(sign-in required)</span></div>
          <div><a href="/docs">API documentation</a></div>
        </div>
      </div></footer>`;
  };

  // ------------------------------------------------------------------ landing
  RQA.Landing = function Landing() {
    const info = RQA.usePublic("/");
    const d = info.data;
    return html`
      <main class="page">
        <section class="hero">
          <div>
            <div class="eyebrow">AI assistant for technical documentation</div>
            <h1>A README is the front door of every project.
              <span class="flourish">Is yours ready for visitors?</span></h1>
            <p class="lede">Paste a README or upload the file. A machine-learning model built from a dataset of 933 open-source
              READMEs estimates its quality score out of 100, says whether it falls on the good or the weak side,
              and lists concrete ways to improve it.</p>
            <div class="actions">
              <a class="btn primary" href="#/analyze">Analyse a README</a>
              <a class="btn secondary" href="#/method">How it works</a>
            </div>
          </div>
          <aside class="hero-aside" aria-label="Model facts from the API">
            ${info.loading && html`<${RQA.Loading} label="Asking the API…" />`}
            ${info.error && html`<p class="small muted">The API is not reachable right now, so live model facts cannot be shown.</p>`}
            ${d && html`<dl>
              <dt>${d.threshold}</dt><dd>Score at or above which a README counts as <em>Good</em> (provisional)</dd>
              <dt>${d.borderline_band[0]}–${d.borderline_band[1]}</dt><dd>Borderline band: labels here are uncertain</dd>
              <dt>${fmt.int(d.max_characters)}</dt><dd>Maximum README length in characters</dd>
            </dl>
            <p class="tiny muted">Model status: ${d.deployment_status}</p>`}
          </aside>
        </section>

        <section class="chapter">
          <div class="marker"><div class="numeral">I.</div><h2>Why README quality matters</h2></div>
          <div class="prose">
            <p class="pull">The README is usually the only documentation a newcomer reads before deciding
              whether to install, use or contribute to a project.</p>
            <p>A clear README answers the first questions quickly: what the project does, how to install it, how to
              use it and under which licence. When those answers are missing, people give up, open avoidable issues,
              or misuse the software.</p>
            <p>Reviewing documentation by hand does not scale across hundreds of repositories. An automatic first
              opinion helps maintainers see where a README is thin before a reader does.</p>
          </div>
        </section>

        <section class="chapter">
          <div class="marker"><div class="numeral">II.</div><h2>What the analyzer does</h2></div>
          <div class="columns-3">
            <div class="feature"><span class="idx">i.</span><h3>Scores the README</h3>
              <p>A regression model predicts a quality score from 0 to 100, and a classifier gives the probability
                that the README is on the good side of the threshold.</p></div>
            <div class="feature"><span class="idx">ii.</span><h3>Explains the result</h3>
              <p>You see whether both models agree, any warnings about the input, and which properties of the text
                pushed the score up or down.</p></div>
            <div class="feature"><span class="idx">iii.</span><h3>Suggests improvements</h3>
              <p>Simple checks look for the sections readers expect, such as installation, usage and licence, and
                explain what to add. They never change the score.</p></div>
          </div>
        </section>

        <section class="chapter">
          <div class="marker"><div class="numeral">III.</div><h2>An honest tool</h2></div>
          <div class="prose">
            <p>The score imitates the dataset's own rule-based quality score, which closely follows length and
              structure. It is not a human judgement. We say this on every result, and the borderline band marks the
              scores where the label is uncertain.</p>
            <p><a href="#/analyze">Try it with your own README →</a></p>
          </div>
        </section>
      </main>`;
  };

  // ------------------------------------------------------------------ analyzer
  RQA.Analyzer = function Analyzer() {
    const [mode, setMode] = useState("paste");
    const [text, setText] = useState("");
    const [file, setFile] = useState(null);
    const [over, setOver] = useState(false);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [result, setResult] = useState(null);
    const [explain, setExplain] = useState(null);
    const fileInput = useRef(null);
    const resultRef = useRef(null);

    useEffect(() => {
      if ((result || error) && resultRef.current) resultRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }, [result, error]);

    function pick(f) {
      setError(null);
      if (!f) return;
      if (f.size > MAX_FILE_BYTES) { setError("This file is too large (the limit is about 4 MB)."); return; }
      setFile(f);
    }
    function clearFile() { setFile(null); if (fileInput.current) fileInput.current.value = ""; }

    async function analyse() {
      setError(null); setResult(null); setExplain(null);
      if (mode === "upload" && !file) { setError("Choose a README file first."); return; }
      if (mode === "paste" && !text.trim()) { setError("Paste the content of a README first."); return; }
      setLoading(true);
      let source = text;
      try {
        let r;
        if (mode === "upload") {
          const fd = new FormData();
          fd.append("file", file);
          r = await RQA.api("/predict/file", { method: "POST", body: fd });
          try { source = await file.text(); } catch (e) { source = null; }
        } else {
          r = await RQA.api("/predict", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
        }
        setResult(r);
        // Optional SHAP explanation (only on servers where /explain exists). Never blocks the result.
        if (source && source.length <= 300000) {
          RQA.api("/explain", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: source, top_k: 6 }) })
            .then((x) => setExplain({ ok: true, data: x }))
            .catch((e) => setExplain({ ok: false, status: e.status }));
        }
      } catch (e) {
        setError(e.message);
      } finally {
        setLoading(false);
      }
    }

    const words = text.trim() ? text.trim().split(/\s+/).length : 0;
    return html`
      <main class="page narrow">
        <div class="eyebrow">Analyse a README</div>
        <h1 style=${{ margin: "8px 0 12px" }}>Score your documentation</h1>
        <p class="lede">Paste Markdown or plain text, or upload a <code>README.md</code>. Nothing is stored except an
          anonymous record of the prediction (a fingerprint of the text, never the text itself).</p>

        <div class="input-sheet" style=${{ marginTop: "28px" }}>
          <div class="input-tabs" role="tablist">
            <button role="tab" aria-selected=${mode === "paste"} class=${mode === "paste" ? "on" : ""} onClick=${() => setMode("paste")}>Paste text</button>
            <button role="tab" aria-selected=${mode === "upload"} class=${mode === "upload" ? "on" : ""} onClick=${() => setMode("upload")}>Upload a file</button>
          </div>
          ${mode === "paste" ? html`
            <label for="readme" class="sr-only">README content</label>
            <textarea id="readme" class="code" placeholder=${"# My project\n\nOne sentence on what it does.\n\n## Installation\n\n## Usage\n\n## License"}
              value=${text} disabled=${loading} onChange=${(e) => setText(e.target.value)}></textarea>` : html`
            <div class=${"dropzone" + (over ? " over" : "")}
              onDragOver=${(e) => { e.preventDefault(); setOver(true); }} onDragLeave=${() => setOver(false)}
              onDrop=${(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}>
              <input ref=${fileInput} id="file" type="file" accept=".md,.markdown,.txt,.rst" onChange=${(e) => pick(e.target.files[0])} />
              ${file ? html`<div><span class="serif" style=${{ fontSize: "20px" }}>${file.name}</span>
                  <div class="small muted">${fmt.bytes(file.size)} · <button class="link" onClick=${clearFile} disabled=${loading}>choose another</button></div></div>`
                : html`<div><div class="serif" style=${{ fontSize: "20px", marginBottom: "6px" }}>Drop a README here</div>
                  <div class="small">or <label for="file" class="link" style=${{ cursor: "pointer" }}>browse your files</label> · .md, .markdown, .txt, .rst</div></div>`}
            </div>`}
          <div class="input-foot">
            <span class="counter">${mode === "paste" ? `${fmt.int(words)} words · ${fmt.int(text.length)} characters` : "The file is read as UTF-8 text"}</span>
            <button class="btn primary" onClick=${analyse} disabled=${loading}>
              ${loading ? html`<span class="spinner"></span> Analysing…` : "Analyse README"}</button>
          </div>
        </div>

        <div ref=${resultRef} style=${{ marginTop: "32px", scrollMarginTop: "90px" }}>
          ${error && html`<div class="notice error" role="alert"><strong>We could not analyse this README.</strong> ${error}</div>`}
          ${result && html`<${Result} r=${result} explain=${explain} />`}
        </div>
      </main>`;
  };

  // ------------------------------------------------------------------ result
  function explanationText(r) {
    const s = fmt.n(r.score, 1), t = r.threshold, [lo, hi] = r.borderline_band;
    const out = [];
    if (r.status === "borderline") out.push(`The score of ${s} lies in the borderline band (${lo}–${hi}) around the threshold of ${t}. A small edit could move it to either side, so treat the label as uncertain.`);
    else if (r.status === "good") out.push(`The score of ${s} is above the threshold of ${t} and outside the borderline band, so the README is classified as Good.`);
    else out.push(`The score of ${s} is below the threshold of ${t} and outside the borderline band, so the README is classified as Bad.`);
    out.push(r.models_agree
      ? `Both models agree: the classifier gives a ${fmt.pct(r.classifier.probability_good, 0)} probability of Good, and the regressor's score points the same way.`
      : `The two models disagree. ${r.disagreement || ""}`);
    return out;
  }

  function Result({ r, explain }) {
    const pct = Math.max(0, Math.min(100, r.score));
    const s = r.improvement_suggestions;
    const checks = (s && s.status === "ok" && s.checks) || [];
    const present = checks.filter((c) => c.present);
    const gaps = checks.filter((c) => !c.present);
    const ex = explain && explain.ok ? explain.data : null;
    const up = ex ? (ex.regressor.raising_score || []).slice(0, 5) : [];
    const down = ex ? (ex.regressor.lowering_score || []).slice(0, 5) : [];
    return html`
      <article class="result-sheet" aria-live="polite">
        <div class="result-top">
          <div>
            <div class="eyebrow">Quality score</div>
            <div class="big-score">${fmt.n(r.score, 1)}<small>/100</small></div>
          </div>
          <div>
            <span class=${"verdict " + r.status}>${STATUS_TEXT[r.status] || r.status}</span>
            <div class="scale" role="img" aria-label=${`Score ${fmt.n(r.score, 1)} of 100; threshold ${r.threshold}`}>
              <div class="band" style=${{ left: r.borderline_band[0] + "%", width: r.borderline_band[1] - r.borderline_band[0] + "%" }}></div>
              <div class="fill" style=${{ width: pct + "%" }}></div>
              <div class="thr" style=${{ left: r.threshold + "%" }}></div>
            </div>
            <div class="scale-legend"><span>0</span><span>threshold ${r.threshold} · borderline ${r.borderline_band[0]}–${r.borderline_band[1]}</span><span>100</span></div>
          </div>
        </div>

        <div class="result-body">
          <section>
            <h3 style=${{ marginBottom: "10px" }}>What this result means</h3>
            ${explanationText(r).map((p, i) => html`<p key=${i} style=${{ color: "var(--ink-2)" }}>${p}</p>`)}
            ${r.warnings.length > 0 && html`<div class="notice warn" style=${{ marginTop: "8px" }}>
              <strong>Please note.</strong>
              <ul style=${{ margin: "6px 0 0", paddingLeft: "18px" }}>${r.warnings.map((w) => html`<li key=${w.code}>${w.message}</li>`)}</ul></div>`}
          </section>

          <div class="models-row">
            <div><div class="eyebrow">Classifier</div><div class="serif" style=${{ fontSize: "22px" }}>${r.classifier.label === "good" ? "Good" : "Bad"}</div>
              <div class="small muted">P(good) ${fmt.pct(r.classifier.probability_good, 1)} · Logistic Regression</div></div>
            <div><div class="eyebrow">Regressor</div><div class="serif" style=${{ fontSize: "22px" }}>${fmt.n(r.regressor.score, 1)}</div>
              <div class="small muted">${r.regressor.label_at_threshold === "good" ? "Good" : "Bad"} at ${r.threshold} · LightGBM</div></div>
            <div><div class="eyebrow">Input</div><div class="serif" style=${{ fontSize: "22px" }}>${fmt.int(r.input_stats.words)} words</div>
              <div class="small muted">${fmt.int(r.input_stats.characters)} characters</div></div>
          </div>

          <div class="result-grid">
            <section>
              <h3 style=${{ marginBottom: "6px" }}>Strengths</h3>
              <p class="small muted">${ex ? "Properties that raised the predicted score (SHAP, score points)." : "Sections your README already has."}</p>
              ${ex ? html`<ul class="factor-list">${up.map((f) => html`<li key=${f.feature}><span>${f.name}${f.value != null ? html` <span class="muted small">(${f.value})</span>` : ""}</span><span class="pts up">+${fmt.n(f.shap, 1)}</span></li>`)}</ul>`
                : present.length ? html`<ul class="factor-list">${present.map((c) => html`<li key=${c.id}><span>${c.label}</span><span class="pts up">present</span></li>`)}</ul>`
                : html`<p class="small muted">None of the expected sections were found.</p>`}
            </section>
            <section>
              <h3 style=${{ marginBottom: "6px" }}>Areas that need improvement</h3>
              <p class="small muted">${ex ? "Properties that lowered the predicted score (SHAP, score points)." : "Expected sections that are missing or empty."}</p>
              ${ex ? html`<ul class="factor-list">${down.map((f) => html`<li key=${f.feature}><span>${f.name}${f.value != null ? html` <span class="muted small">(${f.value})</span>` : ""}</span><span class="pts down">${fmt.n(f.shap, 1)}</span></li>`)}</ul>`
                : gaps.length ? html`<ul class="factor-list">${gaps.map((c) => html`<li key=${c.id}><span>${c.label}</span><span class="pts down">${c.status}</span></li>`)}</ul>`
                : html`<p class="small muted">No gaps found by the section checks.</p>`}
            </section>
          </div>
          ${ex && html`<p class="tiny muted" style=${{ marginTop: "-16px" }}>SHAP explains what drove <em>this model's</em> score, not what makes documentation good.
            The model weighs length and structure heavily, so “more” often scores higher.</p>`}

          ${checks.length > 0 && html`<section>
            <h3 style=${{ marginBottom: "10px" }}>Sections we looked for</h3>
            <ul class="check-grid">${checks.map((c) => html`<li key=${c.id} class=${c.status}>
              <span class="mark" aria-hidden="true">${c.present ? "✓" : c.status === "empty" ? "!" : "✕"}</span>${c.label || fmt.title(c.id)}<span class="sr-only">: ${c.status}</span></li>`)}</ul>
          </section>`}

          ${s && s.status === "ok" && html`<section>
            <h3 style=${{ marginBottom: "4px" }}>Suggestions</h3>
            <p class="small muted">${s.summary}</p>
            ${s.suggestions.length === 0 ? html`<p class="small">Nothing important is missing.</p>` : s.suggestions.map((x) => html`
              <div class="suggestion" key=${x.id}>
                <div class=${"prio " + x.priority}>${x.priority} priority</div>
                <div><h4>${x.status === "empty" ? "Fill in" : "Add"}: ${x.section}</h4>
                  <p>${x.why}</p><p style=${{ color: "var(--ink)" }}>${RQA.inline(x.suggestion, "s")}</p></div>
              </div>`)}
            <p class="tiny muted">These tips come from simple checks of headings and content. They are separate from the score and do not change it.</p>
          </section>`}

          <p class="tiny muted" style=${{ borderTop: "1px solid var(--line)", paddingTop: "12px", margin: 0 }}>${r.disclaimer}</p>
        </div>
      </article>`;
  }

  // ------------------------------------------------------------------ how it works
  RQA.Method = function Method() {
    return html`
      <main class="page">
        <div class="eyebrow">How it works</div>
        <h1 style=${{ margin: "8px 0 12px", maxWidth: "20ch" }}>From a README to a score, <span class="flourish">in four steps</span></h1>
        <p class="lede">A plain description of what happens when you press “Analyse”.</p>

        <section class="chapter">
          <div class="marker"><div class="numeral">1.</div><h2>Checking the input</h2></div>
          <div class="prose"><p>The text must be a non-empty string under one million characters. Empty, binary or
            oversized input is refused with a clear message instead of being scored silently. Unusual input (very
            short, mostly non-English, mostly code) is scored but flagged with a warning.</p></div>
        </section>
        <section class="chapter">
          <div class="marker"><div class="numeral">2.</div><h2>Reading the text</h2></div>
          <div class="prose"><p>The README becomes numbers in two ways. <strong>TF-IDF</strong> counts which words and
            two-word phrases appear, weighted by how distinctive they are. <strong>Structure features</strong> count
            what a reader sees: length, lines, headings, code blocks, links, images, lists, tables, badges, and whether
            there are installation, usage, licence and contributing sections.</p></div>
        </section>
        <section class="chapter">
          <div class="marker"><div class="numeral">3.</div><h2>Two models</h2></div>
          <div class="columns-2">
            <div class="feature"><h3>Classifier</h3><p>Logistic Regression gives the probability that the README is
              on the good side of the threshold of 61.</p></div>
            <div class="feature"><h3>Regressor</h3><p>LightGBM predicts the score itself, from 0 to 100. The shown
              score and the Good/Bad/Borderline label come from it; the classifier is a second opinion.</p></div>
          </div>
        </section>
        <section class="chapter">
          <div class="marker"><div class="numeral">4.</div><h2>Explaining and advising</h2></div>
          <div class="prose"><p>Scores from 56 to 66 are marked <em>borderline</em>. When the two models disagree, the
            result says so. Separate, simple section checks produce the improvement suggestions; they never feed into
            the score.</p>
            <div class="pull">What the score is not: a human review. It reproduces the dataset's rule-based score,
              which rewards length and structure. A short, excellent README can score low.</div>
            <p class="small muted">The full engineering story (data versions, experiments, monitoring, governance) is
              in the <a href="#/admin/overview">MLOps Control Centre</a>, which needs an administrator or auditor token.</p>
          </div>
        </section>
      </main>`;
  };
})();
