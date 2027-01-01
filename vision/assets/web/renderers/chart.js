(function () {
  function buildTraces(chartType, seriesList) {
    return (seriesList || []).map((s) => {
      const kind = chartType || s.type || "bar";
      if (kind === "pie") {
        return { type: "pie", name: s.name, labels: s.x || [], values: s.y || [], hole: 0.48 };
      }
      if (kind === "radar") {
        return { type: "scatterpolar", r: s.y || [], theta: s.x || [], fill: "toself", name: s.name };
      }
      if (kind === "area") {
        return { type: "scatter", mode: "lines+markers", fill: "tozeroy", line: { width: 2.2 }, marker: { size: 5 }, name: s.name, x: s.x || [], y: s.y || [] };
      }
      if (kind === "scatter") {
        return { type: "scatter", mode: "markers", marker: { size: 9 }, name: s.name, x: s.x || [], y: s.y || [] };
      }
      if (kind === "line") {
        return { type: "scatter", mode: "lines+markers", line: { width: 2.4 }, marker: { size: 6 }, name: s.name, x: s.x || [], y: s.y || [] };
      }
      if (kind === "heatmap") {
        return {
          type: "heatmap",
          name: s.name,
          x: s.x || [],
          y: s.y || [],
          z: s.z || s.y || [],
          colorscale: [[0, "rgba(3,20,30,0.4)"], [0.5, "#00B8D4"], [1, "#00FFD1"]],
        };
      }
      return { type: "bar", name: s.name, x: s.x || [], y: s.y || [] };
    });
  }

  function computeStats(seriesList) {
    const nums = [];
    for (const s of seriesList || []) {
      for (const v of s.y || []) {
        const n = Number(v);
        if (Number.isFinite(n)) nums.push(n);
      }
    }
    if (!nums.length) return null;
    const min = Math.min(...nums);
    const max = Math.max(...nums);
    const avg = nums.reduce((a, b) => a + b, 0) / nums.length;
    const fmt = (n) => (Math.abs(n) >= 100 || Number.isInteger(n) ? n.toFixed(0) : n.toFixed(2));
    return { min: fmt(min), max: fmt(max), avg: fmt(avg), count: nums.length };
  }

  window.VisionViz.register("chart", {
    render(root, payload, envelope) {
      const { escapeHtml, renderSourcesBar } = window.VisionViz;
      const initialType = payload.chart_type || "bar";
      const cartesian = ["bar", "line", "area"].includes(initialType);
      const stats = computeStats(payload.series);

      const drawPlot = (targetEl, mode) => {
        const traces = buildTraces(mode, payload.series);
        const layout = Object.assign(
          {
            paper_bgcolor: "rgba(0,0,0,0)",
            plot_bgcolor: "rgba(3,20,30,0.22)",
            font: { color: "#DFFCF8", family: "Cascadia Mono, Segoe UI, sans-serif", size: 10.5 },
            margin: { t: 20, r: 16, b: 42, l: 48 },
            colorway: ["#00E5FF", "#00FFD1", "#FF9D35", "#00B8D4", "#00FF91", "#FFB547"],
            legend: { orientation: "h", y: 1.08, x: 0 },
            xaxis: { title: payload.x_label || "", gridcolor: "rgba(0,229,255,0.16)", zerolinecolor: "rgba(0,229,255,0.28)" },
            yaxis: { title: payload.y_label || "", gridcolor: "rgba(0,229,255,0.16)", zerolinecolor: "rgba(0,229,255,0.28)" },
            transition: { duration: 240, easing: "cubic-in-out" },
          },
          payload.layout_options || {}
        );
        window.Plotly.react(targetEl, traces, layout, { responsive: true, displaylogo: false });
      };

      const existingCanvas = root.querySelector("#plotly-canvas");
      if (
        existingCanvas &&
        window.Plotly &&
        envelope &&
        envelope.mode !== "replace" &&
        root._chartInitialType === initialType &&
        !(payload.sources || []).length
      ) {
        if (stats) {
          const pills = root.querySelectorAll(".hud-pill-stat b");
          if (pills.length >= 3) {
            pills[0].textContent = stats.min;
            pills[1].textContent = stats.avg;
            pills[2].textContent = stats.max;
          }
        }
        const activeMode = root._activeChartType || initialType;
        drawPlot(existingCanvas, activeMode);
        return;
      }

      let activeType = (root._chartInitialType === initialType && root._activeChartType) ? root._activeChartType : initialType;
      root._chartInitialType = initialType;
      root._activeChartType = activeType;
      const sourcesHtml = renderSourcesBar(payload.sources || []);

      const modeButtons = cartesian
        ? ["bar", "line", "area"]
            .map((m) => `<button class="hud-btn ${activeType === m ? "active" : ""}" data-chart-mode="${m}" style="padding:2px 7px;font-size:9.5px;">${m.toUpperCase()}</button>`)
            .join("")
        : `<span class="hud-tag amber">${escapeHtml(initialType.toUpperCase())}</span>`;

      const statsHtml = stats
        ? `<div class="hud-toolbar-group">
             <span class="hud-pill-stat">MIN <b>${escapeHtml(stats.min)}</b></span>
             <span class="hud-pill-stat">AVG <b>${escapeHtml(stats.avg)}</b></span>
             <span class="hud-pill-stat">MAX <b>${escapeHtml(stats.max)}</b></span>
           </div>`
        : "";

      root.innerHTML = `
        <div style="display:flex;flex-direction:column;height:calc(100vh - 20px);min-height:220px;">
          <div class="hud-toolbar" style="margin-bottom:6px;flex-shrink:0;">
            <div class="hud-toolbar-group">${modeButtons}</div>
            ${statsHtml}
          </div>
          <div id="plotly-canvas" style="flex:1;width:100%;min-height:180px;"></div>
          ${sourcesHtml ? `<div style="flex-shrink:0;">${sourcesHtml}</div>` : ""}
        </div>
      `;

      const container = document.getElementById("plotly-canvas");
      if (!window.Plotly) {
        container.innerHTML = `<pre>${escapeHtml(JSON.stringify(payload, null, 2))}</pre>`;
        return;
      }

      drawPlot(container, activeType);
      root.querySelectorAll("[data-chart-mode]").forEach((btn) => {
        btn.onclick = () => {
          activeType = btn.getAttribute("data-chart-mode");
          root._activeChartType = activeType;
          root.querySelectorAll("[data-chart-mode]").forEach((b) => b.classList.toggle("active", b === btn));
          drawPlot(container, activeType);
        };
      });
    },
  });
})();
