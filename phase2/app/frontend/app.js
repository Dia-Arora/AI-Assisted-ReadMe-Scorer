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

  // ------------------------------------------------------------------ Model administration
  // Phase 3: active model, versions/approval, controlled rollback, audit trail, ALCOA+ checks.
  // Everything shown comes from the API; the admin token is kept in memory only.
  const OUTCOME_CLASS = { success: "good", dry_run: "neutral", rejected: "borderline",
    denied: "bad", failed: "bad" };
  const fmtTime = t => t ? t.replace("T", " ").replace(/\.\d+Z$/, " UTC") : "–";

  function Pill({ kind, children }) {
    return html`<span class=${"pill " + (kind || "neutral")}>${children}</span>`;
  }

  function ActiveModel({ a }) {
    if (!a) return null;
    const s = a.serving || {};
    const prod = a.production_alias || {};
    return html`
      <section class="card">
        <h2>Active model</h2>
        <div class="grid">
          <div class="sub">
            <div class="label">Served by this API now</div>
            <div class="value">${s.model_version || "–"}</div>
            <div class="muted small">source: ${s.source}${s.alias ? " · alias @" + s.alias : ""} · loaded ${fmtTime(s.loaded_at)}</div>
          </div>
          <div class="sub">
            <div class="label">Approved for production (registry @production)</div>
            <div class="value">${prod.version != null ? "Version " + prod.version : "none"}</div>
            <div class="muted small">${prod.version != null ? (prod.approved ? "approved" : "NOT approved") : "no version carries the production alias"}</div>
          </div>
        </div>
        <p class="small">
          ${a.consistent_with_registry === true && html`<${Pill} kind="good">Served model matches the registry<//> `}
          ${a.consistent_with_registry === false && html`<${Pill} kind="bad">Served model differs from the registry alias<//> `}
          ${a.serving_approved_for_production ? html`<${Pill} kind="good">Serving an approved production version<//>`
            : html`<${Pill} kind="borderline">Not serving an approved production version<//>`}
        </p>
        ${a.note && html`<p class="muted small">${a.note}</p>`}
        ${!a.rollback_available && html`<p class="muted small">Rollback through this page needs the API started with
          <code>MODEL_SOURCE=registry</code> and <code>MODEL_REGISTRY_ALIAS=production</code>.</p>`}
      </section>`;
  }

  function Versions({ m }) {
    if (!m) return null;
    return html`
      <section class="card">
        <h2>Model versions</h2>
        <div class="table-wrap"><table>
          <thead><tr><th>Version</th><th>Aliases</th><th>Approval</th><th>Approved by / at</th><th>Rollback target?</th></tr></thead>
          <tbody>${m.versions.map(v => html`
            <tr key=${v.version} class=${v.is_active ? "active-row" : ""}>
              <td><strong>v${v.version}</strong>${v.is_active && html` <${Pill} kind="good">active<//>`}</td>
              <td>${v.aliases.map(a => html`<code key=${a}>@${a}</code> `)}</td>
              <td><${Pill} kind=${v.approval_status === "approved" ? "good" : v.approval_status === "rejected" ? "bad" : "borderline"}>${v.approval_status.replace("_", " ")}<//></td>
              <td class="small">${v.approved_by || "–"}<br/><span class="muted">${fmtTime(v.approved_at)}</span></td>
              <td class="small">${v.eligible_for_rollback ? html`<${Pill} kind="good">eligible<//>`
                : html`<span class="muted">${v.not_eligible_because.join("; ")}</span>`}</td>
            </tr>`)}</tbody>
        </table></div>
      </section>`;
  }

  function RollbackForm({ m, token, onDone }) {
    const eligible = m ? m.versions.filter(v => v.eligible_for_rollback) : [];
    const [target, setTarget] = useState("");
    const [reason, setReason] = useState("");
    const [busy, setBusy] = useState(false);
    const [msg, setMsg] = useState(null);
    useEffect(() => { if (eligible.length && !eligible.some(v => String(v.version) === target)) setTarget(String(eligible[0].version)); }, [m]);

    async function run(dryRun) {
      setMsg(null);
      if (!dryRun && !window.confirm(`Roll the production model back from version ${m.active.version} to version ${target}?\n\nReason: ${reason}`)) return;
      setBusy(true);
      try {
        const r = await callApi("/admin/rollback", { method: "POST",
          headers: { "Content-Type": "application/json", "X-Admin-Token": token },
          body: JSON.stringify({ target_version: Number(target), reason, dry_run: dryRun }) });
        setMsg({ ok: true, text: dryRun
          ? `Check passed: version ${target} is approved, loads and predicts (scores ${r.smoke_test.scores.join(", ")}). Nothing was changed.`
          : `Rolled back from version ${r.previous_version} to version ${r.selected_version}. The API now serves ${r.serving_now.model_version} (verified with a test prediction). Audit event ${r.audit_event_id}.` });
      } catch (e) {
        setMsg({ ok: false, text: e.message });
      } finally {
        setBusy(false);
        onDone();
      }
    }

    return html`
      <section class="card">
        <h2>Roll back the production model</h2>
        <p class="muted small">Only earlier versions that are approved, keep the threshold 61 and band 56–66, and pass a
          load-and-predict check can be restored. Every attempt, including refused ones, is written to the audit trail.
          Monitoring alerts never roll back automatically.</p>
        ${eligible.length === 0 ? html`<p>No eligible version to roll back to.</p>` : html`
          <label class="label" for="target">Restore version</label>
          <select id="target" value=${target} onChange=${e => setTarget(e.target.value)} disabled=${busy}>
            ${eligible.map(v => html`<option key=${v.version} value=${v.version}>Version ${v.version} (approved by ${v.approved_by || "?"})</option>`)}
          </select>
          <label class="label" for="reason">Reason (required)</label>
          <textarea id="reason" class="short" value=${reason} disabled=${busy} placeholder="e.g. Version 2 gives unexpected scores for short READMEs"
            onChange=${e => setReason(e.target.value)}></textarea>
          <div class="row">
            <button class="btn secondary" onClick=${() => run(true)} disabled=${busy || !target}>Check only (dry run)</button>
            <button class="btn primary" onClick=${() => run(false)} disabled=${busy || !target || reason.trim().length < 10}>
              ${busy ? html`<span class="spinner" aria-hidden="true"></span> Working…` : "Roll back"}</button>
          </div>`}
        ${msg && html`<div class=${"alert " + (msg.ok ? "ok" : "error")} role="status">${msg.text}</div>`}
      </section>`;
  }

  function Rollbacks({ rows }) {
    return html`
      <section class="card">
        <h2>Rollback history</h2>
        ${rows.length === 0 ? html`<p class="muted">No rollbacks recorded.</p>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>When (UTC)</th><th>Who</th><th>From → to</th><th>Outcome</th><th>Reason</th></tr></thead>
          <tbody>${rows.map(r => html`
            <tr key=${r.event_id}>
              <td class="small">${fmtTime(r.created_at)}</td><td>${r.actor}</td>
              <td>v${r.previous_version ?? "?"} → v${r.selected_version ?? "?"}</td>
              <td><${Pill} kind=${OUTCOME_CLASS[r.outcome]}>${r.outcome}<//>${r.refused_because && html`<div class="muted small">${r.refused_because}</div>`}</td>
              <td class="small">${r.reason || "–"}</td>
            </tr>`)}</tbody>
        </table></div>`}
      </section>`;
  }

  function AuditLog({ events, filter, setFilter, head }) {
    const [open, setOpen] = useState(null);
    const TYPES = ["", "rollback", "approval", "rejection", "promotion", "deployment", "admin_access_denied",
      "feedback_added", "feedback_validated", "monitoring_run", "retrain_trigger_evaluated", "training_run",
      "candidate_created", "evaluation"];
    return html`
      <section class="card">
        <div class="result-head"><h2>Audit trail</h2>
          <select aria-label="Filter by event type" value=${filter} onChange=${e => setFilter(e.target.value)}>
            ${TYPES.map(t => html`<option key=${t} value=${t}>${t || "all event types"}</option>`)}
          </select></div>
        <p class="muted small">Append-only, newest first. Chain head: event #${head && head.last_seq} · hash ${head && head.last_hash ? head.last_hash.slice(0, 12) + "…" : "–"}. Click a row for its full record.</p>
        <div class="table-wrap"><table>
          <thead><tr><th>#</th><th>When (UTC)</th><th>Event</th><th>Who</th><th>Outcome</th><th>What happened</th></tr></thead>
          <tbody>${events.map(e => html`
            <tr key=${e.event_id} class="clickable" onClick=${() => setOpen(open === e.event_id ? null : e.event_id)}>
              <td>${e.seq ?? html`<span class="muted" title="written before the hash chain existed">legacy</span>`}</td>
              <td class="small">${fmtTime(e.created_at)}</td><td><code>${e.event_type}</code></td>
              <td>${e.actor}<div class="muted small">${e.actor_type || ""}</div></td>
              <td>${e.outcome ? html`<${Pill} kind=${OUTCOME_CLASS[e.outcome]}>${e.outcome}<//>` : "–"}</td>
              <td class="small">${e.action}${e.reason && html`<div class="muted">Reason: ${e.reason}</div>`}
                ${open === e.event_id && html`<pre class="details">${JSON.stringify(e, null, 2)}</pre>`}</td>
            </tr>`)}</tbody>
        </table></div>
      </section>`;
  }

  function Integrity({ r }) {
    if (!r) return null;
    return html`
      <section class="card">
        <h2>ALCOA+ data integrity evidence</h2>
        <p class="muted small">Live checks of the stored records (run ${fmtTime(r.generated_at)}). ${r.disclaimer}
          “Partial” means the principle is only partly supported; the limits say why.</p>
        <div class="table-wrap"><table>
          <thead><tr><th>Principle</th><th>Status</th><th>Live checks</th><th>Limits</th></tr></thead>
          <tbody>${r.principles.map(p => html`
            <tr key=${p.principle}>
              <td><strong>${p.principle}</strong></td>
              <td><${Pill} kind=${p.status === "implemented" ? "good" : "borderline"}>${p.status}<//></td>
              <td class="small">${p.checks.map(c => html`<div key=${c.name}>${c.passed ? "✓" : "✕"} ${c.name}<div class="muted">${c.detail}</div></div>`)}</td>
              <td class="small muted">${p.limits || "–"}</td>
            </tr>`)}</tbody>
        </table></div>
      </section>`;
  }

  function Lifecycle({ events }) {
    return html`
      <section class="card">
        <h2>Recent model lifecycle events</h2>
        ${events.length === 0 ? html`<p class="muted">None recorded.</p>` : html`
        <ul class="timeline">${events.slice(0, 12).map(e => html`
          <li key=${e.event_id}><span class="muted small">${fmtTime(e.created_at)}</span>
            <${Pill} kind=${OUTCOME_CLASS[e.outcome]}>${e.event_type}<//> ${e.action}
            <span class="muted small"> — ${e.actor}</span></li>`)}</ul>`}
      </section>`;
  }

  function Admin() {
    const [active, setActive] = useState(null);
    const [token, setToken] = useState("");
    const [who, setWho] = useState(null);
    const [error, setError] = useState(null);
    const [data, setData] = useState({});
    const [filter, setFilter] = useState("");

    async function loadActive() {
      try { setActive(await callApi("/model/active")); } catch (e) { setError(e.message); }
    }
    useEffect(() => { loadActive(); }, []);

    async function loadAll(tok, f) {
      const h = { headers: { "X-Admin-Token": tok } };
      const q = f ? "&event_type=" + encodeURIComponent(f) : "";
      const [models, rb, lc, audit, integ] = await Promise.all([
        callApi("/admin/models", h).catch(e => ({ error: e.message })),
        callApi("/admin/rollbacks", h), callApi("/admin/lifecycle", h),
        callApi("/admin/audit?limit=100" + q, h), callApi("/admin/integrity", h)]);
      setData({ models: models.error ? null : models, modelsError: models.error,
        rollbacks: rb.rollbacks, lifecycle: lc.events, audit: audit.events, head: audit.head, integrity: integ });
    }

    async function signIn(e) {
      e.preventDefault();
      setError(null);
      try {
        const w = await callApi("/admin/whoami", { headers: { "X-Admin-Token": token } });
        setWho(w);
        await loadAll(token, filter);
      } catch (err) { setWho(null); setError(err.message); }
    }

    async function refresh() { await loadActive(); if (who) await loadAll(token, filter); }
    useEffect(() => { if (who) loadAll(token, filter).catch(e => setError(e.message)); }, [filter]);

    return html`
      <div>
        ${error && html`<div class="alert error" role="alert">${error}</div>`}
        <${ActiveModel} a=${active} />
        ${!who ? html`
          <form class="card" onSubmit=${signIn}>
            <h2>Administrator or auditor sign-in</h2>
            <p class="muted small">Enter the token you were given. Auditors can read the records; only administrators can roll back.
              The token stays in this browser tab's memory and is never stored.</p>
            <div class="row"><input type="password" class="token" aria-label="Admin token" value=${token}
              onChange=${e => setToken(e.target.value)} placeholder="Admin or auditor token" autocomplete="off" />
            <button class="btn primary" type="submit" disabled=${!token}>Sign in</button></div>
          </form>` : html`
          <p class="muted small">Signed in as <strong>${who.name}</strong> (${who.role}).
            <button class="link" onClick=${refresh}>refresh</button>
            <button class="link" onClick=${() => { setWho(null); setToken(""); setData({}); }}>sign out</button></p>
          ${data.modelsError && html`<div class="alert error">${data.modelsError}</div>`}
          <${Versions} m=${data.models} />
          ${who.can_rollback && active && active.rollback_available && data.models &&
            html`<${RollbackForm} m=${data.models} token=${token} onDone=${refresh} />`}
          <${Rollbacks} rows=${data.rollbacks || []} />
          <${Lifecycle} events=${data.lifecycle || []} />
          <${Integrity} r=${data.integrity} />
          <${AuditLog} events=${data.audit || []} filter=${filter} setFilter=${setFilter} head=${data.head} />`}
      </div>`;
  }

  function Root() {
    const [view, setView] = useState(window.location.hash === "#admin" ? "admin" : "analyse");
    useEffect(() => {
      const f = () => setView(window.location.hash === "#admin" ? "admin" : "analyse");
      window.addEventListener("hashchange", f);
      return () => window.removeEventListener("hashchange", f);
    }, []);
    return html`
      <div>
        <nav class="tabs container" aria-label="Pages">
          <a href="#" class=${view === "analyse" ? "on" : ""}>Analyse a README</a>
          <a href="#admin" class=${view === "admin" ? "on" : ""}>Model administration</a>
        </nav>
        ${view === "admin" ? html`<main class="container wide"><header><h1>Model administration</h1>
          <p class="muted">Model versions, controlled rollback and the audit trail (Phase 3).</p></header><${Admin} /></main>`
          : html`<${App} />`}
      </div>`;
  }

  ReactDOM.createRoot(document.getElementById("root")).render(html`<${Root} />`);
})();
