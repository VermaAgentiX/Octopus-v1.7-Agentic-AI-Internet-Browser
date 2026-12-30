(function () {
  window.OctopusViz.register("timeline", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref, renderSourcesBar, extractHost } = window.OctopusViz;
      const events = payload.events || [];
      const categories = Array.from(new Set(events.map((e) => e.category).filter(Boolean)));
      let activeCat = "ALL";
      let selectedId = events.length ? events[0].id : null;
      let isHorizontal = payload.orientation === "horizontal";

      function draw() {
        const orientation = isHorizontal ? "timeline-horizontal" : "timeline-vertical";
        const filtered = activeCat === "ALL" ? events : events.filter((e) => e.category === activeCat);
        let selectedIdx = filtered.findIndex((e) => e.id === selectedId);
        if (selectedIdx < 0) selectedIdx = 0;
        const selected = filtered[selectedIdx] || null;
        if (selected) selectedId = selected.id;

        const catButtons = ["ALL", ...categories]
          .map((c) => `<button class="hud-btn ${activeCat === c ? "active" : ""}" data-cat="${escapeHtml(c)}" style="padding:2px 8px;font-size:10px;">${escapeHtml(c)}</button>`)
          .join("");

        const items = filtered
          .map(
            (ev, idx) => `
            <div class="timeline-item ${selected && selected.id === ev.id ? "selected" : ""}" data-ev-id="${escapeHtml(ev.id)}" style="animation: holoReveal 200ms ease-out ${idx * 35}ms both;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <span class="timeline-date">${escapeHtml(ev.date)}</span>
                ${ev.category ? `<span class="hud-tag">${escapeHtml(ev.category)}</span>` : ""}
              </div>
              <div style="margin:3px 0;color:#E8FCFF;font-size:12.5px;font-weight:700;">${escapeHtml(ev.title)}</div>
              ${ev.summary ? `<div style="color:#C8EEF5;font-size:11.5px;line-height:1.45;">${renderMarkdown(ev.summary)}</div>` : ""}
              ${ev.media_url ? `<img src="${escapeHtml(safeHref(ev.media_url))}" style="width:100%;max-height:110px;object-fit:cover;border-radius:4px;margin-top:6px;" />` : ""}
            </div>`
          )
          .join("");

        const detailHtml = selected && (selected.details || selected.summary || selected.source_url)
          ? `<div class="hud-callout" style="margin-top:8px;border-left-color:var(--accent-amber);font-size:12px;">
               <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                 <span class="hud-tag amber">${escapeHtml(selected.date)}</span>
                 <span style="font-weight:700;color:#E8FCFF;">${escapeHtml(selected.title)}</span>
                 ${selected.source_url && safeHref(selected.source_url) !== "#" ? `<a class="hud-source-chip" style="padding:1px 6px;font-size:9.5px;" href="${escapeHtml(safeHref(selected.source_url))}" data-source-url="${escapeHtml(safeHref(selected.source_url))}" data-source-title="${escapeHtml(selected.source_name || selected.title)}">${escapeHtml(selected.source_name || extractHost(selected.source_url))} ↗</a>` : ""}
               </div>
               <div style="color:#D5F4FA;margin-top:5px;line-height:1.5;">${renderMarkdown(selected.details || selected.summary || "")}</div>
             </div>`
          : "";
        const sourcesBarHtml = renderSourcesBar(payload.sources || []);

        root.innerHTML = `
          <div class="hud-toolbar">
            <div class="hud-toolbar-group">
              ${categories.length ? catButtons : `<span class="hud-pill-stat">CHRONO STREAM</span>`}
            </div>
            <div class="hud-toolbar-group">
              ${filtered.length > 1 ? `<button id="tl-prev" class="hud-btn" style="padding:2px 7px;font-size:9.5px;">◀</button>` : ""}
              <span class="hud-pill-stat"><b>${filtered.length ? selectedIdx + 1 : 0}/${filtered.length}</b></span>
              ${filtered.length > 1 ? `<button id="tl-next" class="hud-btn" style="padding:2px 7px;font-size:9.5px;">▶</button>` : ""}
              <button id="tl-orient" class="hud-btn" style="padding:2px 8px;font-size:9.5px;">${isHorizontal ? "VERTICAL" : "RAIL"}</button>
            </div>
          </div>
          <div class="${orientation}">${items || `<div class="hud-panel">No timeline events.</div>`}</div>
          ${detailHtml}
          ${sourcesBarHtml}
        `;

        root.querySelectorAll("[data-cat]").forEach((btn) => {
          btn.onclick = () => {
            activeCat = btn.getAttribute("data-cat");
            draw();
          };
        });
        root.querySelectorAll("[data-ev-id]").forEach((el) => {
          el.onclick = () => {
            selectedId = el.getAttribute("data-ev-id");
            draw();
          };
        });
        const orientBtn = document.getElementById("tl-orient");
        if (orientBtn) {
          orientBtn.onclick = () => {
            isHorizontal = !isHorizontal;
            draw();
          };
        }
        const prevBtn = document.getElementById("tl-prev");
        const nextBtn = document.getElementById("tl-next");
        if (prevBtn && filtered.length > 1) {
          prevBtn.onclick = () => {
            selectedId = filtered[(selectedIdx - 1 + filtered.length) % filtered.length].id;
            draw();
          };
        }
        if (nextBtn && filtered.length > 1) {
          nextBtn.onclick = () => {
            selectedId = filtered[(selectedIdx + 1) % filtered.length].id;
            draw();
          };
        }
      }

      draw();
    },
  });
})();
