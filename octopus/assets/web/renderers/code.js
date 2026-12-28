(function () {
  window.OctopusViz.register("code", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown } = window.OctopusViz;
      const files = payload.files || [];
      if (!files.length) {
        root.innerHTML = `<div class="hud-card">No code files provided.</div>`;
        return;
      }
      let active = payload.active_file || files[0].filename;

      function draw() {
        const current = files.find((f) => f.filename === active) || files[0];
        const tabs = files
          .map(
            (f) =>
              `<button class="hud-btn ${f.filename === current.filename ? "active" : ""}" data-file="${escapeHtml(f.filename)}">${escapeHtml(f.filename)}</button>`
          )
          .join("");

        const rawCode = String(current.code || "");
        const lines = rawCode.split("\n");
        const hiSet = new Set(current.highlights || []);
        const gutter = lines
          .map((_, i) => {
            const ln = i + 1;
            const style = hiSet.has(ln)
              ? "color:#00FFD1;font-weight:700;"
              : "color:#5A8B98;";
            return `<div style="${style}">${ln}</div>`;
          })
          .join("");

        root.innerHTML = `
          <div class="hud-card">
            <div class="code-tabs">${tabs}</div>
            ${current.notes ? `<div style="color:var(--text-muted);font-size:12px;margin-bottom:8px;">${renderMarkdown(current.notes)}</div>` : ""}
            <div style="display:flex;background:rgba(4,14,22,0.88);border:1px solid var(--border-glow);border-radius:6px;overflow:auto;">
              <div style="padding:12px 10px;border-right:1px solid var(--border-glow);font-family:var(--font-mono);font-size:12.5px;line-height:1.5;text-align:right;user-select:none;">${gutter}</div>
              <pre style="border:none;flex:1;margin:0;background:transparent;"><code id="hud-code-block" class="language-${escapeHtml(current.language || "plaintext")}">${escapeHtml(rawCode)}</code></pre>
            </div>
          </div>
        `;

        const codeEl = document.getElementById("hud-code-block");
        if (window.hljs && codeEl) {
          try {
            window.hljs.highlightElement(codeEl);
          } catch (_) {}
        }

        root.querySelectorAll("[data-file]").forEach((btn) => {
          btn.onclick = () => {
            active = btn.getAttribute("data-file");
            draw();
          };
        });
      }

      draw();
    },
  });
})();
