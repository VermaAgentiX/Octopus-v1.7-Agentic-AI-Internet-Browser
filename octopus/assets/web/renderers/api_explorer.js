(function () {
  window.OctopusViz.register("api_explorer", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const endpoints = payload.endpoints || [];
      let selected = 0;

      const draw = () => {
        const ep = endpoints[selected];
        const list = endpoints
          .map((e, idx) => `
            <div class="hud-card" data-api="${idx}" style="cursor:pointer;margin-bottom:6px;border-left:2px solid ${idx === selected ? "#00FFD1" : "rgba(0,229,255,0.4)"};">
              <div style="display:flex;align-items:center;gap:6px;justify-content:space-between;">
                <div>
                  <span class="hud-method ${escapeHtml(e.method || "GET")}">${escapeHtml(e.method || "GET")}</span>
                  <span style="font-family:var(--font-mono);font-size:11px;color:#E8FCFF;margin-left:4px;">${escapeHtml(e.path)}</span>
                </div>
                ${e.status_code ? `<span class="hud-tag ${e.status_code >= 400 ? "danger" : ""}">${e.status_code}</span>` : ""}
              </div>
              ${e.summary ? `<div style="font-size:11px;color:var(--text-muted);margin-top:4px;">${escapeHtml(e.summary)}</div>` : ""}
            </div>`)
          .join("");

        const detail = ep
          ? `<div class="hud-card">
               <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                 <div><span class="hud-method ${escapeHtml(ep.method || "GET")}">${escapeHtml(ep.method || "GET")}</span> <strong style="font-family:var(--font-mono);">${escapeHtml((payload.base_url || "") + ep.path)}</strong></div>
                 ${ep.latency_ms != null ? `<span class="hud-pill-stat">LATENCY: <b>${Math.round(ep.latency_ms)} ms</b></span>` : ""}
               </div>
               ${ep.summary ? `<p style="font-size:12px;color:var(--text-main);margin:8px 0;">${escapeHtml(ep.summary)}</p>` : ""}
               ${ep.request_schema || ep.sample_request ? `<h3 style="margin-top:8px;">REQUEST</h3><pre>${escapeHtml(JSON.stringify(ep.request_schema || ep.sample_request, null, 2))}</pre>` : ""}
               ${ep.response_schema || ep.sample_response ? `<h3 style="margin-top:8px;">RESPONSE</h3><pre>${escapeHtml(JSON.stringify(ep.response_schema || ep.sample_response, null, 2))}</pre>` : ""}
             </div>`
          : `<div class="hud-card">No endpoints supplied.</div>`;

        root.innerHTML = `
          <div class="hud-toolbar">
            <span class="hud-pill-stat">BASE: <b>${escapeHtml(payload.base_url || "relative")}</b></span>
            <span class="hud-pill-stat">ENDPOINTS: <b>${endpoints.length}</b></span>
          </div>
          <div class="hud-split">
            <div>${list}</div>
            <div class="hud-reveal-extra">${detail}</div>
          </div>
        `;
        root.querySelectorAll("[data-api]").forEach((el) => {
          el.onclick = () => { selected = Number(el.getAttribute("data-api")); draw(); };
        });
      };
      draw();
    },
  });
})();
