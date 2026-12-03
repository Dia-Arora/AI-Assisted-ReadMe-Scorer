/* Shared presentation components (tags, panels, tables, charts, states, markdown). */
(function () {
  const RQA = window.RQA;
  const { html, fmt } = RQA;
  const { useState, useEffect } = React;

  // Source/environment badge pills intentionally hidden for a clean, uncluttered interface.
  RQA.Source = function Source() { return null; };
  RQA.SourceLegend = function SourceLegend() { return null; };

  // GitHub file URL helper (only pass paths tracked on origin/main).
  RQA.GITHUB_BASE = "https://github.com/Dia-Arora/AI-Assisted-ReadMe-Scorer";
  RQA.repoUrl = function repoUrl(path) {
    const clean = String(path || "").replace(/^\/+/, "");
    return RQA.GITHUB_BASE + "/blob/main/" + clean;
  };

  // Small source/citation chip placed beside numbers, tables, charts and results.
  RQA.Cite = function Cite({ file, href, label, local, title }) {
    const text = label || file || href;
    if (!text) return null;
    if (local) {
      return html`<span class="cite local-cite" title=${title || "Local file on this computer"}>Source: <code>${text}</code></span>`;
    }
    const url = href || (file ? RQA.repoUrl(file) : null);
    if (!url) return html`<span class="cite">${text}</span>`;
    const external = /^https?:\/\//.test(url);
    return html`<a class="cite" href=${url} target="_blank" rel="noopener" title=${title || "Open source: " + text}>Source: ${text} ↗</a>`;
  };

  // Compact row of real links (dashboards, APIs, workflows, project files).
  RQA.LinkBar = function LinkBar({ items }) {
    const list = (items || []).filter((x) => x && x.href);
    if (!list.length) return null;
    return html`<div class="link-bar">${list.map((it, i) => {
      const internal = String(it.href).startsWith("#");
      return html`<a key=${i} class=${"qlink" + (it.primary ? " primary" : "")} href=${it.href}
        target=${internal ? undefined : "_blank"} rel=${internal ? undefined : "noopener"} title=${it.title || ""}>
        <span>${it.label}</span>
        ${!internal && html`<span class="arr" aria-hidden="true">↗</span>`}
      </a>`;
    })}</div>`;
  };

  RQA.Pill = function Pill({ kind, children, title }) {
    return html`<span class=${"pill " + (kind || "")} title=${title || ""}>${children}</span>`;
  };

  RQA.Panel = function Panel({ title, sub, source, tools, children, flush, foot, id }) {
    return html`
      <section class="panel" id=${id}>
        ${(title || source || tools) && html`
          <div class="panel-head">
            <div class="titles">${title && html`<h3>${title}</h3>`}${sub && html`<div class="sub">${sub}</div>`}</div>
            <div class="tools">${tools}${source && (Array.isArray(source) ? source : [source]).map((s) => html`<${RQA.Source} key=${s} kind=${s} />`)}</div>
          </div>`}
        <div class=${"panel-body" + (flush ? " flush" : "")}>${children}</div>
        ${foot && html`<div class="panel-foot">${foot}</div>`}
      </section>`;
  };

  RQA.Stats = function Stats({ items }) {
    return html`<div class="stats">${items.filter(Boolean).map((s, i) => html`
      <div class="stat" key=${i}>
        <div class="k">${s.k}</div>
        <div class=${"v" + (s.small ? " sm" : "")}>${s.v}</div>
        ${s.n && html`<div class="n">${s.n}</div>`}
        ${s.cite && html`<div class="stat-cite">${s.cite}</div>`}
      </div>`)}</div>`;
  };

  RQA.KV = function KV({ items }) {
    return html`<dl class="kv">${items.filter(Boolean).map(([k, v], i) => html`<${React.Fragment} key=${i}><dt>${k}</dt><dd>${v}</dd><//>`)}</dl>`;
  };

  // columns: [{key, label, right, render(row), strong}]
  RQA.Table = function Table({ columns, rows, empty, rowClass, onRow, max }) {
    if (!rows || rows.length === 0) return html`<${RQA.Empty} title="Nothing to show">${empty || "No records."}<//>`;
    const shown = max ? rows.slice(0, max) : rows;
    return html`
      <div class="table-wrap"><table class="data">
        <thead><tr>${columns.map((c) => html`<th key=${c.key || c.label} class=${c.right ? "r" : ""}>${c.label}</th>`)}</tr></thead>
        <tbody>${shown.map((r, i) => html`
          <tr key=${r.key || r.event_id || r.prediction_id || i} class=${[(rowClass && rowClass(r)) || "", onRow ? "clickable" : ""].join(" ")}
            onClick=${onRow ? () => onRow(r) : undefined}>
            ${columns.map((c) => html`<td key=${c.key || c.label} class=${(c.right ? "r " : "") + (c.strong ? "strong" : "")}>
              ${c.render ? c.render(r) : (r[c.key] == null || r[c.key] === "" ? "–" : String(r[c.key]))}</td>`)}
          </tr>`)}</tbody>
      </table></div>
      ${max && rows.length > max && html`<p class="tiny muted" style=${{ padding: "8px 12px", margin: 0 }}>Showing ${max} of ${rows.length}.</p>`}`;
  };

  // ------------------------------------------------------------------ states
  RQA.Loading = function Loading({ label }) {
    return html`<div class="loading-line" role="status"><span class="spinner dark"></span>${label || "Loading…"}</div>`;
  };
  RQA.Empty = function Empty({ title, children }) {
    return html`<div class="state"><span class="title">${title || "Nothing recorded yet"}</span>${children}</div>`;
  };
  RQA.ErrorState = function ErrorState({ error, what }) {
    const e = error || {};
    const msg = e.status === 503 && e.code === "admin_disabled"
      ? "Administration is disabled on this server (no admin or auditor tokens configured)."
      : e.message || String(error);
    return html`<div class="notice error" role="alert"><strong>${what ? what + " is unavailable." : "Unavailable."}</strong> ${msg}</div>`;
  };
  // Standard wrapper for a useAdmin() result.
  RQA.Async = function Async({ q, what, children }) {
    if (q.loading && !q.data) return html`<${RQA.Loading} />`;
    if (q.error) return html`<${RQA.ErrorState} error=${q.error} what=${what} />`;
    if (!q.data) return null;
    return children(q.data);
  };

  // ------------------------------------------------------------------ charts (plain SVG/CSS)
  // items: [{label, value, hl, alt, note}] ; horizontal bars on one scale.
  RQA.Bars = function Bars({ items, max, digits = 3, unit = "" }) {
    const vals = items.map((i) => Math.abs(Number(i.value) || 0));
    const m = max || Math.max(...vals, 1e-9);
    return html`<div class="bars">${items.map((it, i) => html`
      <div class="bar-row" key=${i} title=${it.note || ""}>
        <span class="lab">${it.label}</span>
        <span class="track"><span class=${"val" + (it.hl ? " hl" : it.alt ? " alt" : it.neg ? " neg" : "")}
          style=${{ width: Math.max(0.5, (Math.abs(Number(it.value) || 0) / m) * 100) + "%", display: "block" }}></span></span>
        <span class="v">${it.value == null ? "–" : fmt.n(it.value, digits) + unit}</span>
      </div>`)}</div>`;
  };

  // Two values per row on a shared axis (e.g. estimated vs simulated F1).
  RQA.DotCompare = function DotCompare({ rows, min = 0, max = 1, a, b, digits = 2 }) {
    const pos = (v) => ((Number(v) - min) / (max - min)) * 100;
    return html`<div>
      <div class="legend" style=${{ marginBottom: "10px" }}>
        <span><i style=${{ background: "var(--burgundy)", borderRadius: "50%" }}></i>${a}</span>
        <span><i style=${{ border: "2px solid var(--tiffany-deep)", borderRadius: "50%" }}></i>${b}</span>
      </div>
      <div class="dots">${rows.map((r, i) => {
        const va = r.a, vb = r.b;
        const lo = Math.min(pos(va ?? 0), pos(vb ?? 0)), hi = Math.max(pos(va ?? 0), pos(vb ?? 0));
        return html`<div class="dot-row" key=${i}>
          <span class="small">${r.label}</span>
          <span class="dot-track">
            ${va != null && vb != null && html`<span class="link-line" style=${{ left: lo + "%", width: hi - lo + "%" }}></span>`}
            ${vb != null && html`<span class="d b" style=${{ left: pos(vb) + "%" }} title=${b + ": " + fmt.n(vb, digits)}></span>`}
            ${va != null && html`<span class="d a" style=${{ left: pos(va) + "%" }} title=${a + ": " + fmt.n(va, digits)}></span>`}
          </span>
          <span class="tiny muted num">${fmt.n(va, digits)} vs ${fmt.n(vb, digits)}</span>
        </div>`;
      })}</div>
    </div>`;
  };

  // Image served by GET /admin/figures/<group>/<name> (needs the token, so fetched as a blob).
  RQA.Figure = function Figure({ name, caption }) {
    const auth = RQA.useAuth();
    const [src, setSrc] = useState(null);
    const [err, setErr] = useState(null);
    useEffect(() => {
      let url = null, alive = true;
      RQA.api("/admin/figures/" + name, { headers: { "X-Admin-Token": auth.token } })
        .then((res) => res.blob()).then((b) => { if (alive) { url = URL.createObjectURL(b); setSrc(url); } })
        .catch((e) => alive && setErr(e.message));
      return () => { alive = false; if (url) URL.revokeObjectURL(url); };
    }, [name]);
    return html`<figure class="fig">
      ${src ? html`<img src=${src} alt=${caption || name} loading="lazy" />` : html`<div class="ph">${err ? "Figure unavailable" : "Loading figure…"}</div>`}
      <figcaption>${caption || name.split("/").pop()} <span class="muted">· ${name}</span></figcaption>
    </figure>`;
  };

  RQA.Raw = function Raw({ data, label }) {
    return html`<details class="raw"><summary>${label || "Show the raw record"}</summary><pre>${JSON.stringify(data, null, 2)}</pre></details>`;
  };

  // ------------------------------------------------------------------ minimal markdown
  // Enough for the project's own reports: headings, paragraphs, lists, tables, bold,
  // italic, inline code and links. Built as React elements (no innerHTML).
  function inline(text, keyBase) {
    const out = [];
    const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|\*[^*\s][^*]*\*)/g;
    let last = 0, m, k = 0;
    const s = String(text);
    while ((m = re.exec(s))) {
      if (m.index > last) out.push(s.slice(last, m.index));
      const t = m[0];
      if (t.startsWith("**")) out.push(html`<strong key=${keyBase + k++}>${t.slice(2, -2)}</strong>`);
      else if (t.startsWith("`")) out.push(html`<code key=${keyBase + k++}>${t.slice(1, -1)}</code>`);
      else if (t.startsWith("[")) {
        const mm = /\[([^\]]+)\]\(([^)]+)\)/.exec(t);
        const href = mm[2];
        if (/^https?:\/\//.test(href)) out.push(html`<a key=${keyBase + k++} href=${href} target="_blank" rel="noopener">${mm[1]}</a>`);
        else out.push(html`<span key=${keyBase + k++}>${mm[1]} <code>${href}</code></span>`);
      } else out.push(html`<em key=${keyBase + k++}>${t.slice(1, -1)}</em>`);
      last = m.index + t.length;
    }
    if (last < s.length) out.push(s.slice(last));
    return out;
  }
  RQA.inline = inline;
  RQA.Markdown = function Markdown({ text }) {
    if (!text) return null;
    const lines = String(text).split("\n");
    const blocks = [];
    let i = 0;
    while (i < lines.length) {
      const l = lines[i];
      if (!l.trim()) { i++; continue; }
      if (/^\|/.test(l)) {
        const rows = [];
        while (i < lines.length && /^\|/.test(lines[i])) { rows.push(lines[i]); i++; }
        const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        const head = cells(rows[0]);
        const body = rows.slice(2).map(cells);
        blocks.push(html`<div class="table-wrap" key=${i}><table><thead><tr>${head.map((h, j) => html`<th key=${j}>${inline(h, "h" + j)}</th>`)}</tr></thead>
          <tbody>${body.map((r, j) => html`<tr key=${j}>${r.map((c, x) => html`<td key=${x}>${inline(c, "c" + x)}</td>`)}</tr>`)}</tbody></table></div>`);
        continue;
      }
      if (/^#{1,6}\s/.test(l)) { blocks.push(html`<h4 key=${i}>${inline(l.replace(/^#+\s/, ""), "t")}</h4>`); i++; continue; }
      if (/^\s*([-*]|\d+\.)\s/.test(l)) {
        const ordered = /^\s*\d+\./.test(l);
        const items = [];
        while (i < lines.length && /^\s*([-*]|\d+\.)\s|^\s{2,}\S/.test(lines[i]) && lines[i].trim()) {
          if (/^\s*([-*]|\d+\.)\s/.test(lines[i])) items.push(lines[i].replace(/^\s*([-*]|\d+\.)\s/, ""));
          else items[items.length - 1] += " " + lines[i].trim();
          i++;
        }
        const li = items.map((t, j) => html`<li key=${j}>${inline(t, "l" + j)}</li>`);
        blocks.push(ordered ? html`<ol key=${i}>${li}</ol>` : html`<ul key=${i}>${li}</ul>`);
        continue;
      }
      if (/^>/.test(l)) {
        const q = [];
        while (i < lines.length && /^>/.test(lines[i])) { q.push(lines[i].replace(/^>\s?/, "")); i++; }
        blocks.push(html`<div class="notice" key=${i}><${RQA.Markdown} text=${q.join("\n")} /></div>`);
        continue;
      }
      if (/^```/.test(l)) {
        const code = []; i++;
        while (i < lines.length && !/^```/.test(lines[i])) { code.push(lines[i]); i++; }
        i++;
        blocks.push(html`<pre key=${i}>${code.join("\n")}</pre>`);
        continue;
      }
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^(\||#|>|```|\s*([-*]|\d+\.)\s)/.test(lines[i])) { para.push(lines[i].trim()); i++; }
      blocks.push(html`<p key=${i}>${inline(para.join(" "), "p")}</p>`);
    }
    return html`<div class="md">${blocks}</div>`;
  };

  RQA.statusPill = function statusPill(s) {
    const map = { approved: "good", success: "good", implemented: "good", completed: "good", validated: "good", done: "good", true: "good",
      rejected: "bad", denied: "bad", failed: "bad", error: "bad", false: "bad",
      not_approved: "warn", pending: "warn", partial: "warn", dry_run: "", insufficient_data: "warn", pending_review: "warn" };
    const label = { true: "yes", false: "no" }[String(s)] || fmt.words(String(s));
    return html`<${RQA.Pill} kind=${map[String(s)] || ""}>${label}<//>`;
  };

  // ------------------------------------------------------------------ plain-English helpers
  // Technical details stay available, one click away.
  RQA.More = function More({ label, children }) {
    return html`<details class="more"><summary>${label || "More details"}</summary><div class="more-body">${children}</div></details>`;
  };

  // Clean status indicators without partial/pending/simulated/demo clutter.
  const STATUS = {
    done: ["good", "Done"], yes: ["good", "Yes"], working: ["good", "Working"], same: ["good", "Same result"],
    handled: ["good", "Handled"], verified: ["good", "Verified"], active: ["good", "Active"],
    match: ["good", "MATCH"], mismatch: ["bad", "MISMATCH"],
    no: ["none", "No"],
    problem: ["bad", "Problem"], down: ["bad", "Down"], different: ["bad", "Different"],
  };
  RQA.Status = function Status({ s, children, title }) {
    if (!children && ["partial", "partly", "pending", "waiting", "progress", "not_yet", "practice", "tested", "demo", "demo_done"].includes(s)) {
      return null;
    }
    const [k, label] = STATUS[s] || ["good", children || s];
    return html`<span class=${"status " + k} title=${title || ""}>${children || label}</span>`;
  };

  RQA.EVENT_NAMES = {
    deployment: "The app started using a model",
    approval: "A model version was approved",
    rejection: "A model version was rejected",
    promotion: "A model version was put into use",
    rollback: "Went back to an earlier version",
    admin_access_denied: "Someone without permission was stopped",
    data_export: "Records were downloaded",
    feedback_added: "Someone sent feedback",
    feedback_validated: "Feedback was checked by a person",
    monitoring_run: "We checked the model's health",
    retrain_trigger_evaluated: "We checked if the model needs retraining",
    retrain_trigger_simulated: "Simulated check: does the model need retraining?",
    reproducibility_check: "Reproducibility check (Run A vs Run B)",
    training_run: "A model was trained",
    candidate_created: "A new version was prepared",
    evaluation: "Two model versions were compared",
  };
  RQA.eventName = (t) => RQA.EVENT_NAMES[t] || fmt.title(t);
  // Was it successful?
  RQA.OUTCOME_WORDS = { success: ["good", "Yes"], dry_run: ["test", "Dry run only"], rejected: ["warn", "Refused"],
    denied: ["bad", "Blocked"], failed: ["bad", "Failed"] };
  RQA.Outcome = function Outcome({ o }) {
    if (!o) return html`<span class="status none" title="Older records did not save this">Not recorded</span>`;
    const [k, label] = RQA.OUTCOME_WORDS[o] || ["none", fmt.title(o)];
    return html`<span class=${"status " + k}>${label}</span>`;
  };
  // "2026-12-03 15:38" in the viewer's local time.
  RQA.when = function when(t) {
    if (!t) return "–";
    const d = new Date(String(t).replace(" ", "T").replace(/(\.\d{3})\d+/, "$1") + (/[Z+]/.test(String(t).slice(10)) ? "" : "Z"));
    if (Number.isNaN(d.getTime())) return fmt.time(t);
    return d.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  };
})();
