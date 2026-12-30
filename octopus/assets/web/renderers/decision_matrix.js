(function () {
  window.OctopusViz.register("decision_matrix", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown } = window.OctopusViz;
      const alts = payload.alternatives || [];
      const criteria = payload.criteria || [];
      const scores = payload.scores || {};
      const measuredSet = new Set(payload.measured_fields || []);
      const estimatedSet = new Set(payload.estimated_fields || []);

      const totals = {};
      for (const alt of alts) {
        let sum = 0;
        let wSum = 0;
        for (const c of criteria) {
          const cell = (scores[alt.id] || {})[c.key];
          const raw = cell && typeof cell === "object" ? Number(cell.value) : Number(cell);
          const w = Number(c.weight ?? 1);
          if (!Number.isNaN(raw)) {
            sum += raw * w;
            wSum += w;
          }
        }
        totals[alt.id] = wSum > 0 ? (sum / wSum) : sum;
      }

      const bestAlt = alts.reduce((best, a) => (!best || totals[a.id] > totals[best.id] ? a : best), null);

      root.innerHTML = `
        <div class="hud-toolbar">
          <span class="hud-pill-stat">ALTERNATIVES: <b>${alts.length}</b></span>
          <div class="hud-toolbar-group">
            <span class="hud-tag">MEASURED</span>
            <span class="hud-tag amber">ESTIMATED</span>
          </div>
        </div>
        <div class="hud-card" style="overflow-x:auto;">
          <table class="hud-table">
            <thead>
              <tr>
                <th>Criterion (Weight)</th>
                ${alts.map((a) => `<th>${escapeHtml(a.name)}${bestAlt && bestAlt.id === a.id ? ' <span class="hud-tag">TOP</span>' : ""}</th>`).join("")}
              </tr>
            </thead>
            <tbody>
              ${criteria.map((c) => `
                <tr>
                  <td><strong>${escapeHtml(c.label)}</strong> <span style="color:var(--text-muted);font-size:10px;">(×${c.weight ?? 1})</span></td>
                  ${alts.map((a) => {
                    const cell = (scores[a.id] || {})[c.key];
                    const val = cell && typeof cell === "object" ? cell.value : cell;
                    const srcType = cell && typeof cell === "object" && cell.source_type
                      ? cell.source_type
                      : measuredSet.has(c.key) ? "measured" : estimatedSet.has(c.key) ? "estimated" : "estimated";
                    const tagCls = srcType === "measured" ? "" : "amber";
                    return `<td><strong>${escapeHtml(val ?? "—")}</strong> <span class="hud-tag ${tagCls}" style="font-size:8.5px;padding:1px 4px;">${escapeHtml(srcType.toUpperCase())}</span></td>`;
                  }).join("")}
                </tr>`).join("")}
              <tr>
                <td><strong>WEIGHTED SCORE</strong></td>
                ${alts.map((a) => `<td class="${bestAlt && bestAlt.id === a.id ? "cell-best" : ""}">${totals[a.id].toFixed(2)}</td>`).join("")}
              </tr>
            </tbody>
          </table>
        </div>
        ${payload.recommendation ? `<div class="hud-callout hud-reveal-extra" style="margin-top:8px;"><h3>RECOMMENDATION</h3>${renderMarkdown(payload.recommendation)}</div>` : ""}
        ${(payload.trade_offs || []).length ? `<div class="hud-card hud-max-only" style="margin-top:8px;"><h3>TRADE-OFFS</h3><ul style="margin:4px 0 0 16px;font-size:12px;">${payload.trade_offs.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul></div>` : ""}
      `;
    },
  });
})();
