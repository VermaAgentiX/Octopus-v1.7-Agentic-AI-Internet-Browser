(function () {
  const STATUS_COLOR = {
    completed: "#00FF91",
    active: "#00E5FF",
    pending: "#83BFCB",
    failed: "#FF5263",
    skipped: "#FFB547",
  };

  window.OctopusViz.register("execution_plan", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const steps = payload.steps || [];
      const doneCount = steps.filter((s) => s.status === "completed").length;
      const pct = typeof payload.progress_percent === "number"
        ? Math.round(payload.progress_percent)
        : steps.length ? Math.round((doneCount / steps.length) * 100) : 0;

      let filter = "all";

      const draw = () => {
        const shown = filter === "all" ? steps : steps.filter((s) => (s.status || "pending") === filter);
        const rows = shown
          .map((s, idx) => {
            const st = String(s.status || "pending").toLowerCase();
            const c = STATUS_COLOR[st] || "#83BFCB";
            const deps = (s.depends_on || []).length
              ? `<div class="hud-reveal-extra" style="font-family:var(--font-mono);font-size:9.5px;color:var(--text-muted);margin-top:3px;">DEPENDS ON: ${escapeHtml(s.depends_on.join(", "))}</div>`
              : "";
            return `
              <div class="hud-card" style="border-left:3px solid ${c};margin-top:6px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                  <span style="font-size:12.5px;font-weight:700;color:#E8FCFF;">${idx + 1}. ${escapeHtml(s.title)}</span>
                  <span class="hud-tag" style="color:${c};border-color:${c};">${escapeHtml(st.toUpperCase())}${s.duration_ms != null ? ` · ${Math.round(s.duration_ms)}ms` : ""}</span>
                </div>
                ${s.detail ? `<div class="hud-reveal-extra" style="font-size:11.5px;color:var(--text-muted);margin-top:4px;">${escapeHtml(s.detail)}</div>` : ""}
                ${deps}
              </div>`;
          })
          .join("");

        root.innerHTML = `
          <div class="hud-callout">
            <div style="display:flex;justify-content:space-between;font-family:var(--font-mono);font-size:10.5px;margin-bottom:5px;">
              <span>EXECUTION PROGRESS (${doneCount}/${steps.length} STEPS)</span>
              <span style="color:var(--accent-mint);font-weight:700;">${pct}%</span>
            </div>
            <div style="height:7px;background:rgba(4,14,24,0.9);border:1px solid rgba(0,229,255,0.3);border-radius:4px;overflow:hidden;">
              <div style="height:100%;width:${pct}%;background:linear-gradient(90deg,#00E5FF,#00FF91);transition:width 240ms ease;"></div>
            </div>
            ${payload.plan_note ? `<div style="font-size:11.5px;color:var(--text-muted);margin-top:6px;">${escapeHtml(payload.plan_note)}</div>` : ""}
          </div>
          <div class="hud-toolbar hud-reveal-extra" style="margin-top:8px;">
            <div class="hud-toolbar-group">
              ${["all", "active", "pending", "completed", "failed"].map((st) => `<button class="hud-btn ${filter === st ? "active" : ""}" data-ep="${st}">${st.toUpperCase()}</button>`).join("")}
            </div>
          </div>
          ${rows || `<div class="hud-card" style="margin-top:8px;">No matching steps.</div>`}
        `;
        root.querySelectorAll("[data-ep]").forEach((b) => {
          b.onclick = () => { filter = b.getAttribute("data-ep"); draw(); };
        });
      };
      draw();
    },
  });
})();
