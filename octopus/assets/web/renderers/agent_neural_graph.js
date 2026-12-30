(function () {
  window.OctopusViz.register("agent_neural_graph", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const nodes = payload.nodes || [];
      const edges = payload.edges || [];
      const activeSet = new Set(payload.active_path || []);

      root.innerHTML = `
        <div class="hud-toolbar">
          <div class="hud-toolbar-group">
            <span class="hud-pill-stat">NODES: <b>${nodes.length}</b></span>
            <span class="hud-pill-stat">EDGES: <b>${edges.length}</b></span>
            <span class="hud-pill-stat">ACTIVE PATH: <b>${activeSet.size}</b></span>
          </div>
          <button id="ang-fit" class="hud-btn">FIT VIEW</button>
        </div>
        <div id="ang-canvas" class="hud-panel" style="height:290px;padding:0;overflow:hidden;"></div>
        <div id="ang-detail" class="hud-card hud-reveal-extra" style="margin-top:8px;font-size:11.5px;color:var(--text-muted);">Click a node to inspect execution status and metrics.</div>
      `;

      const container = document.getElementById("ang-canvas");
      const detail = document.getElementById("ang-detail");
      if (!window.cytoscape) {
        container.innerHTML = `<div style="padding:12px;">${nodes.map((n) => `<span class="hud-tag">${escapeHtml(n.label)} [${escapeHtml(n.status || "idle")}]</span>`).join(" ")}</div>`;
        return;
      }

      const elements = [
        ...nodes.map((n) => ({
          data: {
            id: n.id,
            label: n.label,
            status: n.status || "idle",
            node_type: n.node_type || "task",
            description: n.description || "",
            activeHighlight: activeSet.has(n.id) || n.status === "active" ? "yes" : "no",
          },
        })),
        ...edges.map((e, i) => ({
          data: {
            id: `e-${i}`,
            source: e.source,
            target: e.target,
            label: e.label || "",
            activeHighlight: e.active || (activeSet.has(e.source) && activeSet.has(e.target)) ? "yes" : "no",
          },
        })),
      ];

      const cy = window.cytoscape({
        container,
        elements,
        layout: { name: payload.layout || "breadthfirst", animate: false, padding: 18 },
        style: [
          {
            selector: "node",
            style: {
              label: "data(label)",
              color: "#DFFCF8",
              "font-size": "10px",
              "font-family": "Cascadia Mono, monospace",
              "text-valign": "bottom",
              "text-margin-y": 5,
              "background-color": "#092538",
              "border-width": 2,
              "border-color": "#00E5FF",
              width: 26,
              height: 26,
            },
          },
          {
            selector: 'node[status = "completed"]',
            style: { "border-color": "#00FF91", "background-color": "#073626" },
          },
          {
            selector: 'node[status = "failed"]',
            style: { "border-color": "#FF5263", "background-color": "#380D16" },
          },
          {
            selector: 'node[activeHighlight = "yes"]',
            style: { "border-color": "#00FFD1", "border-width": 3, "background-color": "#0E3C54", width: 32, height: 32 },
          },
          {
            selector: "edge",
            style: {
              width: 1.5,
              "line-color": "rgba(0,229,255,0.35)",
              "target-arrow-color": "#00E5FF",
              "target-arrow-shape": "triangle",
              "curve-style": "bezier",
              label: "data(label)",
              "font-size": "8.5px",
              color: "#83BFCB",
            },
          },
          {
            selector: 'edge[activeHighlight = "yes"]',
            style: { width: 2.5, "line-color": "#00FFD1", "target-arrow-color": "#00FFD1" },
          },
        ],
      });

      cy.on("tap", "node", (evt) => {
        const d = evt.target.data();
        detail.innerHTML = `<strong style="color:#00FFD1;">${escapeHtml(d.label)}</strong> · <span class="hud-tag">${escapeHtml(d.node_type)}</span> · <span class="hud-tag amber">${escapeHtml(d.status)}</span><div style="margin-top:4px;">${escapeHtml(d.description || "Active orchestration node.")}</div>`;
      });

      const fitBtn = document.getElementById("ang-fit");
      if (fitBtn) fitBtn.onclick = () => cy.fit(undefined, 20);
    },
  });
})();
