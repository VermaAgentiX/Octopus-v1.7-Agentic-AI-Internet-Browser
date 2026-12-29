(function () {
  window.OctopusViz.register("circular_scanner", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const metrics = (payload.metrics || []).slice(0, 6);
      const cx = 230;
      const cy = 230;

      const statusColor = (st) => {
        const s = String(st || "nominal").toLowerCase();
        if (s === "critical") return "#FF5263";
        if (s === "warning") return "#FFB547";
        if (s === "active") return "#00FFD1";
        return "#00E5FF";
      };

      // 60 precision degree ticks around outer bezel
      const ticks = Array.from({ length: 60 }, (_, i) => {
        const deg = i * 6;
        const rad = (deg * Math.PI) / 180;
        const major = i % 5 === 0;
        const r1 = major ? 136 : 142;
        const r2 = 149;
        const x1 = (cx + Math.cos(rad) * r1).toFixed(1);
        const y1 = (cy + Math.sin(rad) * r1).toFixed(1);
        const x2 = (cx + Math.cos(rad) * r2).toFixed(1);
        const y2 = (cy + Math.sin(rad) * r2).toFixed(1);
        return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${
          major ? "rgba(0,229,255,0.72)" : "rgba(0,229,255,0.22)"
        }" stroke-width="${major ? "1.6" : "0.9"}" />`;
      }).join("");

      // Cardinal crosshair micro-ticks inside core bezel
      const crosshairs = [0, 90, 180, 270]
        .map((deg) => {
          const rad = (deg * Math.PI) / 180;
          const x1 = (cx + Math.cos(rad) * 76).toFixed(1);
          const y1 = (cy + Math.sin(rad) * 76).toFixed(1);
          const x2 = (cx + Math.cos(rad) * 88).toFixed(1);
          const y2 = (cy + Math.sin(rad) * 88).toFixed(1);
          return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="rgba(255,157,53,0.65)" stroke-width="1.6" />`;
        })
        .join("");

      // Orbital metric telemetry pods (sleek rounded pills with progress bar + junction dot)
      const orbitals = metrics
        .map((m, idx) => {
          const angle = -Math.PI / 2 + idx * ((2 * Math.PI) / Math.max(1, metrics.length));
          const rStart = 96;
          const rEnd = 176;
          const sx = (cx + Math.cos(angle) * rStart).toFixed(1);
          const sy = (cy + Math.sin(angle) * rStart).toFixed(1);
          const nx = Number((cx + Math.cos(angle) * rEnd).toFixed(1));
          const ny = Number((cy + Math.sin(angle) * rEnd).toFixed(1));
          const col = statusColor(m.status);

          const rawLabel = String(m.label || "").toUpperCase();
          const label = rawLabel.length > 12 ? rawLabel.slice(0, 11) + "…" : rawLabel;
          const rawVal = `${m.value ?? ""}${m.unit ? " " + m.unit : ""}`.trim();
          const valText = rawVal.length > 12 ? rawVal.slice(0, 11) + "…" : rawVal;
          const pct =
            typeof m.percent === "number"
              ? Math.max(0, Math.min(100, m.percent))
              : 72;

          const pw = 96;
          const ph = 38;
          const px = (nx - pw / 2).toFixed(1);
          const py = (ny - ph / 2).toFixed(1);
          const barW = ((pw - 18) * (pct / 100)).toFixed(1);

          return `
          <g class="scanner-node" data-idx="${idx}" style="cursor:pointer;">
            <line x1="${sx}" y1="${sy}" x2="${nx}" y2="${ny}" stroke="${col}" stroke-opacity="0.55" stroke-width="1.2" stroke-dasharray="4 4" style="animation:dashFlow 1.6s linear infinite;" />
            <circle cx="${sx}" cy="${sy}" r="2.8" fill="${col}" />
            <rect class="scanner-pod-bg" x="${px}" y="${py}" width="${pw}" height="${ph}" rx="10"
                  fill="rgba(3,18,28,0.88)" stroke="${col}" stroke-opacity="0.80" stroke-width="1.25" />
            <text x="${nx}" y="${(ny - 6).toFixed(1)}" text-anchor="middle" fill="#83BFCB"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="8.2" letter-spacing="0.6">${escapeHtml(label)}</text>
            <text x="${nx}" y="${(ny + 7).toFixed(1)}" text-anchor="middle" fill="${col}"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="10" font-weight="700">${escapeHtml(valText)}</text>
            <rect x="${(nx - (pw - 18) / 2).toFixed(1)}" y="${(ny + 12).toFixed(1)}" width="${pw - 18}" height="2.2" rx="1" fill="rgba(255,255,255,0.08)" />
            <rect x="${(nx - (pw - 18) / 2).toFixed(1)}" y="${(ny + 12).toFixed(1)}" width="${barW}" height="2.2" rx="1" fill="${col}" />
          </g>`;
        })
        .join("");

      const statusText = String(payload.status || "SCANNING").toUpperCase().slice(0, 16);
      const coreVal = String(payload.core_value || "ONLINE");
      const valFontSize = coreVal.length > 10 ? 13 : coreVal.length > 7 ? 15 : 17.5;
      const coreTitle = String(payload.core_title || "").slice(0, 18);
      const coreSub = String(payload.core_subtitle || "").slice(0, 22);

      root.innerHTML = `
        <div style="position:relative;width:100%;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;">
          <svg viewBox="0 0 460 460" style="width:100%;max-width:440px;max-height:440px;overflow:visible;">
            <defs>
              <radialGradient id="jarvisCoreGlow" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stop-color="rgba(0,229,255,0.26)" />
                <stop offset="55%" stop-color="rgba(3,20,30,0.42)" />
                <stop offset="100%" stop-color="rgba(3,20,30,0.0)" />
              </radialGradient>
              <linearGradient id="sweepGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stop-color="rgba(0,255,209,0.22)" />
                <stop offset="100%" stop-color="rgba(0,229,255,0.0)" />
              </linearGradient>
              <filter id="coreShadow" x="-20%" y="-20%" width="140%" height="140%">
                <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#00E5FF" flood-opacity="0.35" />
              </filter>
            </defs>

            <circle cx="${cx}" cy="${cy}" r="152" fill="url(#jarvisCoreGlow)" />

            <!-- Outer Tick Reticle -->
            <g class="ring-cw">${ticks}</g>
            ${crosshairs}

            <!-- Concentric Holographic Rings -->
            <circle cx="${cx}" cy="${cy}" r="132" fill="none" stroke="rgba(0,229,255,0.38)" stroke-width="1.4" stroke-dasharray="32 14 8 10" class="ring-ccw" />
            <circle cx="${cx}" cy="${cy}" r="114" fill="none" stroke="rgba(0,255,209,0.58)" stroke-width="2.0" stroke-dasharray="52 18" class="ring-cw" />
            <circle cx="${cx}" cy="${cy}" r="98" fill="none" stroke="rgba(255,157,53,0.52)" stroke-width="1.4" stroke-dasharray="14 22" class="ring-fast" />

            <!-- Rotating Radar Sweep Wedge -->
            <path d="M ${cx} ${cy} L ${cx} ${cy - 112} A 112 112 0 0 1 ${cx + 97} ${cy - 56} Z"
                  fill="url(#sweepGrad)" class="ring-fast" />

            <!-- Double-Bevel Central Core -->
            <circle cx="${cx}" cy="${cy}" r="74" fill="rgba(3,18,28,0.86)" stroke="#00E5FF" stroke-width="1.8" filter="url(#coreShadow)" />
            <circle cx="${cx}" cy="${cy}" r="66" fill="none" stroke="rgba(0,255,209,0.28)" stroke-width="1.0" stroke-dasharray="6 4" />

            <text x="${cx}" y="${cy - 27}" text-anchor="middle" fill="#00FFD1"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="8.8" font-weight="700" letter-spacing="1.8">${escapeHtml(statusText)}</text>
            <text x="${cx}" y="${cy + 2}" text-anchor="middle" fill="#E8FCFF"
                  font-family="Segoe UI, sans-serif" font-size="${valFontSize}" font-weight="800" letter-spacing="0.5">${escapeHtml(coreVal)}</text>
            <text x="${cx}" y="${cy + 21}" text-anchor="middle" fill="#00E5FF"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="9.2" font-weight="700">${escapeHtml(coreTitle)}</text>
            ${
              coreSub
                ? `<text x="${cx}" y="${cy + 36}" text-anchor="middle" fill="#FF9D35" font-family="Cascadia Mono, Consolas, monospace" font-size="7.6" letter-spacing="0.4">${escapeHtml(coreSub)}</text>`
                : ""
            }

            ${orbitals}
          </svg>
          <div id="scanner-detail" style="min-height:18px;font-family:var(--font-mono);font-size:10px;color:#00FFD1;text-align:center;"></div>
        </div>
      `;

      const detail = document.getElementById("scanner-detail");
      root.querySelectorAll(".scanner-node").forEach((el) => {
        el.onclick = () => {
          root.querySelectorAll(".scanner-pod-bg").forEach((r) => r.setAttribute("stroke-width", "1.25"));
          const pod = el.querySelector(".scanner-pod-bg");
          if (pod) pod.setAttribute("stroke-width", "2.6");
          const m = metrics[Number(el.getAttribute("data-idx"))];
          if (!m || !detail) return;
          const pct = typeof m.percent === "number" ? ` · ${m.percent}%` : "";
          detail.textContent = `◈ ${m.label}: ${m.value}${m.unit ? " " + m.unit : ""}${pct} [${String(m.status || "nominal").toUpperCase()}]`;
          if (window.OctopusViz && window.OctopusViz.emitUiEvent) {
            window.OctopusViz.emitUiEvent("metric_selected", m);
          }
        };
      });
    },
  });
})();
