(function () {
  window.OctopusViz.register("comparison", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref, extractHost } = window.OctopusViz;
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

      const numericCriteria = criteria.filter((c) => criterionStats[c.key].maxVal && criterionStats[c.key].maxVal > 0);
      const canRadar = Boolean(window.Plotly && entities.length >= 2 && numericCriteria.length >= 3);
      let viewMode = "matrix";
      let diffOnly = false;

      const duelBar = entities.length === 2
        ? `<div class="hud-duel-bar">
             <div style="text-align:left;">
               <div style="font-family:var(--font-mono);font-size:9.5px;color:var(--accent-cyan);">CONTENDER 01 · ${winCounts[entities[0].id] || 0} LEADS</div>
               <div style="font-size:15px;font-weight:800;color:#E8FCFF;">${escapeHtml(entities[0].name)}</div>
             </div>
             <span class="hud-tag" style="border-color:var(--accent-mint);color:var(--accent-mint);font-weight:800;">VS</span>
             <div style="text-align:right;">
               <div style="font-family:var(--font-mono);font-size:9.5px;color:var(--accent-amber);">CONTENDER 02 · ${winCounts[entities[1].id] || 0} LEADS</div>
               <div style="font-size:15px;font-weight:800;color:#E8FCFF;">${escapeHtml(entities[1].name)}</div>
             </div>
           </div>`
        : "";

      const entityCards = entities
        .map((e, idx) => {
          const wins = winCounts[e.id] || 0;
          const pros = Array.isArray(e.pros) ? e.pros : [];
          const cons = Array.isArray(e.cons) ? e.cons : [];
          const prosHtml = pros.length
            ? `<div style="margin-top:8px;font-size:11.5px;color:var(--accent-success);">+ ${pros.map(escapeHtml).join(" · ")}</div>`
            : "";
          const consHtml = cons.length
            ? `<div style="margin-top:4px;font-size:11.5px;color:var(--accent-amber);">− ${cons.map(escapeHtml).join(" · ")}</div>`
            : "";
          const accent = idx % 2 === 0 ? "var(--accent-cyan)" : "var(--accent-amber)";
          return `
            <div class="kpi-card" style="border-top:2px solid ${wins > 0 ? "var(--accent-mint)" : accent};">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <span class="kpi-label">${escapeHtml(e.badge || "SUBJECT")}</span>
                <span class="hud-tag ${wins > 0 ? "" : "amber"}">${wins} ${wins === 1 ? "LEAD" : "LEADS"}</span>
              </div>
              <div style="font-size:17px;font-weight:800;color:var(--text-main);margin-top:5px;">${escapeHtml(e.name)}</div>
              ${e.subtitle ? `<div style="font-size:11.5px;color:var(--text-muted);margin-top:3px;">${escapeHtml(e.subtitle)}</div>` : ""}
              ${e.source_url && safeHref(e.source_url) !== "#" ? `<div style="margin-top:5px;"><a class="hud-source-chip" style="padding:1px 6px;font-size:9.5px;" href="${escapeHtml(safeHref(e.source_url))}" data-source-url="${escapeHtml(safeHref(e.source_url))}" data-source-title="${escapeHtml(e.name)}">${escapeHtml(extractHost(e.source_url))} ↗</a></div>` : ""}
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

      function draw() {
        const visibleCriteria = diffOnly
          ? criteria.filter((c) => {
              const vals = new Set(entities.map((e) => String(values?.[e.id]?.[c.key] ?? "—")));
              return vals.size > 1;
            })
          : criteria;

        const rows = visibleCriteria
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
                return `<td class="${isBest ? "cell-best" : ""}"><div>${escapeHtml(display + unit)}${isBest ? " <span style='color:var(--accent-mint);font-size:10px;'>★</span>" : ""}</div>${barHtml}</td>`;
              })
              .join("");

            return `
              <tr>
                <td><strong>${escapeHtml(c.label)}</strong>${c.unit ? ` <span style="color:var(--text-muted);font-size:11px;">(${escapeHtml(c.unit)})</span>` : ""}</td>
                ${cells}
              </tr>`;
          })
          .join("");

        const toolbar = `
          <div class="hud-toolbar">
            <div class="hud-toolbar-group">
              <button class="hud-btn ${viewMode === "matrix" ? "active" : ""}" id="cmp-mode-matrix" style="padding:2px 8px;font-size:9.5px;">MATRIX</button>
              ${canRadar ? `<button class="hud-btn ${viewMode === "radar" ? "active" : ""}" id="cmp-mode-radar" style="padding:2px 8px;font-size:9.5px;">RADAR</button>` : ""}
              <button class="hud-btn ${diffOnly ? "active" : ""}" id="cmp-diff-only" style="padding:2px 8px;font-size:9.5px;">DIFFS ONLY</button>
            </div>
            <span class="hud-pill-stat">CRITERIA: <b>${visibleCriteria.length}/${criteria.length}</b></span>
          </div>
        `;

        const mainBody = viewMode === "radar" && canRadar
          ? `<div class="hud-card"><div id="cmp-radar-plot" style="width:100%;height:300px;"></div></div>`
          : `<div class="hud-card" style="overflow-x:auto;">
               <table class="hud-table">
                 <thead>
                   <tr>
                     <th>Specification / Metric</th>
                     ${headerCols}
                   </tr>
                 </thead>
                 <tbody>
                   ${rows || `<tr><td colspan="${entities.length + 1}" style="color:var(--text-muted);">No matching criteria.</td></tr>`}
                 </tbody>
               </table>
             </div>`;

        root.innerHTML = `
          ${duelBar}
          ${entityCards ? `<div class="kpi-row">${entityCards}</div>` : ""}
          ${toolbar}
          ${mainBody}
          ${
            payload.verdict
              ? `<div class="hud-callout" style="margin-top:10px;border-left-color:var(--accent-amber);"><h3>RECOMMENDATION & VERDICT</h3><div style="line-height:1.6;">${renderMarkdown(payload.verdict)}</div></div>`
              : ""
          }
        `;

        document.getElementById("cmp-mode-matrix").onclick = () => {
          viewMode = "matrix";
          draw();
        };
        const radarBtn = document.getElementById("cmp-mode-radar");
        if (radarBtn) {
          radarBtn.onclick = () => {
            viewMode = "radar";
            draw();
          };
        }
        document.getElementById("cmp-diff-only").onclick = () => {
          diffOnly = !diffOnly;
          draw();
        };

        if (viewMode === "radar" && canRadar) {
          const plotEl = document.getElementById("cmp-radar-plot");
          const palette = ["#00E5FF", "#FF9D35", "#00FFD1", "#7C8CFF"];
          const traces = entities.map((e, idx) => ({
            type: "scatterpolar",
            fill: "toself",
            name: e.name,
            line: { color: palette[idx % palette.length], width: 2 },
            theta: numericCriteria.map((c) => c.label),
            r: numericCriteria.map((c) => {
              const raw = Number(values?.[e.id]?.[c.key]);
              const maxV = criterionStats[c.key].maxVal || 1;
              return Number.isFinite(raw) ? Math.round((raw / maxV) * 100) : 0;
            }),
          }));
          window.Plotly.react(
            plotEl,
            traces,
            {
              paper_bgcolor: "rgba(0,0,0,0)",
              font: { color: "#DFFCF8", size: 10.5, family: "Cascadia Mono, Segoe UI, sans-serif" },
              margin: { t: 24, r: 36, b: 24, l: 36 },
              polar: {
                bgcolor: "rgba(3,20,30,0.45)",
                radialaxis: { visible: true, range: [0, 100], gridcolor: "rgba(0,229,255,0.2)" },
                angularaxis: { gridcolor: "rgba(0,229,255,0.2)" },
              },
              legend: { orientation: "h", y: -0.1 },
            },
            { responsive: true, displaylogo: false }
          );
        }
      }

      draw();
    },
  });
})();
