(function () {
  window.OctopusViz.register("information", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref, renderIndicators } = window.OctopusViz;
      const tags = (payload.tags || [])
        .map((t) => `<span class="hud-tag">${escapeHtml(t)}</span>`)
        .join("");

      const facts = (payload.facts || [])
        .map(
          (f) => `
          <div class="fact-box">
            <div class="fact-label">${escapeHtml(f.label)}</div>
            <div class="fact-value">${escapeHtml(f.value)}</div>
          </div>`
        )
        .join("");

      const images = (payload.related_images || payload.images || [])
        .slice(0, 4)
        .map(
          (img) => `
          <div class="gallery-card" style="cursor:default;">
            <img src="${escapeHtml(safeHref(typeof img === "string" ? img : img.url))}" alt="${escapeHtml(img.title || "")}" style="height:110px;" loading="lazy" />
            ${img.title ? `<div class="gallery-caption" style="color:var(--accent-cyan);font-size:10.5px;">${escapeHtml(img.title)}</div>` : ""}
          </div>`
        )
        .join("");

      const sections = (payload.sections || [])
        .map((sec, idx) => {
          const num = String(idx + 1).padStart(2, "0");
          const bullets = (sec.bullets || []).length
            ? `<ul style="margin:4px 0 0 16px;padding:0;line-height:1.5;font-size:12.5px;color:#D6F6FC;">${sec.bullets.map((b) => `<li style="margin-bottom:3px;">${renderMarkdown(b)}</li>`).join("")}</ul>`
            : "";
          return `
            <section class="holo-section" style="animation-delay:${idx * 55}ms;">
              <h3 class="holo-sec-toggle" data-sec="${idx}" style="cursor:pointer;">${num} // ${escapeHtml(sec.heading)} <span style="color:var(--accent-amber);font-size:9px;">▾</span></h3>
              <div class="holo-sec-body" data-sec-body="${idx}">
                ${sec.body_markdown ? `<div style="line-height:1.55;font-size:12.5px;color:#D5F4FA;">${renderMarkdown(sec.body_markdown)}</div>` : ""}
                ${bullets}
              </div>
            </section>`;
        })
        .join("");

      const sources = (payload.sources || []).length
        ? `<div style="margin-top:10px;padding-top:8px;border-top:1px solid rgba(0,229,255,0.2);display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
             <span style="font-family:var(--font-mono);font-size:9.5px;color:var(--text-muted);letter-spacing:0.1em;">SOURCES //</span>
             ${payload.sources
               .map(
                 (s) =>
                   `<a class="hud-btn" style="text-decoration:none;color:var(--accent-cyan);font-size:10px;padding:2px 7px;" href="${escapeHtml(safeHref(s.url))}" target="_blank" rel="noopener">${escapeHtml(s.title || s.url)} ↗</a>`
               )
               .join("")}
           </div>`
        : "";

      root.innerHTML = `
        <div class="hud-panel" style="border-left:2px solid var(--accent-mint);">
          <div style="font-size:13px;line-height:1.58;color:var(--text-main);">${renderMarkdown(payload.summary || "")}</div>
          ${tags ? `<div class="hud-tags">${tags}</div>` : ""}
        </div>
        ${facts ? `<div class="facts-grid">${facts}</div>` : ""}
        ${renderIndicators(payload)}
        ${images ? `<div class="gallery-grid" style="grid-template-columns:repeat(auto-fit,minmax(140px,1fr));margin-top:8px;">${images}</div>` : ""}
        ${sections}
        ${sources}
      `;

      root.querySelectorAll(".holo-sec-toggle").forEach((hdr) => {
        hdr.onclick = () => {
          const id = hdr.getAttribute("data-sec");
          const body = root.querySelector(`[data-sec-body="${id}"]`);
          if (body) {
            body.style.display = body.style.display === "none" ? "block" : "none";
          }
        };
      });
    },
  });
})();
