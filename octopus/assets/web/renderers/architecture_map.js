(function () {
  window.OctopusViz.register("architecture_map", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const nodes = payload.nodes || [];
      const edges = payload.edges || [];

      root.innerHTML = `
        <div class="hud-toolbar">
          <div class="hud-toolbar-group">
            <span class="hud-pill-stat">MODULES: <b>${nodes.length}</b></span>
            <span class="hud-pill-stat">LINKS: <b>${edges.length}</b></span>
          </div>
          <button id="arch-fit" class="hud-btn">FIT ARCHITECTURE</button>
        </div>
        <div id="arch-canvas" class="hud-panel" style="height:290px;padding:0;overflow:hidden;"></div>
        <div id="arch-detail" class="hud-card hud-reveal-extra" style="margin-top:8px;font-size:11.5px;color:var(--text-muted);">Select a module node to inspect its layer, dependencies, and protocols.</div>
      `;

      const container = document.getElementById("arch-canvas");
      const detail = document.getElementById("arch-detail");
      if (!window.cytoscape) {
        container.innerHTML = `<div style="padding:12px;">${nodes.map((n) => `<span class="hud-tag">${escapeHtml(n.label)} (${escapeHtml(n.layer || "core")})</span>`).join(" ")}</div>`;
        return;
      }

      const layerColors = { ui: "#00E5FF", core: "#00FFD1", mcp: "#7C8CFF", data: "#FF9D35", external: "#FFB547" };
      const cy = window.cytoscape({
        container,
        elements: [
          ...nodes.map((n) => ({
            data: { id: n.id, label: n.label, layer: n.layer || "core", kind: n.kind || "module", description: n.description || "", color: layerColors[String(n.layer || "core").toLowerCase()] || "#00E5FF" },
          })),
          ...edges.map((e, i) => ({
            data: { id: `ae-${i}`, source: e.source, target: e.target, label: e.label || e.protocol || "" },
          })),
        ],
        layout: { name: payload.layout || "breadthfirst", animate: false, padding: 18 },
        style: [
          {
            selector: "node",
            style: {
              shape: "round-rectangle",
              label: "data(label)",
              color: "#E8FCFF",
              "font-size": "10px",
              "text-valign": "center",
              "text-halign": "center",
              "background-color": "#061D2E",
              "border-width": 2,
              "border-color": "data(color)",
              width: "label",
              padding: "10px",
            },
          },
          {
            selector: "edge",
            style: {
              width: 1.6,
              "line-color": "rgba(0,229,255,0.45)",
              "target-arrow-color": "#00FFD1",
              "target-arrow-shape": "triangle",
              "curve-style": "bezier",
              label: "data(label)",
              "font-size": "8.5px",
              color: "#FF9D35",
            },
          },
        ],
      });

      cy.on("tap", "node", (evt) => {
        const d = evt.target.data();
        detail.innerHTML = `<strong style="color:${d.color};">${escapeHtml(d.label)}</strong> <span class="hud-tag">${escapeHtml(d.layer)}</span> <span class="hud-tag amber">${escapeHtml(d.kind)}</span><div style="margin-top:4px;">${escapeHtml(d.description || "System component.")}</div>`;
      });
      const fit = document.getElementById("arch-fit");
      if (fit) fit.onclick = () => cy.fit(undefined, 20);
    },
  });
})();
