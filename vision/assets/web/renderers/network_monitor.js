(function () {
  window.VisionViz.register("network_monitor", {
    render(root, payload) {
      const { escapeHtml } = window.VisionViz;
      const reqs = payload.requests || [];
      let stateFilter = "all";

      const draw = () => {
        const shown = stateFilter === "all" ? reqs : reqs.filter((r) => (r.state || "completed") === stateFilter);
        root.innerHTML = `
          <div class="kpi-row">
            <div class="kpi-card"><div class="kpi-label">REQUESTS</div><div class="kpi-value">${reqs.length}</div></div>
            <div class="kpi-card"><div class="kpi-label">ACTIVE CONN</div><div class="kpi-value">${payload.active_connections ?? 0}</div></div>
            <div class="kpi-card hud-reveal-extra"><div class="kpi-label">THROUGHPUT</div><div class="kpi-value">${payload.throughput_kbps != null ? `${Number(payload.throughput_kbps).toFixed(1)} KB/s` : "—"}</div></div>
            <div class="kpi-card hud-reveal-extra"><div class="kpi-label">ERROR RATE</div><div class="kpi-value">${Number(payload.error_rate_pct || 0).toFixed(1)}%</div></div>
          </div>
          <div class="hud-toolbar hud-reveal-extra">
            <div class="hud-toolbar-group">
              ${["all", "active", "completed", "failed"].map((st) => `<button class="hud-btn ${stateFilter === st ? "active" : ""}" data-nm="${st}">${st.toUpperCase()}</button>`).join("")}
            </div>
          </div>
          <div class="hud-card" style="overflow-x:auto;">
            <table class="hud-table">
              <thead><tr><th>Method</th><th>Endpoint</th><th>Status</th><th>Latency</th><th class="hud-reveal-extra">State</th></tr></thead>
              <tbody>
                ${shown.map((r) => {
                  const stCode = r.status_code ?? r.status ?? "—";
                  const latMs = r.latency_ms ?? r.duration_ms;
                  const bad = r.state === "failed" || (typeof stCode === "number" && stCode >= 400);
                  return `<tr>
                    <td><span class="hud-method ${escapeHtml(r.method || "GET")}">${escapeHtml(r.method || "GET")}</span></td>
                    <td style="font-family:var(--font-mono);font-size:11px;">${escapeHtml(r.endpoint || r.url)}</td>
                    <td><span class="hud-tag ${bad ? "danger" : ""}">${escapeHtml(stCode)}</span></td>
                    <td style="font-family:var(--font-mono);">${latMs != null ? `${Math.round(latMs)} ms` : "—"}</td>
                    <td class="hud-reveal-extra">${escapeHtml(r.state || "completed")}</td>
                  </tr>`;
                }).join("")}
              </tbody>
            </table>
          </div>
        `;
        root.querySelectorAll("[data-nm]").forEach((b) => {
          b.onclick = () => { stateFilter = b.getAttribute("data-nm"); draw(); };
        });
      };
      draw();
    },
  });
})();
