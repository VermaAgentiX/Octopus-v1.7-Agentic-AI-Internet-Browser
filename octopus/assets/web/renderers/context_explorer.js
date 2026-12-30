(function () {
  window.OctopusViz.register("context_explorer", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const items = payload.items || [];
      let query = String(payload.filter_query || "").toLowerCase();
      let selectedIdx = 0;

      const draw = () => {
        const filtered = items.filter((it) => {
          if (!query) return true;
          return `${it.source_name} ${it.source_type} ${it.reason} ${it.content_preview}`.toLowerCase().includes(query);
        });
        if (selectedIdx >= filtered.length) selectedIdx = 0;
        const active = filtered[selectedIdx];

        const listHtml = filtered
          .map(
            (it, idx) => `
            <div class="hud-card" data-ci="${idx}" style="cursor:pointer;margin-bottom:6px;border-left:2px solid ${idx === selectedIdx ? "#00FFD1" : it.active === false ? "#FF5263" : "#7C8CFF"};opacity:${it.active === false ? 0.55 : 1};">
              <div style="display:flex;justify-content:space-between;gap:4px;align-items:center;">
                <span style="font-size:11.5px;font-weight:700;color:#E8FCFF;">${escapeHtml(it.source_name)}</span>
                <span class="hud-tag">${escapeHtml(String(it.source_type || "file").toUpperCase())}</span>
              </div>
              <div style="font-size:11px;color:var(--text-muted);margin-top:3px;">Why: ${escapeHtml(it.reason || it.relevance || "Selected by agent")}</div>
            </div>`
          )
          .join("");

        const detailHtml = active
          ? `<div class="hud-card">
               <h3>${escapeHtml(active.source_name)}</h3>
               <div class="hud-tags" style="margin-bottom:8px;">
                 <span class="hud-tag">${escapeHtml(active.source_type || "file")}</span>
                 <span class="hud-tag ${active.active === false ? "danger" : ""}">${active.active === false ? "REMOVED" : "ACTIVE"}</span>
                 ${active.tokens ? `<span class="hud-tag amber">${active.tokens} tokens</span>` : ""}
               </div>
               <div style="font-size:12px;color:var(--accent-mint);margin-bottom:6px;">Selection Rationale: ${escapeHtml(active.reason || active.relevance || "Relevant to current task")}</div>
               ${active.source_ref ? `<div style="font-family:var(--font-mono);font-size:10px;color:var(--text-muted);margin-bottom:6px;">REF: ${escapeHtml(active.source_ref)}</div>` : ""}
               ${active.content_preview ? `<pre>${escapeHtml(active.content_preview)}</pre>` : `<div style="font-size:11.5px;color:var(--text-muted);">No inline preview attached.</div>`}
             </div>`
          : `<div class="hud-card">No context items match the filter.</div>`;

        root.innerHTML = `
          <div class="hud-toolbar">
            <span class="hud-pill-stat">CONTEXT ITEMS: <b>${filtered.length}/${items.length}</b></span>
            <input id="ce-q" class="hud-input" value="${escapeHtml(query)}" placeholder="Filter context..." style="min-width:150px;padding:3px 7px;font-size:10.5px;" />
          </div>
          <div class="hud-split">
            <div>${listHtml}</div>
            <div class="hud-reveal-extra">${detailHtml}</div>
          </div>
        `;
        const inp = document.getElementById("ce-q");
        if (inp) {
          inp.oninput = () => {
            query = inp.value.toLowerCase();
            draw();
            const again = document.getElementById("ce-q");
            if (again) { again.focus(); again.setSelectionRange(again.value.length, again.value.length); }
          };
        }
        root.querySelectorAll("[data-ci]").forEach((el) => {
          el.onclick = () => { selectedIdx = Number(el.getAttribute("data-ci")); draw(); };
        });
      };
      draw();
    },
  });
})();
