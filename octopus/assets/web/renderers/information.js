(function () {
  function extractHost(url) {
    try {
      return new URL(url).hostname.replace(/^www\./, "");
    } catch (_) {
      return "link";
    }
  }

  window.OctopusViz.register("information", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref, renderIndicators } = window.OctopusViz;
      const tags = (payload.tags || [])
        .map((t) => `<span class="hud-tag hud-interactive-tag" data-tag="${escapeHtml(t)}" title="Click to copy tag">${escapeHtml(t)}</span>`)
        .join("");

      const facts = (payload.facts || [])
        .map(
          (f, idx) => `
          <div class="fact-box hud-copy-fact" data-fact="${escapeHtml(`${f.label}: ${f.value}`)}" title="Click to copy" style="cursor:pointer;border-top:2px solid ${idx % 2 === 0 ? "var(--accent-cyan)" : "var(--accent-mint)"};">
            <div class="fact-label">◈ ${escapeHtml(f.label)}</div>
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

      const rawSections = payload.sections || [];
      const sections = rawSections
        .map((sec, idx) => {
          const num = String(idx + 1).padStart(2, "0");
          const bullets = (sec.bullets || []).length
            ? `<ul style="margin:5px 0 0 16px;padding:0;line-height:1.52;font-size:12.5px;color:#D6F6FC;">${sec.bullets.map((b) => `<li style="margin-bottom:3px;">${renderMarkdown(b)}</li>`).join("")}</ul>`
            : "";
          return `
            <section class="holo-section" style="animation-delay:${idx * 55}ms;">
              <h3 class="holo-sec-toggle" data-sec="${idx}" style="cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <span>${num} // ${escapeHtml(sec.heading)}</span>
                <span class="holo-sec-chev" style="color:var(--accent-amber);font-size:10px;transition:transform 160ms ease;">▾</span>
              </h3>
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
               .map((s) => {
                 const href = safeHref(s.url);
                 const host = extractHost(href);
                 return `<a class="hud-btn" style="text-decoration:none;color:var(--accent-cyan);font-size:10px;padding:2px 8px;" href="${escapeHtml(href)}" target="_blank" rel="noopener">${escapeHtml(s.title || host)} <span style="color:var(--accent-amber);">[${escapeHtml(host)}]</span> ↗</a>`;
               })
               .join("")}
           </div>`
        : "";

      const sectionCtrl = rawSections.length >= 2
        ? `<div class="hud-toolbar" style="margin-top:8px;margin-bottom:4px;padding:3px 8px;">
             <span class="hud-pill-stat">DOSSIER SECTIONS: <b>${rawSections.length}</b></span>
             <button id="info-toggle-all" class="hud-btn" style="padding:2px 8px;font-size:9.5px;">COLLAPSE ALL</button>
           </div>`
        : "";

      root.innerHTML = `
        <div class="hud-callout">
          <div style="font-size:13px;line-height:1.58;color:var(--text-main);">${renderMarkdown(payload.summary || "")}</div>
          ${tags ? `<div class="hud-tags">${tags}</div>` : ""}
        </div>
        ${facts ? `<div class="facts-grid">${facts}</div>` : ""}
        ${renderIndicators(payload)}
        ${images ? `<div class="gallery-grid" style="grid-template-columns:repeat(auto-fit,minmax(140px,1fr));margin-top:8px;">${images}</div>` : ""}
        ${sectionCtrl}
        ${sections}
        ${sources}
      `;

      const toggleSection = (hdr, forceOpen) => {
        const id = hdr.getAttribute("data-sec");
        const body = root.querySelector(`[data-sec-body="${id}"]`);
        const chev = hdr.querySelector(".holo-sec-chev");
        if (!body) return;
        const open = forceOpen !== undefined ? forceOpen : body.style.display === "none";
        body.style.display = open ? "block" : "none";
        if (chev) chev.style.transform = open ? "rotate(0deg)" : "rotate(-90deg)";
      };

      root.querySelectorAll(".holo-sec-toggle").forEach((hdr) => {
        hdr.onclick = () => toggleSection(hdr);
      });

      const allBtn = document.getElementById("info-toggle-all");
      if (allBtn) {
        let expanded = true;
        allBtn.onclick = () => {
          expanded = !expanded;
          root.querySelectorAll(".holo-sec-toggle").forEach((hdr) => toggleSection(hdr, expanded));
          allBtn.textContent = expanded ? "COLLAPSE ALL" : "EXPAND ALL";
        };
      }

      root.querySelectorAll(".hud-copy-fact").forEach((box) => {
        box.onclick = () => {
          const val = box.getAttribute("data-fact") || "";
          if (window.OctopusViz.copyText) window.OctopusViz.copyText(val);
          box.classList.add("hud-copied");
          window.setTimeout(() => box.classList.remove("hud-copied"), 650);
        };
      });

      root.querySelectorAll(".hud-interactive-tag").forEach((tag) => {
        tag.onclick = () => {
          const val = tag.getAttribute("data-tag") || "";
          if (window.OctopusViz.copyText) window.OctopusViz.copyText(val);
          if (window.OctopusViz.emitUiEvent) window.OctopusViz.emitUiEvent("tag_click", { tag: val });
          tag.classList.add("hud-copied");
          window.setTimeout(() => tag.classList.remove("hud-copied"), 650);
        };
      });
    },
  });
})();
