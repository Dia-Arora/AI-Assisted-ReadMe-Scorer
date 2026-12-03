/* Section 10 "Looking after the model": a home page and four simple pages.
     What happened?            audit trail + prediction records  (GET /admin/audit, /admin/predictions)
     Our model versions        versions and going back            (GET /admin/models, POST /admin/rollback)
     Are our records correct?  the nine ALCOA+ principles         (GET /admin/integrity)
     Our model's journey       lifecycle with real states         (GET /admin/lifecycle/stages)
   Everything here is read from the running backend; nothing is simulated in the browser. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useEffect, useMemo } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Panel, Async, More, Status, Outcome, Empty, Table, KV, Markdown, when } = RQA;
  const BACK = { href: "#/admin/governance", label: "Looking after the model" };

  // public GET that re-runs when `tick` changes
  RQA.usePublicTick = function usePublicTick(path, tick) {
    const [st, setSt] = useState({ data: null, error: null, loading: true });
    useEffect(() => {
      let alive = true;
      setSt((s) => ({ ...s, loading: true }));
      RQA.api(path).then((d) => alive && setSt({ data: d, error: null, loading: false }))
        .catch((e) => alive && setSt({ data: null, error: e, loading: false }));
      return () => { alive = false; };
    }, [path, tick]);
    return st;
  };

  // ================================================================== home
  S.governance = function GovernanceHome({ meta }) {
    const integ = RQA.useAdmin("/admin/integrity");
    const models = RQA.useAdmin("/admin/models");
    const audit = RQA.useAdmin("/admin/audit?limit=1");
    const life = RQA.useAdmin("/admin/lifecycle/stages");
    const peek = {
      history: audit.data ? `Last thing recorded: ${RQA.eventName(((audit.data.events || [])[0] || {}).event_type)}` : null,
      versions: models.data ? versionsPeek(models.data) : null,
      records: integ.data ? recordsPeek(integ.data) : null,
      journey: life.data ? "8 steps: what really happened, what was tested, what is still to come" : null,
    };
    return html`
      <${RQA.SectionHead} n=${meta.n} title=${meta.title} lede="Four simple questions about how we look after the model." />
      <div class="tiles">${RQA.GOV_PAGES.map((g, i) => html`
        <a class="tile" key=${g.id} href=${"#/admin/governance/" + g.id}>
          <span class="tile-n">${i + 1}</span>
          <h2>${g.title}</h2>
          <p>${g.lede}</p>
          <p class="tile-peek">${peek[g.id] || " "}</p>
          <span class="btn secondary small">${g.btn} →</span>
        </a>`)}</div>`;
  };

  function versionsPeek(m) {
    if (m.active && m.active.version != null) return `In use: version ${m.active.version}`;
    const last = m.versions[m.versions.length - 1];
    return last ? `Version ${last.version} is saved, but not approved yet` : "No versions saved";
  }
  function recordsPeek(r) {
    const yes = r.principles.filter((p) => p.status === "implemented" && p.checks_passed).length;
    return `${yes} of 9 fully yes, ${r.principles.length - yes} partly`;
  }

  // ================================================================== 1. What happened?
  S.gov_history = function History({ meta }) {
    const auth = RQA.useAuth();
    const [tab, setTab] = useState("events");
    const [tick, setTick] = useState(0);
    const audit = RQA.useAdmin("/admin/audit?limit=1000", [tick]);
    const [q, setQ] = useState("");
    const [kind, setKind] = useState("");
    const [result, setResult] = useState("");
    const [open, setOpen] = useState(null);
    const [check, setCheck] = useState(null);
    const [msg, setMsg] = useState(null);

    async function checkIntact() {
      setCheck({ busy: true });
      try {
        const r = await RQA.api("/admin/integrity", { headers: { "X-Admin-Token": auth.token } });
        setCheck({ r });
      } catch (e) { setCheck({ err: e.message }); }
    }
    async function exp(kindName, format) {
      setMsg(null);
      try {
        await RQA.download(`/admin/export/${kindName}?format=${format}`, auth.token, `readme_quality_${kindName}.${format}`);
        setMsg({ ok: true, t: "Downloaded. The download itself was recorded too." }); setTick((t) => t + 1);
      } catch (e) { setMsg({ ok: false, t: e.message }); }
    }

    const events = (audit.data && audit.data.events) || [];
    const kinds = useMemo(() => [...new Set(events.map((e) => e.event_type))], [audit.data]);
    const shown = events.filter((e) => (!kind || e.event_type === kind) && (!result || e.outcome === result)
      && (!q || [RQA.eventName(e.event_type), e.action, e.actor, e.reason, e.model_version].join(" ").toLowerCase().includes(q.toLowerCase())));

    return html`
      <${RQA.SectionHead} back=${BACK} title=${meta.title} lede="A list of everything the system has recorded. Click a line to see more." />
      <div class="toolbar">
        <button class="btn primary small" onClick=${checkIntact} disabled=${check && check.busy}>${check && check.busy ? "Checking…" : "Check the records are untouched"}</button>
        <button class="btn secondary small" onClick=${() => exp("audit", "csv")}>Download (CSV)</button>
        <button class="btn secondary small" onClick=${() => exp("audit", "json")}>Download (JSON)</button>
      </div>
      ${check && check.r && html`<div class=${"notice " + (check.r.audit_chain.ok ? "ok" : "error")} role="status">
        ${check.r.audit_chain.ok
          ? html`<strong>Untouched.</strong> Every protected record still matches its fingerprint, and nothing is missing.`
          : html`<strong>Problem found.</strong> ${(check.r.audit_chain.problems || []).join("; ")}`}
        <${More}><p class="small">Each new record carries a fingerprint (SHA-256 hash) of the one before it, like links in a chain. Changing or deleting
          any record breaks the chain. Checked ${check.r.audit_chain.chained_events} protected record(s).
          ${check.r.audit_chain.legacy_events ? ` ${check.r.audit_chain.legacy_events} older record(s) were written before the fingerprints were added, so they are not covered.` : ""}</p><//>
      </div>`}
      ${check && check.err && html`<div class="notice error">${check.err}</div>`}
      ${msg && html`<div class=${"notice " + (msg.ok ? "ok" : "error")}>${msg.t}</div>`}

      <div class="input-tabs" style=${{ marginTop: "8px" }}>
        <button class=${tab === "events" ? "on" : ""} onClick=${() => setTab("events")}>Things that happened</button>
        <button class=${tab === "scores" ? "on" : ""} onClick=${() => setTab("scores")}>Scores the model gave</button>
      </div>

      ${tab === "scores" ? html`<${Scores} onExport=${exp} />` : html`
        <div class="filters">
          <input type="search" placeholder="Search…" value=${q} onInput=${(e) => setQ(e.target.value)} aria-label="Search" />
          <select value=${kind} onChange=${(e) => setKind(e.target.value)} aria-label="What happened">
            <option value="">Everything</option>${kinds.map((k) => html`<option key=${k} value=${k}>${RQA.eventName(k)}</option>`)}</select>
          <select value=${result} onChange=${(e) => setResult(e.target.value)} aria-label="Was it successful">
            <option value="">Any result</option>${Object.entries(RQA.OUTCOME_WORDS).map(([k, [, l]]) => html`<option key=${k} value=${k}>${l}</option>`)}</select>
        </div>
        <${Async} q=${audit} what="The records">${() => shown.length === 0 ? html`<${Empty} title="Nothing matches">Try a different search.<//>` : html`
          <div class="event-list">
            <div class="event-row head"><span>What happened?</span><span>Who did it?</span><span>When?</span><span>Successful?</span></div>
            ${shown.slice(0, 200).map((e) => html`<${React.Fragment} key=${e.event_id}>
              <button class=${"event-row" + (open === e.event_id ? " on" : "")} onClick=${() => setOpen(open === e.event_id ? null : e.event_id)} aria-expanded=${open === e.event_id}>
                <span><strong>${RQA.eventName(e.event_type)}</strong>${isPractice(e) ? html` <span class="tag sim">Practice data</span>` : ""}</span>
                <span>${e.actor}</span><span class="small muted">${when(e.created_at)}</span><span><${Outcome} o=${e.outcome} /></span>
              </button>
              ${open === e.event_id && html`<${EventDetail} e=${e} />`}<//>`)}
          </div>
          <p class="tiny muted">${shown.length > 200 ? "Showing the newest 200 of " + shown.length + "." : shown.length + " record(s)."}</p>`}<//>`}`;
  };

  const isPractice = (e) => e.event_type === "retrain_trigger_simulated" || /synthetic|"experiment:/.test(JSON.stringify(e.details || {}));

  function EventDetail({ e }) {
    return html`<div class="event-detail">
      <p style=${{ fontSize: "16px", color: "var(--ink)", marginTop: 0 }}>${e.action || "An older record without a written sentence. Its saved details are below."}</p>
      <${KV} items=${[
        e.reason && ["Reason given", e.reason],
        ["Done by", e.actor + (e.actor_type === "system" ? " (the system)" : e.actor_type === "user" ? " (a person)" : "")],
        isPractice(e) && ["Data", "Practice data (made-up READMEs), not real users"],
        e.model_version && ["Model version", e.model_version],
        ["When", when(e.created_at)],
        ["Record number", e.seq != null ? "#" + e.seq : "older record (before fingerprints were added)"],
      ]} />
      <${More} label="All recorded details"><pre>${JSON.stringify(e, null, 2)}</pre><//>
    </div>`;
  }

  function Scores({ onExport }) {
    const preds = RQA.useAdmin("/admin/predictions?limit=100");
    return html`
      <p class="small muted">Every score the model gave. We never keep the README itself, only a fingerprint of it.</p>
      <div class="toolbar"><button class="btn secondary small" onClick=${() => onExport("predictions", "csv")}>Download (CSV)</button>
        <button class="btn secondary small" onClick=${() => onExport("predictions", "json")}>Download (JSON)</button></div>
      <${Async} q=${preds} what="Scores">${(d) => html`
        <${Table} columns=${[{ label: "When", render: (r) => html`<span class="small">${when(r.created_at)}</span>` },
          { label: "Score", render: (r) => (r.request_status === "success" ? html`<strong>${fmt.n(r.score, 1)}</strong> ${r.status_label === "good" ? "Good" : "Bad"}` : html`<${Status} s="problem">${fmt.title(r.request_status)}<//>`) },
          { label: "Where from", render: (r) => html`${r.traffic_type === "production" ? "Real user" : r.traffic_type === "synthetic" ? html`<span class="tag sim">Practice data</span>` : fmt.title(r.traffic_type)}` },
          { label: "Model version", render: (r) => html`<span class="tiny">${r.model_version || "–"}</span>` },
          { label: "ID", render: (r) => html`<code class="tiny" title=${r.prediction_id}>${fmt.short(r.prediction_id, 8)}</code>` },
          { label: "README fingerprint", render: (r) => html`<code class="tiny" title=${r.input_sha256}>${fmt.short(r.input_sha256, 10)}</code>` }]}
          rows=${d.predictions} empty="No scores recorded yet." />
        <p class="tiny muted">${fmt.int(d.total)} score(s) recorded in total.</p>`}<//>`;
  }

  // ================================================================== 2. Our model versions
  S.gov_versions = function Versions({ meta }) {
    const auth = RQA.useAuth();
    const [tick, setTick] = useState(0);
    const active = RQA.usePublicTick("/model/active", tick);
    const models = RQA.useAdmin("/admin/models", [tick]);
    const rbs = RQA.useAdmin("/admin/rollbacks", [tick]);
    const docs = RQA.useAdmin("/admin/governance-docs");
    const env = auth.env || {};
    const refresh = () => setTick((t) => t + 1);
    return html`
      <${RQA.SectionHead} back=${BACK} title=${meta.title} lede="Which version is in use, which ones are approved, and how to go back to an earlier one." />
      <${Async} q=${models} what="The model versions">${(m) => { const servedV = String(((active.data || {}).serving || {}).classifier_version || ""); return html`
        <${InUse} m=${m} active=${active.data} demo=${env.mode === "demo"} />
        <h3 class="h-plain">All versions</h3>
        <div class="version-list">${m.versions.slice().reverse().map((v) => html`
          <div key=${v.version} class=${"version" + (v.is_active ? " on" : "")}>
            <div class="vn">Version ${v.version}</div>
            <div><span class="tiny muted">In use?</span><br />${v.is_active ? html`<${Status} s="yes" />`
              : !(m.active && m.active.version != null) && servedV === String(v.version) ? html`<${Status} s="waiting">Yes, as a trial<//>` : html`<${Status} s="no" />`}</div>
            <div><span class="tiny muted">Approved?</span><br />${v.approval_status === "approved" ? html`<${Status} s="yes" />` : v.approval_status === "rejected" ? html`<${Status} s="problem">Rejected<//>` : html`<${Status} s="waiting">Not yet<//>`}</div>
            <div><span class="tiny muted">Can we go back to it?</span><br />${v.eligible_for_rollback ? html`<${Status} s="yes" />` : html`<${Status} s="no" title=${(v.not_eligible_because || []).join("; ")} />`}</div>
            <div class="small muted">${v.approved_by ? `Approved by ${v.approved_by}` : ""}</div>
          </div>`)}</div>
        <${More}><${Table} columns=${[{ label: "Version", render: (v) => "v" + v.version }, { label: "Labels in the model store", render: (v) => v.aliases.map((a) => "@" + a).join(", ") || "–" },
          { label: "Approval", render: (v) => fmt.words(v.approval_status) }, { label: "When approved", render: (v) => when(v.approved_at) },
          { label: "Pass mark / unsure zone", render: (v) => `${v.threshold || "–"} / ${v.borderline_band || "–"}` },
          { label: "Why we cannot go back to it", render: (v) => html`<span class="tiny">${(v.not_eligible_because || []).join("; ") || "–"}</span>` }]} rows=${m.versions} />
          <p class="small">Approving a new version is done on purpose outside the website, by a named person, with a written reason:</p>
          <pre>python -m phase3.pipeline.governance review --candidate ID --decision approve --by "Name" --reason "…"
python -m phase3.pipeline.governance promote --candidate ID --by "Name" --execute</pre><//>

        ${auth.who.role === "admin" ? html`<${GoBack} m=${m} active=${active.data} onDone=${refresh} />`
          : html`<div class="notice" style=${{ marginTop: "28px" }}><strong>You can look, but not change.</strong> Only an administrator can go back to an earlier version.
              If you try, the system says no and records the attempt.</div>`}`; }}<//>

      <h3 class="h-plain">Times we went back</h3>
      <${Async} q=${rbs} what="History">${(d) => d.rollbacks.length === 0 ? html`<${Empty} title="Never">Nobody has gone back to an earlier version here.<//>` : html`
        <div class="event-list">
          <div class="event-row head plain"><span>What</span><span>Who</span><span>When</span><span>Result</span></div>
          ${d.rollbacks.map((r) => html`<div class="event-row plain" key=${r.event_id}>
            <span>Version ${r.previous_version ?? "?"} → version ${r.selected_version ?? "?"}<div class="tiny muted">${r.reason || ""}</div></span>
            <span>${r.actor}</span><span class="small muted">${when(r.created_at)}</span>
            <span><${Outcome} o=${r.outcome} />${r.verified ? html`<div class="tiny muted">Tested afterwards ✓</div>` : ""}${r.refused_because ? html`<div class="tiny muted">${r.refused_because}</div>` : ""}</span>
          </div>`)}</div>`}<//>

      <h3 class="h-plain">About the model</h3>
      <${ModelDocs} q=${docs} />`;
  };

  function InUse({ m, active, demo }) {
    const s = (active && active.serving) || {};
    const prod = m.active && m.active.version != null;
    return html`<div class="hero-card">
      <div>
        <div class="eyebrow">In use right now</div>
        <div class="big">${prod ? "Version " + m.active.version : s.classifier_version ? "Version " + s.classifier_version : "Model A"}</div>
        <p class="small" style=${{ margin: "6px 0 0" }}>${prod
          ? html`Approved and in use${demo ? " (demo copy)" : ""}.`
          : html`This version is ready but <strong>not approved yet</strong>. No version has been officially put into use, so there is nothing to go back from.`}</p>
      </div>
      <div class="hero-card-side">
        <div><span class="tiny muted">Approved versions</span><br /><strong>${m.versions.filter((v) => v.production_approved).map((v) => v.version).join(", ") || "none"}</strong></div>
        <div><span class="tiny muted">Can go back to</span><br /><strong>${m.versions.filter((v) => v.eligible_for_rollback).map((v) => "version " + v.version).join(", ") || "none"}</strong></div>
      </div>
    </div>`;
  }

  // The six steps: choose, reason, check, restore, did it work, updated version.
  function GoBack({ m, active, onDone }) {
    const auth = RQA.useAuth();
    const eligible = m.versions.filter((v) => v.eligible_for_rollback);
    const [target, setTarget] = useState(eligible.length ? String(eligible[0].version) : "");
    const [reason, setReason] = useState("");
    const [checked, setChecked] = useState(null);     // {target, reason, ok, text}
    const [done, setDone] = useState(null);
    const [err, setErr] = useState(null);
    const [busy, setBusy] = useState(false);
    useEffect(() => { if (eligible.length && !eligible.some((v) => String(v.version) === target)) setTarget(String(eligible[0].version)); }, [m]);
    const available = active && active.rollback_available;
    const checkOk = checked && checked.ok && checked.target === target && checked.reason === reason;

    async function call(dryRun) {
      setErr(null); setBusy(true);
      if (dryRun) setChecked(null);
      try {
        const r = await RQA.api("/admin/rollback", { method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Token": auth.token },
          body: JSON.stringify({ target_version: Number(target), reason, dry_run: dryRun }) });
        if (dryRun) setChecked({ target, reason, ok: true, scores: (r.smoke_test && r.smoke_test.scores) || [] });
        else { setDone(r); setChecked(null); setReason(""); }
      } catch (e) {
        if (dryRun) setChecked({ target, reason, ok: false, text: e.message }); else setErr(e.message);
      } finally { setBusy(false); onDone(); }
    }
    function restore() {
      if (!window.confirm(`Go back from version ${m.active.version} to version ${target}?\n\nReason: ${reason}\n\nThis will be recorded.`)) return;
      call(false);
    }

    if (!available) return html`<div class="notice warn" style=${{ marginTop: "28px" }}><strong>Going back is not possible here.</strong>
      ${m.active && m.active.version != null ? " The app is not using the officially approved version." : " No version has been approved and put into use yet, so there is no earlier one to go back to."}
      To see how it works, open the demo: double-click <code>phase3/scripts/rollback_demo.command</code>. It uses a copy, so the real project is never changed.</div>`;

    return html`<section class="panel steps-panel" style=${{ marginTop: "28px" }}>
      <div class="panel-head"><div class="titles"><h3>Go back to an earlier version</h3><div class="sub">For when the current version causes problems.</div></div>
        <div class="tools"><${RQA.Source} kind=${(auth.env || {}).mode === "demo" ? "demo" : "live"} /></div></div>
      <div class="panel-body">
        ${eligible.length === 0 ? html`<${Empty} title="No earlier approved version">There is nothing to go back to.<//>` : html`
        <ol class="steps">
          <li><div class="step-t">Choose a version</div>
            <div class="choices">${eligible.map((v) => html`<label key=${v.version} class=${"choice" + (target === String(v.version) ? " on" : "")}>
              <input type="radio" name="rb-target" value=${v.version} checked=${target === String(v.version)} onChange=${() => setTarget(String(v.version))} disabled=${busy} />
              Version ${v.version}<span class="tiny muted"> approved by ${v.approved_by || "?"}</span></label>`)}</div></li>
          <li><div class="step-t">Say why</div>
            <textarea id="rb-reason" rows="2" value=${reason} disabled=${busy} placeholder="For example: version ${m.active.version} gives strange scores" onChange=${(e) => setReason(e.target.value)}></textarea>
            <div class="tiny muted">At least 10 characters. It is saved with the record.</div></li>
          <li><div class="step-t">Check it is safe</div>
            <button class="btn secondary" onClick=${() => call(true)} disabled=${busy || !target || reason.trim().length < 10}>${busy && !checkOk ? "Checking…" : "Check it is safe"}</button>
            ${checked && checked.target === target && html`<div class=${"notice " + (checked.ok ? "ok" : "error")} style=${{ marginTop: "10px" }} role="status">
              ${checked.ok ? html`<strong>Safe to restore.</strong> Version ${target} is approved, uses the same pass mark (61), and loaded and scored a test README without errors. Nothing was changed yet.`
                : html`<strong>Not safe.</strong> ${checked.text}`}</div>`}</li>
          <li><div class="step-t">Restore it</div>
            <button class="btn primary" onClick=${restore} disabled=${busy || !checkOk}>${busy && checkOk ? html`<span class="spinner"></span> Restoring…` : "Restore version " + target}</button>
            ${!checkOk && html`<div class="tiny muted">Run the safety check first.</div>`}</li>
          <li><div class="step-t">Did it work?</div>
            ${done ? html`<div class="notice ok" role="status"><strong>Yes, it worked.</strong> We switched from version ${done.previous_version} to version ${done.selected_version},
                then scored a test README to prove the app really uses it.</div>`
              : err ? html`<div class="notice error" role="alert"><strong>It did not work.</strong> ${err} If the switch had started, the app was put back automatically.</div>`
              : html`<span class="small muted">You will see the result here.</span>`}</li>
          <li><div class="step-t">The version now in use</div>
            <span class="big-inline">${active && active.serving ? "Version " + (m.active.version ?? "?") : "–"}</span>
            ${done && html`<${More}><${KV} items=${[["App reports", (done.serving_now || {}).model_version], ["Record number", done.audit_event_id]]} /><//>`}</li>
        </ol>`}
      </div>
    </section>`;
  }

  function ModelDocs({ q }) {
    const [tab, setTab] = useState("card");
    return html`<${Async} q=${q} what="Model documents">${(d) => html`
      <div class="input-tabs">${[["card", "Model card"], ["risk", "Known risks"], ["gov", "Our rules"]].map(([k, l]) =>
        html`<button key=${k} class=${tab === k ? "on" : ""} onClick=${() => setTab(k)}>${l}</button>`)}</div>
      ${tab === "risk" ? html`<div class="risk-list">${d.risk_register.map((r) => html`<div key=${r.id} class="risk">
          <span class=${"status " + (/high/i.test(r.severity) ? "bad" : /medium/i.test(r.severity) ? "warn" : "none")}>${r.severity}</span>
          <div><strong>${r.risk}</strong><${More} label="Evidence"><p class="small">${r.evidence}</p><//></div></div>`)}</div>`
        : html`<${More} label=${tab === "card" ? "Read the model card" : "Read our rules"}><div class="grid-2">${Object.entries((tab === "card" ? d.model_card : d.governance) || {}).map(([h, t]) =>
            html`<div key=${h}><div class="sub-h">${h}</div><${Markdown} text=${t} /></div>`)}</div><//>`}`}<//>`;
  }

  // ================================================================== 3. Are our records correct?
  const QUESTIONS = {
    Attributable: ["Can we tell who did something?", "Every record says who or what did it.",
      "People are identified by an access code, not a personal account."],
    Legible: ["Can we read the records clearly?", "Every record has a plain sentence saying what happened."],
    Contemporaneous: ["Was the time recorded when it happened?", "The server adds the time itself, at that moment."],
    Original: ["Are old records protected?", "Records cannot be edited or deleted, and fingerprints show any change.",
      "Someone with direct access to the database file could still replace it."],
    Accurate: ["Are the recorded results correct?", "Each score is saved with the exact model version that made it."],
    Complete: ["Is all important information present?", "Records missing required facts are refused, and gaps are detected."],
    Consistent: ["Are records kept in the same format?", "One time format and fixed word lists everywhere."],
    Enduring: ["Are records saved safely?", "Records are kept in a database file on disk.",
      "There is no automatic backup, and the online copy is wiped on every update."],
    Available: ["Can the right people access them?", "Administrators and auditors can read and download them here."],
  };

  S.gov_records = function Records({ meta }) {
    const [tick, setTick] = useState(0);
    const q = RQA.useAdmin("/admin/integrity", [tick]);
    const [open, setOpen] = useState(null);
    return html`
      <${RQA.SectionHead} back=${BACK} title=${meta.title} lede="Nine questions about our records. The system checks them live each time you open this page." />
      <${Async} q=${q} what="The record checks">${(r) => {
        const yes = r.principles.filter((p) => p.status === "implemented" && p.checks_passed).length;
        const partly = r.principles.filter((p) => p.status === "partial" && p.checks_passed).length;
        const bad = r.principles.filter((p) => !p.checks_passed).length;
        return html`
          <div class="score-strip">
            <div><span class="big">${yes}</span> <${Status} s="yes" /></div>
            <div><span class="big">${partly}</span> <${Status} s="partly" /></div>
            <div><span class="big">${bad}</span> <${Status} s="problem" /></div>
            <span class="spacer"></span>
            <span class="tiny muted">Checked ${when(r.generated_at)}</span>
            <button class="btn secondary small" onClick=${() => setTick((t) => t + 1)}>Check again</button>
          </div>
          <div class="questions">${r.principles.map((p, i) => {
            const [question, explain, missing] = QUESTIONS[p.principle] || [p.principle, ""];
            const st = !p.checks_passed ? "problem" : p.status === "implemented" ? "yes" : "partly";
            return html`<div key=${p.principle} class=${"question" + (open === p.principle ? " on" : "")}>
              <span class="qn">${i + 1}</span>
              <div class="qbody">
                <h3>${question}</h3>
                <p>${explain}${st === "partly" && missing ? html` <span class="muted">Not fully: ${missing}</span>` : ""}</p>
                <button class="link" onClick=${() => setOpen(open === p.principle ? null : p.principle)} aria-expanded=${open === p.principle}>
                  ${open === p.principle ? "Hide proof" : "See proof"}</button>
                ${open === p.principle && html`<div class="proof">
                  <div class="sub-h">What the system just checked</div>
                  ${p.checks.map((c) => html`<div key=${c.name} class="proof-line"><span class=${c.passed ? "ok-mark" : "bad-mark"}>${c.passed ? "✓" : "✕"}</span>
                    <span><strong>${fmt.title(c.name)}</strong><br /><span class="small muted">${c.detail}</span></span></div>`)}
                  <${More} label="How it is protected"><ul class="small">${p.controls.map((c, j) => html`<li key=${j}>${c}</li>`)}</ul>
                    ${p.limits && html`<p class="small"><strong>Limits:</strong> ${p.limits}</p>`}<//>
                </div>`}
              </div>
              <div class="qstatus"><${Status} s=${st} /></div>
            </div>`;
          })}</div>
          <p class="tiny muted" style=${{ marginTop: "18px" }}>These questions follow the ALCOA+ principles for trustworthy records. This is our own check for a student
            project, not an official certificate or a claim to meet any regulation.</p>`;
      }}<//>`;
  };

  // ================================================================== 4. Our model's journey
  // Eight plain steps built from the ten lifecycle stages the backend reports.
  const STEP_DEFS = [
    { title: "We built our first model", keys: ["baseline"] },
    { title: "We tested it", keys: [], tested: true },
    { title: "We checked for problems", keys: ["monitoring", "issue", "continues"] },
    { title: "We prepared another version", keys: ["recommendation", "candidate"] },
    { title: "We compared the versions", keys: ["evaluation"] },
    { title: "Someone approves the new version", keys: ["decision"] },
    { title: "We start using it", keys: ["promotion"] },
    { title: "We can go back if something goes wrong", keys: ["rollback"] },
  ];

  function stepState(def, by, overview, demo) {
    const st = (k) => (by[k] || {}).state;
    const tm = (overview && overview.test_metrics) || {};
    switch (STEP_DEFS.indexOf(def)) {
      case 0: return [st("baseline") === "done" ? "done" : "not_yet", "Model A reads a README and gives it a score out of 100."];
      case 1: return [tm.classification ? "done" : "not_yet", tm.classification
        ? `On ${fmt.int(tm.n_test)} READMEs it had never seen, it chose Good or Bad correctly ${fmt.pct(tm.classification.accuracy, 0)} of the time. Its scores were off by ${fmt.n(tm.regression && tm.regression.mae, 1)} points on average.`
        : "Test results are not available on this server."];
      case 2: return st("monitoring") === "done" ? ["done", "We check real use regularly for problems."]
        : st("issue") === "simulated" ? ["practice", "We built the health checks and tried them on made-up READMEs. They found the problems we planted. Real-user checks start when enough people use the app."]
        : ["progress", "The health checks are built. They need more real use before they can run."];
      case 3: return st("candidate") === "done" ? ["done", "A new version was trained."]
        : st("candidate") === "partial" ? ["tested", "We rebuilt the model once to prove the process works. No new version was needed yet."]
        : ["not_yet", "No new version has been prepared."];
      case 4: return st("evaluation") === "done" ? [st("candidate") === "done" ? "done" : "tested", "We compared the rebuilt model with Model A on the same test READMEs. They matched."]
        : ["not_yet", "No comparison yet."];
      case 5: return st("decision") === "demo" ? ["demo_done", "In the demo, a person approved versions 1 and 2 with a written reason."]
        : st("decision") === "done" || st("decision") === "partial" ? ["done", "A person made a recorded decision."] : ["not_yet", "Nobody has approved a version yet. Version 1 is waiting."];
      case 6: return st("promotion") === "demo" ? ["demo_done", "In the demo, version 2 was put into use."]
        : st("promotion") === "done" ? ["done", "An approved version is in use."] : ["not_yet", "No version has been officially put into use yet."];
      case 7: return st("rollback") === "demo" ? ["demo_done", "In the demo, we went back from version 2 to version 1, and checked it worked."]
        : st("rollback") === "done" ? ["done", "We went back to an earlier version."]
        : st("rollback") === "partial" ? ["progress", "Someone tried, but it was refused."] : ["not_yet", "We have not needed to go back."];
      default: return ["not_yet", ""];
    }
  }

  S.gov_journey = function Journey({ meta }) {
    const q = RQA.useAdmin("/admin/lifecycle/stages");
    const ov = RQA.useAdmin("/admin/overview");
    const [open, setOpen] = useState(null);
    const demo = ((RQA.useAuth().env) || {}).mode === "demo";
    return html`
      <${RQA.SectionHead} back=${BACK} title=${meta.title} lede="How a model is born, checked, replaced and, if needed, brought back." />
      <div class="legend" style=${{ marginBottom: "18px" }}>
        <span><${Status} s="done" /> really happened</span>
        <span><${Status} s="tested" /> tried out, to prove it works</span>
        <span><${Status} s="demo" /> shown in the demo copy</span>
        <span><${Status} s="not_yet" /></span>
      </div>
      <${Async} q=${q} what="The journey">${(d) => {
        const by = Object.fromEntries(d.stages.map((s) => [s.key, s]));
        return html`<ol class="journey">${STEP_DEFS.map((def, i) => {
          const [state, sentence] = stepState(def, by, ov.data, demo);
          const extra = !demo && i >= 5 && state === "not_yet";
          const evs = def.keys.flatMap((k) => (by[k] || {}).events || []);
          return html`<li key=${i} class=${"j-step " + state + (open === i ? " on" : "")}>
            <span class="j-dot">${i + 1}</span>
            <div class="j-body">
              <div class="j-top"><h3>${def.title}</h3><span><${Status} s=${state} />${extra ? html` <${Status} s="demo" />` : ""}</span></div>
              <p>${sentence}</p>
              <button class="link" onClick=${() => setOpen(open === i ? null : i)} aria-expanded=${open === i}>${open === i ? "Hide" : "See what happened"}</button>
              ${open === i && html`<div class="proof">
                ${evs.length ? html`${evs.map((e) => html`<div class="proof-line" key=${e.event_id}><${Outcome} o=${e.outcome} />
                    <span><strong>${RQA.eventName(e.event_type)}</strong> · <span class="small muted">${when(e.created_at)} · ${e.actor}</span><br /><span class="small">${e.action}</span></span></div>`)}`
                  : html`<p class="small muted" style=${{ margin: 0 }}>${i === 1 ? "See section 03, Models we tried, for the full test results."
                      : state === "practice" ? "See section 06, Is our model working properly?, for the practice test."
                      : extra ? "Nothing recorded yet. Double-click phase3/scripts/rollback_demo.command to see this step in the demo copy." : "Nothing recorded yet."}</p>`}
                <${More}>${def.keys.map((k) => by[k] && html`<p class="small" key=${k}><strong>${by[k].title}:</strong> ${by[k].summary}</p>`)}<//>
              </div>`}
            </div>
          </li>`;
        })}</ol>`;
      }}<//>`;
  };
})();
