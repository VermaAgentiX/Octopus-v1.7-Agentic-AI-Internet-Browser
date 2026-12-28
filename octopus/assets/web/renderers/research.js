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
        ? `<div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
             <svg viewBox="0 0 56 56" width="52" height="52">
               <circle cx="28" cy="28" r="23" fill="none" stroke="rgba(0,229,255,0.18)" stroke-width="4" />
               <circle cx="28" cy="28" r="23" fill="none" stroke="${gaugeColor}" stroke-width="4"
                 stroke-dasharray="${dashLen} 145" stroke-linecap="round" transform="rotate(-90 28 28)" />
               <text x="28" y="32" text-anchor="middle" fill="#E8FCFF" font-family="Cascadia Mono, monospace" font-size="11" font-weight="700">${confPct}%</text>
             </svg>
           </div>`
        : "";

      const findingsHtml = findings
        .map((f, idx) => {
          const st = String(f.status || "verified").toLowerCase();
          const tagCls = st === "verified" ? "" : st === "probable" ? "amber" : st === "disputed" ? "danger" : "warn";
          const pct = typeof f.confidence === "number" ? ` · ${Math.round(f.confidence * 100)}%` : "";
          return `
            <div class="holo-section" style="animation-delay:${idx * 45}ms;">
              <span class="hud-tag ${tagCls}">${escapeHtml(st.toUpperCase() + pct)}</span>
              <div style="font-size:12.5px;font-weight:600;color:var(--text-main);margin-top:4px;line-height:1.45;">${escapeHtml(f.claim)}</div>
              ${f.evidence ? `<div style="font-size:11.5px;color:var(--text-muted);margin-top:3px;">${renderMarkdown(f.evidence)}</div>` : ""}
            </div>`;
        })
        .join("");

      const resultsHtml = results
        .map(
          (r) => `
          <div style="padding:6px 0;border-bottom:1px solid rgba(0,229,255,0.16);display:flex;justify-content:space-between;align-items:center;gap:8px;">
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
        <div class="hud-panel" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
          <div style="flex:1;min-width:180px;">
            ${payload.query ? `<div style="font-family:var(--font-mono);font-size:10px;color:var(--accent-cyan);">QUERY // ${escapeHtml(payload.query)}</div>` : ""}
            <div style="font-size:12.5px;line-height:1.55;color:var(--text-main);margin-top:4px;">${renderMarkdown(payload.summary || "")}</div>
          </div>
          ${confRing}
        </div>
        ${findingsHtml}
        ${resultsHtml ? `<div style="margin-top:10px;"><div class="fact-label" style="margin-bottom:4px;">SOURCES (${results.length})</div>${resultsHtml}</div>` : ""}
        ${topicsHtml ? `<div class="hud-tags">${topicsHtml}</div>` : ""}
      `;
    },
  });
})();
