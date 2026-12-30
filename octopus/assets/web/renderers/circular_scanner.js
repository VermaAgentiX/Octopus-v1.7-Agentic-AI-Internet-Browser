(function () {
  window.OctopusViz.register("circular_scanner", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const metrics = (payload.metrics || []).slice(0, 6);
      const tags = (payload.tags || []).slice(0, 5);
      const cx = 260;
      const cy = 260;

      const statusColor = (st) => {
        const s = String(st || "nominal").toLowerCase();
        if (s === "critical") return "#FF5263";
        if (s === "warning") return "#FFB547";
        if (s === "active") return "#00FFD1";
        return "#00E5FF";
      };

      const polar = (r, rad) => ({
        x: cx + Math.cos(rad) * r,
        y: cy + Math.sin(rad) * r,
      });

      const arcPath = (r, startRad, endRad) => {
        const p1 = polar(r, startRad);
        const p2 = polar(r, endRad);
        const largeArc = endRad - startRad > Math.PI ? 1 : 0;
        return `M ${p1.x.toFixed(1)} ${p1.y.toFixed(1)} A ${r} ${r} 0 ${largeArc} 1 ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
      };

      const wrapText = (str, maxChars) => {
        const words = String(str || "").trim().split(/\s+/).filter(Boolean);
        if (!words.length) return [];
        const lines = [];
        let cur = "";
        for (const w of words) {
          if (!cur) {
            cur = w;
          } else if ((cur + " " + w).length <= maxChars) {
            cur += " " + w;
          } else {
            lines.push(cur);
            cur = w;
          }
          if (lines.length >= 2) break;
        }
        if (cur && lines.length < 2) lines.push(cur);
        return lines.slice(0, 2);
      };

      // 60 precision degree ticks around outer bezel
      const ticks = Array.from({ length: 60 }, (_, i) => {
        const rad = (i * 6 * Math.PI) / 180;
        const major = i % 5 === 0;
        const r1 = major ? 136 : 142;
        const r2 = 149;
        const p1 = polar(r1, rad);
        const p2 = polar(r2, rad);
        return `<line x1="${p1.x.toFixed(1)}" y1="${p1.y.toFixed(1)}" x2="${p2.x.toFixed(1)}" y2="${p2.y.toFixed(1)}" stroke="${
          major ? "rgba(0,229,255,0.72)" : "rgba(0,229,255,0.22)"
        }" stroke-width="${major ? "1.6" : "0.9"}" />`;
      }).join("");

      // Cardinal crosshair micro-ticks inside core bezel
      const crosshairs = [0, 90, 180, 270]
        .map((deg) => {
          const rad = (deg * Math.PI) / 180;
          const p1 = polar(80, rad);
          const p2 = polar(92, rad);
          return `<line x1="${p1.x.toFixed(1)}" y1="${p1.y.toFixed(1)}" x2="${p2.x.toFixed(1)}" y2="${p2.y.toFixed(1)}" stroke="rgba(255,157,53,0.68)" stroke-width="1.6" />`;
        })
        .join("");

      // Radial progress arcs around r=86 for each metric
      const slotCount = Math.max(1, metrics.length);
      const slotSpan = (2 * Math.PI) / slotCount;
      const metricArcs = metrics
        .map((m, idx) => {
          const pctRaw = typeof m.percent === "number" ? m.percent : typeof m.progress === "number" ? m.progress : 72;
          const pct = Math.max(0, Math.min(100, pctRaw));
          const col = statusColor(m.status);
          const centerAngle = -Math.PI / 2 + idx * slotSpan;
          const arcMax = slotSpan * 0.72;
          const startA = centerAngle - arcMax / 2;
          const endA = startA + arcMax * (pct / 100);
          return `
            <path d="${arcPath(86, startA, startA + arcMax)}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="3" stroke-linecap="round" />
            <path d="${arcPath(86, startA, Math.max(startA + 0.04, endA))}" fill="none" stroke="${col}" stroke-opacity="0.85" stroke-width="3" stroke-linecap="round" />
          `;
        })
        .join("");

      // Orbital metric telemetry pods (dynamically sized so text never clips awkwardly)
      const orbitals = metrics
        .map((m, idx) => {
          const angle = -Math.PI / 2 + idx * slotSpan;
          const rStart = 100;
          const rEnd = 194;
          const pStart = polar(rStart, angle);
          const pEnd = polar(rEnd, angle);
          const nx = Number(pEnd.x.toFixed(1));
          const ny = Number(pEnd.y.toFixed(1));
          const col = statusColor(m.status);

          const rawLabel = String(m.label || "").toUpperCase();
          const label = rawLabel.length > 18 ? rawLabel.slice(0, 17) + "…" : rawLabel;
          const rawVal = `${m.value ?? ""}${m.unit ? " " + m.unit : ""}`.trim();
          const valText = rawVal.length > 18 ? rawVal.slice(0, 17) + "…" : rawVal;
          const pctRaw = typeof m.percent === "number" ? m.percent : typeof m.progress === "number" ? m.progress : 72;
          const pct = Math.max(0, Math.min(100, pctRaw));

          const maxChars = Math.max(label.length, valText.length);
          const pw = Math.max(108, Math.min(144, maxChars * 7.2 + 24));
          const ph = 42;
          const px = (nx - pw / 2).toFixed(1);
          const py = (ny - ph / 2).toFixed(1);
          const barW = ((pw - 20) * (pct / 100)).toFixed(1);
          const valFont = valText.length > 14 ? 9.0 : 10.2;

          return `
          <g class="scanner-node" data-idx="${idx}" style="cursor:pointer;">
            <line x1="${pStart.x.toFixed(1)}" y1="${pStart.y.toFixed(1)}" x2="${nx}" y2="${ny}" stroke="${col}" stroke-opacity="0.58" stroke-width="1.2" stroke-dasharray="4 4" style="animation:dashFlow 1.6s linear infinite;" />
            <circle cx="${pStart.x.toFixed(1)}" cy="${pStart.y.toFixed(1)}" r="3.0" fill="${col}" />
            <rect class="scanner-pod-bg" x="${px}" y="${py}" width="${pw}" height="${ph}" rx="10"
                  fill="rgba(3,18,28,0.90)" stroke="${col}" stroke-opacity="0.82" stroke-width="1.25" />
            <text x="${nx}" y="${(ny - 7).toFixed(1)}" text-anchor="middle" fill="#83BFCB"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="7.8" letter-spacing="0.5">${escapeHtml(label)}</text>
            <text x="${nx}" y="${(ny + 7).toFixed(1)}" text-anchor="middle" fill="${col}"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="${valFont}" font-weight="700">${escapeHtml(valText)}</text>
            <rect x="${(nx - (pw - 20) / 2).toFixed(1)}" y="${(ny + 13).toFixed(1)}" width="${pw - 20}" height="2.4" rx="1.2" fill="rgba(255,255,255,0.08)" />
            <rect x="${(nx - (pw - 20) / 2).toFixed(1)}" y="${(ny + 13).toFixed(1)}" width="${barW}" height="2.4" rx="1.2" fill="${col}" />
          </g>`;
        })
        .join("");

      const statusText = String(payload.status || "SCANNING").toUpperCase().slice(0, 18);
      const coreVal = String(payload.core_value || "ONLINE");
      const valFontSize = coreVal.length > 12 ? 12.5 : coreVal.length > 8 ? 15 : 17.5;
      const coreTitle = String(payload.core_title || "").slice(0, 22);
      const subLines = wrapText(payload.core_subtitle || "", 20);
      const subSvg = subLines
        .map(
          (line, i) =>
            `<text x="${cx}" y="${cy + 32 + i * 10}" text-anchor="middle" fill="#FF9D35" font-family="Cascadia Mono, Consolas, monospace" font-size="7.4" letter-spacing="0.3">${escapeHtml(line)}</text>`
        )
        .join("");

      const defaultDetail = tags.length
        ? tags.map((t) => `#${t}`).join("  ·  ")
        : `${coreTitle || "CORE"} · ${metrics.length} TELEMETRY CHANNELS`;

      root.innerHTML = `
        <div class="scanner-shell">
          <svg class="scanner-svg" viewBox="0 0 520 520" preserveAspectRatio="xMidYMid meet">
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

            <circle cx="${cx}" cy="${cy}" r="154" fill="url(#jarvisCoreGlow)" />

            <!-- Outer Tick Reticle -->
            <g class="ring-cw">${ticks}</g>
            ${crosshairs}

            <!-- Concentric Holographic Rings -->
            <circle cx="${cx}" cy="${cy}" r="132" fill="none" stroke="rgba(0,229,255,0.38)" stroke-width="1.4" stroke-dasharray="32 14 8 10" class="ring-ccw" />
            <circle cx="${cx}" cy="${cy}" r="114" fill="none" stroke="rgba(0,255,209,0.58)" stroke-width="2.0" stroke-dasharray="52 18" class="ring-cw" />
            <circle cx="${cx}" cy="${cy}" r="100" fill="none" stroke="rgba(255,157,53,0.48)" stroke-width="1.3" stroke-dasharray="14 22" class="ring-fast" />

            <!-- Radial Metric Progress Arcs -->
            ${metricArcs}

            <!-- Rotating Radar Sweep Wedge -->
            <path d="M ${cx} ${cy} L ${cx} ${cy - 112} A 112 112 0 0 1 ${cx + 97} ${cy - 56} Z"
                  fill="url(#sweepGrad)" class="ring-fast" />

            <!-- Double-Bevel Central Core -->
            <circle cx="${cx}" cy="${cy}" r="76" fill="rgba(3,18,28,0.88)" stroke="#00E5FF" stroke-width="1.8" filter="url(#coreShadow)" />
            <circle cx="${cx}" cy="${cy}" r="68" fill="none" stroke="rgba(0,255,209,0.28)" stroke-width="1.0" stroke-dasharray="6 4" />

            <text x="${cx}" y="${cy - 30}" text-anchor="middle" fill="#00FFD1"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="8.6" font-weight="700" letter-spacing="1.8">${escapeHtml(statusText)}</text>
            <text x="${cx}" y="${cy - 1}" text-anchor="middle" fill="#E8FCFF"
                  font-family="Segoe UI, sans-serif" font-size="${valFontSize}" font-weight="800" letter-spacing="0.5">${escapeHtml(coreVal)}</text>
            <text x="${cx}" y="${cy + 18}" text-anchor="middle" fill="#00E5FF"
                  font-family="Cascadia Mono, Consolas, monospace" font-size="9.0" font-weight="700">${escapeHtml(coreTitle)}</text>
            ${subSvg}

            ${orbitals}
          </svg>
          <div id="scanner-detail" class="scanner-detail-bar">${escapeHtml(defaultDetail)}</div>
        </div>
      `;

      const detail = document.getElementById("scanner-detail");
      const updateDetail = (m) => {
        if (!m || !detail) return;
        const pctVal = typeof m.percent === "number" ? m.percent : typeof m.progress === "number" ? m.progress : null;
        const pct = pctVal !== null ? ` · ${pctVal}%` : "";
        detail.textContent = `◈ ${m.label}: ${m.value}${m.unit ? " " + m.unit : ""}${pct} [${String(m.status || "nominal").toUpperCase()}]`;
      };

      root.querySelectorAll(".scanner-node").forEach((el) => {
        el.onmouseenter = () => {
          const m = metrics[Number(el.getAttribute("data-idx"))];
          updateDetail(m);
        };
        el.onclick = () => {
          root.querySelectorAll(".scanner-pod-bg").forEach((r) => r.setAttribute("stroke-width", "1.25"));
          const pod = el.querySelector(".scanner-pod-bg");
          if (pod) pod.setAttribute("stroke-width", "2.6");
          const m = metrics[Number(el.getAttribute("data-idx"))];
          updateDetail(m);
          if (m && window.OctopusViz && window.OctopusViz.emitUiEvent) {
            window.OctopusViz.emitUiEvent("metric_selected", m);
          }
        };
      });
    },
  });
})();
