/* MLOps Control Centre shell: sign-in gate, sidebar navigation, page header.
   Uses the existing token system (X-Admin-Token; PHASE3_ADMIN_TOKENS / PHASE3_AUDITOR_TOKENS).
   Auditors can read everything; only administrators see and use the rollback controls
   (the backend enforces this too: POST /admin/rollback answers 403 to an auditor). */
(function () {
  const RQA = window.RQA;
  const { html } = RQA;
  const { useState } = React;

  RQA.SECTIONS = [
    { id: "overview", n: "01", title: "Project Overview" },
    { id: "data", n: "02", title: "Data Management" },
    { id: "development", n: "03", title: "Model Development" },
    { id: "tracking", n: "04", title: "Experiment Tracking" },
    { id: "delivery", n: "05", title: "Production & CI/CD" },
    { id: "monitoring", n: "06", title: "Model Monitoring" },
    { id: "explainability", n: "07", title: "Explainability" },
    { id: "feedback", n: "08", title: "Feedback & Retraining" },
    { id: "audit", n: "09", title: "Audit & Reproducibility" },
    { id: "governance", n: "10", title: "Model Governance" },
  ];
  const LIFECYCLE = { id: "lifecycle", n: "◇", title: "Model Lifecycle" };

  function SignIn() {
    const auth = RQA.useAuth();
    const [token, setToken] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    async function submit(e) {
      e.preventDefault();
      setBusy(true); setError(null);
      try { await auth.signIn(token.trim()); }
      catch (err) { setError(err); }
      finally { setBusy(false); }
    }
    const disabled = error && error.code === "admin_disabled";
    return html`
      <div class="signin">
        <div class="left">
          <div>
            <a href="#/" class="small">← README Quality Analyzer</a>
            <h1>MLOps Control Centre</h1>
            <p class="lede">The engineering record of the project: data, experiments, deployment, monitoring,
              explainability, feedback, audit trail and model governance, across all three phases.</p>
            <div class="roles">
              <div><b>Administrator</b>Reads everything and can perform a controlled model rollback.</div>
              <div><b>Auditor</b>Reads everything and can export audit records. Cannot change the model.</div>
            </div>
          </div>
          <p class="tiny muted">Every refused administrative action is recorded in the audit trail.</p>
        </div>
        <div class="right">
          <form onSubmit=${submit}>
            <div class="eyebrow" style=${{ marginBottom: "6px" }}>Restricted area</div>
            <h2 style=${{ marginBottom: "20px" }}>Sign in with your token</h2>
            <label class="field" for="tok">Administrator or auditor token</label>
            <input id="tok" type="password" autocomplete="off" value=${token} onChange=${(e) => setToken(e.target.value)} placeholder="Paste the token you were given" />
            <button class="btn primary" type="submit" disabled=${!token.trim() || busy} style=${{ width: "100%" }}>
              ${busy ? html`<span class="spinner"></span> Checking…` : "Enter the Control Centre"}</button>
            ${error && html`<div class=${"notice " + (disabled ? "warn" : "error")} style=${{ marginTop: "16px" }} role="alert">
              ${disabled ? html`<strong>Administration is switched off on this server.</strong> No admin or auditor tokens
                are configured. Start the app with <code>start_control_centre.command</code> (it creates tokens for this session).`
                : error.status === 401 ? html`<strong>That token was not accepted.</strong> Check it and try again.` : error.message}</div>`}
            <p class="tiny muted" style=${{ marginTop: "16px" }}>The token is kept only in this tab's memory. Reloading the page signs you out.</p>
          </form>
        </div>
      </div>`;
  }

  function Sidebar({ section, open, onNavigate }) {
    const auth = RQA.useAuth();
    const env = auth.env;
    const item = (s) => html`<a key=${s.id} href=${"#/admin/" + s.id} class=${section === s.id ? "on" : ""} onClick=${onNavigate}>
      <span class="n">${s.n}</span><span>${s.title}</span></a>`;
    return html`
      <aside class=${"cc-side" + (open ? " open" : "")} aria-label="Control Centre sections">
        <div class="cc-brand"><a class="t" href="#/admin/overview">MLOps Control Centre</a>
          <span class="s">README Quality Analyzer</span></div>
        <nav class="cc-nav">
          <div class="grp">Sections</div>
          ${RQA.SECTIONS.map(item)}
          <div class="grp">Lifecycle</div>
          ${item(LIFECYCLE)}
        </nav>
        <div class="cc-user">
          <div class="who">${auth.who.name}</div>
          <div>${auth.who.role === "admin" ? "Administrator" : "Auditor (read only)"}</div>
          ${env && html`<div style=${{ margin: "10px 0" }}>${env.mode === "demo" ? html`<${RQA.Source} kind="demo" />` : html`<span class="tag record">Project data</span>`}</div>`}
          <button class="link" onClick=${() => { auth.signOut(); }}>Sign out</button>
          <span class="sep-dot"></span><a href="#/">Public site</a>
        </div>
      </aside>`;
  }

  RQA.SectionHead = function SectionHead({ n, title, lede, sources }) {
    return html`<header class="cc-head">
      <div class="eyebrow">${n ? "Section " + n : "Model lifecycle"}</div>
      <h1>${title}</h1>
      ${lede && html`<p class="lede">${lede}</p>`}
      ${sources && html`<div class="tags"><span class="tiny muted">Data on this page:</span>${sources.map((s) => html`<${RQA.Source} key=${s} kind=${s} />`)}</div>`}
    </header>`;
  };

  RQA.AdminApp = function AdminApp({ section }) {
    const auth = RQA.useAuth();
    const [open, setOpen] = useState(false);
    if (!auth.who) return html`<${SignIn} />`;
    const S = RQA.AdminSections || {};
    const known = RQA.SECTIONS.concat([LIFECYCLE]).find((s) => s.id === section) || RQA.SECTIONS[0];
    const Page = S[known.id];
    const env = auth.env;
    return html`
      <div class="cc">
        <${Sidebar} section=${known.id} open=${open} onNavigate=${() => setOpen(false)} />
        <div class="cc-main">
          <div class="cc-top">
            <button class="btn secondary small cc-menu-btn" onClick=${() => setOpen(!open)} aria-expanded=${open}>Sections</button>
            <span>${known.n !== "◇" ? known.n + " · " : ""}${known.title}</span>
            <span class="spacer"></span>
            ${env && env.mode === "demo" && html`<span class="tag demo" title=${env.label}>Demo registry</span>`}
            <span class="tiny muted">Serving: ${env ? (env.model_source === "registry" ? "registry @" + env.model_alias : "model files") : "–"}</span>
          </div>
          <div class="cc-content">
            ${env && env.mode === "demo" && html`<div class="notice demo" style=${{ marginBottom: "24px" }}><strong>Demo environment.</strong> ${env.label}</div>`}
            ${Page ? html`<${Page} key=${known.id} meta=${known} />` : html`<${RQA.Empty} title="Section not available" />`}
          </div>
        </div>
      </div>`;
  };
})();
