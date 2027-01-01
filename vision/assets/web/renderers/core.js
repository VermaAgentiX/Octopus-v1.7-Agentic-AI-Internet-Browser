(function () {
  const renderers = {};
  let currentEnvelope = null;
  let particleTimer = null;
  let particleResizeHandler = null;
  let visibilityBound = false;

  function deepMerge(base, patch) {
    const out = structuredClone(base || {});
    for (const [k, v] of Object.entries(patch || {})) {
      if (v && typeof v === "object" && !Array.isArray(v) && out[k] && typeof out[k] === "object" && !Array.isArray(out[k])) {
        out[k] = deepMerge(out[k], v);
      } else if (Array.isArray(v) && Array.isArray(out[k])) {
        const idField = ["id", "key", "filename", "name", "url"].find(
          (f) => out[k].length && typeof out[k][0] === "object" && f in out[k][0]
        );
        if (idField && v.every((x) => x && typeof x === "object" && idField in x)) {
          const map = new Map(out[k].map((item, idx) => [item[idField], idx]));
          for (const item of v) {
            const key = item[idField];
            if (map.has(key)) {
              out[k][map.get(key)] = deepMerge(out[k][map.get(key)], item);
            } else {
              map.set(key, out[k].length);
              out[k].push(structuredClone(item));
            }
          }
        } else {
          out[k] = structuredClone(v);
        }
      } else {
        out[k] = structuredClone(v);
      }
    }
    return out;
  }

  function appendPayload(base, patch) {
    const out = structuredClone(base || {});
    for (const [k, v] of Object.entries(patch || {})) {
      if (Array.isArray(v) && Array.isArray(out[k])) {
        out[k] = out[k].concat(structuredClone(v));
      } else if (v && typeof v === "object" && !Array.isArray(v) && out[k] && typeof out[k] === "object") {
        out[k] = appendPayload(out[k], v);
      } else {
        out[k] = structuredClone(v);
      }
    }
    return out;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderMarkdown(md) {
    const rawText = String(md ?? "");
    if (window.marked && typeof window.marked.parse === "function") {
      const html = window.marked.parse(rawText, { breaks: true, gfm: true });
      if (window.DOMPurify && typeof window.DOMPurify.sanitize === "function") {
        return window.DOMPurify.sanitize(html);
      }
      return html;
    }
    return `<p>${escapeHtml(rawText).replace(/\n/g, "<br/>")}</p>`;
  }

  function safeHref(url) {
    try {
      const parsed = new URL(String(url));
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.toString();
      }
    } catch (_) {}
    return "#";
  }

  function extractHost(url) {
    try {
      return new URL(String(url)).hostname.replace(/^www\./, "");
    } catch (_) {
      return "source";
    }
  }

  function normalizeSources(payloadOrList) {
    const raw = Array.isArray(payloadOrList)
      ? payloadOrList
      : (payloadOrList && (payloadOrList.sources || payloadOrList.results || payloadOrList.citations)) || [];
    const seen = new Set();
    const out = [];
    for (const item of raw) {
      if (!item || typeof item !== "object") continue;
      const href = safeHref(item.url || item.source_url || "");
      if (href === "#") continue;
      const key = href.replace(/\/+$/, "").toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      const host = item.source || item.source_name || extractHost(href);
      out.push({
        source_id: String(item.source_id || item.id || ""),
        title: String(item.title || host || href),
        url: href,
        source: String(host),
        snippet: String(item.snippet || item.excerpt || item.quote || ""),
        credibility: String(item.credibility || "web"),
        verified: Boolean(item.verified),
      });
    }
    return out;
  }

  function renderSourcesBar(payloadOrList, opts) {
    const items = normalizeSources(payloadOrList);
    if (!items.length) return "";
    const options = opts || {};
    const label = String(options.label || "VERIFIED SOURCES");
    const extraClass = options.revealExtra ? " hud-reveal-extra" : "";
    const chips = items
      .map((s) => {
        const badge = s.verified
          ? `<span class="hud-source-badge">✓ ${escapeHtml(String(s.credibility || "VERIFIED").toUpperCase())}</span>`
          : "";
        const tip = s.snippet ? `${s.title} — ${s.snippet.slice(0, 140)}` : `${s.title} (${s.url})`;
        return `<a class="hud-source-chip" href="${escapeHtml(s.url)}" data-source-id="${escapeHtml(s.source_id || "")}" data-source-url="${escapeHtml(s.url)}" data-source-title="${escapeHtml(s.title)}" title="${escapeHtml(tip)}">
          <span>${escapeHtml(s.title.slice(0, 56))}</span>
          <span class="hud-source-host">[${escapeHtml(s.source)}]</span>
          ${badge}
          <span style="color:var(--accent-mint);">↗</span>
        </a>`;
      })
      .join("");
    return `<div class="hud-sources-bar${extraClass}">
      <div class="hud-sources-head">
        <span>◈ ${escapeHtml(label)} (${items.length})</span>
        <span style="color:var(--accent-cyan);">CLICK ANY SOURCE TO OPEN IN BROWSER HUD</span>
      </div>
      <div class="hud-sources-list">${chips}</div>
    </div>`;
  }

  function startParticles() {
    if (document.body.classList.contains("circular-mode") || document.body.classList.contains("hud-no-particles")) {
      return;
    }
    const canvas = document.getElementById("hud-particles");
    if (!canvas || particleTimer) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const resize = () => {
      canvas.width = window.innerWidth || 800;
      canvas.height = window.innerHeight || 600;
    };
    resize();
    if (particleResizeHandler) {
      window.removeEventListener("resize", particleResizeHandler);
    }
    particleResizeHandler = resize;
    window.addEventListener("resize", particleResizeHandler);

    if (!visibilityBound) {
      visibilityBound = true;
      document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
          if (particleTimer) {
            window.clearInterval(particleTimer);
            particleTimer = null;
          }
        } else if (!document.body.classList.contains("hud-no-particles") && !document.body.classList.contains("circular-mode")) {
          startParticles();
        }
      });
    }

    const dots = Array.from({ length: 16 }, (_, i) => ({
      x: Math.random() * canvas.width,
      y: Math.random() * canvas.height,
      vx: (Math.random() - 0.5) * 0.4,
      vy: (Math.random() - 0.5) * 0.3,
      r: i % 5 === 0 ? 1.8 : 1.1,
      c: i % 6 === 0 ? "rgba(255,157,53,0.35)" : "rgba(0,229,255,0.28)",
    }));

    particleTimer = window.setInterval(() => {
      if (document.hidden || document.body.classList.contains("hud-no-particles") || document.body.classList.contains("circular-mode")) return;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const d of dots) {
        d.x += d.vx;
        d.y += d.vy;
        if (d.x < 0) d.x = canvas.width;
        if (d.x > canvas.width) d.x = 0;
        if (d.y < 0) d.y = canvas.height;
        if (d.y > canvas.height) d.y = 0;
        ctx.fillStyle = d.c;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
        ctx.fill();
      }
    }, 66);
  }

  function stopParticles() {
    if (particleTimer) {
      window.clearInterval(particleTimer);
      particleTimer = null;
    }
    const canvas = document.getElementById("hud-particles");
    if (canvas) {
      const ctx = canvas.getContext("2d");
      if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
  }

  function renderIndicators(payload) {
    const statuses = payload.status_indicators || [];
    const progresses = payload.progress_indicators || [];
    if (!statuses.length && !progresses.length) return "";

    const stateColor = (st) => {
      const s = String(st || "active").toLowerCase();
      if (s === "complete" || s === "online") return "#00FF91";
      if (s === "warning") return "#FFB547";
      if (s === "error") return "#FF5263";
      if (s === "idle") return "#83BFCB";
      return "#00E5FF";
    };

    const statusHtml = statuses.length
      ? `<div class="facts-grid" style="margin:10px 0;">
           ${statuses
             .map((s) => {
               const c = stateColor(s.state);
               return `
               <div class="fact-box" style="border-top:2px solid ${c};">
                 <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                   <span class="fact-label">${escapeHtml(s.label || "STATUS")}</span>
                   <span class="hud-tag" style="color:${c};border-color:${c};">${escapeHtml(String(s.state || "ACTIVE").toUpperCase())}</span>
                 </div>
                 ${s.detail ? `<div style="font-size:12px;color:var(--text-main);margin-top:6px;">${escapeHtml(s.detail)}</div>` : ""}
               </div>`;
             })
             .join("")}
         </div>`
      : "";

    const progressHtml = progresses.length
      ? `<div class="hud-card" style="margin-top:10px;">
           <h3>EXECUTION TELEMETRY</h3>
           <div style="display:flex;flex-direction:column;gap:10px;margin-top:8px;">
             ${progresses
               .map((p) => {
                 const val = Math.max(0, Math.min(100, Number(p.value || 0)));
                 return `
                 <div>
                   <div style="display:flex;justify-content:space-between;font-family:var(--font-mono);font-size:11px;margin-bottom:4px;">
                     <span style="color:var(--text-main);">${escapeHtml(p.label || "Progress")}</span>
                     <span style="color:var(--accent-mint);">${val}%${p.status ? ` · ${escapeHtml(p.status)}` : ""}</span>
                   </div>
                   <div style="height:6px;background:rgba(6,16,25,0.9);border:1px solid var(--border-glow);border-radius:3px;overflow:hidden;">
                     <div style="height:100%;width:${val}%;background:linear-gradient(90deg, #00E5FF, #00FFD1);"></div>
                   </div>
                 </div>`;
               })
               .join("")}
           </div>
         </div>`
      : "";

    return statusHtml + progressHtml;
  }

  let currentDensity = "compact";
  let currentFilter = { query: "", filters: {} };

  window.VisionViz = {
    register(vizType, renderer) {
      renderers[vizType] = renderer;
    },
    escapeHtml,
    renderMarkdown,
    safeHref,
    extractHost,
    normalizeSources,
    renderSourcesBar,
    openSourceUrl(url, title, sourceId) {
      const href = safeHref(url);
      if (href === "#") return false;
      const vizId = (currentEnvelope && currentEnvelope.viz_id) || "";
      const payload = (currentEnvelope && currentEnvelope.payload) || {};
      const sessionId = payload.research_session_id || payload.session_id || "";
      this.emitUiEvent("open_url", {
        source_id: String(sourceId || ""),
        originating_hud_id: String(vizId),
        research_session_id: String(sessionId),
        source_url: href,
        source_title: String(title || extractHost(href)),
        url: href,
        title: String(title || extractHost(href)),
      });
      return true;
    },
    renderIndicators,
    getDensity() {
      return currentDensity;
    },
    getFilter() {
      return currentFilter;
    },
    setDensity(density) {
      const d = ["compact", "expanded", "maximized"].includes(density) ? density : "compact";
      currentDensity = d;
      document.body.classList.remove("hud-density-compact", "hud-density-expanded", "hud-density-maximized");
      document.body.classList.add(`hud-density-${d}`);
      if (currentEnvelope) {
        const renderer = renderers[currentEnvelope.viz_type];
        const root = document.getElementById("hud-root");
        if (renderer && root && renderer.onDensityChange) {
          renderer.onDensityChange(root, d, currentEnvelope.payload || {}, currentEnvelope);
        }
      }
    },
    applyFilter(query, filters) {
      currentFilter = { query: String(query || ""), filters: filters || {} };
      if (currentEnvelope) {
        const renderer = renderers[currentEnvelope.viz_type];
        const root = document.getElementById("hud-root");
        if (renderer && root) {
          if (renderer.applyFilter) {
            renderer.applyFilter(root, currentFilter, currentEnvelope.payload || {});
          } else {
            renderer.render(root, currentEnvelope.payload || {}, currentEnvelope);
          }
        }
      }
    },
    handleGraphAction(actionPayload) {
      if (currentEnvelope) {
        const renderer = renderers[currentEnvelope.viz_type];
        const root = document.getElementById("hud-root");
        if (renderer && root && renderer.onGraphAction) {
          return renderer.onGraphAction(root, actionPayload || {}, currentEnvelope.payload || {});
        }
      }
      return null;
    },
    applySettings(settings) {
      const s = settings || {};
      const lowGpu = Boolean(s.low_gpu_mode);
      document.body.classList.toggle("hud-no-anim", lowGpu || s.animations_enabled === false);
      document.body.classList.toggle("hud-no-scanlines", lowGpu || s.scanlines_enabled === false);
      const wantParticles = !lowGpu && s.particles_enabled !== false;
      document.body.classList.toggle("hud-no-particles", !wantParticles);
      if (wantParticles) {
        startParticles();
      } else {
        stopParticles();
      }
    },
    emitUiEvent(event, data) {
      if (window._visionBridge && currentEnvelope) {
        window._visionBridge.onUiEvent(
          JSON.stringify({ viz_id: currentEnvelope.viz_id, event, data })
        );
      }
    },
    copyText(text) {
      const str = String(text ?? "");
      if (!str) return;
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(str).catch(() => {});
        }
      } catch (_) {}
      this.emitUiEvent("copy_text", { text: str });
    },
    dispatch(envelope) {
      const root = document.getElementById("hud-root");
      const wasEmpty = !currentEnvelope || !root || root.children.length === 0;
      const prevSig = currentEnvelope
        ? JSON.stringify({ viz_type: currentEnvelope.viz_type, title: currentEnvelope.title, payload: currentEnvelope.payload })
        : "";

      if (!currentEnvelope || envelope.mode === "replace") {
        currentEnvelope = structuredClone(envelope);
      } else if (envelope.mode === "append") {
        currentEnvelope.title = envelope.title || currentEnvelope.title;
        currentEnvelope.version = envelope.version;
        currentEnvelope.payload = appendPayload(currentEnvelope.payload, envelope.payload);
        currentEnvelope.changed_keys = envelope.changed_keys || [];
      } else {
        currentEnvelope.title = envelope.title || currentEnvelope.title;
        currentEnvelope.version = envelope.version;
        currentEnvelope.payload = deepMerge(currentEnvelope.payload, envelope.payload);
        currentEnvelope.changed_keys = envelope.changed_keys || [];
      }

      document.body.dataset.vizType = String(currentEnvelope.viz_type || "");
      document.body.classList.toggle("circular-mode", currentEnvelope.viz_type === "circular_scanner");
      document.getElementById("hud-type-chip").textContent =
        String(currentEnvelope.viz_type || "").replace(/_/g, " ").toUpperCase();
      document.getElementById("hud-title").textContent = currentEnvelope.title || "VISION";
      document.getElementById("hud-meta").textContent =
        `v${currentEnvelope.version}`;

      const nextSig = JSON.stringify({ viz_type: currentEnvelope.viz_type, title: currentEnvelope.title, payload: currentEnvelope.payload });
      if (!wasEmpty && envelope.mode !== "replace" && prevSig === nextSig) {
        return;
      }

      const prevScrollTop = root ? root.scrollTop : 0;
      const prevScrollLeft = root ? root.scrollLeft : 0;
      const renderer = renderers[currentEnvelope.viz_type];
      if (!renderer) {
        root.innerHTML = `<div class="hud-card"><h3>Unsupported visualization type: ${escapeHtml(currentEnvelope.viz_type)}</h3><pre>${escapeHtml(JSON.stringify(currentEnvelope.payload, null, 2))}</pre></div>`;
        return;
      }
      if ((wasEmpty || envelope.mode === "replace") && !document.body.classList.contains("hud-no-anim")) {
        root.classList.remove("hud-materialize");
        void root.offsetWidth;
        root.classList.add("hud-materialize");
      }
      renderer.render(root, currentEnvelope.payload || {}, currentEnvelope);
      if (
        !["circular_scanner", "custom_hud", "webpage"].includes(String(currentEnvelope.viz_type || "")) &&
        !root.querySelector(".hud-sources-bar")
      ) {
        const autoHtml = renderSourcesBar(currentEnvelope.payload || {});
        if (autoHtml) {
          let wrap = root.querySelector("#hud-auto-sources");
          if (!wrap) {
            wrap = document.createElement("div");
            wrap.id = "hud-auto-sources";
            root.appendChild(wrap);
          }
          wrap.innerHTML = autoHtml;
        }
      }
      if (!wasEmpty && envelope.mode !== "replace" && root && (prevScrollTop > 0 || prevScrollLeft > 0)) {
        window.requestAnimationFrame(() => {
          root.scrollTop = prevScrollTop;
          root.scrollLeft = prevScrollLeft;
        });
      }
    },
  };

  function connectQtBridge() {
    const params = new URLSearchParams(window.location.search);
    const vizId = params.get("id") || "";
    if (params.get("embedded") === "1") {
      document.body.classList.add("embedded-mode");
      const hdr = document.querySelector(".hud-header");
      if (hdr) hdr.style.display = "none";
      const root = document.getElementById("hud-root");
      if (root) root.style.minHeight = "100%";
    } else {
      document.body.classList.add("standalone-mode");
    }
    startParticles();
    if (window.qt && window.qt.webChannelTransport && typeof QWebChannel === "function") {
      new QWebChannel(window.qt.webChannelTransport, function (channel) {
        window._visionBridge = channel.objects.visionBridge;
        if (window._visionBridge && typeof window._visionBridge.notifyReady === "function") {
          window._visionBridge.notifyReady(vizId);
        }
      });
    }
  }

  window.addEventListener("DOMContentLoaded", () => {
    connectQtBridge();
    document.addEventListener("click", (e) => {
      const target = e.target && e.target.closest ? e.target.closest("[data-source-url], a[href^='http://'], a[href^='https://']") : null;
      if (!target) return;
      const rawUrl = target.getAttribute("data-source-url") || target.getAttribute("href") || "";
      const title = target.getAttribute("data-source-title") || (target.textContent || "").trim();
      const sourceId = target.getAttribute("data-source-id") || "";
      if (rawUrl && safeHref(rawUrl) !== "#") {
        e.preventDefault();
        e.stopPropagation();
        window.VisionViz.openSourceUrl(rawUrl, title, sourceId);
      }
    });
    document.addEventListener("pointerdown", (e) => {
      if (document.body.classList.contains("hud-no-anim")) return;
      const ring = document.createElement("span");
      ring.className = "hud-ripple";
      ring.style.left = `${e.clientX}px`;
      ring.style.top = `${e.clientY}px`;
      document.body.appendChild(ring);
      window.setTimeout(() => ring.remove(), 400);
    });
  });
})();
