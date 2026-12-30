(function () {
  window.OctopusViz.register("workflow_simulator", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const states = payload.states || [];
      const transitions = payload.transitions || [];
      let activeId = payload.active_state || payload.initial_state || (states[0] && states[0].id) || "";
      let timer = null;
      let playing = false;

      const stepNext = () => {
        const out = transitions.find((t) => t.from_state === activeId);
        if (out) {
          activeId = out.to_state;
        } else {
          playing = false;
          if (timer) { clearInterval(timer); timer = null; }
        }
        draw();
      };

      const draw = () => {
        const activeState = states.find((s) => s.id === activeId);
        const cards = states
          .map((s) => {
            const isAct = s.id === activeId;
            const c = isAct ? "#00FFD1" : s.status === "completed" ? "#00FF91" : s.status === "failed" ? "#FF5263" : "rgba(0,229,255,0.35)";
            return `<div class="hud-card" data-ws="${escapeHtml(s.id)}" style="cursor:pointer;border:1px solid ${c};box-shadow:${isAct ? "0 0 14px rgba(0,255,209,0.35)" : "none"};">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong style="color:${isAct ? "#00FFD1" : "#E8FCFF"};font-size:12px;">${escapeHtml(s.label)}</strong>
                <span class="hud-tag ${isAct ? "" : "amber"}">${escapeHtml(isAct ? "ACTIVE" : (s.kind || "task").toUpperCase())}</span>
              </div>
              ${s.description ? `<div class="hud-reveal-extra" style="font-size:11px;color:var(--text-muted);margin-top:4px;">${escapeHtml(s.description)}</div>` : ""}
            </div>`;
          })
          .join("");

        const transHtml = transitions
          .map((t) => `<div style="font-family:var(--font-mono);font-size:10.5px;padding:3px 6px;border-left:2px solid ${t.from_state === activeId ? "#00FFD1" : "rgba(0,229,255,0.25)"};">${escapeHtml(t.from_state)} → ${escapeHtml(t.to_state)} ${t.condition || t.label ? `<span style="color:var(--accent-amber);">[${escapeHtml(t.condition || t.label)}]</span>` : ""}</div>`)
          .join("");

        root.innerHTML = `
          <div class="hud-toolbar">
            <span class="hud-pill-stat">WORKFLOW: <b>${escapeHtml(payload.workflow_name || "State Machine")}</b></span>
            <div class="hud-toolbar-group">
              <button id="wf-play" class="hud-btn">${playing ? "PAUSE" : "PLAY"}</button>
              <button id="wf-step" class="hud-btn">STEP →</button>
              <button id="wf-reset" class="hud-btn">RESET</button>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;">${cards}</div>
          <div class="hud-card hud-reveal-extra" style="margin-top:8px;">
            <h3>TRANSITIONS ${activeState ? `// ACTIVE: ${escapeHtml(activeState.label)}` : ""}</h3>
            ${transHtml || `<div style="font-size:11px;color:var(--text-muted);">No transitions defined.</div>`}
          </div>
        `;
        const pl = document.getElementById("wf-play");
        const st = document.getElementById("wf-step");
        const rs = document.getElementById("wf-reset");
        if (pl) {
          pl.onclick = () => {
            playing = !playing;
            if (playing) {
              timer = window.setInterval(stepNext, 900);
            } else if (timer) {
              clearInterval(timer);
              timer = null;
            }
            draw();
          };
        }
        if (st) st.onclick = () => stepNext();
        if (rs) {
          rs.onclick = () => {
            playing = false;
            if (timer) { clearInterval(timer); timer = null; }
            activeId = payload.initial_state || (states[0] && states[0].id) || "";
            draw();
          };
        }
        root.querySelectorAll("[data-ws]").forEach((el) => {
          el.onclick = () => { activeId = el.getAttribute("data-ws"); draw(); };
        });
      };
      draw();
    },
  });
})();
