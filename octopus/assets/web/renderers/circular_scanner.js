(function () {
  window.OctopusViz.register("circular_scanner", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const metrics = (payload.metrics || []).slice(0, 6);
      const cx = 190;
      const cy = 190;

      const statusColor = (st) => {
        const s = String(st || "nominal").toLowerCase();
        if (s === "critical") return "#FF5263";
        if (s === "warning") return "#FFB547";
        if (s === "active") return "#00FFD1";
        return "#00E5FF";
      };

      // Generate degree tick marks around outer ring
      const ticks = Array.from({ length: 36 }, (_, i) => {
        const deg = i * 10;
        const rad = (deg * Math.PI) / 180;
        const r1 = i % 3 === 0 ? 142 : 147;
        const r2 = 154;
        const x1 = (cx + Math.cos(rad) * r1).toFixed(1);
        const y1 = (cy + Math.sin(rad) * r1).toFixed(1);
        const x2 = (cx + Math.cos(rad) * r2).toFixed(1);
        const y2 = (cy + Math.sin(rad) * r2).toFixed(1);
        return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${i % 3 === 0 ? "rgba(0,229,255,0.65)" : "rgba(0,229,255,0.22)"}" stroke-width="${i % 3 === 0 ? "1.6" : "1"}" />`;
      }).join("");

      // Orbital metric nodes & animated dashed signal paths
      const orbitals = metrics.map((m, idx) => {
        const angle = (-Math.PI / 2) + (idx * (2 * Math.PI / Math.max(1, metrics.length)));
        const rInner = 92;
        const rOuter = 166;
        const sx = (cx + Math.cos(angle) * rInner).toFixed(1);
        const sy = (cy + Math.sin(angle) * rInner).toFixed(1);
        const nx = (cx + Math.cos(angle) * rOuter).toFixed(1);
        const ny = (cy + Math.sin(angle) * rOuter).toFixed(1);
        const col = statusColor(m.status);
        const valText = `${m.value}${m.unit ? " " + m.unit : ""}`;

        return `
          <g class="scanner-node" data-idx="${idx}" style="cursor:pointer;">
            <line x1="${sx}" y1="${sy}" x2="${nx}" y2="${ny}" stroke="${col}" stroke-opacity="0.55" stroke-width="1.2" stroke-dasharray="4 4" style="animation:dashFlow 1.6s linear infinite;" />
            <circle cx="${nx}" cy="${ny}" r="22" fill="rgba(3,20,30,0.68)" stroke="${col}" stroke-width="1.4" />
            <text x="${nx}" y="${Number(ny) - 3}" text-anchor="middle" fill="#83BFCB" font-family="Cascadia Mono, monospace" font-size="8.2">${escapeHtml(String(m.label || "").slice(0, 10))}</text>
            <text x="${nx}" y="${Number(ny) + 9}" text-anchor="middle" fill="${col}" font-family="Cascadia Mono, monospace" font-size="9.5" font-weight="700">${escapeHtml(valText.slice(0, 10))}</text>
          </g>`;
      }).join("");

      root.innerHTML = `
        <div style="position:relative;width:100%;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;">
          <svg viewBox="-14 -14 408 408" style="width:100%;max-width:400px;max-height:400px;overflow:visible;">
            <defs>
              <radialGradient id="jarvisCoreGlow" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stop-color="rgba(0,229,255,0.28)" />
                <stop offset="60%" stop-color="rgba(3,20,30,0.35)" />
                <stop offset="100%" stop-color="rgba(3,20,30,0.0)" />
              </radialGradient>
              <linearGradient id="sweepGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stop-color="rgba(0,255,209,0.24)" />
                <stop offset="100%" stop-color="rgba(0,229,255,0.0)" />
              </linearGradient>
            </defs>

            <circle cx="${cx}" cy="${cy}" r="145" fill="url(#jarvisCoreGlow)" />

            <!-- Outer Tick Reticle -->
            <g class="ring-cw">${ticks}</g>

            <!-- Concentric Holographic Rings -->
            <circle cx="${cx}" cy="${cy}" r="134" fill="none" stroke="rgba(0,229,255,0.42)" stroke-width="1.4" stroke-dasharray="28 12 8 10" class="ring-ccw" />
            <circle cx="${cx}" cy="${cy}" r="112" fill="none" stroke="rgba(0,255,209,0.55)" stroke-width="1.8" stroke-dasharray="46 18" class="ring-cw" />
            <circle cx="${cx}" cy="${cy}" r="94" fill="none" stroke="rgba(255,157,53,0.48)" stroke-width="1.5" stroke-dasharray="16 24" class="ring-fast" />

            <!-- Rotating Radar Sweep Wedge -->
            <path d="M ${cx} ${cy} L ${cx} ${cy - 110} A 110 110 0 0 1 ${cx + 95} ${cy - 55} Z"
                  fill="url(#sweepGrad)" class="ring-fast" />

            <!-- Central Core Circle -->
            <circle cx="${cx}" cy="${cy}" r="70" fill="rgba(3,20,30,0.62)" stroke="#00E5FF" stroke-width="1.6" />
            <text x="${cx}" y="${cy - 22}" text-anchor="middle" fill="#00FFD1" font-family="Cascadia Mono, monospace" font-size="9.5" letter-spacing="1.6">${escapeHtml(String(payload.status || "SCANNING").toUpperCase())}</text>
            <text x="${cx}" y="${cy + 3}" text-anchor="middle" fill="#E8FCFF" font-family="Segoe UI, sans-serif" font-size="16" font-weight="800">${escapeHtml(String(payload.core_value || "ONLINE"))}</text>
            <text x="${cx}" y="${cy + 21}" text-anchor="middle" fill="#00E5FF" font-family="Cascadia Mono, monospace" font-size="9.5">${escapeHtml(String(payload.core_title || ""))}</text>
            ${payload.core_subtitle ? `<text x="${cx}" y="${cy + 36}" text-anchor="middle" fill="#FF9D35" font-family="Cascadia Mono, monospace" font-size="8.5">${escapeHtml(String(payload.core_subtitle))}</text>` : ""}

            ${orbitals}
          </svg>
          <div id="scanner-detail" style="min-height:20px;font-family:var(--font-mono);font-size:10.5px;color:#00FFD1;text-align:center;"></div>
        </div>
      `;

      const detail = document.getElementById("scanner-detail");
      root.querySelectorAll(".scanner-node").forEach((el) => {
        el.onclick = () => {
          const m = metrics[Number(el.getAttribute("data-idx"))];
          if (!m || !detail) return;
          const pct = typeof m.percent === "number" ? ` · ${m.percent}%` : "";
          detail.textContent = `◈ ${m.label}: ${m.value}${m.unit ? " " + m.unit : ""}${pct} [${String(m.status || "nominal").toUpperCase()}]`;
        };
      });
    },
  });
})();
