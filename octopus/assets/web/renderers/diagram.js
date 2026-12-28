(function () {
  let zoom = 1.0;

  window.OctopusViz.register("diagram", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      zoom = 1.0;
      root.innerHTML = `
        <div style="display:flex;flex-direction:column;height:calc(100vh - 50px);min-height:220px;position:relative;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;gap:6px;">
            <span class="hud-tag">${escapeHtml((payload.diagram_type || "diagram").toUpperCase())}</span>
            <div style="display:flex;gap:4px;">
              <button class="hud-btn" id="mmd-zoom-in" style="padding:2px 7px;">+</button>
              <button class="hud-btn" id="mmd-zoom-out" style="padding:2px 7px;">-</button>
              <button class="hud-btn" id="mmd-zoom-reset" style="padding:2px 7px;">Fit</button>
            </div>
          </div>
          <div id="mmd-viewport" style="flex:1;overflow:auto;background:transparent;padding:8px;display:flex;align-items:center;justify-content:center;">
            <div id="mmd-target" style="transform-origin:center center;width:100%;display:flex;justify-content:center;"></div>
          </div>
          ${payload.caption ? `<div style="margin-top:4px;color:var(--text-muted);font-family:var(--font-mono);font-size:10.5px;">// ${escapeHtml(payload.caption)}</div>` : ""}
        </div>
      `;

      const target = document.getElementById("mmd-target");
      const applyZoom = () => {
        target.style.transform = `scale(${zoom})`;
      };
      document.getElementById("mmd-zoom-in").onclick = () => { zoom = Math.min(3, zoom + 0.15); applyZoom(); };
      document.getElementById("mmd-zoom-out").onclick = () => { zoom = Math.max(0.35, zoom - 0.15); applyZoom(); };
      document.getElementById("mmd-zoom-reset").onclick = () => { zoom = 1.0; applyZoom(); };

      if (!window.mermaid) {
        target.innerHTML = `<pre>${escapeHtml(payload.mermaid_code || "")}</pre>`;
        return;
      }

      window.mermaid.initialize({
        startOnLoad: false,
        theme: "dark",
        securityLevel: "strict",
        themeVariables: {
          darkMode: true,
          background: "transparent",
          primaryColor: "rgba(3, 20, 30, 0.55)",
          primaryTextColor: "#DFFCF8",
          primaryBorderColor: "#00E5FF",
          lineColor: "#00FFD1",
          secondaryColor: "rgba(3, 20, 30, 0.45)",
          tertiaryColor: "rgba(3, 20, 30, 0.35)",
          edgeLabelBackground: "rgba(3, 20, 30, 0.72)",
        },
      });

      const id = "mmd_" + Date.now();
      window.mermaid
        .render(id, payload.mermaid_code || "graph TD; A[Empty]-->B[Diagram];")
        .then(({ svg }) => {
          target.innerHTML = svg;
          const svgEl = target.querySelector("svg");
          if (svgEl) {
            svgEl.style.maxWidth = "100%";
            svgEl.style.height = "auto";
            svgEl.style.background = "transparent";
          }
        })
        .catch((err) => {
          target.innerHTML = `<div style="color:var(--accent-danger);">Mermaid syntax error: ${escapeHtml(err.message || err)}</div><pre style="margin-top:8px;">${escapeHtml(payload.mermaid_code || "")}</pre>`;
        });
    },
  });
})();
