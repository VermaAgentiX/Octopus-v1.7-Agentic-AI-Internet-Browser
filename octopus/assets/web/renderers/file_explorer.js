(function () {
  const STATUS_BADGE = { added: "A", modified: "M", deleted: "D", renamed: "R", unchanged: "·" };
  const STATUS_COLOR = { added: "#00FF91", modified: "#FFB547", deleted: "#FF5263", renamed: "#00E5FF", unchanged: "#83BFCB" };

  window.OctopusViz.register("file_explorer", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const files = payload.files || [];
      let q = "";
      let selected = Math.max(0, files.findIndex((f) => f.path === payload.selected_path));

      const draw = () => {
        const filtered = files.filter((f) => !q || `${f.path} ${f.name}`.toLowerCase().includes(q));
        if (selected >= filtered.length) selected = 0;
        const cur = filtered[selected];

        const treeHtml = filtered
          .map((f, idx) => {
            const st = f.status || "unchanged";
            const col = STATUS_COLOR[st] || "#83BFCB";
            return `<div class="hud-card" data-fe="${idx}" style="cursor:pointer;padding:6px 8px;margin-bottom:4px;border-left:2px solid ${idx === selected ? "#00FFD1" : col};">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <span style="font-family:var(--font-mono);font-size:11px;color:#E8FCFF;">${f.is_dir ? "📁" : "📄"} ${escapeHtml(f.path || f.name)}</span>
                <span style="font-family:var(--font-mono);font-size:10px;color:${col};font-weight:700;">${STATUS_BADGE[st] || "·"}</span>
              </div>
            </div>`;
          })
          .join("");

        const previewHtml = cur
          ? `<div class="hud-card">
               <h3>${escapeHtml(cur.path)}</h3>
               <div class="hud-tags" style="margin-bottom:8px;">
                 <span class="hud-tag">${escapeHtml(cur.status || "unchanged")}</span>
                 ${cur.language ? `<span class="hud-tag amber">${escapeHtml(cur.language)}</span>` : ""}
                 ${cur.size_bytes != null ? `<span class="hud-tag">${cur.size_bytes} B</span>` : ""}
                 ${cur.lines != null ? `<span class="hud-tag">${cur.lines} lines</span>` : ""}
               </div>
               ${cur.preview ? `<pre><code class="language-${escapeHtml(cur.language || "plaintext")}">${escapeHtml(cur.preview)}</code></pre>` : `<div style="color:var(--text-muted);font-size:11.5px;">Select a file with preview content to inspect.</div>`}
             </div>`
          : `<div class="hud-card">No matching files.</div>`;

        root.innerHTML = `
          <div class="hud-toolbar">
            <span class="hud-pill-stat">ROOT: <b>${escapeHtml(payload.root_path || ".")}</b></span>
            <input id="fe-q" class="hud-input" value="${escapeHtml(q)}" placeholder="Search files..." style="width:150px;padding:2px 7px;font-size:10.5px;" />
          </div>
          <div class="hud-split">
            <div>${treeHtml}</div>
            <div class="hud-reveal-extra">${previewHtml}</div>
          </div>
        `;
        if (window.hljs) root.querySelectorAll("pre code").forEach((b) => window.hljs.highlightElement(b));
        const inp = document.getElementById("fe-q");
        if (inp) {
          inp.oninput = () => {
            q = inp.value.toLowerCase();
            draw();
            const again = document.getElementById("fe-q");
            if (again) { again.focus(); again.setSelectionRange(again.value.length, again.value.length); }
          };
        }
        root.querySelectorAll("[data-fe]").forEach((el) => {
          el.onclick = () => { selected = Number(el.getAttribute("data-fe")); draw(); };
        });
      };
      draw();
    },
  });
})();
