/* Core helpers shared by every page: API client, formatting, routing, admin session.
   No build step: React 18 and htm come from a CDN (see index.html); each file adds to
   window.RQA. Nothing here invents data - every number on screen comes from the API. */
(function () {
  const RQA = (window.RQA = window.RQA || {});
  const { useState, useEffect, useCallback, useRef, createContext, useContext } = React;
  RQA.html = htm.bind(React.createElement);

  // Same origin when served by FastAPI at /ui/; otherwise the local API (override ?api=...).
  const params = new URLSearchParams(window.location.search);
  RQA.API_BASE = params.get("api")
    || (window.location.pathname.startsWith("/ui") ? window.location.origin : "http://127.0.0.1:8000");

  class ApiError extends Error {
    constructor(message, status, code, body) { super(message); this.status = status; this.code = code; this.body = body; }
  }
  RQA.ApiError = ApiError;

  RQA.api = async function api(path, options = {}) {
    let res;
    try {
      res = await fetch(RQA.API_BASE + path, options);
    } catch (e) {
      throw new ApiError(`Cannot reach the API at ${RQA.API_BASE}. Is the backend running?`, 0, "unreachable");
    }
    let body = null;
    const isJson = (res.headers.get("content-type") || "").includes("json");
    if (isJson) { try { body = await res.json(); } catch (e) { /* empty */ } }
    if (!res.ok) {
      if (res.status === 403 && !(body && body.error)) {
        // Not from our API: the hosting provider's firewall (e.g. Cloudflare in front of
        // Render) can block READMEs that contain certain shell commands or passwords.
        throw new ApiError("The hosting provider's firewall blocked this request (HTTP 403). This can happen when "
          + "a README contains certain shell commands or password examples. Try removing those lines, or run the "
          + "app locally.", 403, "firewall");
      }
      const err = body && body.error;
      const msg = err ? err.message : (body && body.detail ? String(body.detail) : `Request failed (HTTP ${res.status})`);
      throw new ApiError(msg, res.status, err ? err.code : "http_" + res.status, body);
    }
    return isJson ? body : res;
  };

  // ------------------------------------------------------------------ formatting
  const nf = (d) => new Intl.NumberFormat("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
  RQA.fmt = {
    n(v, d = 0) { return v == null || v === "" || Number.isNaN(Number(v)) ? "–" : nf(d).format(Number(v)); },
    pct(v, d = 1) { return v == null ? "–" : nf(d).format(Number(v) * 100) + "%"; },
    int(v) { return v == null ? "–" : nf(0).format(Number(v)); },
    time(t) { return t ? String(t).replace("T", " ").replace(/(\.\d+)?Z$/, " UTC").replace(/(\.\d+)?\+00:00$/, " UTC") : "–"; },
    date(t) { return t ? String(t).slice(0, 10) : "–"; },
    bytes(b) {
      if (b == null) return "–";
      const u = ["B", "KB", "MB", "GB"]; let i = 0; let v = Number(b);
      while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
      return nf(i ? 1 : 0).format(v) + " " + u[i];
    },
    short(h, n = 10) { return h ? String(h).slice(0, n) : "–"; },
    words(s) { return s ? String(s).replace(/_/g, " ") : "–"; },
    title(s) { const w = RQA.fmt.words(s); return w.charAt(0).toUpperCase() + w.slice(1); },
  };

  // ------------------------------------------------------------------ hash routing
  // "#/", "#/analyze", "#/method", "#/admin/<section>". Old "#admin" links still work.
  function parseHash() {
    let h = window.location.hash || "#/";
    if (h === "#admin" || h === "#/admin" || h === "#/admin/") h = "#/admin/overview";
    const parts = h.replace(/^#\/?/, "").split("/").filter(Boolean);
    return { parts, area: parts[0] === "admin" ? "admin" : "public", page: parts[0] || "home", section: parts[1] || "overview" };
  }
  RQA.useRoute = function useRoute() {
    const [route, setRoute] = useState(parseHash());
    useEffect(() => {
      const f = () => { setRoute(parseHash()); window.scrollTo(0, 0); };
      window.addEventListener("hashchange", f);
      return () => window.removeEventListener("hashchange", f);
    }, []);
    return route;
  };

  // ------------------------------------------------------------------ admin session
  // The token is kept in memory only (never in localStorage/cookies): a reload signs out.
  const AuthContext = createContext(null);
  RQA.AuthContext = AuthContext;
  RQA.useAuth = () => useContext(AuthContext);

  RQA.AuthProvider = function AuthProvider({ children }) {
    const [state, setState] = useState({ token: null, who: null, env: null });
    const signIn = useCallback(async (token) => {
      const h = { headers: { "X-Admin-Token": token } };
      const who = await RQA.api("/admin/whoami", h);
      let env = null;
      try { env = await RQA.api("/admin/context", h); } catch (e) { /* older server */ }
      setState({ token, who, env });
      return who;
    }, []);
    const signOut = useCallback(() => setState({ token: null, who: null, env: null }), []);
    return RQA.html`<${AuthContext.Provider} value=${{ ...state, signIn, signOut }}>${children}<//>`;
  };

  // Admin GET with the session token. Returns {data, error, loading, reload}.
  RQA.useAdmin = function useAdmin(path, deps = []) {
    const auth = RQA.useAuth();
    const [st, setSt] = useState({ data: null, error: null, loading: !!path });
    const seq = useRef(0);
    const load = useCallback(async () => {
      if (!path || !auth || !auth.token) return;
      const my = ++seq.current;
      setSt((s) => ({ ...s, loading: true, error: null }));
      try {
        const data = await RQA.api(path, { headers: { "X-Admin-Token": auth.token } });
        if (my === seq.current) setSt({ data, error: null, loading: false });
      } catch (e) {
        if (my === seq.current) setSt({ data: null, error: e, loading: false });
      }
    }, [path, auth && auth.token]);
    useEffect(() => { load(); }, [load, ...deps]);
    return { ...st, reload: load };
  };

  // Public GET/POST without a token.
  RQA.usePublic = function usePublic(path) {
    const [st, setSt] = useState({ data: null, error: null, loading: true });
    const load = useCallback(async () => {
      setSt((s) => ({ ...s, loading: true }));
      try { setSt({ data: await RQA.api(path), error: null, loading: false }); }
      catch (e) { setSt({ data: null, error: e, loading: false }); }
    }, [path]);
    useEffect(() => { load(); }, [load]);
    return { ...st, reload: load };
  };

  // Download a protected file (audit/prediction export) with the token header.
  RQA.download = async function download(path, token, filename) {
    const res = await RQA.api(path, { headers: { "X-Admin-Token": token } });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  };

  // A small hand-written README for the "Use an example" buttons (not from the dataset).
  RQA.SAMPLE_README = [
    "# tinycsv", "", "![build](https://img.shields.io/badge/build-passing-green)", "",
    "A tiny, fast CSV reader for Python with no dependencies.", "",
    "## Installation", "", "```bash", "pip install tinycsv", "```", "",
    "## Usage", "", "```python", "import tinycsv", "rows = tinycsv.read('data.csv')", "print(rows[0])", "```", "",
    "## Features", "", "- Reads files of any size", "- Handles quoted fields", "- Pure Python", "",
    "## Contributing", "", "Pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).", "",
    "## License", "", "MIT",
  ].join("\n");
})();
