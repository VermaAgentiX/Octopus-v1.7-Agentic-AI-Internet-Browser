(function () {
  function extractHost(url) {
    try {
      return new URL(url).hostname.replace(/^www\./, "");
    } catch (_) {
      return "link";
    }
  }

  window.VisionViz.register("information", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref, renderIndicators, renderSourcesBar, extractHost } = window.VisionViz;
      const tags = (payload.tags || [])
        .map((t) => `<span class="hud-tag hud-interactive-tag" data-tag="${escapeHtml(t)}" title="Click to copy tag">${escapeHtml(t)}</span>`)
        .join("");

      const facts = (payload.facts || [])
        .map(
          (f, idx) => {
            const fSrc = f.source_url && safeHref(f.source_url) !== "#"
              ? `<a class="hud-source-chip" style="margin-top:4px;padding:1px 6px;font-size:9px;" href="${escapeHtml(safeHref(f.source_url))}" data-source-url="${escapeHtml(safeHref(f.source_url))}" data-source-title="${escapeHtml(f.source_name || f.label)}" onclick="event.stopPropagation();">${escapeHtml(f.source_name || extractHost(f.source_url))} ↗</a>`
              : "";
            return `
          <div class="fact-box hud-copy-fact ${idx >= 4 ? "hud-reveal-extra" : ""}" data-fact="${escapeHtml(`${f.label}: ${f.value}`)}" title="Click to copy" style="cursor:pointer;border-top:2px solid ${idx % 2 === 0 ? "var(--accent-cyan)" : "var(--accent-mint)"};">
            <div class="fact-label">◈ ${escapeHtml(f.label)}</div>
            <div class="fact-value">${escapeHtml(f.value)}</div>
            ${fSrc}
          </div>`;
          }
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
      const dims = payload.knowledge_dimensions || [];
      const nextQuestions = payload.next_questions || [];
      const planId = payload.plan_id || "";
      const infoState = (root._infoState = root._infoState || { activeLevel: 1, collapsedSecs: {} });
      let activeLevel = infoState.activeLevel;

      const sections = rawSections
        .map((sec, idx) => {
          const num = String(idx + 1).padStart(2, "0");
          const bullets = (sec.bullets || []).length
            ? `<ul style="margin:5px 0 0 16px;padding:0;line-height:1.52;font-size:12.5px;color:#D6F6FC;">${sec.bullets.map((b) => `<li style="margin-bottom:3px;">${renderMarkdown(b)}</li>`).join("")}</ul>`
            : "";
          return `
            <section class="holo-section ${idx >= 1 ? "hud-reveal-extra" : ""}" style="animation-delay:${idx * 55}ms;">
              <h3 class="holo-sec-toggle" data-sec="${idx}" style="cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <span>${num} // ${escapeHtml(sec.heading)}</span>
                <span class="holo-sec-chev" style="color:var(--accent-amber);font-size:10px;transition:transform 160ms ease;">▾</span>
              </h3>
              <div class="holo-sec-body" data-sec-body="${idx}">
                ${sec.body_markdown ? `<div style="line-height:1.55;font-size:12.5px;color:#D5F4FA;">${renderMarkdown(sec.body_markdown)}</div>` : ""}
                ${bullets}
                ${sec.source_url && safeHref(sec.source_url) !== "#" ? `<div style="margin-top:6px;"><a class="hud-source-chip" style="font-size:9.5px;padding:1px 7px;" href="${escapeHtml(safeHref(sec.source_url))}" data-source-url="${escapeHtml(safeHref(sec.source_url))}" data-source-title="${escapeHtml(sec.source_name || sec.heading)}">${escapeHtml(sec.source_name || extractHost(sec.source_url))} ↗</a></div>` : ""}
              </div>
            </section>`;
        })
        .join("");

      function renderKnowledgeDimensions(lvl) {
        if (!dims.length) return "";
        const cards = dims
          .map((d, idx) => {
            const body = lvl === 3 ? (d.level_3 || d.level_2 || d.level_1 || "") : lvl === 2 ? (d.level_2 || d.level_1 || "") : (d.level_1 || "");
            const eqs = (d.equations || []).length && lvl >= 2
              ? `<div style="margin-top:5px;display:flex;flex-wrap:wrap;gap:5px;">${d.equations.map((eq) => `<code style="background:rgba(0,229,255,0.1);border:1px solid rgba(0,229,255,0.28);padding:2px 6px;border-radius:3px;font-size:11px;color:#00FFD1;">${escapeHtml(eq)}</code>`).join("")}</div>`
              : "";
            const prioColor = d.priority === "ESSENTIAL" ? "var(--accent-mint)" : d.priority === "RELEVANT" ? "var(--accent-cyan)" : "var(--accent-amber)";
            return `
              <div class="holo-section ${idx >= 2 ? "hud-reveal-extra" : ""}" style="margin-top:6px;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                  <span style="font-weight:700;color:#E8FCFF;font-size:12.5px;">${escapeHtml(d.title)}</span>
                  <div style="display:flex;align-items:center;gap:5px;">
                    <span class="hud-tag" style="font-size:9px;border-color:${prioColor};color:${prioColor};">${escapeHtml(d.priority || "RELEVANT")}</span>
                    <button class="hud-btn hud-dim-open" data-dim="${escapeHtml(d.dimension_id)}" style="padding:1px 7px;font-size:9px;">OPEN HUD ↗</button>
                  </div>
                </div>
                <div style="margin-top:4px;font-size:12px;line-height:1.5;color:#D5F4FA;">${renderMarkdown(body)}</div>
                ${eqs}
              </div>`;
          })
          .join("");

        const nextHtml = nextQuestions.length
          ? `<div class="hud-reveal-extra" style="margin-top:8px;padding-top:6px;border-top:1px dashed rgba(0,229,255,0.25);">
               <div class="fact-label" style="margin-bottom:5px;">FURTHER EXPLORATION // CLICK TO EXPLORE</div>
               <div style="display:flex;flex-wrap:wrap;gap:5px;">
                 ${nextQuestions.map((q) => `<button class="hud-btn hud-next-q" data-q="${escapeHtml(q)}" style="font-size:10px;padding:3px 8px;text-align:left;">↗ ${escapeHtml(q)}</button>`).join("")}
               </div>
             </div>`
          : "";

        return `
          <div class="hud-toolbar hud-reveal-extra" style="margin-top:8px;">
            <span class="hud-pill-stat">KNOWLEDGE DEPTH</span>
            <div class="hud-toolbar-group">
              <button class="hud-btn hud-lvl-btn ${lvl === 1 ? "active" : ""}" data-lvl="1" style="padding:2px 7px;font-size:9.5px;">L1 OVERVIEW</button>
              <button class="hud-btn hud-lvl-btn ${lvl === 2 ? "active" : ""}" data-lvl="2" style="padding:2px 7px;font-size:9.5px;">L2 DETAILED</button>
              <button class="hud-btn hud-lvl-btn ${lvl === 3 ? "active" : ""}" data-lvl="3" style="padding:2px 7px;font-size:9.5px;">L3 ADVANCED</button>
            </div>
          </div>
          <div id="info-dims-list">${cards}</div>
          ${nextHtml}`;
      }

      const sources = renderSourcesBar(payload.sources || []);

      const sectionCtrl = !dims.length && rawSections.length >= 2
        ? `<div class="hud-toolbar" style="margin-top:8px;margin-bottom:4px;padding:3px 8px;">
             <span class="hud-pill-stat">DOSSIER SECTIONS: <b>${rawSections.length}</b></span>
             <button id="info-toggle-all" class="hud-btn" style="padding:2px 8px;font-size:9.5px;">COLLAPSE ALL</button>
           </div>`
        : "";

      function wireInteractive(lvl) {
        const dimBox = document.getElementById("info-dims-host");
        if (dimBox && dims.length) {
          dimBox.innerHTML = renderKnowledgeDimensions(lvl);
          dimBox.querySelectorAll(".hud-lvl-btn").forEach((btn) => {
            btn.onclick = () => {
              activeLevel = Number(btn.getAttribute("data-lvl") || 1);
              infoState.activeLevel = activeLevel;
              wireInteractive(activeLevel);
            };
          });
          dimBox.querySelectorAll(".hud-dim-open").forEach((btn) => {
            btn.onclick = () => {
              const did = btn.getAttribute("data-dim") || "";
              if (window.VisionViz.emitUiEvent) {
                window.VisionViz.emitUiEvent("explore_dimension", { plan_id: planId, dimension_id: did, level: Math.max(2, activeLevel) });
              }
            };
          });
          dimBox.querySelectorAll(".hud-next-q").forEach((btn) => {
            btn.onclick = () => {
              const concept = btn.getAttribute("data-q") || "";
              if (window.VisionViz.emitUiEvent) {
                window.VisionViz.emitUiEvent("explore_concept", { plan_id: planId, concept });
              }
            };
          });
        }
      }

      root.innerHTML = `
        <div class="hud-callout">
          <div style="font-size:13px;line-height:1.58;color:var(--text-main);">${renderMarkdown(payload.summary || "")}</div>
          ${tags ? `<div class="hud-tags">${tags}</div>` : ""}
        </div>
        ${facts ? `<div class="facts-grid">${facts}</div>` : ""}
        ${renderIndicators(payload)}
        ${images ? `<div class="gallery-grid" style="grid-template-columns:repeat(auto-fit,minmax(140px,1fr));margin-top:8px;">${images}</div>` : ""}
        ${dims.length ? `<div id="info-dims-host"></div>` : `${sectionCtrl}${sections}`}
        ${sources}
      `;

      wireInteractive(activeLevel);
      root._updateKnowledgeDensity = (density) => {
        if (!dims.length) return;
        const target = density === "maximized" ? 3 : density === "expanded" ? Math.max(activeLevel, 2) : 1;
        if (target !== activeLevel) {
          activeLevel = target;
          wireInteractive(activeLevel);
        }
      };

      const toggleSection = (hdr, forceOpen) => {
        const id = hdr.getAttribute("data-sec");
        const body = root.querySelector(`[data-sec-body="${id}"]`);
        const chev = hdr.querySelector(".holo-sec-chev");
        if (!body) return;
        const open = forceOpen !== undefined ? forceOpen : body.style.display === "none";
        infoState.collapsedSecs[id] = !open;
        body.style.display = open ? "block" : "none";
        if (chev) chev.style.transform = open ? "rotate(0deg)" : "rotate(-90deg)";
      };

      root.querySelectorAll(".holo-sec-toggle").forEach((hdr) => {
        const id = hdr.getAttribute("data-sec");
        if (infoState.collapsedSecs[id]) {
          toggleSection(hdr, false);
        }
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
          if (window.VisionViz.copyText) window.VisionViz.copyText(val);
          box.classList.add("hud-copied");
          window.setTimeout(() => box.classList.remove("hud-copied"), 650);
        };
      });

      root.querySelectorAll(".hud-interactive-tag").forEach((tag) => {
        tag.onclick = () => {
          const val = tag.getAttribute("data-tag") || "";
          if (window.VisionViz.copyText) window.VisionViz.copyText(val);
          if (window.VisionViz.emitUiEvent) window.VisionViz.emitUiEvent("tag_click", { tag: val });
          tag.classList.add("hud-copied");
          window.setTimeout(() => tag.classList.remove("hud-copied"), 650);
        };
      });
    },
    onDensityChange(root, density) {
      if (root && typeof root._updateKnowledgeDensity === "function") {
        root._updateKnowledgeDensity(density);
      }
    },
  });
})();
