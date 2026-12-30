(function () {
  window.OctopusViz.register("database_explorer", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const tables = payload.tables || [];
      const rels = payload.relationships || [];
      const qCols = payload.query_columns || [];
      const qRows = payload.query_rows || [];
      let activeTable = 0;

      const draw = () => {
        const tbl = tables[activeTable];
        const tableList = tables
          .map((t, i) => `
            <div class="hud-card" data-db="${i}" style="cursor:pointer;margin-bottom:6px;border-left:2px solid ${i === activeTable ? "#00FFD1" : "rgba(0,229,255,0.35)"};">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong style="font-family:var(--font-mono);font-size:11.5px;">${escapeHtml(t.name)}</strong>
                ${t.row_count != null ? `<span class="hud-tag">${t.row_count} rows</span>` : ""}
              </div>
              <div style="font-size:10.5px;color:var(--text-muted);margin-top:2px;">${(t.columns || []).length} columns</div>
            </div>`)
          .join("");

        const schemaHtml = tbl
          ? `<div class="hud-card">
               <h3>TABLE SCHEMA // ${escapeHtml(tbl.name)}</h3>
               <table class="hud-table">
                 <thead><tr><th>Column</th><th>Type</th><th>Keys</th></tr></thead>
                 <tbody>
                   ${(tbl.columns || []).map((c) => `
                     <tr>
                       <td style="font-family:var(--font-mono);color:#E8FCFF;">${escapeHtml(c.name)}</td>
                       <td style="font-family:var(--font-mono);color:var(--accent-mint);">${escapeHtml(c.type || "TEXT")}</td>
                       <td>${c.primary_key ? `<span class="hud-tag">PK</span> ` : ""}${c.foreign_key ? `<span class="hud-tag amber">FK→${escapeHtml(c.foreign_key)}</span>` : ""}</td>
                     </tr>`).join("")}
                 </tbody>
               </table>
             </div>`
          : "";

        const relHtml = rels.length
          ? `<div class="hud-card hud-reveal-extra" style="margin-top:8px;">
               <h3>RELATIONSHIPS</h3>
               ${rels.map((r) => `<div style="font-family:var(--font-mono);font-size:11px;padding:2px 0;">${escapeHtml(r.from_table)}.${escapeHtml(r.from_column)} → ${escapeHtml(r.to_table)}.${escapeHtml(r.to_column)} <span class="hud-tag">${escapeHtml(r.cardinality)}</span></div>`).join("")}
             </div>`
          : "";

        const queryHtml = qRows.length
          ? `<div class="hud-card hud-reveal-extra" style="margin-top:8px;overflow-x:auto;">
               <h3>QUERY RESULTS (${qRows.length})</h3>
               ${payload.query ? `<pre style="margin-bottom:6px;">${escapeHtml(payload.query)}</pre>` : ""}
               <table class="hud-table">
                 <thead><tr>${(qCols.length ? qCols : Object.keys(qRows[0] || {})).map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
                 <tbody>
                   ${qRows.slice(0, 25).map((r) => {
                     const cells = Array.isArray(r) ? r : (qCols.length ? qCols : Object.keys(r)).map((k) => r[k]);
                     return `<tr>${cells.map((v) => `<td>${escapeHtml(v)}</td>`).join("")}</tr>`;
                   }).join("")}
                 </tbody>
               </table>
             </div>`
          : "";

        root.innerHTML = `
          <div class="hud-toolbar">
            <span class="hud-pill-stat">ENGINE: <b>${escapeHtml(String(payload.engine || "sqlite").toUpperCase())}</b></span>
            ${payload.database_name ? `<span class="hud-pill-stat">DB: <b>${escapeHtml(payload.database_name)}</b></span>` : ""}
            <span class="hud-pill-stat">TABLES: <b>${tables.length}</b></span>
          </div>
          <div class="hud-split">
            <div>${tableList}</div>
            <div>${schemaHtml}${relHtml}${queryHtml}</div>
          </div>
        `;
        root.querySelectorAll("[data-db]").forEach((el) => {
          el.onclick = () => { activeTable = Number(el.getAttribute("data-db")); draw(); };
        });
      };
      draw();
    },
  });
})();
