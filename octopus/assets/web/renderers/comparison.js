(function () {
  window.OctopusViz.register("comparison", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown } = window.OctopusViz;
      const entities = payload.entities || [];
      const criteria = payload.criteria || [];
      const values = payload.values || {};

      const winCounts = Object.fromEntries(entities.map((e) => [e.id, 0]));
      const criterionStats = {};

      for (const c of criteria) {
        const nums = entities.map((e) => {
          const v = values?.[e.id]?.[c.key];
          return typeof v === "number" ? v : Number.isFinite(Number(v)) && v !== "" && v !== null ? Number(v) : NaN;
        });
        const valid = nums.filter((n) => !Number.isNaN(n));
        let bestVal = null;
        const maxVal = valid.length ? Math.max(...valid) : null;
        if (typeof c.higher_is_better === "boolean" && valid.length) {
          bestVal = c.higher_is_better ? Math.max(...valid) : Math.min(...valid);
          entities.forEach((e, idx) => {
            if (!Number.isNaN(nums[idx]) && nums[idx] === bestVal) {
              winCounts[e.id] = (winCounts[e.id] || 0) + 1;
            }
          });
        }
        criterionStats[c.key] = { nums, bestVal, maxVal };
      }

      const entityCards = entities
        .map((e) => {
          const wins = winCounts[e.id] || 0;
          const pros = Array.isArray(e.pros) ? e.pros : [];
          const cons = Array.isArray(e.cons) ? e.cons : [];
          const prosHtml = pros.length
            ? `<div style="margin-top:8px;font-size:11.5px;color:var(--accent-success);">+ ${pros.map(escapeHtml).join(" · ")}</div>`
            : "";
          const consHtml = cons.length
            ? `<div style="margin-top:4px;font-size:11.5px;color:var(--accent-amber);">− ${cons.map(escapeHtml).join(" · ")}</div>`
            : "";
          return `
            <div class="kpi-card" style="border-top:2px solid ${wins > 0 ? "var(--accent-mint)" : "var(--accent-cyan)"};">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <span class="kpi-label">${escapeHtml(e.badge || "SUBJECT")}</span>
                <span class="hud-tag ${wins > 0 ? "" : "amber"}">${wins} ${wins === 1 ? "LEAD" : "LEADS"}</span>
              </div>
              <div style="font-size:18px;font-weight:800;color:var(--text-main);margin-top:6px;">${escapeHtml(e.name)}</div>
              ${e.subtitle ? `<div style="font-size:11.5px;color:var(--text-muted);margin-top:3px;">${escapeHtml(e.subtitle)}</div>` : ""}
              ${prosHtml}
              ${consHtml}
            </div>`;
        })
        .join("");

      const headerCols = entities
        .map(
          (e) => `
          <th>
            <div>${escapeHtml(e.name)}</div>
            ${e.badge ? `<span class="hud-tag" style="margin-top:4px;display:inline-block;">${escapeHtml(e.badge)}</span>` : ""}
          </th>`
        )
        .join("");

      const rows = criteria
        .map((c) => {
          const { nums, bestVal, maxVal } = criterionStats[c.key];
          const cells = entities
            .map((e, idx) => {
              const raw = values?.[e.id]?.[c.key];
              const display = raw === undefined || raw === null ? "—" : String(raw);
              const unit = c.unit && raw !== undefined && raw !== null ? ` ${c.unit}` : "";
              const num = nums[idx];
              const isBest = bestVal !== null && !Number.isNaN(num) && num === bestVal;
              const pct = maxVal && !Number.isNaN(num) && maxVal > 0 ? Math.max(8, Math.min(100, Math.round((num / maxVal) * 100))) : 0;
              const barHtml = pct > 0
                ? `<div style="height:5px;background:rgba(6,16,25,0.9);border-radius:3px;margin-top:6px;overflow:hidden;border:1px solid var(--border-glow);">
                     <div style="height:100%;width:${pct}%;background:${isBest ? "linear-gradient(90deg, #00E5FF, #00FFD1)" : "linear-gradient(90deg, #00B8D4, #00E5FF)"};"></div>
                   </div>`
                : "";
              return `<td class="${isBest ? "cell-best" : ""}"><div>${escapeHtml(display + unit)}</div>${barHtml}</td>`;
            })
            .join("");

          return `
            <tr>
              <td><strong>${escapeHtml(c.label)}</strong>${c.unit ? ` <span style="color:var(--text-muted);font-size:11px;">(${escapeHtml(c.unit)})</span>` : ""}</td>
              ${cells}
            </tr>`;
        })
        .join("");

      root.innerHTML = `
        ${entityCards ? `<div class="kpi-row">${entityCards}</div>` : ""}
        <div class="hud-card" style="overflow-x:auto;">
          <table class="hud-table">
            <thead>
              <tr>
                <th>Specification / Metric</th>
                ${headerCols}
              </tr>
            </thead>
            <tbody>
              ${rows || `<tr><td colspan="${entities.length + 1}" style="color:var(--text-muted);">No criteria provided.</td></tr>`}
            </tbody>
          </table>
        </div>
        ${
          payload.verdict
            ? `<div class="hud-card" style="margin-top:12px;border-left:3px solid var(--accent-amber);"><h3>RECOMMENDATION & VERDICT</h3><div style="line-height:1.6;">${renderMarkdown(payload.verdict)}</div></div>`
            : ""
        }
      `;
    },
  });
})();
