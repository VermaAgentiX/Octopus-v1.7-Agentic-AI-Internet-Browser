(function () {
  window.OctopusViz.register("debugger", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const frames = payload.frames || [];
      let selected = Math.max(0, frames.length - 1);

      const draw = () => {
        const frame = frames[selected];
        const frameList = frames
          .map((fr, idx) => `
            <div class="hud-card" data-fr="${idx}" style="cursor:pointer;margin-bottom:5px;border-left:2px solid ${idx === selected ? "#FF5263" : "rgba(0,229,255,0.3)"};">
              <div style="font-family:var(--font-mono);font-size:11px;color:#E8FCFF;font-weight:700;">${escapeHtml(fr.function)}()</div>
              <div style="font-family:var(--font-mono);font-size:10px;color:var(--text-muted);">${escapeHtml(fr.file)}:${fr.line}</div>
            </div>`)
          .join("");

        let codeHtml = "";
        if (frame && (frame.code_context || []).length) {
          const start = frame.start_line || Math.max(1, frame.line - 2);
          const hl = frame.highlight_line || frame.line;
          codeHtml = `<pre style="margin-top:6px;">${frame.code_context.map((ln, idx) => {
            const num = start + idx;
            return `<span class="hud-code-line ${num === hl ? "highlighted" : ""}">${String(num).padStart(4, " ")} | ${escapeHtml(ln)}</span>`;
          }).join("")}</pre>`;
        }

        const localsObj = (frame && frame.locals && Object.keys(frame.locals).length) ? frame.locals : (payload.variables || {});
        const localsHtml = Object.keys(localsObj).length
          ? `<div class="hud-card hud-reveal-extra" style="margin-top:8px;"><h3>LOCALS / STATE</h3><pre>${escapeHtml(JSON.stringify(localsObj, null, 2))}</pre></div>`
          : "";

        root.innerHTML = `
          <div class="hud-callout" style="border-left-color:#FF5263;">
            <span class="hud-tag danger">${escapeHtml(payload.error_type || "ERROR")}</span>
            <div style="font-size:13px;font-weight:700;color:#FFD0D5;margin-top:5px;">${escapeHtml(payload.message || "Unhandled exception")}</div>
            ${payload.suggestion ? `<div style="font-size:11.5px;color:#00FF91;margin-top:5px;">Fix Hint: ${escapeHtml(payload.suggestion)}</div>` : ""}
          </div>
          <div class="hud-split" style="margin-top:8px;">
            <div>${frameList || `<div class="hud-card">No stack frames</div>`}</div>
            <div>
              ${frame ? `<div class="hud-card"><h3>SOURCE // ${escapeHtml(frame.file)}:${frame.line}</h3>${codeHtml}</div>` : ""}
              ${localsHtml}
              ${payload.traceback ? `<div class="hud-card hud-max-only" style="margin-top:8px;"><h3>FULL TRACEBACK</h3><pre>${escapeHtml(payload.traceback)}</pre></div>` : ""}
            </div>
          </div>
        `;
        root.querySelectorAll("[data-fr]").forEach((el) => {
          el.onclick = () => { selected = Number(el.getAttribute("data-fr")); draw(); };
        });
      };
      draw();
    },
  });
})();
