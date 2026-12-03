/* MLOps Control Centre shell: sign-in, sidebar, page header.
   Uses the existing token system (X-Admin-Token; PHASE3_ADMIN_TOKENS / PHASE3_AUDITOR_TOKENS).
   Auditors can look at everything; only administrators see the "restore" controls
   (the backend enforces this too: POST /admin/rollback answers 403 to an auditor).
   Words on screen are plain English on purpose: the audience is not assumed to know ML. */
(function () {
  const RQA = window.RQA;
  const { html } = RQA;
  const { useState } = React;

  RQA.SECTIONS = [
    { id: "overview", n: "01", title: "About the project", lede: "What we built, and how far we got." },
    { id: "data", n: "02", title: "The data", lede: "What we collected and how we cleaned it." },
    { id: "development", n: "03", title: "Models we tried", lede: "Which models we tried, and which one won." },
    { id: "tracking", n: "04", title: "Experiment results", lede: "Every training run we saved, with its real results." },
    { id: "delivery", n: "05", title: "Is the app running?", lede: "Where the app lives and whether it works right now." },
    { id: "monitoring", n: "06", title: "Is our model working properly?", lede: "How we watch the model for problems." },
    { id: "explainability", n: "07", title: "Why this score?", lede: "What raised or lowered a README's score." },
    { id: "feedback", n: "08", title: "Feedback and teaching again", lede: "What people reported, and what happens next." },
    { id: "audit", n: "09", title: "Same result again?", lede: "Check that the same README always gets the same score." },
    { id: "governance", n: "10", title: "Looking after the model", lede: "Records, versions and safety checks." },
  ];
  // Pages inside "Looking after the model"
  RQA.GOV_PAGES = [
    { id: "history", title: "What happened?", lede: "Everything the system has recorded, newest first.", btn: "See what happened" },
    { id: "versions", title: "Our model versions", lede: "Which version is in use, and going back to an earlier one.", btn: "See the versions" },
    { id: "records", title: "Are our records correct?", lede: "Nine simple questions about our records, checked live.", btn: "Check our records" },
    { id: "journey", title: "Our model's journey", lede: "From our first model to today, step by step.", btn: "Follow the journey" },
  ];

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

  function Sidebar({ section, sub, open, onNavigate }) {
    const auth = RQA.useAuth();
    const env = auth.env;
    const item = (s) => html`<a key=${s.id} href=${"#/admin/" + s.id} class=${section === s.id && !(s.id === "governance" && sub) ? "on" : ""} onClick=${onNavigate}>
      <span class="n">${s.n}</span><span>${s.title}</span></a>`;
    return html`
      <aside class=${"cc-side" + (open ? " open" : "")} aria-label="Control Centre sections">
        <div class="cc-brand"><a class="t" href="#/admin/overview">MLOps Control Centre</a>
          <span class="s">README Quality Analyzer</span></div>
        <nav class="cc-nav">
          ${RQA.SECTIONS.map((s) => html`<${React.Fragment} key=${s.id}>${item(s)}
            ${s.id === "governance" && section === "governance" && html`<div class="cc-subnav">${RQA.GOV_PAGES.map((g) => html`
              <a key=${g.id} href=${"#/admin/governance/" + g.id} class=${sub === g.id ? "on" : ""} onClick=${onNavigate}>${g.title}</a>`)}</div>`}<//>`)}
        </nav>
        <div class="cc-user">
          <div class="who">${auth.who.name}</div>
          <div>${auth.who.role === "admin" ? "Administrator" : "Auditor (look only)"}</div>
          ${env && html`<div style=${{ margin: "10px 0" }}>${env.mode === "demo" ? html`<${RQA.Source} kind="demo" />` : html`<span class="tag record">Real project records</span>`}</div>`}
          <button class="link" onClick=${() => { auth.signOut(); }}>Sign out</button>
          <span class="sep-dot"></span><a href="#/">Public site</a>
        </div>
      </aside>`;
  }

  RQA.SectionHead = function SectionHead({ n, title, lede, back }) {
    return html`<header class="cc-head">
      ${back ? html`<a class="small back" href=${back.href}>← ${back.label}</a>` : html`<div class="eyebrow">${n ? "Section " + n : ""}</div>`}
      <h1>${title}</h1>
      ${lede && html`<p class="lede">${lede}</p>`}
    </header>`;
  };

  RQA.AdminApp = function AdminApp({ section, sub }) {
    const auth = RQA.useAuth();
    const [open, setOpen] = useState(false);
    if (!auth.who) return html`<${SignIn} />`;
    if (section === "lifecycle") { section = "governance"; sub = "journey"; }        // old link
    const S = RQA.AdminSections || {};
    const known = RQA.SECTIONS.find((s) => s.id === section) || RQA.SECTIONS[0];
    const gov = known.id === "governance" ? RQA.GOV_PAGES.find((g) => g.id === sub) : null;
    const Page = gov ? S["gov_" + gov.id] : S[known.id];
    const env = auth.env;
    return html`
      <div class="cc">
        <${Sidebar} section=${known.id} sub=${gov && gov.id} open=${open} onNavigate=${() => setOpen(false)} />
        <div class="cc-main">
          <div class="cc-top">
            <button class="btn secondary small cc-menu-btn" onClick=${() => setOpen(!open)} aria-expanded=${open}>Menu</button>
            <span>${known.n} · ${known.title}${gov ? " · " + gov.title : ""}</span>
            <span class="spacer"></span>
            ${env && env.mode === "demo" && html`<span class="tag demo" title=${env.label}>Demo copy</span>`}
          </div>
          <div class="cc-content">
            ${env && env.mode === "demo" && html`<div class="notice demo" style=${{ marginBottom: "24px" }}><strong>You are looking at the demo.</strong>${" "}This is a copy of the model store, made to show going back to an earlier version. The real project is not changed.</div>`}
            ${Page ? html`<${Page} key=${known.id + (gov ? gov.id : "")} meta=${gov ? { ...gov, n: known.n } : known} />` : html`<${RQA.Empty} title="This page is not available" />`}
          </div>
        </div>
      </div>`;
  };
})();
