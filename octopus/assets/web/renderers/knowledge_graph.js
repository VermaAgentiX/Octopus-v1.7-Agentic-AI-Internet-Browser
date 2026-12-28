(function () {
  const GROUP_COLORS = ["#00E5FF", "#00FFD1", "#FF9D35", "#00B8D4", "#00FF91", "#FFB547"];

  window.OctopusViz.register("knowledge_graph", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      root.innerHTML = `
        <div style="position:relative;height:calc(100vh - 50px);min-height:240px;display:flex;flex-direction:column;">
          <div style="display:flex;gap:6px;align-items:center;margin-bottom:4px;z-index:3;">
            <input id="cy-filter" class="hud-input" placeholder="Filter nodes..." style="width:170px;font-size:10.5px;padding:3px 7px;" />
            <button id="cy-fit" class="hud-btn" style="padding:3px 8px;">Fit</button>
            <button id="cy-clear" class="hud-btn" style="padding:3px 8px;">Reset</button>
          </div>
          <div id="cy-canvas" style="flex:1;width:100%;min-height:200px;background:transparent;"></div>
          <div id="cy-inspector" class="hud-panel" style="display:none;position:absolute;right:8px;bottom:8px;max-width:260px;z-index:4;font-size:11.5px;line-height:1.45;"></div>
        </div>
      `;

      const container = document.getElementById("cy-canvas");
      const inspector = document.getElementById("cy-inspector");

      if (!window.cytoscape) {
        container.innerHTML = `<pre>${escapeHtml(JSON.stringify(payload, null, 2))}</pre>`;
        return;
      }

      const groupMap = new Map();
      function colorForGroup(grp) {
        const g = grp || "default";
        if (!groupMap.has(g)) {
          groupMap.set(g, GROUP_COLORS[groupMap.size % GROUP_COLORS.length]);
        }
        return groupMap.get(g);
      }

      const elements = [];
      for (const n of payload.nodes || []) {
        elements.push({
          data: {
            id: n.id,
            label: n.label || n.id,
            group: n.group || "default",
            color: colorForGroup(n.group),
            description: n.description || "",
            metadata: n.metadata || {},
          },
        });
      }
      for (const e of payload.edges || []) {
        elements.push({
          data: {
            id: `${e.source}__${e.target}__${e.label || ""}`,
            source: e.source,
            target: e.target,
            label: e.label || "",
            weight: e.weight || 1,
          },
        });
      }

      const cy = window.cytoscape({
        container,
        elements,
        layout: { name: payload.layout || "cose", animate: false, padding: 20 },
        style: [
          {
            selector: "node",
            style: {
              "background-color": "rgba(3,20,30,0.68)",
              "border-color": "data(color)",
              "border-width": 2,
              width: 28,
              height: 28,
              label: "data(label)",
              color: "#E8FCFF",
              "font-family": "Cascadia Mono, Segoe UI, sans-serif",
              "font-size": 10.5,
              "text-valign": "bottom",
              "text-margin-y": 5,
            },
          },
          {
            selector: "edge",
            style: {
              width: 1.5,
              "line-style": "dashed",
              "line-dash-pattern": [5, 4],
              "line-color": "rgba(0,229,255,0.65)",
              "target-arrow-color": "#00FFD1",
              "target-arrow-shape": "triangle",
              "curve-style": "bezier",
              label: "data(label)",
              color: "#83BFCB",
              "font-size": 9,
              "text-background-color": "rgba(3,20,30,0.72)",
              "text-background-opacity": 0.9,
              "text-background-padding": 2,
            },
          },
          {
            selector: ".dimmed",
            style: { opacity: 0.16 },
          },
          {
            selector: ":selected",
            style: { "border-color": "#FF9D35", "border-width": 2.8, "background-color": "rgba(0,229,255,0.2)" },
          },
        ],
      });

      cy.on("tap", "node", (evt) => {
        const node = evt.target;
        cy.elements().addClass("dimmed");
        node.closedNeighborhood().removeClass("dimmed");

        const d = node.data();
        const neighbors = node.neighborhood("node").map((n) => `<span class="hud-tag">${escapeHtml(n.data("label"))}</span>`).join(" ");
        inspector.style.display = "block";
        inspector.innerHTML = `
          <span class="hud-tag" style="border-color:${d.color};color:${d.color};">${escapeHtml(d.group)}</span>
          <div style="color:#E8FCFF;margin:6px 0 3px;font-size:13.5px;font-weight:700;">${escapeHtml(d.label)}</div>
          <div style="color:#BCEAF2;">${escapeHtml(d.description || "Holographic graph entity.")}</div>
          ${neighbors ? `<div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:4px;">${neighbors}</div>` : ""}
        `;
      });

      cy.on("tap", "edge", (evt) => {
        const edge = evt.target;
        cy.elements().addClass("dimmed");
        edge.removeClass("dimmed");
        edge.connectedNodes().removeClass("dimmed");
        const d = edge.data();
        inspector.style.display = "block";
        inspector.innerHTML = `
          <span class="hud-tag amber">LINK</span>
          <div style="margin-top:5px;color:#E8FCFF;"><b>${escapeHtml(d.source)}</b> → <b>${escapeHtml(d.target)}</b></div>
          <div style="color:var(--accent-mint);margin-top:2px;">${escapeHtml(d.label || "connected")}</div>
        `;
      });

      cy.on("tap", (evt) => {
        if (evt.target === cy) {
          cy.elements().removeClass("dimmed");
          inspector.style.display = "none";
        }
      });

      document.getElementById("cy-fit").onclick = () => cy.fit(undefined, 22);
      document.getElementById("cy-clear").onclick = () => {
        document.getElementById("cy-filter").value = "";
        inspector.style.display = "none";
        cy.elements().removeClass("dimmed").unselect();
        cy.fit(undefined, 22);
      };
      document.getElementById("cy-filter").oninput = (ev) => {
        const q = ev.target.value.trim().toLowerCase();
        cy.nodes().forEach((n) => {
          const match = !q || String(n.data("label") || "").toLowerCase().includes(q);
          n.style("opacity", match ? 1 : 0.16);
        });
      };
    },
  });
})();
