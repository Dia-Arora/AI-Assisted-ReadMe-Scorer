/* Entry point: picks the public site or the MLOps Control Centre from the URL hash. */
(function () {
  const RQA = window.RQA;
  const { html } = RQA;

  function Root() {
    const route = RQA.useRoute();
    if (route.area === "admin") return html`<${RQA.AdminApp} section=${route.section} sub=${route.parts[2]} />`;
    const page = { home: RQA.Landing, analyze: RQA.Analyzer, method: RQA.Method }[route.page] || RQA.Landing;
    return html`<div>
      <${RQA.SiteHeader} page=${route.page in { home: 1, analyze: 1, method: 1 } ? route.page : "home"} />
      <${page} />
      <${RQA.SiteFooter} />
    </div>`;
  }

  ReactDOM.createRoot(document.getElementById("root")).render(html`<${RQA.AuthProvider}><${Root} /><//>`);
})();
