(function () {
  window.OctopusViz.register("agent_intent", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown } = window.OctopusViz;
      const deliverables = (payload.expected_deliverables || []).map((d) => `<span class="hud-tag">${escapeHtml(d)}</span>`).join("");
      const caps = (payload.required_capabilities || []).map((c) => `<span class="hud-tag amber">${escapeHtml(c)}</span>`).join("");
      const constraints = (payload.constraints || []).map((c) => `<li>${escapeHtml(c)}</li>`).join("");
      const changes = (payload.intent_changes || [])
        .map(
          (ch) => `
          <div class="holo-section">
            <div style="font-family:var(--font-mono);font-size:10px;color:var(--accent-amber);">REV ${escapeHtml(ch.revision || 1)} ${ch.timestamp ? `· ${escapeHtml(ch.timestamp)}` : ""}</div>
            ${ch.previous_intent ? `<div style="font-size:11px;color:var(--text-muted);text-decoration:line-through;">${escapeHtml(ch.previous_intent)}</div>` : ""}
            <div style="font-size:12px;color:var(--text-main);font-weight:600;">→ ${escapeHtml(ch.new_intent || "")}</div>
            ${ch.reason ? `<div style="font-size:11px;color:var(--accent-mint);">Reason: ${escapeHtml(ch.reason)}</div>` : ""}
          </div>`
        )
        .join("");

      root.innerHTML = `
        <div class="facts-grid">
          <div class="fact-box"><div class="fact-label">CATEGORY</div><div class="fact-value">${escapeHtml(String(payload.category || "research").toUpperCase())}</div></div>
          <div class="fact-box"><div class="fact-label">EXECUTION MODE</div><div class="fact-value">${escapeHtml(payload.execution_mode || "autonomous")}</div></div>
          ${payload.task_id ? `<div class="fact-box hud-reveal-extra"><div class="fact-label">TASK ID</div><div class="fact-value">${escapeHtml(payload.task_id)}</div></div>` : ""}
        </div>
        <div class="hud-callout">
          <div class="fact-label">CURRENT INTERPRETED INTENT</div>
          <div style="font-size:13.5px;font-weight:600;color:#E8FCFF;margin-top:4px;">${renderMarkdown(payload.interpreted_intent || payload.user_request || "Awaiting objective...")}</div>
          ${payload.main_objective ? `<div style="font-size:12px;color:var(--accent-mint);margin-top:6px;">Objective: ${escapeHtml(payload.main_objective)}</div>` : ""}
        </div>
        ${deliverables ? `<div class="hud-card hud-reveal-extra" style="margin-top:8px;"><h3>EXPECTED DELIVERABLES</h3><div class="hud-tags">${deliverables}</div></div>` : ""}
        ${caps ? `<div class="hud-card hud-reveal-extra" style="margin-top:8px;"><h3>REQUIRED CAPABILITIES</h3><div class="hud-tags">${caps}</div></div>` : ""}
        ${constraints ? `<div class="hud-card hud-max-only" style="margin-top:8px;"><h3>CONSTRAINTS</h3><ul style="margin:4px 0 0 16px;font-size:12px;">${constraints}</ul></div>` : ""}
        ${changes ? `<div class="hud-card hud-reveal-extra" style="margin-top:8px;"><h3>INTENT REVISION HISTORY (${payload.intent_changes.length})</h3>${changes}</div>` : ""}
      `;
    },
  });
})();
