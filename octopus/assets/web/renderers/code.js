(function () {
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).catch(() => {});
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
    } catch (_) {}
    ta.remove();
    return Promise.resolve();
  }

  window.OctopusViz.register("code", {
    render(root, payload) {
      const { escapeHtml, renderMarkdown } = window.OctopusViz;
      const files = payload.files || [];
      if (!files.length) {
        root.innerHTML = `<div class="hud-card">No code files provided.</div>`;
        return;
      }
      let active = payload.active_file || files[0].filename;
      let wrapLines = false;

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
              ? "color:#00FFD1;font-weight:700;background:rgba(0,255,209,0.12);"
              : "color:#5A8B98;";
            return `<div style="padding:0 6px;${style}">${ln}</div>`;
          })
          .join("");

        root.innerHTML = `
          <div class="hud-card">
            <div class="hud-toolbar" style="margin-bottom:8px;">
              <div class="code-tabs" style="margin-bottom:0;">${tabs}</div>
              <div class="hud-toolbar-group">
                <span class="hud-pill-stat">${escapeHtml((current.language || "text").toUpperCase())} · <b>${lines.length}L</b></span>
                <button id="code-wrap-btn" class="hud-btn ${wrapLines ? "active" : ""}" style="padding:2px 7px;font-size:9.5px;">WRAP</button>
                <button id="code-copy-btn" class="hud-btn" style="padding:2px 8px;font-size:9.5px;">COPY</button>
              </div>
            </div>
            ${current.notes ? `<div style="color:var(--text-muted);font-size:12px;margin-bottom:8px;">${renderMarkdown(current.notes)}</div>` : ""}
            <div style="display:flex;background:rgba(4,14,22,0.88);border:1px solid var(--border-glow);border-radius:6px;overflow:auto;">
              <div style="padding:10px 0;border-right:1px solid var(--border-glow);font-family:var(--font-mono);font-size:12px;line-height:1.5;text-align:right;user-select:none;">${gutter}</div>
              <pre style="border:none;flex:1;margin:0;background:transparent;padding:10px 0;${wrapLines ? "white-space:pre-wrap;word-break:break-word;" : ""}"><code id="hud-code-block" class="language-${escapeHtml(current.language || "plaintext")}">${escapeHtml(rawCode)}</code></pre>
            </div>
          </div>
        `;

        const codeEl = document.getElementById("hud-code-block");
        if (window.hljs && codeEl) {
          try {
            window.hljs.highlightElement(codeEl);
          } catch (_) {}
        }
        if (codeEl && hiSet.size) {
          const renderedLines = codeEl.innerHTML.split("\n");
          codeEl.innerHTML = renderedLines
            .map((htmlLine, idx) => {
              const cls = hiSet.has(idx + 1) ? "hud-code-line highlighted" : "hud-code-line";
              return `<span class="${cls}">${htmlLine || " "}</span>`;
            })
            .join("");
        }

        const wrapBtn = document.getElementById("code-wrap-btn");
        if (wrapBtn) {
          wrapBtn.onclick = () => {
            wrapLines = !wrapLines;
            draw();
          };
        }
        const copyBtn = document.getElementById("code-copy-btn");
        if (copyBtn) {
          copyBtn.onclick = () => {
            copyText(rawCode).then(() => {
              copyBtn.textContent = "COPIED ✓";
              window.setTimeout(() => {
                if (copyBtn) copyBtn.textContent = "COPY";
              }, 1400);
            });
          };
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
