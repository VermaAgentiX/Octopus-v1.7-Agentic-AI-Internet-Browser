(function () {
  window.OctopusViz.register("geospatial_map", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const markers = payload.markers || [];
      const routes = payload.routes || [];
      const allPts = [
        ...markers.map((m) => ({ lat: m.lat, lon: m.lon })),
        ...routes.flatMap((r) => r.points || []),
      ];

      if (!allPts.length) {
        root.innerHTML = `<div class="hud-card">No valid geographic coordinates supplied.</div>`;
        return;
      }

      const minLat = Math.min(...allPts.map((p) => p.lat));
      const maxLat = Math.max(...allPts.map((p) => p.lat));
      const minLon = Math.min(...allPts.map((p) => p.lon));
      const maxLon = Math.max(...allPts.map((p) => p.lon));
      const padLat = Math.max(0.05, (maxLat - minLat) * 0.2);
      const padLon = Math.max(0.05, (maxLon - minLon) * 0.2);
      const w = 520, h = 250;

      const proj = (lat, lon) => {
        const x = ((lon - (minLon - padLon)) / ((maxLon - minLon) + padLon * 2)) * (w - 40) + 20;
        const y = h - 20 - ((lat - (minLat - padLat)) / ((maxLat - minLat) + padLat * 2)) * (h - 40);
        return [x, y];
      };

      const routePaths = routes
        .map((r) => {
          const pts = (r.points || []).map((p) => proj(p.lat, p.lon).join(",")).join(" ");
          return `<polyline points="${pts}" fill="none" stroke="#FF9D35" stroke-width="2.4" stroke-dasharray="6 4" />`;
        })
        .join("");

      const markerEls = markers
        .map((m, idx) => {
          const [cx, cy] = proj(m.lat, m.lon);
          return `<g data-gm="${idx}" style="cursor:pointer;">
            <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="10" fill="rgba(0,229,255,0.16)" stroke="#00E5FF" stroke-width="1.2" />
            <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="4" fill="#00FFD1" />
            <text x="${(cx + 9).toFixed(1)}" y="${(cy + 3).toFixed(1)}" fill="#E8FCFF" font-size="10" font-family="Cascadia Mono, monospace">${escapeHtml(m.label)}</text>
          </g>`;
        })
        .join("");

      root.innerHTML = `
        <div class="hud-toolbar">
          <span class="hud-pill-stat">MARKERS: <b>${markers.length}</b></span>
          <span class="hud-pill-stat">ROUTES: <b>${routes.length}</b></span>
          ${routes[0]?.distance_km != null ? `<span class="hud-pill-stat">DISTANCE: <b>${routes[0].distance_km} km</b></span>` : ""}
        </div>
        <div class="hud-panel" style="padding:6px;">
          <svg viewBox="0 0 ${w} ${h}" width="100%" height="230" style="background:rgba(2,12,22,0.85);border-radius:4px;">
            <g stroke="rgba(0,229,255,0.1)" stroke-width="1">
              <line x1="0" y1="62" x2="${w}" y2="62"/><line x1="0" y1="125" x2="${w}" y2="125"/><line x1="0" y1="188" x2="${w}" y2="188"/>
              <line x1="130" y1="0" x2="130" y2="${h}"/><line x1="260" y1="0" x2="260" y2="${h}"/><line x1="390" y1="0" x2="390" y2="${h}"/>
            </g>
            ${routePaths}
            ${markerEls}
          </svg>
        </div>
        <div id="gm-info" class="hud-card hud-reveal-extra" style="margin-top:8px;font-size:11.5px;">
          ${markers[0] ? `<strong>${escapeHtml(markers[0].label)}</strong> (${markers[0].lat.toFixed(4)}, ${markers[0].lon.toFixed(4)}) — ${escapeHtml(markers[0].description || markers[0].category || "")}` : "Click any marker to inspect coordinates."}
        </div>
      `;
      const infoEl = document.getElementById("gm-info");
      root.querySelectorAll("[data-gm]").forEach((g) => {
        g.onclick = () => {
          const m = markers[Number(g.getAttribute("data-gm"))];
          if (m && infoEl) {
            infoEl.innerHTML = `<strong style="color:#00FFD1;">${escapeHtml(m.label)}</strong> · <span class="hud-tag">${m.lat.toFixed(4)}, ${m.lon.toFixed(4)}</span><div style="margin-top:3px;">${escapeHtml(m.description || m.category || "")}</div>`;
          }
        };
      });
    },
  });
})();
