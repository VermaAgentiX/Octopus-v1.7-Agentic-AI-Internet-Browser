(function () {
  window.OctopusViz.register("document_viewer", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown, safeHref, renderSourcesBar, extractHost } = window.OctopusViz;
      const sections = payload.sections || [];
      const citations = payload.citations || [];
      let activeSec = 0;

      const draw = () => {
        const cur = sections[activeSec];
        const outline = sections
          .map((s, idx) => `<div class="hud-card" data-dv="${idx}" style="cursor:pointer;margin-bottom:5px;border-left:2px solid ${idx === activeSec ? "#00FFD1" : "rgba(0,229,255,0.3)"};">
            <div style="font-size:11.5px;font-weight:700;color:#E8FCFF;">${idx + 1}. ${escapeHtml(s.heading)}</div>
            ${s.page != null ? `<div style="font-family:var(--font-mono);font-size:9.5px;color:var(--text-muted);">p.${s.page}</div>` : ""}
          </div>`)
          .join("");

        const citHtml = citations.length
          ? `<div class="hud-card" style="margin-top:8px;">
               <h3>CITATIONS & REFERENCES (${citations.length})</h3>
               ${citations.map((c) => `<div style="padding:4px 0;border-bottom:1px solid rgba(0,229,255,0.14);font-size:11.5px;">
                 <strong>[${escapeHtml(c.label)}]</strong> ${escapeHtml(c.source || "")}
                 ${c.url && safeHref(c.url) !== "#" ? `<a class="hud-source-chip" style="padding:1px 6px;font-size:9.5px;margin-left:4px;" href="${escapeHtml(safeHref(c.url))}" data-source-url="${escapeHtml(safeHref(c.url))}" data-source-title="${escapeHtml(c.source || c.label)}">${escapeHtml(extractHost(c.url))} ↗</a>` : ""}
                 ${c.quote ? `<div style="color:var(--text-muted);font-style:italic;margin-top:2px;">"${escapeHtml(c.quote)}"</div>` : ""}
               </div>`).join("")}
             </div>`
          : "";
        const extraSourcesHtml = !citations.length ? renderSourcesBar(payload.sources || []) : "";

        root.innerHTML = `
          <div class="hud-callout">
            <div style="font-size:13.5px;font-weight:700;color:#E8FCFF;">${escapeHtml(payload.document_title || "Document")}</div>
            <div style="font-family:var(--font-mono);font-size:10px;color:var(--accent-mint);margin-top:3px;">
              ${payload.author ? `AUTHOR: ${escapeHtml(payload.author)} · ` : ""}${payload.published_at ? escapeHtml(payload.published_at) : ""}
              ${payload.source_url && safeHref(payload.source_url) !== "#" ? ` · <a class="hud-source-chip" style="padding:1px 6px;font-size:9.5px;" href="${escapeHtml(safeHref(payload.source_url))}" data-source-url="${escapeHtml(safeHref(payload.source_url))}" data-source-title="${escapeHtml(payload.document_title || "Source")}">SOURCE [${escapeHtml(extractHost(payload.source_url))}] ↗</a>` : ""}
            </div>
            ${payload.summary ? `<div style="font-size:12px;margin-top:6px;">${renderMarkdown(payload.summary)}</div>` : ""}
          </div>
          <div class="hud-split" style="margin-top:8px;">
            <div>${outline || `<div class="hud-card">No sections.</div>`}</div>
            <div>
              ${cur ? `<div class="hud-card"><h3>${escapeHtml(cur.heading)}</h3><div style="font-size:12.5px;line-height:1.58;">${renderMarkdown(cur.content || "")}</div></div>` : ""}
              ${citHtml}
              ${extraSourcesHtml}
            </div>
          </div>
        `;
        root.querySelectorAll("[data-dv]").forEach((el) => {
          el.onclick = () => { activeSec = Number(el.getAttribute("data-dv")); draw(); };
        });
      };
      draw();
    },
  });
})();
