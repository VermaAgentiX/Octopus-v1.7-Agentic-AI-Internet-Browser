(function () {
  window.OctopusViz.register("code_diff", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const files = payload.files || [];
      let activeIdx = Math.max(0, files.findIndex((f) => f.filename === payload.active_file));
      let sideBySide = true;

      const draw = () => {
        const f = files[activeIdx] || files[0];
        if (!f) {
          root.innerHTML = `<div class="hud-card">No diff files provided.</div>`;
          return;
        }
        const oldLines = String(f.old_code || "").split("\n");
        const newLines = String(f.new_code || "").split("\n");
        const diffLines = String(f.diff_text || "").split("\n");

        let bodyHtml = "";
        if (sideBySide && (f.old_code || f.new_code)) {
          bodyHtml = `
            <div class="diff-grid">
              <div class="hud-card" style="padding:6px;">
                <div class="fact-label" style="margin-bottom:4px;color:#FF5263;">BEFORE (-${f.removed_lines || 0})</div>
                <pre>${oldLines.map((ln, i) => `<span class="diff-line-del">${String(i + 1).padStart(3, " ")} | ${escapeHtml(ln)}</span>`).join("")}</pre>
              </div>
              <div class="hud-card" style="padding:6px;">
                <div class="fact-label" style="margin-bottom:4px;color:#00FF91;">AFTER (+${f.added_lines || 0})</div>
                <pre>${newLines.map((ln, i) => `<span class="diff-line-add">${String(i + 1).padStart(3, " ")} | ${escapeHtml(ln)}</span>`).join("")}</pre>
              </div>
            </div>`;
        } else {
          bodyHtml = `<pre>${diffLines.map((ln) => {
            const cls = ln.startsWith("+") ? "diff-line-add" : ln.startsWith("-") ? "diff-line-del" : "diff-line-ctx";
            return `<span class="${cls}">${escapeHtml(ln)}</span>`;
          }).join("")}</pre>`;
        }

        root.innerHTML = `
          <div class="hud-toolbar">
            <div class="hud-toolbar-group">
              ${files.map((item, idx) => `<button class="hud-btn ${idx === activeIdx ? "active" : ""}" data-df="${idx}">${escapeHtml(item.filename)}</button>`).join("")}
            </div>
            <div class="hud-toolbar-group">
              <button id="diff-mode" class="hud-btn">${sideBySide ? "UNIFIED" : "SIDE-BY-SIDE"}</button>
              <button id="diff-approve" class="hud-btn" style="color:#00FF91;border-color:#00FF91;">APPROVE</button>
              <button id="diff-reject" class="hud-btn" style="color:#FF5263;border-color:#FF5263;">REJECT</button>
            </div>
          </div>
          ${payload.summary ? `<div class="hud-callout" style="margin-bottom:8px;font-size:12px;">${escapeHtml(payload.summary)} · Status: <strong style="color:var(--accent-mint);">${escapeHtml(String(f.approval_status || "pending").toUpperCase())}</strong></div>` : ""}
          ${bodyHtml}
        `;

        root.querySelectorAll("[data-df]").forEach((b) => {
          b.onclick = () => { activeIdx = Number(b.getAttribute("data-df")); draw(); };
        });
        const dm = document.getElementById("diff-mode");
        if (dm) dm.onclick = () => { sideBySide = !sideBySide; draw(); };
        const ap = document.getElementById("diff-approve");
        if (ap) ap.onclick = () => { f.approval_status = "approved"; window.OctopusViz.emitUiEvent("diff_decision", { filename: f.filename, status: "approved" }); draw(); };
        const rj = document.getElementById("diff-reject");
        if (rj) rj.onclick = () => { f.approval_status = "rejected"; window.OctopusViz.emitUiEvent("diff_decision", { filename: f.filename, status: "rejected" }); draw(); };
      };
      draw();
    },
  });
})();
