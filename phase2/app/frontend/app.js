/* README Quality Analyzer: React frontend for the Phase 2 FastAPI backend.
   All predictions come from the API (POST /predict, POST /predict/file); nothing is computed here. */
(function () {
  const { useState, useRef, useEffect } = React;
  const html = htm.bind(React.createElement);

  // Same origin when served by FastAPI at /ui/; otherwise the local API (override with ?api=...)
  const params = new URLSearchParams(window.location.search);
  const API_BASE = params.get("api")
    || (window.location.pathname.startsWith("/ui") ? window.location.origin : "http://127.0.0.1:8000");
  const MAX_FILE_BYTES = 4000000;

  const STATUS_TEXT = { good: "Good", bad: "Bad", borderline: "Borderline" };

  async function callApi(path, options) {
    let res;
    try {
      res = await fetch(API_BASE + path, options);
    } catch (e) {
      throw new Error(`Cannot reach the API at ${API_BASE}. Is the backend running?`);
    }
    let body = null;
    try { body = await res.json(); } catch (e) { /* non-JSON */ }
    if (!res.ok) {
      if (res.status === 403 && !(body && body.error)) {
        // Not from our API: the hosting provider's firewall (e.g. Cloudflare in front of
        // Render) can block READMEs that contain certain shell commands or passwords.
        throw new Error("The hosting provider's firewall blocked this request (HTTP 403). This "
          + "can happen when a README contains certain shell commands or password examples. "
          + "Try removing those lines, or run the app locally with Docker.");
      }
      const msg = body && body.error ? body.error.message : `Request failed (HTTP ${res.status})`;
      throw new Error(msg);
    }
    return body;
  }

  function Result({ r }) {
    const pct = Math.max(0, Math.min(100, r.score));
    return html`
      <section class="card result" aria-live="polite">
        <div class="result-head">
          <div>
            <div class="label">Quality score</div>
            <div class="score">${r.score.toFixed(1)}<span>/100</span></div>
          </div>
          <span class=${"badge " + r.status}>${STATUS_TEXT[r.status] || r.status}</span>
        </div>
        <div class="bar" role="img" aria-label=${`Score ${r.score.toFixed(1)} of 100`}>
          <div class="band" style=${{ left: r.borderline_band[0] + "%", width: (r.borderline_band[1] - r.borderline_band[0]) + "%" }}></div>
          <div class="thr" style=${{ left: r.threshold + "%" }}></div>
          <div class="fill" style=${{ width: pct + "%" }}></div>
        </div>
        <div class="bar-legend">
          <span>0</span><span>Threshold ${r.threshold} · borderline ${r.borderline_band[0]}–${r.borderline_band[1]}</span><span>100</span>
        </div>

        <div class="grid">
          <div class="sub">
            <div class="label">Classifier (Logistic Regression)</div>
            <div class="value">${r.classifier.label === "good" ? "Good" : "Bad"}</div>
            <div class="muted">P(good) = ${(r.classifier.probability_good * 100).toFixed(1)}%</div>
          </div>
          <div class="sub">
            <div class="label">Regressor (LightGBM)</div>
            <div class="value">${r.regressor.score.toFixed(1)}</div>
            <div class="muted">${r.regressor.label_at_threshold === "good" ? "Good" : "Bad"} at threshold ${r.threshold}</div>
          </div>
        </div>

        ${!r.models_agree && html`
          <div class="alert disagree"><strong>Models disagree.</strong> ${r.disagreement}</div>`}

        ${r.warnings.length > 0 && html`
          <div class="warnings">
            <div class="label">Warnings</div>
            <ul>${r.warnings.map(w => html`<li key=${w.code}><code>${w.code}</code> ${w.message}</li>`)}</ul>
          </div>`}
        ${r.warnings.length === 0 && r.models_agree && html`<p class="muted">No warnings.</p>`}
        <p class="muted small">${r.input_stats.words.toLocaleString()} words · ${r.input_stats.characters.toLocaleString()} characters · model source: ${r.model.source}</p>
      </section>`;
  }

  const PRIORITY_TEXT = { high: "High", medium: "Medium", low: "Low" };

  // `text in backticks` -> <code> (React escapes everything else)
  function withCode(text) {
    return String(text).split("`").map((part, i) => i % 2 ? html`<code key=${i}>${part}</code>` : part);
  }

  // Rule-based README checks from the API (field improvement_suggestions). They are
  // computed by the backend after the prediction and never change the score.
  function Suggestions({ s }) {
    if (!s || s.status !== "ok") return null;
    return html`
      <section class="card improve" aria-labelledby="improve-title">
        <h2 id="improve-title">How can you improve your README?</h2>
        <p class=${"improve-summary" + (s.comprehensive ? " positive" : "")}>
          ${s.comprehensive && html`<span aria-hidden="true">✓ </span>`}${s.summary}
        </p>

        <ul class="checks" aria-label="Sections found in your README">
          ${s.checks.map(c => html`
            <li key=${c.id} class=${"check " + c.status}>
              <span aria-hidden="true">${c.present ? "✓" : c.status === "empty" ? "!" : "✕"}</span>
              ${c.label}<span class="sr-only">: ${c.status}</span>
            </li>`)}
        </ul>

        ${s.suggestions.length > 0 && html`
          <div class="suggestions">
            ${s.suggestions.map(x => html`
              <article key=${x.id} class=${"suggestion " + x.priority}>
                <div class="suggestion-head">
                  <h3>${x.status === "empty" ? "Empty: " : "Missing: "}${x.section}</h3>
                  <span class=${"prio " + x.priority}>${PRIORITY_TEXT[x.priority]} priority</span>
                </div>
                <p class="why">${x.why}</p>
                <p class="tip">${withCode(x.suggestion)}</p>
              </article>`)}
          </div>`}
        <p class="muted small">These tips come from simple checks of your README's headings and
          content. They are separate from the quality score and do not change it.</p>
      </section>`;
  }

  function App() {
    const [text, setText] = useState("");
    const [file, setFile] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [result, setResult] = useState(null);
    const fileInput = useRef(null);
    const resultRef = useRef(null);

    // On small screens the result appears below the fold: bring it into view.
    useEffect(() => {
      if ((result || error) && resultRef.current && window.innerWidth < 700) {
        resultRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }, [result, error]);

    function onFile(e) {
      const f = e.target.files[0] || null;
      setError(null);
      if (f && f.size > MAX_FILE_BYTES) {
        setError("File is too large (limit about 4 MB).");
        e.target.value = "";
        return;
      }
      setFile(f);
    }

    function clearFile() {
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
    }

    async function analyse() {
      setError(null);
      setResult(null);
      if (!file && !text.trim()) {
        setError("Paste README content or choose a README.md file first.");
        return;
      }
      setLoading(true);
      try {
        let r;
        if (file) {
          const fd = new FormData();
          fd.append("file", file);
          r = await callApi("/predict/file", { method: "POST", body: fd });
        } else {
          r = await callApi("/predict", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text }),
          });
        }
        setResult(r);
      } catch (e) {
        setError(e.message);
      } finally {
        setLoading(false);
      }
    }

    return html`
      <main class="container">
        <header>
          <h1>README Quality Analyzer</h1>
          <p class="muted">Estimate a README's quality score with the project's final model (Model A).</p>
        </header>

        <section class="card">
          <label for="readme" class="label">README content</label>
          <textarea id="readme" placeholder="# My project\n\nPaste your README.md here..."
            value=${text} disabled=${!!file || loading}
            onChange=${e => setText(e.target.value)}></textarea>

          <div class="row">
            <div class="file">
              <input ref=${fileInput} id="file" type="file" accept=".md,.markdown,.txt,.rst"
                onChange=${onFile} disabled=${loading} />
              <label for="file" class="btn secondary">Upload README.md</label>
              ${file && html`<span class="filename">${file.name}
                <button class="link" onClick=${clearFile} disabled=${loading}>remove</button></span>`}
            </div>
            <button class="btn primary" onClick=${analyse} disabled=${loading}>
              ${loading ? html`<span class="spinner" aria-hidden="true"></span> Analysing…` : "Analyse"}
            </button>
          </div>
          ${file && html`<p class="muted small">The uploaded file is analysed instead of the text box.</p>`}
        </section>

        <div ref=${resultRef}>
          ${error && html`<div class="alert error" role="alert">${error}</div>`}
          ${result && html`<${Result} r=${result} />`}
          ${result && html`<${Suggestions} s=${result.improvement_suggestions} />`}
        </div>

        <footer class="note">
          <strong>About this score.</strong> It predicts this dataset's rule-based README quality
          score, which mostly follows README length and structure. It has not been checked
          against human judgement of documentation quality. Padding can raise it, and short but
          clear READMEs or non-English READMEs can score low. The threshold of 61 is provisional.
          Treat the result as a hint, not a verdict.
        </footer>
      </main>`;
  }

  ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} />`);
})();
