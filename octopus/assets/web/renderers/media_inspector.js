(function () {
  window.OctopusViz.register("media_inspector", {
    render(root, payload) {
      const { escapeHtml, safeHref } = window.OctopusViz;
      const items = payload.items || [];
      let idx = Math.max(0, Math.min(Number(payload.active_index || 0), Math.max(0, items.length - 1)));
      let zoom = 1.0;
      let grid = false;

      const draw = () => {
        const it = items[idx];
        if (!it) {
          root.innerHTML = `<div class="hud-card">No media items available.</div>`;
          return;
        }
        const safeUrl = it.url && it.url.startsWith("data:image/") ? it.url : safeHref(it.url);
        root.innerHTML = `
          <div class="hud-toolbar">
            <div class="hud-toolbar-group">
              ${items.map((m, i) => `<button class="hud-btn ${i === idx ? "active" : ""}" data-mi="${i}">${escapeHtml(m.title || `Media ${i + 1}`)}</button>`).join("")}
            </div>
            <div class="hud-toolbar-group">
              <button id="mi-zin" class="hud-btn">+</button>
              <button id="mi-zout" class="hud-btn">-</button>
              <button id="mi-grid" class="hud-btn ${grid ? "active" : ""}">GRID</button>
            </div>
          </div>
          <div class="hud-panel" style="position:relative;overflow:auto;max-height:240px;text-align:center;background:${grid ? "repeating-linear-gradient(0deg, rgba(0,229,255,0.08) 0 1px, transparent 1px 20px), repeating-linear-gradient(90deg, rgba(0,229,255,0.08) 0 1px, transparent 1px 20px), rgba(2,10,18,0.85)" : "rgba(2,10,18,0.85)"};">
            <img src="${escapeHtml(safeUrl)}" alt="${escapeHtml(it.title || "")}" style="max-width:100%;transform:scale(${zoom});transform-origin:center;border-radius:4px;" />
          </div>
          <div class="facts-grid hud-reveal-extra">
            ${it.width && it.height ? `<div class="fact-box"><div class="fact-label">DIMENSIONS</div><div class="fact-value">${it.width} × ${it.height}</div></div>` : ""}
            ${it.format ? `<div class="fact-box"><div class="fact-label">FORMAT</div><div class="fact-value">${escapeHtml(it.format.toUpperCase())}</div></div>` : ""}
            ${it.color_space ? `<div class="fact-box"><div class="fact-label">COLOR SPACE</div><div class="fact-value">${escapeHtml(it.color_space)}</div></div>` : ""}
            ${it.size_bytes != null ? `<div class="fact-box"><div class="fact-label">SIZE</div><div class="fact-value">${(it.size_bytes / 1024).toFixed(1)} KB</div></div>` : ""}
          </div>
        `;
        root.querySelectorAll("[data-mi]").forEach((b) => {
          b.onclick = () => { idx = Number(b.getAttribute("data-mi")); zoom = 1.0; draw(); };
        });
        const zi = document.getElementById("mi-zin");
        const zo = document.getElementById("mi-zout");
        const gr = document.getElementById("mi-grid");
        if (zi) zi.onclick = () => { zoom = Math.min(3.0, zoom + 0.25); draw(); };
        if (zo) zo.onclick = () => { zoom = Math.max(0.5, zoom - 0.25); draw(); };
        if (gr) gr.onclick = () => { grid = !grid; draw(); };
      };
      draw();
    },
  });
})();
