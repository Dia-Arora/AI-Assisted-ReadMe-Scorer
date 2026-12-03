/* MLOps Control Centre shell: sign-in, sidebar, page header.
   Uses the existing token system (X-Admin-Token; PHASE3_ADMIN_TOKENS / PHASE3_AUDITOR_TOKENS).
   Auditors can look at everything; only administrators see the "restore" controls
   (the backend enforces this too: POST /admin/rollback answers 403 to an auditor).
   Words on screen are plain English on purpose: the audience is not assumed to know ML. */
(function () {
  const RQA = window.RQA;
  const { html } = RQA;
  const { useState } = React;

  // The 14 sections, with the exact headings DA asked for. `where` says where each one
  // really runs: LIVE (public Render app), LOCAL (this computer only), SIMULATED, DEMO.
  RQA.SECTIONS = [
    { id: "problem", n: "1", title: "Problem Statement", where: ["deployed"], lede: "What problem we solve, and what we built." },
    { id: "data", n: "2", title: "Data Collection, Cleaning, Processing and EDA", where: ["local"], lede: "Where the READMEs came from and how we cleaned them." },
    { id: "features", n: "3", title: "Feature Engineering", where: ["local"], lede: "What the model actually looks at." },
    { id: "models", n: "4", title: "Model Comparisons, Selection and Evaluation", where: ["local", "demo"], lede: "Every model we tried, the winner, and its versions in MLflow." },
    { id: "risk", n: "5", title: "Risk Mitigation", where: ["deployed"], lede: "Known risks and what protects users from them." },
    { id: "cicd", n: "6", title: "CI/CD Pipeline", where: ["deployed"], lede: "Every change is tested automatically." },
    { id: "docker", n: "7", title: "Dockerization", where: ["deployed", "local"], lede: "How the app is packaged to run anywhere." },
    { id: "deployment", n: "8", title: "Deployment", where: ["deployed"], lede: "Where the public app runs, checked now." },
    { id: "drift", n: "9", title: "Drift Detection, Calculations and Explainability", where: ["local", "simulated"], lede: "Do new READMEs look different, and why does a README get its score?" },
    { id: "metrics", n: "10", title: "Application Metrics and Logging using Python", where: ["deployed", "local", "simulated"], lede: "Requests, speed, errors and log lines." },
    { id: "reproducibility", n: "11", title: "Reproducibility", where: ["local"], lede: "Same model, same README, same answer." },
    { id: "auditing", n: "12", title: "Auditing", where: ["local"], lede: "Every recorded action: what, who and when." },
    { id: "traceability", n: "13", title: "Traceability", where: ["local"], lede: "Follow any score back to its input and model version." },
    { id: "rollback", n: "14", title: "Rollback", where: ["local", "demo"], lede: "Go back to an earlier approved model version safely." },
  ];
  // Old addresses keep working.
  RQA.SECTION_ALIASES = { overview: "problem", development: "models", tracking: "models", delivery: "deployment",
    monitoring: "drift", explainability: "drift", feedback: "drift", audit: "reproducibility", lifecycle: "rollback" };
  RQA.GOV_ALIASES = { history: "auditing", records: "auditing", versions: "rollback", journey: "rollback" };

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
            <h1>MLOps Control Centre</h1>
            <p class="lede">A guided tour of how we built, tested and look after the README Analyzer.</p>
            <div class="roles">
              <div><b>Administrator</b>Can look at everything and can go back to an earlier model version.</div>
              <div><b>Auditor</b>Can look at everything and download records. Cannot change anything.</div>
            </div>
          </div>
          <p class="tiny muted">Failed attempts to change things are recorded.</p>
        </div>
        <div class="right">
          <form onSubmit=${submit}>
            <div class="eyebrow" style=${{ marginBottom: "6px" }}>Sign in</div>
            <h2 style=${{ marginBottom: "20px" }}>Paste your access code</h2>
            <label class="field" for="tok">Access code (token)</label>
            <input id="tok" type="password" autocomplete="off" value=${token} onChange=${(e) => setToken(e.target.value)} placeholder="Paste the code you were given" />
            <button class="btn primary" type="submit" disabled=${!token.trim() || busy} style=${{ width: "100%" }}>
              ${busy ? html`<span class="spinner"></span> Checking…` : "Enter"}</button>
            ${error && html`<div class=${"notice " + (disabled ? "warn" : "error")} style=${{ marginTop: "16px" }} role="alert">
              ${disabled ? html`<strong>Sign-in is switched off here.</strong> Start the app with <code>start_control_centre.command</code>. It creates codes for you.`
                : error.status === 401 ? html`<strong>That code did not work.</strong> Check it and try again.` : error.message}</div>`}
            <p class="tiny muted" style=${{ marginTop: "16px" }}>The code is only kept in this tab. Reloading the page signs you out.</p>
          </form>
        </div>
      </div>`;
  }

  function Sidebar({ section, open, onNavigate }) {
    const auth = RQA.useAuth();
    const env = auth.env;
    return html`
      <aside class=${"cc-side" + (open ? " open" : "")} aria-label="Control Centre sections">
        <div class="cc-brand"><a class="t" href="#/admin/problem">MLOps Control Centre</a>
          <span class="s">README Quality Analyzer</span></div>
        <nav class="cc-nav">
          ${RQA.SECTIONS.map((s) => html`<a key=${s.id} href=${"#/admin/" + s.id} class=${section === s.id ? "on" : ""} onClick=${onNavigate}>
            <span class="n">${s.n}</span><span>${s.title}</span></a>`)}
        </nav>
        <div class="cc-user">
          <div class="who">${auth.who.name}</div>
          <div>${auth.who.role === "admin" ? "Administrator" : "Auditor (look only)"}</div>
          ${env && html`<div style=${{ margin: "10px 0" }}>${env.mode === "demo" ? html`<${RQA.Source} kind="demo" />` : html`<span class="tag local">Project records</span>`}</div>`}
          <button class="link" onClick=${() => { auth.signOut(); }}>Sign out</button>
          <span class="sep-dot"></span><a href="#/">Public site</a>
        </div>
      </aside>`;
  }

  RQA.SectionHead = function SectionHead({ n, title, lede, where, back }) {
    return html`<header class="cc-head">
      ${back ? html`<a class="small back" href=${back.href}>← ${back.label}</a>` : ""}
      <div class="head-row"><h1>${n ? html`<span class="h-n">${n}.</span> ` : ""}${title}</h1>
        ${where && html`<div class="where">${where.map((w) => html`<${RQA.Source} key=${w} kind=${w} />`)}</div>`}</div>
      ${lede && html`<p class="lede">${lede}</p>`}
    </header>`;
  };
  RQA.Head = ({ meta }) => html`<${RQA.SectionHead} n=${meta.n} title=${meta.title} lede=${meta.lede} where=${meta.where} />`;

  RQA.AdminApp = function AdminApp({ section, sub }) {
    const auth = RQA.useAuth();
    const [open, setOpen] = useState(false);
    if (!auth.who) return html`<${SignIn} />`;
    if (section === "governance") section = RQA.GOV_ALIASES[sub] || "auditing";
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
            ${env && env.mode === "demo" && html`<span class="tag demo" title=${env.label}>DEMO</span>`}
          </div>
          <div class="cc-content">
            ${env && env.mode === "demo" && html`<div class="notice demo" style=${{ marginBottom: "24px" }}><strong>DEMO registry.</strong>${" "}This server uses a copy of the model registry made to show rollback. The real project registry is never changed.</div>`}
            ${Page ? html`<${Page} key=${known.id} meta=${known} />` : html`<${RQA.Empty} title="This page is not available" />`}
            <nav class="pager">${prev ? html`<a href=${"#/admin/" + prev.id}>← ${prev.n}. ${prev.title}</a>` : html`<span></span>`}
              ${next ? html`<a href=${"#/admin/" + next.id}>${next.n}. ${next.title} →</a>` : html`<span></span>`}</nav>
          </div>
        </div>
      </div>`;
  };
})();
