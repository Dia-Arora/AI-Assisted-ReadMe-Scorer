/* Admin Dashboard sections 6-8:
     6  Audit log     (GET /admin/audit, /admin/integrity, /admin/export/audit)
     7  Traceability  (GET /admin/predictions, /admin/export/predictions, POST /predict)
     8  Governance    (GET /admin/integrity, /admin/governance-docs)
   Everything is read live from the local backend; nothing is mocked. */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useEffect, useMemo, useRef } = React;
  const S = (RQA.AdminSections = RQA.AdminSections || {});
  const { Stats, Async, More, Status, Outcome, Empty, Table, KV, Markdown, Cite, Source, when } = RQA;
  const Head = RQA.Head;

  // Shared helper: public GET that re-runs when `tick` changes (also used by section 2).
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

  // ================================================================== 6. Audit log
  const isSimulatedEvent = (e) => e.event_type === "retrain_trigger_simulated" || /synthetic|"experiment:/.test(JSON.stringify(e.details || {}));

  S.audit = function AuditLog({ meta }) {
    const auth = RQA.useAuth();
    const [tab, setTab] = useState("all");
    const [tick, setTick] = useState(0);
    const audit = RQA.useAdmin("/admin/audit?limit=1000", [tick]);
    const [q, setQ] = useState("");
    const [kind, setKind] = useState("");
    const [result, setResult] = useState("");
    const [open, setOpen] = useState(null);
    const [check, setCheck] = useState(null);
    const [msg, setMsg] = useState(null);

    async function verifyChain() {
      setCheck({ busy: true });
      try {
        const r = await RQA.api("/admin/integrity", { headers: { "X-Admin-Token": auth.token } });
        setCheck({ r });
      } catch (e) { setCheck({ err: e.message }); }
    }

    async function download(format) {
      setMsg(null);
      try {
        await RQA.download(`/admin/export/audit?format=${format}`, auth.token, `readme_quality_audit.${format}`);
        setMsg({ ok: true, t: `Exported audit log (${format.toUpperCase()}). This download was logged below.` });
        setTick((t) => t + 1);
      } catch (e) { setMsg({ ok: false, t: e.message }); }
    }

    const events = (audit.data && audit.data.events) || [];
    const kinds = useMemo(() => [...new Set(events.map((e) => e.event_type))], [audit.data]);
    const shown = events.filter((e) =>
      (tab !== "changes" || ["rollback", "promotion", "approval", "rejection", "deployment"].includes(e.event_type))
      && (!kind || e.event_type === kind)
      && (!result || e.outcome === result)
      && (!q || [RQA.eventName(e.event_type), e.action, e.actor, e.reason, e.model_version].join(" ").toLowerCase().includes(q.toLowerCase()))
    );

    const topLinks = [
      { label: "audit.py", href: RQA.repoUrl("phase3/core/audit.py") },
      { label: "integrity.py", href: RQA.repoUrl("phase3/core/integrity.py") },
      { label: "Audit & ALCOA+ Report", href: RQA.repoUrl("phase3/docs/ROLLBACK_AND_ALCOA_REPORT.md") },
    ];

    return html`
      <${Head} meta=${meta}
        built="Append-only SQLite audit log protected by SQL triggers and a SHA-256 hash chain, with live tamper verification and audited CSV/JSON exports."
        links=${topLinks} />

      <${Async} q=${audit} what="Audit summary">${(d) => {
        const ev = d.events || [];
        const people = new Set(ev.filter((e) => e.actor_type === "user").map((e) => e.actor));
        const changes = ev.filter((e) => ["rollback", "promotion", "approval", "rejection", "deployment"].includes(e.event_type));
        return html`<${Stats} items=${[
          { k: "Total actions", v: fmt.int(ev.length), cite: html`<${Cite} local=${true} label="phase3.db" />` },
          { k: "Model changes", v: fmt.int(changes.length), n: "start-ups, approvals, rollbacks" },
          { k: "Blocked / Refused", v: fmt.int(ev.filter((e) => ["denied", "rejected"].includes(e.outcome)).length) },
          { k: "Named people", v: fmt.int(people.size) },
          { k: "Latest action", v: when((ev[0] || {}).created_at), small: true },
        ]} />`;
      }}<//>

      <div class="toolbar">
        <button class="btn primary small" onClick=${verifyChain} disabled=${check && check.busy}>
          ${check && check.busy ? "Verifying hash chain…" : "Verify records are untouched"}
        </button>
        <button class="btn secondary small" onClick=${() => download("csv")}>Export CSV</button>
        <button class="btn secondary small" onClick=${() => download("json")}>Export JSON</button>
        <button class="btn quiet small" onClick=${() => setTick((t) => t + 1)}>Refresh</button>
      </div>

      ${check && check.r && html`<div class=${"notice " + (check.r.audit_chain.ok ? "ok" : "error")} style=${{ marginBottom: "14px" }} role="status">
        ${check.r.audit_chain.ok
          ? html`<strong>Hash chain valid — untouched.</strong> Checked ${check.r.audit_chain.chained_events} protected record(s); every SHA-256 link matches and no sequence gaps exist.`
          : html`<strong>Tampering or gap detected:</strong> ${(check.r.audit_chain.problems || []).join("; ")}`}
        ${check.r.audit_chain.legacy_events ? html` <span class="tiny muted">(${check.r.audit_chain.legacy_events} older pre-chain rows excluded.)</span>` : ""}
      </div>`}
      ${check && check.err && html`<div class="notice error" style=${{ marginBottom: "14px" }}>${check.err}</div>`}
      ${msg && html`<div class=${"notice " + (msg.ok ? "ok" : "error")} style=${{ marginBottom: "14px" }}>${msg.t}</div>`}

      <div class="input-tabs" style=${{ marginTop: "6px" }}>
        <button class=${tab === "all" ? "on" : ""} onClick=${() => setTab("all")}>All actions (${fmt.int(events.length)})</button>
        <button class=${tab === "changes" ? "on" : ""} onClick=${() => setTab("changes")}>Model changes only</button>
      </div>

      <div class="filters">
        <input type="search" placeholder="Search what happened, who, model version, reason…" value=${q} onInput=${(e) => setQ(e.target.value)} aria-label="Search audit log" />
        <select value=${kind} onChange=${(e) => setKind(e.target.value)} aria-label="Action type">
          <option value="">All action types</option>
          ${kinds.map((k) => html`<option key=${k} value=${k}>${RQA.eventName(k)}</option>`)}
        </select>
        <select value=${result} onChange=${(e) => setResult(e.target.value)} aria-label="Result">
          <option value="">Any result</option>
          ${Object.entries(RQA.OUTCOME_WORDS).map(([k, [, l]]) => html`<option key=${k} value=${k}>${l}</option>`)}
        </select>
      </div>

      <${Async} q=${audit} what="Audit log">${() => shown.length === 0 ? html`<${Empty} title="No matching records">Try clearing your filters.<//>` : html`
        <div class="event-list">
          <div class="event-row head"><span>What happened</span><span>Who</span><span>When</span><span>Result</span></div>
          ${shown.slice(0, 200).map((e) => html`<${React.Fragment} key=${e.event_id}>
            <button class=${"event-row" + (open === e.event_id ? " on" : "")} onClick=${() => setOpen(open === e.event_id ? null : e.event_id)} aria-expanded=${open === e.event_id}>
              <span><strong>${RQA.eventName(e.event_type)}</strong>${e.model_version ? html` <span class="tiny muted">· ${e.model_version}</span>` : ""}${isSimulatedEvent(e) ? html` <${Source} kind="simulated" />` : ""}</span>
              <span>${e.actor}</span>
              <span class="small muted">${when(e.created_at)}</span>
              <span><${Outcome} o=${e.outcome} /></span>
            </button>
            ${open === e.event_id && html`<div class="event-detail">
              <p style=${{ fontSize: "15px", color: "var(--ink)", marginTop: 0 }}>${e.action || "Legacy record (details below)."}</p>
              <${KV} items=${[
                e.reason && ["Reason", e.reason],
                ["Who", e.actor + (e.actor_type === "system" ? " (system)" : e.actor_type === "user" ? " (person)" : "")],
                e.model_version && ["Model version", e.model_version],
                ["When", when(e.created_at)],
                ["Record #", e.seq != null ? "#" + e.seq : "Legacy (pre-chain)"],
                e.record_hash && ["SHA-256 hash", html`<code class="tiny">${fmt.short(e.record_hash, 24)}</code>`],
              ]} />
              <${More} label="More details (raw JSON)"><pre>${JSON.stringify(e, null, 2)}</pre><//>
            </div>`}<//>`)}
        </div>
        <p class="tiny muted" style=${{ marginTop: "8px" }}>${shown.length > 200 ? `Showing newest 200 of ${shown.length}.` : `${shown.length} record(s).`} Click any row to inspect full details.</p>`}<//>`;
  };

  // ================================================================== 7. Traceability
  S.traceability = function Traceability({ meta }) {
    const auth = RQA.useAuth();
    const [tick, setTick] = useState(0);
    const preds = RQA.useAdmin("/admin/predictions?limit=300", [tick]);
    const [find, setFind] = useState("");
    const [text, setText] = useState("");
    const [mine, setMine] = useState(null);
    const [busy, setBusy] = useState(false);
    const [err, setErr] = useState(null);
    const [msg, setMsg] = useState(null);
    const fileRef = useRef(null);

    async function sha256(t) {
      const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t));
      return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
    }

    async function scoreAndTrace() {
      setBusy(true); setErr(null); setMine(null);
      try {
        const r = await fetch(RQA.API_BASE + "/predict", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        const body = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error((body.error && body.error.message) || "Request failed (HTTP " + r.status + ")");
        const id = r.headers.get("X-Prediction-ID");
        const hash = window.crypto && crypto.subtle ? await sha256(text) : null;
        setMine({ id, hash, score: body.score, status: body.status });
        setFind(id || hash || "");
        setTick((t) => t + 1);
      } catch (e) { setErr(e.message); } finally { setBusy(false); }
    }

    async function download(format) {
      setMsg(null);
      try {
        await RQA.download(`/admin/export/predictions?format=${format}`, auth.token, `readme_quality_predictions.${format}`);
        setMsg(`Exported predictions (${format.toUpperCase()}). Logged in 6. Audit log.`);
      } catch (e) { setMsg(e.message); }
    }

    const f = find.trim().toLowerCase();
    const topLinks = [
      { label: "prediction_logger.py", href: RQA.repoUrl("phase3/core/prediction_logger.py") },
      { label: "Swagger /docs", href: "/docs", tag: "local" },
      { label: "Audit log", href: "#/admin/audit" },
    ];

    return html`
      <${Head} meta=${meta}
        built="Every prediction gets a unique X-Prediction-ID, SHA-256 input fingerprint, UTC timestamp, model version, and git commit — without saving raw README text."
        links=${topLinks} />

      <div class="try">
        <div class="side-head">
          <strong>Live Demo: Score a README and verify its trace record</strong>
          <span>
            <button class="link small" onClick=${() => setText(RQA.SAMPLE_README)}>Use an example</button> ·
            <button class="link small" onClick=${() => fileRef.current && fileRef.current.click()}>Upload file</button>
          </span>
          <input ref=${fileRef} type="file" accept=".md,.txt,.markdown,.rst,text/plain" style=${{ display: "none" }}
            onChange=${(e) => e.target.files[0] && e.target.files[0].text().then(setText)} />
        </div>
        <textarea class="code" style=${{ minHeight: "88px" }} value=${text} onChange=${(e) => setText(e.target.value)} placeholder="Paste a README or click Use an example…"></textarea>
        <div class="toolbar" style=${{ marginTop: "10px", marginBottom: 0 }}>
          <button class="btn primary small" onClick=${scoreAndTrace} disabled=${busy || !text.trim()}>${busy ? "Scoring…" : "Score & trace now"}</button>
          <span class="tiny muted">Calls <code>POST /predict</code> locally. Your browser re-computes SHA-256 to prove it matches the database record.</span>
        </div>
        ${err && html`<div class="notice error" style=${{ marginTop: "10px" }}>${err}</div>`}
        ${mine && html`<div class="notice ok" style=${{ marginTop: "10px" }}>
          <strong>Score ${fmt.n(mine.score, 1)} (${fmt.title(mine.status)}).</strong>
          {" "}Prediction ID: <code>${mine.id}</code> · Browser SHA-256: <code>${fmt.short(mine.hash, 16)}</code>.
          Matching row highlighted below.
        </div>`}
      </div>

      <div class="toolbar" style=${{ marginTop: "18px" }}>
        <input type="search" style=${{ flex: 1, minWidth: "240px" }} placeholder="Filter by prediction ID, SHA-256 fingerprint, or model version…" value=${find} onInput=${(e) => setFind(e.target.value)} aria-label="Filter predictions" />
        ${find && html`<button class="btn quiet small" onClick=${() => setFind("")}>Clear</button>`}
        <button class="btn secondary small" onClick=${() => download("csv")}>Export CSV</button>
        <button class="btn secondary small" onClick=${() => download("json")}>Export JSON</button>
      </div>
      ${msg && html`<div class="notice" style=${{ marginBottom: "12px" }}>${msg}</div>`}

      <${Async} q=${preds} what="Prediction trace records">${(d) => {
        const rows = d.predictions.filter((r) => !f || [r.prediction_id, r.input_sha256, r.model_version, r.code_version].join(" ").toLowerCase().includes(f));
        return html`
          <${Table} max=${100} columns=${[
            { label: "Prediction ID", render: (r) => html`<code class="tiny" title=${r.prediction_id}>${fmt.short(r.prediction_id, 13)}</code>` },
            { label: "Input fingerprint (SHA-256)", render: (r) => html`<code class="tiny" title=${r.input_sha256}>${fmt.short(r.input_sha256, 14)}</code>` },
            { label: "Timestamp", render: (r) => html`<span class="small">${when(r.created_at)}</span>` },
            { label: "Model version", render: (r) => html`<span class="tiny">${r.model_version || "–"}</span>` },
            { label: "Result", render: (r) => (r.request_status === "success" ? html`<strong>${fmt.n(r.score, 1)}</strong> ${fmt.title(r.status_label)}` : html`<${Status} s="no">${fmt.title(r.request_status)}<//>`) },
          ]} rows=${rows} rowClass=${(r) => (mine && r.prediction_id === mine.id ? "trace-hl" : "")} empty=${f ? "No matching trace record." : "No predictions recorded yet."} />
          <p class="tiny muted" style=${{ marginTop: "8px" }}>
            ${f ? `${rows.length} matching of ` : ""}${fmt.int(d.total)} total record(s) (newest 300 shown). Raw README text is never stored.
            ${" "}<${Cite} local=${true} label="GET /admin/predictions" />
          </p>`;
      }}<//>`;
  };

  // ================================================================== 8. Governance (ALCOA+)
  const ALCOA_PLAIN = {
    Attributable: ["Who did it?", "Every action names a person (via token) or system process.", "Uses access tokens rather than personal SSO accounts."],
    Legible: ["Easy to read?", "Every record stores a plain-English summary alongside structured fields.", ""],
    Contemporaneous: ["Timestamped immediately?", "Server writes UTC timestamps automatically at the exact moment of the event.", ""],
    Original: ["Protected from editing?", "SQL triggers block edits/deletes and SHA-256 hashes detect tampering.", "Someone with direct OS file access could still replace the local SQLite file."],
    Accurate: ["Results match the model?", "Every score stores the exact model version and git commit that created it.", ""],
    Complete: ["All required fields present?", "Missing required fields are rejected and sequence gaps are flagged.", ""],
    Consistent: ["Uniform format?", "Single UTC timestamp format and strict allowed lists for events and outcomes.", ""],
    Enduring: ["Stored durably?", "Persisted in local SQLite database with WAL mode.", "No automated off-site cloud backup yet."],
    Available: ["Accessible to reviewers?", "Admins and auditors can inspect and export records in CSV or JSON.", ""],
  };

  S.governance = function Governance({ meta }) {
    const [tick, setTick] = useState(0);
    const q = RQA.useAdmin("/admin/integrity", [tick]);
    const docs = RQA.useAdmin("/admin/governance-docs");
    const [open, setOpen] = useState(null);

    const topLinks = [
      { label: "integrity.py", href: RQA.repoUrl("phase3/core/integrity.py") },
      { label: "MODEL_CARD.md", href: RQA.repoUrl("phase3/governance/MODEL_CARD.md") },
      { label: "GOVERNANCE.md", href: RQA.repoUrl("phase3/governance/GOVERNANCE.md") },
      { label: "ALCOA+ Report", href: RQA.repoUrl("phase3/docs/ROLLBACK_AND_ALCOA_REPORT.md") },
    ];

    return html`
      <${Head} meta=${meta}
        built="9 live ALCOA+ data-integrity checks run directly on the database, plus our Model Card and written governance rules."
        links=${topLinks} />

      <${Async} q=${q} what="ALCOA+ checklist">${(r) => {
        const passedN = r.principles.filter((p) => p.checks_passed).length;
        const badN = r.principles.filter((p) => !p.checks_passed).length;
        return html`
          <div class="score-strip">
            <div><span class="big">${passedN}/${r.principles.length}</span> <${Status} s="done">Verified<//></div>
            ${badN > 0 && html`<div><span class="big">${badN}</span> <${Status} s="problem" /></div>`}
            <span class="spacer"></span>
            <span class="tiny muted">Checked ${when(r.generated_at)}</span>
            <button class="btn primary small" onClick=${() => setTick((t) => t + 1)}>Re-check now</button>
          </div>

          <div class="questions">${r.principles.map((p, i) => {
            const [qTitle, explain] = ALCOA_PLAIN[p.principle] || [p.principle, ""];
            const st = p.checks_passed ? "done" : "problem";
            const isOpen = open === p.principle;
            return html`<div key=${p.principle} class=${"question" + (isOpen ? " on" : "")}>
              <span class="qn">${i + 1}</span>
              <div class="qbody">
                <h3><strong>${p.principle}</strong> — ${qTitle}</h3>
                <p class="small">${explain}</p>
                <button class="link small" onClick=${() => setOpen(isOpen ? null : p.principle)} aria-expanded=${isOpen}>
                  ${isOpen ? "Hide evidence" : `Inspect evidence (${p.checks.length} check${p.checks.length === 1 ? "" : "s"})`}
                </button>
                ${isOpen && html`<div class="proof">
                  <div class="sub-h">Automated checks <${Cite} file="phase3/core/integrity.py" label="integrity.py" /></div>
                  ${p.checks.map((c) => html`<div key=${c.name} class="proof-line">
                    <span class=${c.passed ? "ok-mark" : "bad-mark"}>${c.passed ? "✓" : "✕"}</span>
                    <span><strong>${fmt.title(c.name)}</strong><br /><span class="small muted">${c.detail}</span></span>
                  </div>`)}
                  <${More} label="More details: controls & notes">
                    <ul class="small">${(p.controls || []).map((c, j) => html`<li key=${j}>${c}</li>`)}</ul>
                    ${p.limits && html`<p class="small"><strong>Note:</strong> ${p.limits}</p>`}
                  <//>
                </div>`}
              </div>
              <div class="qstatus"><${Status} s=${st}>${st === "done" ? "Done" : "Problem"}<//></div>
            </div>`;
          })}</div>

          <p class="tiny muted" style=${{ marginTop: "14px" }}><${Cite} local=${true} label="GET /admin/integrity" /></p>`;
      }}<//>

      <${More} label="More details: Model Card & Governance Rules">
        <${GovDocs} q=${docs} />
      <//>`;
  };

  function GovDocs({ q }) {
    const [tab, setTab] = useState("card");
    return html`<${Async} q=${q} what="Governance documents">${(d) => html`
      <div class="input-tabs">
        <button class=${tab === "card" ? "on" : ""} onClick=${() => setTab("card")}>Model Card</button>
        <button class=${tab === "gov" ? "on" : ""} onClick=${() => setTab("gov")}>Governance Rules</button>
      </div>
      <div class="grid-2">${Object.entries((tab === "card" ? d.model_card : d.governance) || {}).map(([h, t]) =>
        html`<div key=${h}><div class="sub-h">${h}</div><${Markdown} text=${t} /></div>`)}</div>`}<//>`;
  }
})();
