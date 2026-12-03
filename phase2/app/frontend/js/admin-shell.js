/* Admin Dashboard shell: sign-in, 10-section sidebar, header, routing.
   Uses existing token auth (X-Admin-Token; PHASE3_ADMIN_TOKENS / PHASE3_AUDITOR_TOKENS).
   Auditors can view and export everything; only administrators can execute rollback
   (the backend enforces this too: POST /admin/rollback returns 403 to an auditor). */
(function () {
  const RQA = window.RQA;
  const { html } = RQA;
  const { useState } = React;

  // The 10 clear Admin Dashboard sections.
  RQA.SECTIONS = [
    { id: "overview", n: "1", title: "Overview", where: ["live", "local"],
      lede: "What is working right now, key project numbers, and links to every tool." },
    { id: "models", n: "2", title: "Model versions", where: ["local", "demo"],
      lede: "Available models, versions, active version, approval status, and safe rollback." },
    { id: "monitoring", n: "3", title: "Monitoring", where: ["local", "simulated", "estimated"],
      lede: "README drift checks, what changed, NannyML results, and live score explanations." },
    { id: "health", n: "4", title: "API health", where: ["local", "live", "simulated"],
      lede: "Request counts, errors, response times, Grafana/Prometheus, and Python logs." },
    { id: "reproducibility", n: "5", title: "Reproducibility", where: ["local", "live"],
      lede: "Upload or paste one README and compare two independently loaded copies of Model A." },
    { id: "audit", n: "6", title: "Audit log", where: ["local", "live"],
      lede: "Append-only record of what happened, who did it, when, and the result." },
    { id: "traceability", n: "7", title: "Traceability", where: ["local", "live"],
      lede: "Score a README and trace its prediction ID, SHA-256 fingerprint, timestamp, and model version." },
    { id: "governance", n: "8", title: "Governance",
      lede: "ALCOA+ data-integrity checklist with verifiable database evidence." },
    { id: "risk", n: "9", title: "Risk management", where: ["live", "local"],
      lede: "Main model risks, safety checks you can test live, and the borderline band." },
    { id: "lifecycle", n: "10", title: "Model lifecycle", where: ["local", "live", "demo"],
      lede: "The full journey from GitHub dataset to training, evaluation, registry, deployment, and monitoring." },
  ];

  // Backward-compatible aliases so bookmarks and scripts (e.g. rollback_demo.command) keep working.
  RQA.SECTION_ALIASES = {
    problem: "overview",
    rollback: "models",
    development: "models",
    tracking: "models",
    drift: "monitoring",
    explainability: "monitoring",
    feedback: "monitoring",
    metrics: "health",
    auditing: "audit",
    data: "lifecycle",
    features: "lifecycle",
    cicd: "lifecycle",
    docker: "lifecycle",
    deployment: "lifecycle",
    delivery: "lifecycle",
  };
  RQA.GOV_ALIASES = { history: "audit", records: "governance", versions: "models", journey: "lifecycle" };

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
            <a href="#/" class="small">← Back to the README Analyzer</a>
            <h1>Admin Dashboard</h1>
            <p class="lede">Live demos, statuses, and evidence for the README Quality Analyzer. Runs locally on this computer.</p>
            <div class="roles">
              <div><b>Administrator</b>View everything, run demos, and execute model rollbacks.</div>
              <div><b>Auditor</b>View everything, run read-only checks, and export records. Cannot change models.</div>
            </div>
          </div>
          <p class="tiny muted">Unauthorized change attempts are logged in the audit trail.</p>
        </div>
        <div class="right">
          <form onSubmit=${submit}>
            <div class="eyebrow" style=${{ marginBottom: "6px" }}>Sign in</div>
            <h2 style=${{ marginBottom: "20px" }}>Paste your access token</h2>
            <label class="field" for="tok">Access token</label>
            <input id="tok" type="password" autocomplete="off" value=${token} onChange=${(e) => setToken(e.target.value)} placeholder="Paste your admin or auditor token" />
            <button class="btn primary" type="submit" disabled=${!token.trim() || busy} style=${{ width: "100%" }}>
              ${busy ? html`<span class="spinner"></span> Checking…` : "Sign in"}</button>
            ${error && html`<div class=${"notice " + (disabled ? "warn" : "error")} style=${{ marginTop: "16px" }} role="alert">
              ${disabled ? html`<strong>Admin sign-in is disabled here.</strong> Start the local server with <code>start_control_centre.command</code>.`
                : error.status === 401 ? html`<strong>Invalid token.</strong> Check it and try again.` : error.message}</div>`}
            <p class="tiny muted" style=${{ marginTop: "16px" }}>Kept in this browser tab only. Reloading signs you out.</p>
          </form>
        </div>
      </div>`;
  }

  function Sidebar({ section, open, onNavigate }) {
    const auth = RQA.useAuth();
    const env = auth.env;
    return html`
      <aside class=${"cc-side" + (open ? " open" : "")} aria-label="Admin sections">
        <div class="cc-brand"><a class="t" href="#/admin/overview">Admin Dashboard</a>
          <span class="s">README Quality Analyzer</span></div>
        <nav class="cc-nav">
          ${RQA.SECTIONS.map((s) => html`<a key=${s.id} href=${"#/admin/" + s.id} class=${section === s.id ? "on" : ""} onClick=${onNavigate}>
            <span class="n">${s.n}</span><span>${s.title}</span></a>`)}
        </nav>
        <div class="cc-user">
          <div class="who">${auth.who.name}</div>
          <div>${auth.who.role === "admin" ? "Administrator" : "Auditor (read-only)"}</div>
          <div style=${{ marginTop: "8px" }}>
            <button class="link" onClick=${() => { auth.signOut(); }}>Sign out</button>
            <span class="sep-dot"></span><a href="#/">Public site</a>
          </div>
        </div>
      </aside>`;
  }

  RQA.SectionHead = function SectionHead({ n, title, lede, where, built, links, back }) {
    return html`<header class="cc-head">
      ${back ? html`<a class="small back" href=${back.href}>← ${back.label}</a>` : ""}
      <div class="head-row">
        <h1>${n ? html`<span class="h-n">${n}.</span> ` : ""}${title}</h1>
        ${where && html`<div class="where">${where.map((w) => html`<${RQA.Source} key=${w} kind=${w} />`)}</div>`}
      </div>
      ${lede && html`<p class="lede">${lede}</p>`}
      ${built && html`<p class="built"><strong>What we built:</strong> ${built}</p>`}
      ${links && html`<${RQA.LinkBar} items=${links} />`}
    </header>`;
  };
  RQA.Head = ({ meta, built, links }) => html`<${RQA.SectionHead} n=${meta.n} title=${meta.title} lede=${meta.lede} where=${meta.where} built=${built} links=${links} />`;

  RQA.AdminApp = function AdminApp({ section, sub }) {
    const auth = RQA.useAuth();
    const [open, setOpen] = useState(false);
    if (!auth.who) return html`<${SignIn} />`;
    const rawSection = section;
    if (section === "governance" && sub && RQA.GOV_ALIASES[sub]) section = RQA.GOV_ALIASES[sub];
    section = RQA.SECTION_ALIASES[section] || section;
    const S = RQA.AdminSections || {};
    const known = RQA.SECTIONS.find((s) => s.id === section) || RQA.SECTIONS[0];
    const Page = S[known.id];
    const env = auth.env;
    const i = RQA.SECTIONS.indexOf(known);
    const prev = RQA.SECTIONS[i - 1], next = RQA.SECTIONS[i + 1];
    return html`
      <div class="cc">
        <${Sidebar} section=${known.id} open=${open} onNavigate=${() => setOpen(false)} />
        <div class="cc-main">
          <div class="cc-top">
            <button class="btn secondary small cc-menu-btn" onClick=${() => setOpen(!open)} aria-expanded=${open}>Menu</button>
            <span>${known.n}. ${known.title}</span>
            <span class="spacer"></span>
          </div>
          <div class="cc-content">
            ${Page ? html`<${Page} key=${known.id} meta=${known} focusHint=${rawSection === "rollback" ? "rollback" : sub} />` : html`<${RQA.Empty} title="This page is not available" />`}
            <nav class="pager">${prev ? html`<a href=${"#/admin/" + prev.id}>← ${prev.n}. ${prev.title}</a>` : html`<span></span>`}
              ${next ? html`<a href=${"#/admin/" + next.id}>${next.n}. ${next.title} →</a>` : html`<span></span>`}</nav>
          </div>
        </div>
      </div>`;
  };
})();
