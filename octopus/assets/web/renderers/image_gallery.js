(function () {
  window.OctopusViz.register("image_gallery", {
    render(root, payload) {
      const { escapeHtml, safeHref } = window.OctopusViz;
      const cols = Math.min(6, Math.max(1, Number(payload.columns || 3)));
      const images = payload.images || [];
      let currentIdx = 0;

      const cards = images
        .map(
          (img, idx) => `
          <div class="gallery-card" data-idx="${idx}">
            <img src="${escapeHtml(safeHref(img.url))}" alt="${escapeHtml(img.title || "")}" loading="lazy" />
            <div class="gallery-caption">
              ${img.title ? `<div style="font-weight:600;color:var(--accent-cyan);">${escapeHtml(img.title)}</div>` : ""}
              ${img.caption ? `<div style="color:var(--text-muted);margin-top:2px;">${escapeHtml(img.caption)}</div>` : ""}
              ${img.source_url ? `<a class="source-link" style="font-size:10.5px;display:inline-block;margin-top:4px;" href="${escapeHtml(safeHref(img.source_url))}" target="_blank" rel="noopener" onclick="event.stopPropagation();">Source ↗</a>` : ""}
            </div>
          </div>`
        )
        .join("");

      root.innerHTML = `
        <div class="gallery-grid" style="grid-template-columns: repeat(${cols}, minmax(0, 1fr));">
          ${cards || `<div class="hud-card">No images provided.</div>`}
        </div>
        <div id="hud-lightbox" class="lightbox">
          <img id="hud-lb-img" src="" alt="" />
          <div id="hud-lb-cap" style="margin-top:10px;color:var(--text-main);font-size:14px;"></div>
          <div style="display:flex;gap:10px;margin-top:10px;">
            <button id="hud-lb-prev" class="hud-btn">◀ PREV</button>
            <button id="hud-lb-next" class="hud-btn">NEXT ▶</button>
            <button id="hud-lb-close" class="hud-btn">CLOSE ×</button>
          </div>
        </div>
      `;

      const lb = document.getElementById("hud-lightbox");
      const lbImg = document.getElementById("hud-lb-img");
      const lbCap = document.getElementById("hud-lb-cap");

      function showAt(idx) {
        if (!images.length) return;
        currentIdx = (idx + images.length) % images.length;
        const item = images[currentIdx];
        lbImg.src = safeHref(item.url);
        lbCap.textContent = [item.title, item.caption].filter(Boolean).join(" — ");
        lb.classList.add("open");
      }

      document.getElementById("hud-lb-close").onclick = () => lb.classList.remove("open");
      document.getElementById("hud-lb-prev").onclick = (e) => { e.stopPropagation(); showAt(currentIdx - 1); };
      document.getElementById("hud-lb-next").onclick = (e) => { e.stopPropagation(); showAt(currentIdx + 1); };
      lb.onclick = (e) => { if (e.target === lb) lb.classList.remove("open"); };

      root.querySelectorAll(".gallery-card").forEach((card) => {
        card.onclick = () => showAt(Number(card.getAttribute("data-idx")));
      });
    },
  });
})();
