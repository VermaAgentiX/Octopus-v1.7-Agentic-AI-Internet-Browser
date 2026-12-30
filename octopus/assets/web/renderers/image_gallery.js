(function () {
  window.OctopusViz.register("image_gallery", {
    render(root, payload) {
      const { escapeHtml, safeHref } = window.OctopusViz;
      let cols = Math.min(6, Math.max(1, Number(payload.columns || 3)));
      const images = payload.images || [];
      let currentIdx = 0;

      function draw() {
        const cards = images
          .map(
            (img, idx) => `
            <div class="gallery-card" data-idx="${idx}" style="position:relative;">
              <img src="${escapeHtml(safeHref(img.url))}" alt="${escapeHtml(img.title || "")}" loading="lazy" />
              <span style="position:absolute;top:6px;right:6px;background:rgba(3,20,30,0.82);border:1px solid rgba(0,229,255,0.45);border-radius:3px;padding:1px 5px;font-family:var(--font-mono);font-size:9px;color:var(--accent-mint);">#${idx + 1}</span>
              <div class="gallery-caption">
                ${img.title ? `<div style="font-weight:600;color:var(--accent-cyan);">${escapeHtml(img.title)}</div>` : ""}
                ${img.caption ? `<div style="color:var(--text-muted);margin-top:2px;">${escapeHtml(img.caption)}</div>` : ""}
                ${img.source_url ? `<a class="hud-source-chip" style="font-size:10px;padding:1px 6px;margin-top:4px;" href="${escapeHtml(safeHref(img.source_url))}" data-source-url="${escapeHtml(safeHref(img.source_url))}" data-source-title="${escapeHtml(img.title || "Image Source")}" onclick="event.stopPropagation();">Source ↗</a>` : ""}
              </div>
            </div>`
          )
          .join("");

        root.innerHTML = `
          <div class="hud-toolbar">
            <span class="hud-pill-stat">OPTICAL RECON · <b>${images.length}</b> ASSETS</span>
            <div class="hud-toolbar-group">
              ${[2, 3, 4]
                .map((c) => `<button class="hud-btn ${cols === c ? "active" : ""}" data-cols="${c}" style="padding:2px 7px;font-size:9.5px;">${c}×GRID</button>`)
                .join("")}
            </div>
          </div>
          <div class="gallery-grid" style="grid-template-columns: repeat(${cols}, minmax(0, 1fr));">
            ${cards || `<div class="hud-card">No images provided.</div>`}
          </div>
          <div id="hud-lightbox" class="lightbox">
            <img id="hud-lb-img" src="" alt="" />
            <div id="hud-lb-cap" style="margin-top:10px;color:var(--text-main);font-size:14px;"></div>
            <div id="hud-lb-idx" style="margin-top:4px;font-family:var(--font-mono);font-size:10px;color:var(--accent-mint);"></div>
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
        const lbIdx = document.getElementById("hud-lb-idx");

        function showAt(idx) {
          if (!images.length) return;
          currentIdx = (idx + images.length) % images.length;
          const item = images[currentIdx];
          lbImg.src = safeHref(item.url);
          lbCap.textContent = [item.title, item.caption].filter(Boolean).join(" — ");
          if (lbIdx) lbIdx.textContent = `FRAME ${currentIdx + 1} / ${images.length}`;
          lb.classList.add("open");
        }

        document.getElementById("hud-lb-close").onclick = () => lb.classList.remove("open");
        document.getElementById("hud-lb-prev").onclick = (e) => { e.stopPropagation(); showAt(currentIdx - 1); };
        document.getElementById("hud-lb-next").onclick = (e) => { e.stopPropagation(); showAt(currentIdx + 1); };
        lb.onclick = (e) => { if (e.target === lb) lb.classList.remove("open"); };

        root.querySelectorAll("[data-cols]").forEach((btn) => {
          btn.onclick = () => {
            cols = Number(btn.getAttribute("data-cols"));
            draw();
          };
        });
        root.querySelectorAll(".gallery-card").forEach((card) => {
          card.onclick = () => showAt(Number(card.getAttribute("data-idx")));
        });

        window.onkeydown = (ev) => {
          if (!lb.classList.contains("open")) return;
          if (ev.key === "Escape") lb.classList.remove("open");
          else if (ev.key === "ArrowLeft") showAt(currentIdx - 1);
          else if (ev.key === "ArrowRight") showAt(currentIdx + 1);
        };
      }

      draw();
    },
  });
})();
