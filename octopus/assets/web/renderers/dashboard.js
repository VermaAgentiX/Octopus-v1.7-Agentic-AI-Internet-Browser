(function () {
  window.OctopusViz.register("dashboard", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, renderIndicators } = window.OctopusViz;
      const kpis = (payload.kpis || [])
        .map((k, idx) => {
          const topColor = idx % 3 === 0 ? "var(--accent-mint)" : idx % 3 === 1 ? "var(--accent-cyan)" : "var(--accent-amber)";
          return `
          <div class="kpi-card" style="border-top:2px solid ${topColor};">
            <div class="kpi-label">${escapeHtml(k.label)}</div>
            <div class="kpi-value">${escapeHtml(k.value)}</div>
            ${k.delta ? `<div class="kpi-delta ${escapeHtml(k.trend || "neutral")}">${escapeHtml(k.delta)}</div>` : ""}
          </div>`;
        })
        .join("");

      const widgetsHtml = (payload.widgets || [])
        .map((w, idx) => {
          const span = Math.min(12, Math.max(1, Number(w.span || 6)));
          let body = "";
          if (w.kind === "chart") {
            body = `<div id="dash-chart-${idx}" style="width:100%;height:260px;"></div>`;
          } else if (w.kind === "table") {
            const cols = w.config?.columns || [];
            const rows = w.config?.rows || [];
            body = `
              <div style="overflow-x:auto;">
                <table class="hud-table">
                  <thead><tr>${cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
                  <tbody>${rows.map((r) => `<tr>${r.map((cell) => `<td>${escapeHtml(cell)}</td>`).join("")}</tr>`).join("")}</tbody>
                </table>
              </div>`;
          } else if (w.kind === "metrics") {
            const items = w.config?.items || [];
            body = `<div class="facts-grid">${items.map((m) => `<div class="fact-box"><div class="fact-label">${escapeHtml(m.label)}</div><div class="fact-value">${escapeHtml(m.value)}</div></div>`).join("")}</div>`;
          } else if (w.kind === "status") {
            body = renderIndicators({ status_indicators: w.config?.items || [w.config || {}] });
          } else if (w.kind === "progress") {
            body = renderIndicators({ progress_indicators: w.config?.items || [w.config || {}] });
          } else {
            body = `<div style="line-height:1.6;">${renderMarkdown(w.config?.markdown || w.config?.text || "")}</div>`;
          }
          return `
            <div class="hud-card" style="grid-column: span ${span};">
              ${w.title ? `<h3 style="margin-bottom:10px;">${escapeHtml(w.title)}</h3>` : ""}
              ${body}
            </div>`;
        })
        .join("");

      root.innerHTML = `
        ${payload.subtitle ? `<div style="font-family:var(--font-mono);font-size:11.5px;color:var(--text-muted);margin-bottom:12px;">// ${escapeHtml(payload.subtitle)}</div>` : ""}
        ${kpis ? `<div class="kpi-row">${kpis}</div>` : ""}
        ${renderIndicators(payload)}
        <div class="hud-grid-12">${widgetsHtml}</div>
      `;

      (payload.widgets || []).forEach((w, idx) => {
        if (w.kind === "chart" && window.Plotly) {
          const el = document.getElementById(`dash-chart-${idx}`);
          const cfg = w.config || {};
          const chartType = cfg.chart_type || "bar";
          const traces = (cfg.series || []).map((s) => ({
            type: s.type || (chartType === "line" ? "scatter" : chartType),
            mode: chartType === "line" ? "lines+markers" : undefined,
            name: s.name,
            x: s.x || [],
            y: s.y || [],
          }));
          window.Plotly.react(
            el,
            traces,
            {
              paper_bgcolor: "rgba(0,0,0,0)",
              plot_bgcolor: "rgba(5,20,30,0.68)",
              font: { color: "#E8FCFF", size: 11, family: "Cascadia Mono, Segoe UI, sans-serif" },
              margin: { t: 16, r: 16, b: 36, l: 44 },
              colorway: ["#00E5FF", "#00FFD1", "#FF9D35", "#00B8D4"],
              xaxis: { gridcolor: "rgba(0,229,255,0.14)" },
              yaxis: { gridcolor: "rgba(0,229,255,0.14)" },
            },
            { responsive: true, displaylogo: false }
          );
        }
      });
    },
  });
})();
