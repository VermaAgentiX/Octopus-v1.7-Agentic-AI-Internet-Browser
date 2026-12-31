(function () {
  window.VisionViz.register("agent_performance", {
    render(root, payload) {
      const { escapeHtml } = window.VisionViz;
      const tok = payload.token_usage || {};
      const lats = payload.tool_latencies || [];
      const sys = payload.system_metrics || {};

      root.innerHTML = `
        <div class="kpi-row">
          <div class="kpi-card"><div class="kpi-label">TASK DURATION</div><div class="kpi-value">${payload.task_duration_ms != null ? `${Math.round(payload.task_duration_ms)} ms` : "LIVE"}</div></div>
          <div class="kpi-card"><div class="kpi-label">MODEL</div><div class="kpi-value" style="font-size:14px;">${escapeHtml(payload.model || payload.provider || "Auto")}</div></div>
          <div class="kpi-card"><div class="kpi-label">TOKENS</div><div class="kpi-value">${escapeHtml(tok.total_tokens ?? (Number(tok.prompt_tokens ?? tok.input_tokens ?? 0) + Number(tok.completion_tokens ?? tok.output_tokens ?? 0)))}</div></div>
          ${payload.throughput_tps != null ? `<div class="kpi-card hud-reveal-extra"><div class="kpi-label">THROUGHPUT</div><div class="kpi-value">${Number(payload.throughput_tps).toFixed(1)} tok/s</div></div>` : ""}
        </div>
        <div id="ap-chart" class="hud-panel hud-reveal-extra" style="height:220px;"></div>
        ${Object.keys(sys).length ? `<div class="hud-card hud-max-only" style="margin-top:8px;"><h3>HOST METRICS</h3><div class="hud-tags">${Object.entries(sys).map(([k, v]) => `<span class="hud-tag">${escapeHtml(k)}: ${escapeHtml(v)}</span>`).join("")}</div></div>` : ""}
      `;

      const chartEl = document.getElementById("ap-chart");
      if (chartEl && lats.length && window.Plotly) {
        window.Plotly.newPlot(
          chartEl,
          [{
            type: "bar",
            x: lats.map((l) => l.tool_name),
            y: lats.map((l) => l.duration_ms),
            marker: { color: lats.map((l) => (l.status === "failed" ? "#FF5263" : "#00E5FF")) },
          }],
          {
            margin: { t: 24, r: 14, b: 42, l: 48 },
            paper_bgcolor: "rgba(0,0,0,0)",
            plot_bgcolor: "rgba(3,18,28,0.45)",
            font: { color: "#DFFCF8", size: 10 },
            title: { text: "Tool Latency (ms)", font: { size: 11, color: "#00FFD1" } },
          },
          { displayModeBar: false, responsive: true }
        );
      } else if (chartEl) {
        chartEl.innerHTML = lats.length
          ? lats.map((l) => `<div style="font-family:var(--font-mono);font-size:11px;padding:3px 0;">${escapeHtml(l.tool_name)}: ${Math.round(l.duration_ms)} ms</div>`).join("")
          : `<div style="color:var(--text-muted);font-size:11.5px;">No tool latency samples yet.</div>`;
      }
    },
  });
})();
