(function () {
  const LVL_COLOR = { INFO: "#00E5FF", WARN: "#FFB547", ERROR: "#FF5263", TOOL: "#00FF91", DEBUG: "#7C8CFF" };

  window.VisionViz.register("terminal", {
    render(root, payload) {
      const { escapeHtml } = window.VisionViz;
      const entries = payload.entries || [];
      const termState = (root._termState = root._termState || { lvlFilter: "ALL", q: "" });
      let lvlFilter = termState.lvlFilter;
      let q = termState.q;

      const draw = () => {
        const shown = entries.filter((e) => {
          const okL = lvlFilter === "ALL" || String(e.level || "INFO").toUpperCase() === lvlFilter;
          const okQ = !q || `${e.source} ${e.message}`.toLowerCase().includes(q);
          return okL && okQ;
        });

        const lines = shown
          .map((e) => {
            const lvl = String(e.level || "INFO").toUpperCase();
            const c = LVL_COLOR[lvl] || "#DFFCF8";
            return `<div style="font-family:var(--font-mono);font-size:11px;line-height:1.45;padding:2px 4px;border-bottom:1px solid rgba(0,229,255,0.08);">
              <span style="color:#83BFCB;">${escapeHtml(e.timestamp || "")}</span>
              <span style="color:${c};font-weight:700;">[${escapeHtml(lvl)}]</span>
              ${e.source ? `<span style="color:#FF9D35;">${escapeHtml(e.source)}:</span>` : ""}
              <span style="color:#DFFCF8;">${escapeHtml(e.message)}</span>
            </div>`;
          })
          .join("");

        root.innerHTML = `
          <div class="hud-toolbar">
            <div class="hud-toolbar-group">
              ${["ALL", "INFO", "TOOL", "WARN", "ERROR"].map((l) => `<button class="hud-btn ${lvlFilter === l ? "active" : ""}" data-tl="${l}">${l}</button>`).join("")}
            </div>
            <div class="hud-toolbar-group">
              <input id="term-q" class="hud-input" value="${escapeHtml(q)}" placeholder="Filter logs..." style="width:120px;padding:2px 6px;font-size:10px;" />
              <button id="term-copy" class="hud-btn">COPY</button>
            </div>
          </div>
          <div id="term-box" class="hud-panel" style="max-height:310px;overflow-y:auto;background:rgba(2,10,18,0.82);padding:8px;">
            ${lines || `<div style="color:var(--text-muted);font-family:var(--font-mono);font-size:11px;">No terminal entries.</div>`}
          </div>
        `;
        root.querySelectorAll("[data-tl]").forEach((b) => {
          b.onclick = () => { lvlFilter = b.getAttribute("data-tl"); termState.lvlFilter = lvlFilter; draw(); };
        });
        const inp = document.getElementById("term-q");
        if (inp) {
          inp.oninput = () => {
            q = inp.value.toLowerCase();
            termState.q = q;
            draw();
            const again = document.getElementById("term-q");
            if (again) { again.focus(); again.setSelectionRange(again.value.length, again.value.length); }
          };
        }
        const copyBtn = document.getElementById("term-copy");
        if (copyBtn) {
          copyBtn.onclick = () => {
            const text = shown.map((e) => `[${e.timestamp}] [${e.level}] ${e.source ? e.source + ": " : ""}${e.message}`).join("\n");
            if (window.VisionViz.copyText) window.VisionViz.copyText(text);
          };
        }
        const box = document.getElementById("term-box");
        if (box && payload.auto_scroll !== false) box.scrollTop = box.scrollHeight;
      };
      draw();
    },
  });
})();
