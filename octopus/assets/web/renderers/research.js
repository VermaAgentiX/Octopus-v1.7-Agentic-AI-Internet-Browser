(function () {
  window.OctopusViz.register("research", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref } = window.OctopusViz;
      const findings = payload.findings || [];
      const results = payload.results || [];
      const topics = payload.related_topics || [];
      const confPct =
        typeof payload.overall_confidence === "number"
          ? Math.round(Math.max(0, Math.min(1, payload.overall_confidence)) * 100)
          : null;

      const gaugeColor = confPct === null ? "#00E5FF" : confPct >= 75 ? "#00FF91" : confPct >= 45 ? "#FFB547" : "#FF5263";
      const dashLen = confPct !== null ? Math.round((confPct / 100) * 144.5) : 110;

      const confRing = confPct !== null
        ? `<div style="display:flex;flex-direction:column;align-items:center;gap:2px;flex-shrink:0;">
             <svg viewBox="0 0 60 60" width="56" height="56">
               <circle cx="30" cy="30" r="27" fill="none" stroke="rgba(0,229,255,0.2)" stroke-width="1" stroke-dasharray="2 4" />
               <circle cx="30" cy="30" r="23" fill="none" stroke="rgba(0,229,255,0.18)" stroke-width="4" />
               <circle cx="30" cy="30" r="23" fill="none" stroke="${gaugeColor}" stroke-width="4"
                 stroke-dasharray="${dashLen} 145" stroke-linecap="round" transform="rotate(-90 30 30)" />
               <text x="30" y="34" text-anchor="middle" fill="#E8FCFF" font-family="Cascadia Mono, monospace" font-size="11.5" font-weight="700">${confPct}%</text>
             </svg>
             <span style="font-family:var(--font-mono);font-size:8px;color:var(--text-muted);letter-spacing:0.08em;">CONFIDENCE</span>
           </div>`
        : "";

      const counts = findings.reduce((acc, f) => {
        const st = String(f.status || "verified").toLowerCase();
        acc[st] = (acc[st] || 0) + 1;
        return acc;
      }, {});

      let activeStatus = "all";

      function draw() {
        const visibleFindings = activeStatus === "all"
          ? findings
          : findings.filter((f) => String(f.status || "verified").toLowerCase() === activeStatus);

        const filterBar = findings.length
          ? `<div class="hud-toolbar" style="margin-top:8px;">
               <div class="hud-toolbar-group">
                 <button class="hud-btn ${activeStatus === "all" ? "active" : ""}" data-rf="all" style="padding:2px 7px;font-size:9.5px;">ALL (${findings.length})</button>
                 ${Object.entries(counts)
                   .map(([k, n]) => `<button class="hud-btn ${activeStatus === k ? "active" : ""}" data-rf="${escapeHtml(k)}" style="padding:2px 7px;font-size:9.5px;">${escapeHtml(k.toUpperCase())} (${n})</button>`)
                   .join("")}
               </div>
               <span class="hud-pill-stat">CITATIONS: <b>${results.length}</b></span>
             </div>`
          : "";

        const findingsHtml = visibleFindings
          .map((f, idx) => {
            const st = String(f.status || "verified").toLowerCase();
            const tagCls = st === "verified" ? "" : st === "probable" ? "amber" : st === "disputed" ? "danger" : "warn";
            const pct = typeof f.confidence === "number" ? ` · ${Math.round(f.confidence * 100)}%` : "";
            const densityCls = idx >= 3 ? "hud-reveal-extra" : "";
            return `
              <div class="holo-section ${densityCls}" style="animation-delay:${idx * 40}ms;">
                <span class="hud-tag ${tagCls}">${escapeHtml(st.toUpperCase() + pct)}</span>
                <div style="font-size:12.5px;font-weight:600;color:var(--text-main);margin-top:4px;line-height:1.45;">${escapeHtml(f.claim)}</div>
                ${f.evidence ? `<div class="hud-reveal-extra" style="font-size:11.5px;color:var(--text-muted);margin-top:3px;">${renderMarkdown(f.evidence)}</div>` : ""}
              </div>`;
          })
          .join("");

        const resultsHtml = results
          .map(
            (r, rIdx) => `
            <div class="${rIdx >= 3 ? "hud-max-only" : "hud-reveal-extra"}" style="padding:6px 0;border-bottom:1px solid rgba(0,229,255,0.16);display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <div style="min-width:0;">
                <a class="source-link" style="font-weight:600;" href="${escapeHtml(safeHref(r.url))}" target="_blank" rel="noopener">${escapeHtml(r.title)} ↗</a>
                <div style="font-family:var(--font-mono);font-size:9.5px;color:var(--accent-amber);">${escapeHtml(r.source || r.url)}</div>
              </div>
              ${r.verified ? `<span class="hud-tag">VERIFIED</span>` : ""}
            </div>`
          )
          .join("");

        const topicsHtml = topics.map((t) => `<span class="hud-tag">${escapeHtml(t)}</span>`).join("");

        root.innerHTML = `
          <div class="hud-callout" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
            <div style="flex:1;min-width:180px;">
              ${payload.query ? `<div style="font-family:var(--font-mono);font-size:10px;color:var(--accent-mint);">INTELLIGENCE QUERY // ${escapeHtml(payload.query)}</div>` : ""}
              <div style="font-size:12.5px;line-height:1.55;color:var(--text-main);margin-top:4px;">${renderMarkdown(payload.summary || "")}</div>
            </div>
            ${confRing}
          </div>
          ${filterBar}
          ${findingsHtml}
          ${resultsHtml ? `<div class="hud-reveal-extra" style="margin-top:10px;"><div class="fact-label" style="margin-bottom:4px;">VERIFIED SOURCES (${results.length})</div>${resultsHtml}</div>` : ""}
          ${topicsHtml ? `<div class="hud-tags hud-max-only">${topicsHtml}</div>` : ""}
        `;

        root.querySelectorAll("[data-rf]").forEach((btn) => {
          btn.onclick = () => {
            activeStatus = btn.getAttribute("data-rf");
            draw();
          };
        });
      }

      draw();
    },
  });
})();
