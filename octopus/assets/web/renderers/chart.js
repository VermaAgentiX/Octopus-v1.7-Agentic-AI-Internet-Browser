(function () {
  function buildTraces(chartType, seriesList) {
    return (seriesList || []).map((s) => {
      const kind = s.type || chartType || "bar";
      if (kind === "pie") {
        return { type: "pie", name: s.name, labels: s.x || [], values: s.y || [], hole: 0.45 };
      }
      if (kind === "radar") {
        return { type: "scatterpolar", r: s.y || [], theta: s.x || [], fill: "toself", name: s.name };
      }
      if (kind === "area") {
        return { type: "scatter", mode: "lines", fill: "tozeroy", line: { width: 2 }, name: s.name, x: s.x || [], y: s.y || [] };
      }
      if (kind === "scatter") {
        return { type: "scatter", mode: "markers", marker: { size: 9 }, name: s.name, x: s.x || [], y: s.y || [] };
      }
      if (kind === "line") {
        return { type: "scatter", mode: "lines+markers", line: { width: 2.2 }, marker: { size: 6 }, name: s.name, x: s.x || [], y: s.y || [] };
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

  window.OctopusViz.register("chart", {
    render(root, payload) {
      root.innerHTML = `<div id="plotly-canvas" style="width:100%;height:calc(100vh - 50px);min-height:220px;"></div>`;
      const container = document.getElementById("plotly-canvas");
      if (!window.Plotly) {
        container.innerHTML = `<pre>${window.OctopusViz.escapeHtml(JSON.stringify(payload, null, 2))}</pre>`;
        return;
      }
      const traces = buildTraces(payload.chart_type, payload.series);
      const layout = Object.assign(
        {
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "rgba(3,20,30,0.18)",
          font: { color: "#DFFCF8", family: "Cascadia Mono, Segoe UI, sans-serif", size: 10.5 },
          margin: { t: 22, r: 16, b: 42, l: 48 },
          colorway: ["#00E5FF", "#00FFD1", "#FF9D35", "#00B8D4", "#00FF91", "#FFB547"],
          legend: { orientation: "h", y: 1.08, x: 0 },
          xaxis: { title: payload.x_label || "", gridcolor: "rgba(0,229,255,0.16)", zerolinecolor: "rgba(0,229,255,0.28)" },
          yaxis: { title: payload.y_label || "", gridcolor: "rgba(0,229,255,0.16)", zerolinecolor: "rgba(0,229,255,0.28)" },
          transition: { duration: 350, easing: "cubic-in-out" },
        },
        payload.layout_options || {}
      );
      window.Plotly.react(container, traces, layout, { responsive: true, displaylogo: false });
    },
  });
})();
