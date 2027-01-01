(function () {
  window.VisionViz.register("diagram", {
    render(root, payload, envelope) {
      const { escapeHtml, renderSourcesBar } = window.VisionViz;
      const view = (root._mmdView = root._mmdView || { zoom: 1.0, panX: 0, panY: 0, showGrid: true });
      const nextCode = payload.mermaid_code || "graph TD; A[Empty]-->B[Diagram];";

      const existingTarget = root.querySelector("#mmd-target");
      if (
        existingTarget &&
        envelope &&
        envelope.mode !== "replace" &&
        root._lastMermaidCode === nextCode &&
        existingTarget.querySelector("svg")
      ) {
        return;
      }

      let zoom = view.zoom;
      let panX = view.panX;
      let panY = view.panY;
      let dragging = false;
      let startX = 0;
      let startY = 0;
      let startPanX = 0;
      let startPanY = 0;

      let showGrid = view.showGrid;
      const gridBg = "radial-gradient(circle at center, rgba(0,229,255,0.04) 0%, transparent 72%), repeating-linear-gradient(0deg, rgba(0,229,255,0.04) 0 1px, transparent 1px 28px), repeating-linear-gradient(90deg, rgba(0,229,255,0.04) 0 1px, transparent 1px 28px)";
      root.innerHTML = `
        <div style="display:flex;flex-direction:column;height:calc(100vh - 20px);min-height:220px;position:relative;user-select:none;">
          <div class="hud-toolbar" style="margin-bottom:4px;padding:4px 8px;">
            <div class="hud-toolbar-group">
              <span class="hud-tag">${escapeHtml((payload.diagram_type || "diagram").toUpperCase())}</span>
              <button class="hud-btn ${showGrid ? "active" : ""}" id="mmd-grid-toggle" style="padding:2px 7px;font-size:9.5px;" title="Toggle Blueprint Grid">GRID</button>
            </div>
            <div class="hud-toolbar-group">
              <span id="mmd-zoom-pct" class="hud-pill-stat">${Math.round(zoom * 100)}%</span>
              <button class="hud-btn" id="mmd-zoom-in" style="padding:2px 7px;" title="Zoom In">+</button>
              <button class="hud-btn" id="mmd-zoom-out" style="padding:2px 7px;" title="Zoom Out">-</button>
              <button class="hud-btn" id="mmd-zoom-reset" style="padding:2px 7px;" title="Reset View">Fit</button>
            </div>
          </div>
          <div id="mmd-viewport" style="flex:1;overflow:hidden;background:${showGrid ? gridBg : "transparent"};border:1px solid rgba(0,255,209,0.18);border-radius:5px;padding:8px;display:flex;align-items:center;justify-content:center;cursor:grab;touch-action:none;position:relative;">
            <div id="mmd-target" style="transform-origin:center center;width:100%;display:flex;justify-content:center;will-change:transform;"></div>
          </div>
          ${payload.caption ? `<div style="margin-top:4px;color:var(--text-muted);font-family:var(--font-mono);font-size:10.5px;">// ${escapeHtml(payload.caption)} · Drag to pan · Scroll to zoom</div>` : `<div style="margin-top:4px;color:var(--text-muted);font-family:var(--font-mono);font-size:10px;">Drag to pan · Scroll to zoom · Double-click to reset</div>`}
          ${renderSourcesBar(payload.sources || [])}
        </div>
      `;

      const viewport = document.getElementById("mmd-viewport");
      const gridBtn = document.getElementById("mmd-grid-toggle");
      if (gridBtn && viewport) {
        gridBtn.onclick = () => {
          showGrid = !showGrid;
          view.showGrid = showGrid;
          gridBtn.classList.toggle("active", showGrid);
          viewport.style.background = showGrid ? gridBg : "transparent";
        };
      }
      const target = document.getElementById("mmd-target");
      const zoomPct = document.getElementById("mmd-zoom-pct");

      const applyTransform = () => {
        view.zoom = zoom;
        view.panX = panX;
        view.panY = panY;
        target.style.transform = `translate(${panX.toFixed(1)}px, ${panY.toFixed(1)}px) scale(${zoom.toFixed(3)})`;
        if (zoomPct) {
          zoomPct.textContent = `${Math.round(zoom * 100)}%`;
        }
      };

      const resetView = () => {
        zoom = 1.0;
        panX = 0;
        panY = 0;
        applyTransform();
      };

      document.getElementById("mmd-zoom-in").onclick = () => {
        zoom = Math.min(5.0, zoom * 1.18);
        applyTransform();
      };
      document.getElementById("mmd-zoom-out").onclick = () => {
        zoom = Math.max(0.25, zoom / 1.18);
        applyTransform();
      };
      document.getElementById("mmd-zoom-reset").onclick = resetView;

      viewport.addEventListener("dblclick", resetView);

      viewport.addEventListener(
        "wheel",
        (e) => {
          e.preventDefault();
          const rect = viewport.getBoundingClientRect();
          const cx = rect.left + rect.width / 2;
          const cy = rect.top + rect.height / 2;
          const dx = e.clientX - cx;
          const dy = e.clientY - cy;

          const prevZoom = zoom;
          const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
          zoom = Math.max(0.25, Math.min(5.0, zoom * factor));
          const ratio = zoom / prevZoom;

          // Zoom smoothly toward the mouse cursor
          panX = dx - ratio * (dx - panX);
          panY = dy - ratio * (dy - panY);
          applyTransform();
        },
        { passive: false }
      );

      viewport.addEventListener("pointerdown", (e) => {
        if (e.button !== 0) return;
        dragging = true;
        startX = e.clientX;
        startY = e.clientY;
        startPanX = panX;
        startPanY = panY;
        viewport.style.cursor = "grabbing";
        try {
          viewport.setPointerCapture(e.pointerId);
        } catch (_) {}
      });

      viewport.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        panX = startPanX + (e.clientX - startX);
        panY = startPanY + (e.clientY - startY);
        applyTransform();
      });

      const endDrag = (e) => {
        if (!dragging) return;
        dragging = false;
        viewport.style.cursor = "grab";
        try {
          viewport.releasePointerCapture(e.pointerId);
        } catch (_) {}
      };
      viewport.addEventListener("pointerup", endDrag);
      viewport.addEventListener("pointercancel", endDrag);

      if (!window.mermaid) {
        target.innerHTML = `<pre>${escapeHtml(payload.mermaid_code || "")}</pre>`;
        return;
      }

      window.mermaid.initialize({
        startOnLoad: false,
        theme: "dark",
        securityLevel: "strict",
        themeVariables: {
          darkMode: true,
          background: "transparent",
          primaryColor: "rgba(3, 20, 30, 0.55)",
          primaryTextColor: "#DFFCF8",
          primaryBorderColor: "#00E5FF",
          lineColor: "#00FFD1",
          secondaryColor: "rgba(3, 20, 30, 0.45)",
          tertiaryColor: "rgba(3, 20, 30, 0.35)",
          edgeLabelBackground: "rgba(3, 20, 30, 0.72)",
        },
      });

      const id = "mmd_" + Date.now();
      window.mermaid
        .render(id, nextCode)
        .then(({ svg }) => {
          root._lastMermaidCode = nextCode;
          target.innerHTML = svg;
          const svgEl = target.querySelector("svg");
          if (svgEl) {
            svgEl.style.maxWidth = "100%";
            svgEl.style.height = "auto";
            svgEl.style.background = "transparent";
          }
          applyTransform();
        })
        .catch((err) => {
          target.innerHTML = `<div style="color:var(--accent-danger);">Mermaid syntax error: ${escapeHtml(err.message || err)}</div><pre style="margin-top:8px;">${escapeHtml(payload.mermaid_code || "")}</pre>`;
        });
    },
  });
})();
