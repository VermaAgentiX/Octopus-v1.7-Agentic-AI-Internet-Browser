(function () {
  window.VisionViz.register("agent_activity", {
    render(root, payload) {
      const { escapeHtml } = window.VisionViz;
      const items = payload.activities || [];
      const aaState = (root._aaState = root._aaState || { toolFilter: "all", typeFilter: "all" });
      let toolFilter = aaState.toolFilter;
      let typeFilter = aaState.typeFilter;

      const tools = ["all", ...new Set(items.map((i) => i.tool_name).filter(Boolean))];
      const types = ["all", ...new Set(items.map((i) => i.activity_type || "tool"))];
      if (!tools.includes(toolFilter)) toolFilter = "all";
      if (!types.includes(typeFilter)) typeFilter = "all";

      const draw = () => {
        const filtered = items.filter((i) => {
          const okT = toolFilter === "all" || i.tool_name === toolFilter;
          const okK = typeFilter === "all" || (i.activity_type || "tool") === typeFilter;
          return okT && okK;
        });

        const listHtml = filtered
          .map((a) => {
            const st = String(a.status || "running").toLowerCase();
            const color = st === "completed" ? "#00FF91" : st === "failed" ? "#FF5263" : st === "retrying" ? "#FFB547" : "#00E5FF";
            return `
              <div class="hud-card" style="border-left:3px solid ${color};margin-top:6px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                  <span style="font-family:var(--font-mono);font-size:11.5px;font-weight:700;color:#E8FCFF;">${escapeHtml(a.tool_name)} <span style="color:var(--text-muted);font-weight:400;">[${escapeHtml(a.activity_type || "tool")}]</span></span>
                  <span class="hud-tag" style="color:${color};border-color:${color};">${escapeHtml(st.toUpperCase())}${a.duration_ms != null ? ` · ${Math.round(a.duration_ms)}ms` : ""}</span>
                </div>
                ${a.operation ? `<div style="font-size:11.5px;color:var(--text-main);margin-top:3px;">${escapeHtml(a.operation)}</div>` : ""}
                <div class="hud-reveal-extra" style="font-family:var(--font-mono);font-size:10px;color:var(--text-muted);margin-top:3px;">
                  ${a.start_time ? `START: ${escapeHtml(a.start_time)}` : ""} ${a.mcp_server ? `· SERVER: ${escapeHtml(a.mcp_server)}` : ""}
                </div>
                ${a.input_summary ? `<div class="hud-reveal-extra" style="font-size:11px;color:var(--text-muted);margin-top:3px;">IN: ${escapeHtml(a.input_summary)}</div>` : ""}
                ${a.output_summary ? `<div class="hud-reveal-extra" style="font-size:11px;color:var(--accent-mint);margin-top:2px;">OUT: ${escapeHtml(a.output_summary)}</div>` : ""}
                ${a.error ? `<div style="font-size:11px;color:#FF5263;margin-top:2px;">ERR: ${escapeHtml(a.error)}</div>` : ""}
              </div>`;
          })
          .join("");

        root.innerHTML = `
          <div class="hud-toolbar">
            <span class="hud-pill-stat">EVENTS: <b>${filtered.length}/${items.length}</b></span>
            <div class="hud-toolbar-group hud-reveal-extra">
              <select id="aa-tool" class="hud-input" style="padding:2px 6px;font-size:10px;">
                ${tools.map((t) => `<option value="${escapeHtml(t)}" ${t === toolFilter ? "selected" : ""}>Tool: ${escapeHtml(t)}</option>`).join("")}
              </select>
              <select id="aa-type" class="hud-input" style="padding:2px 6px;font-size:10px;">
                ${types.map((t) => `<option value="${escapeHtml(t)}" ${t === typeFilter ? "selected" : ""}>Type: ${escapeHtml(t)}</option>`).join("")}
              </select>
            </div>
          </div>
          ${listHtml || `<div class="hud-card">No matching activity events.</div>`}
        `;
        const ts = document.getElementById("aa-tool");
        const ks = document.getElementById("aa-type");
        if (ts) ts.onchange = () => { toolFilter = ts.value; aaState.toolFilter = toolFilter; draw(); };
        if (ks) ks.onchange = () => { typeFilter = ks.value; aaState.typeFilter = typeFilter; draw(); };
      };
      draw();
    },
  });
})();
