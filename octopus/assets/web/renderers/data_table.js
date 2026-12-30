(function () {
  window.OctopusViz.register("data_table", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const cols = (payload.columns || []).map((c) => ({ ...c, visible: c.visible !== false }));
      const rows = payload.rows || [];
      const pageSize = Math.max(5, Number(payload.page_size || 12));
      let query = "";
      let sortKey = payload.default_sort || "";
      let sortAsc = true;
      let page = 0;

      const draw = () => {
        const visibleCols = cols.filter((c) => c.visible);
        let filtered = rows.filter((r) => {
          if (!query) return true;
          return visibleCols.some((c) => String(r[c.key] ?? "").toLowerCase().includes(query));
        });
        if (sortKey) {
          filtered = [...filtered].sort((a, b) => {
            const va = a[sortKey] ?? "";
            const vb = b[sortKey] ?? "";
            const na = Number(va), nb = Number(vb);
            const cmp = (!Number.isNaN(na) && !Number.isNaN(nb) && va !== "" && vb !== "")
              ? na - nb
              : String(va).localeCompare(String(vb));
            return sortAsc ? cmp : -cmp;
          });
        }
        const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
        page = Math.max(0, Math.min(page, totalPages - 1));
        const slice = filtered.slice(page * pageSize, (page + 1) * pageSize);

        root.innerHTML = `
          <div class="hud-toolbar">
            <div class="hud-toolbar-group">
              <span class="hud-pill-stat">ROWS: <b>${filtered.length}/${rows.length}</b></span>
              ${payload.searchable !== false ? `<input id="dt-q" class="hud-input" value="${escapeHtml(query)}" placeholder="Search table..." style="width:140px;padding:2px 7px;font-size:10.5px;" />` : ""}
            </div>
            <div class="hud-toolbar-group hud-reveal-extra">
              ${cols.map((c, idx) => `<button class="hud-btn ${c.visible ? "active" : ""}" data-col="${idx}" style="padding:2px 6px;font-size:9.5px;">${escapeHtml(c.label || c.key)}</button>`).join("")}
            </div>
          </div>
          <div class="hud-card" style="overflow-x:auto;">
            <table class="hud-table">
              <thead><tr>${visibleCols.map((c) => `<th data-sort="${escapeHtml(c.key)}" style="cursor:pointer;">${escapeHtml(c.label || c.key)} ${sortKey === c.key ? (sortAsc ? "▲" : "▼") : ""}</th>`).join("")}</tr></thead>
              <tbody>
                ${slice.map((r) => `<tr>${visibleCols.map((c) => `<td>${escapeHtml(r[c.key] ?? "")}</td>`).join("")}</tr>`).join("")}
              </tbody>
            </table>
          </div>
          <div class="hud-toolbar" style="margin-top:8px;">
            <span class="hud-pill-stat">PAGE <b>${page + 1}/${totalPages}</b></span>
            <div class="hud-toolbar-group">
              <button id="dt-prev" class="hud-btn" ${page === 0 ? "disabled" : ""}>PREV</button>
              <button id="dt-next" class="hud-btn" ${page >= totalPages - 1 ? "disabled" : ""}>NEXT</button>
            </div>
          </div>
        `;
        const inp = document.getElementById("dt-q");
        if (inp) {
          inp.oninput = () => {
            query = inp.value.toLowerCase();
            page = 0;
            draw();
            const again = document.getElementById("dt-q");
            if (again) { again.focus(); again.setSelectionRange(again.value.length, again.value.length); }
          };
        }
        root.querySelectorAll("[data-sort]").forEach((th) => {
          th.onclick = () => {
            const k = th.getAttribute("data-sort");
            if (sortKey === k) sortAsc = !sortAsc;
            else { sortKey = k; sortAsc = true; }
            draw();
          };
        });
        root.querySelectorAll("[data-col]").forEach((b) => {
          b.onclick = () => {
            const i = Number(b.getAttribute("data-col"));
            if (cols.filter((c) => c.visible).length > 1 || !cols[i].visible) {
              cols[i].visible = !cols[i].visible;
              draw();
            }
          };
        });
        const pv = document.getElementById("dt-prev");
        const nx = document.getElementById("dt-next");
        if (pv) pv.onclick = () => { page = Math.max(0, page - 1); draw(); };
        if (nx) nx.onclick = () => { page = Math.min(totalPages - 1, page + 1); draw(); };
      };
      draw();
    },
  });
})();
