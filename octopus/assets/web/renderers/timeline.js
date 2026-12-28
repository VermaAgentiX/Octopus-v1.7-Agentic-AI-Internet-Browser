(function () {
  window.OctopusViz.register("timeline", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref } = window.OctopusViz;
      const events = payload.events || [];
      const categories = Array.from(new Set(events.map((e) => e.category).filter(Boolean)));
      let activeCat = "ALL";
      let selectedId = events.length ? events[0].id : null;
      const orientation = payload.orientation === "horizontal" ? "timeline-horizontal" : "timeline-vertical";

      function draw() {
        const filtered = activeCat === "ALL" ? events : events.filter((e) => e.category === activeCat);
        const selected = filtered.find((e) => e.id === selectedId) || filtered[0] || null;
        if (selected) selectedId = selected.id;

        const catButtons = ["ALL", ...categories]
          .map((c) => `<button class="hud-btn ${activeCat === c ? "active" : ""}" data-cat="${escapeHtml(c)}" style="padding:2px 8px;font-size:10px;">${escapeHtml(c)}</button>`)
          .join("");

        const items = filtered
          .map(
            (ev, idx) => `
            <div class="timeline-item ${selected && selected.id === ev.id ? "selected" : ""}" data-ev-id="${escapeHtml(ev.id)}" style="animation: holoReveal 200ms ease-out ${idx * 40}ms both;">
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

        const detailHtml = selected && selected.details
          ? `<div class="hud-panel" style="margin-top:8px;border-left:2px solid var(--accent-amber);font-size:12px;">
               <span class="hud-tag amber">${escapeHtml(selected.date)}</span>
               <span style="margin-left:6px;font-weight:700;color:#E8FCFF;">${escapeHtml(selected.title)}</span>
               <div style="color:#D5F4FA;margin-top:4px;line-height:1.5;">${renderMarkdown(selected.details)}</div>
             </div>`
          : "";

        root.innerHTML = `
          ${categories.length ? `<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:8px;">${catButtons}</div>` : ""}
          <div class="${orientation}">${items || `<div class="hud-panel">No timeline events.</div>`}</div>
          ${detailHtml}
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
      }

      draw();
    },
  });
})();
