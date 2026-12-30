(function () {
  const SEMANTIC_COLORS = {
    root: "#00E5FF",
    fundamentals: "#00FFD1",
    overview: "#00FFD1",
    structure: "#38BDF8",
    components: "#38BDF8",
    construction: "#38BDF8",
    working: "#FF9D35",
    functional: "#FF9D35",
    classification: "#A78BFA",
    types: "#A78BFA",
    equations: "#F472B6",
    characteristics: "#F472B6",
    applications: "#34D399",
    practical: "#34D399",
    tradeoffs: "#FB7185",
    limitations: "#FB7185",
    broader_context: "#7C8CFF",
    related: "#7C8CFF",
  };
  const FALLBACK_PALETTE = [
    "#00E5FF",
    "#00FFD1",
    "#38BDF8",
    "#FF9D35",
    "#A78BFA",
    "#34D399",
    "#F472B6",
    "#7C8CFF",
  ];

  const EDGE_COLORS = {
    hierarchy: "rgba(0, 229, 255, 0.45)",
    prerequisite: "#A78BFA",
    mechanism: "#FF9D35",
    component: "#38BDF8",
    contrast: "#FB7185",
    limitation: "#FB7185",
    bundled: "rgba(0, 255, 209, 0.45)",
    related: "rgba(124, 140, 255, 0.65)",
  };

  let _measureCanvas = null;
  function getMeasureCtx() {
    if (!_measureCanvas) {
      _measureCanvas = document.createElement("canvas");
    }
    return _measureCanvas.getContext("2d");
  }

  function semanticColor(clusterId, groupName) {
    const cid = String(clusterId || "").toLowerCase();
    if (SEMANTIC_COLORS[cid]) return SEMANTIC_COLORS[cid];
    const grp = String(groupName || "").toLowerCase();
    for (const [k, col] of Object.entries(SEMANTIC_COLORS)) {
      if (grp.includes(k)) return col;
    }
    let h = 0;
    const key = cid || grp || "default";
    for (let i = 0; i < key.length; i++) {
      h = (h * 31 + key.charCodeAt(i)) >>> 0;
    }
    return FALLBACK_PALETTE[h % FALLBACK_PALETTE.length];
  }

  function wrapAndMeasureLabel(rawLabel, badgeText, importance) {
    const fullLabel = String(rawLabel || "").trim() || "Concept";
    const fontSize = importance === 1 ? 13 : importance === 2 ? 11.5 : 10.5;
    const maxLineChars = importance === 1 ? 20 : importance === 2 ? 18 : 16;
    const maxLines = 2;

    const words = fullLabel.split(/\s+/);
    const lines = [];
    let current = "";
    for (const w of words) {
      if (!current) {
        current = w.length > maxLineChars + 3 ? w.slice(0, maxLineChars + 2) + "…" : w;
      } else if (current.length + 1 + w.length <= maxLineChars) {
        current += " " + w;
      } else {
        lines.push(current);
        if (lines.length >= maxLines) {
          current = "";
          break;
        }
        current = w.length > maxLineChars + 3 ? w.slice(0, maxLineChars + 2) + "…" : w;
      }
    }
    if (current && lines.length < maxLines) {
      lines.push(current);
    }
    // Truncate cleanly if words remain beyond maxLines
    const joinedWords = lines.join(" ").replace(/…$/, "");
    if (joinedWords.length < fullLabel.length && lines.length === maxLines) {
      const last = lines[lines.length - 1];
      if (!last.endsWith("…")) {
        lines[lines.length - 1] = (last.length > maxLineChars - 1 ? last.slice(0, maxLineChars - 1) : last) + "…";
      }
    }
    if (badgeText) {
      lines.push(badgeText);
    }

    const ctx = getMeasureCtx();
    let maxPx = 0;
    if (ctx) {
      ctx.font = `700 ${fontSize}px "Cascadia Mono", "Segoe UI", sans-serif`;
      for (const ln of lines) {
        maxPx = Math.max(maxPx, ctx.measureText(ln).width);
      }
    } else {
      for (const ln of lines) {
        maxPx = Math.max(maxPx, ln.length * fontSize * 0.62);
      }
    }

    const padX = importance === 1 ? 26 : 20;
    const padY = importance === 1 ? 18 : 14;
    const lineHeight = Math.round(fontSize * 1.32);
    const nodeW = Math.round(Math.max(importance === 1 ? 110 : 88, Math.min(220, maxPx + padX)));
    const nodeH = Math.round(Math.max(importance === 1 ? 42 : 34, lines.length * lineHeight + padY));

    return {
      fullLabel,
      displayLabel: lines.join("\n"),
      fontSize,
      nodeW,
      nodeH,
      textMaxW: nodeW - 12,
    };
  }

  // Deterministic AABB Bounding-Box Collision Resolver
  function resolveLabelCollisions(nodesList, positions, padding = 18, maxIters = 64) {
    if (!nodesList.length) return;
    const boxes = nodesList.map((n) => {
      const pos = positions[n.id] || { x: 0, y: 0 };
      return {
        id: n.id,
        x: pos.x,
        y: pos.y,
        hw: (n.nodeW || 110) / 2 + padding / 2,
        hh: (n.nodeH || 40) / 2 + padding / 2,
        pinned: n.importance === 1,
      };
    });

    for (let iter = 0; iter < maxIters; iter++) {
      let moved = false;
      for (let i = 0; i < boxes.length; i++) {
        for (let j = i + 1; j < boxes.length; j++) {
          const a = boxes[i];
          const b = boxes[j];
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const ox = a.hw + b.hw - Math.abs(dx);
          const oy = a.hh + b.hh - Math.abs(dy);
          if (ox > 0 && oy > 0) {
            moved = true;
            if (ox < oy) {
              const push = (dx >= 0 ? 1 : -1) * (ox + 1.5);
              if (a.pinned && !b.pinned) {
                b.x += push;
              } else if (b.pinned && !a.pinned) {
                a.x -= push;
              } else {
                a.x -= push * 0.5;
                b.x += push * 0.5;
              }
            } else {
              const push = (dy >= 0 ? 1 : -1) * (oy + 1.5);
              if (a.pinned && !b.pinned) {
                b.y += push;
              } else if (b.pinned && !a.pinned) {
                a.y -= push;
              } else {
                a.y -= push * 0.5;
                b.y += push * 0.5;
              }
            }
          }
        }
      }
      if (!moved) break;
    }

    for (const b of boxes) {
      positions[b.id] = { x: Math.round(b.x), y: Math.round(b.y) };
    }
  }

  function computeHierarchicalPositions(visibleNodes, visibleEdges, viewportW, viewportH) {
    const positions = {};
    if (!visibleNodes.length) return positions;

    const nodeMap = new Map(visibleNodes.map((n) => [n.id, n]));
    const children = new Map(visibleNodes.map((n) => [n.id, []]));
    const hasParent = new Set();

    // Build tree spanning from explicit parent_id first, then directed edges
    for (const n of visibleNodes) {
      if (n.parent_id && nodeMap.has(n.parent_id) && n.parent_id !== n.id) {
        children.get(n.parent_id).push(n.id);
        hasParent.add(n.id);
      }
    }
    for (const e of visibleEdges) {
      if (nodeMap.has(e.source) && nodeMap.has(e.target) && e.source !== e.target && !hasParent.has(e.target)) {
        children.get(e.source).push(e.target);
        hasParent.add(e.target);
      }
    }

    let roots = visibleNodes.filter((n) => !hasParent.has(n.id)).map((n) => n.id);
    if (!roots.length) {
      roots = [visibleNodes[0].id];
    }
    // Sort roots so importance=1 comes first
    roots.sort((a, b) => (nodeMap.get(a).importance || 3) - (nodeMap.get(b).importance || 3));

    // Left-to-Right when landscape or wide labels so siblings stack vertically without horizontal label collisions
    const useLR = viewportW >= viewportH * 0.85 || visibleNodes.length > 10;
    const siblingGap = useLR ? 20 : 28;
    const layerGap = useLR ? 64 : 58;

    const visited = new Set();
    const treeChildren = new Map(visibleNodes.map((n) => [n.id, []]));
    const queue = [];
    for (const r of roots) {
      if (!visited.has(r)) {
        visited.add(r);
        queue.push(r);
      }
    }
    while (queue.length) {
      const cur = queue.shift();
      for (const ch of children.get(cur) || []) {
        if (!visited.has(ch)) {
          visited.add(ch);
          treeChildren.get(cur).push(ch);
          queue.push(ch);
        }
      }
    }

    const spanMemo = new Map();
    function measureSpan(nid) {
      if (spanMemo.has(nid)) return spanMemo.get(nid);
      const n = nodeMap.get(nid);
      const selfSize = useLR ? n.nodeH : n.nodeW;
      const kids = treeChildren.get(nid) || [];
      if (!kids.length) {
        spanMemo.set(nid, selfSize);
        return selfSize;
      }
      let sumKids = 0;
      for (let i = 0; i < kids.length; i++) {
        sumKids += measureSpan(kids[i]);
        if (i > 0) sumKids += siblingGap;
      }
      const res = Math.max(selfSize, sumKids);
      spanMemo.set(nid, res);
      return res;
    }

    const layerMaxDepthSize = new Map();
    function assignDepth(nid, depth) {
      const n = nodeMap.get(nid);
      const dSize = useLR ? n.nodeW : n.nodeH;
      layerMaxDepthSize.set(depth, Math.max(layerMaxDepthSize.get(depth) || 0, dSize));
      for (const ch of treeChildren.get(nid) || []) {
        assignDepth(ch, depth + 1);
      }
    }
    roots.forEach((r) => assignDepth(r, 0));

    const layerOffset = new Map();
    let acc = 0;
    const maxDepth = Math.max(0, ...Array.from(layerMaxDepthSize.keys()));
    for (let d = 0; d <= maxDepth; d++) {
      const sz = layerMaxDepthSize.get(d) || 120;
      layerOffset.set(d, acc + sz / 2);
      acc += sz + layerGap;
    }

    function place(nid, depth, minorStart) {
      const n = nodeMap.get(nid);
      const kids = treeChildren.get(nid) || [];
      const totalSpan = measureSpan(nid);
      const centerMinor = minorStart + totalSpan / 2;
      const majorCoord = layerOffset.get(depth) || 0;
      positions[nid] = useLR
        ? { x: majorCoord, y: centerMinor }
        : { x: centerMinor, y: majorCoord };

      let cursor = minorStart;
      if (kids.length) {
        let kidsSum = 0;
        kids.forEach((k, idx) => {
          kidsSum += measureSpan(k) + (idx > 0 ? siblingGap : 0);
        });
        cursor = minorStart + Math.max(0, (totalSpan - kidsSum) / 2);
        for (const ch of kids) {
          const cs = measureSpan(ch);
          place(ch, depth + 1, cursor);
          cursor += cs + siblingGap;
        }
      }
    }

    let rootCursor = 0;
    for (const r of roots) {
      const rs = measureSpan(r);
      place(r, 0, rootCursor);
      rootCursor += rs + siblingGap * 2;
    }

    resolveLabelCollisions(visibleNodes, positions, 16, 48);
    return positions;
  }

  function computeRadialPositions(visibleNodes, visibleEdges) {
    const positions = {};
    if (!visibleNodes.length) return positions;
    const nodeMap = new Map(visibleNodes.map((n) => [n.id, n]));

    const root =
      visibleNodes.find((n) => n.importance === 1) ||
      visibleNodes.find((n) => !n.parent_id || !nodeMap.has(n.parent_id)) ||
      visibleNodes[0];

    positions[root.id] = { x: 0, y: 0 };
    const ring1 = visibleNodes.filter((n) => n.id !== root.id && (n.parent_id === root.id || n.level === 1));
    if (!ring1.length) {
      // Fallback: place all non-root nodes in concentric rings
      const others = visibleNodes.filter((n) => n.id !== root.id);
      const perim = others.reduce((s, n) => s + Math.hypot(n.nodeW, n.nodeH) + 24, 0);
      const r = Math.max(150, perim / (2 * Math.PI));
      others.forEach((n, idx) => {
        const ang = (2 * Math.PI * idx) / Math.max(1, others.length) - Math.PI / 2;
        positions[n.id] = { x: r * Math.cos(ang), y: r * Math.sin(ang) };
      });
      resolveLabelCollisions(visibleNodes, positions, 18, 64);
      return positions;
    }

    const r1Perim = ring1.reduce((s, n) => s + Math.max(n.nodeW, n.nodeH) + 34, 0);
    const R1 = Math.max(175, r1Perim / (2 * Math.PI));

    const childrenByParent = new Map(visibleNodes.map((n) => [n.id, []]));
    for (const n of visibleNodes) {
      if (n.id !== root.id && !ring1.includes(n)) {
        const pid = nodeMap.has(n.parent_id) ? n.parent_id : ring1[0].id;
        childrenByParent.get(pid).push(n);
      }
    }

    // Weight angular sectors with a guaranteed minimum sector per Ring-1 node so collapsed clusters stay balanced
    function countSubtree(nid) {
      const kids = childrenByParent.get(nid) || [];
      return 1 + Math.sqrt(kids.length) * 1.6;
    }
    const rawWeights = ring1.map((n) => Math.max(1, countSubtree(n.id)));
    const rawSum = rawWeights.reduce((a, b) => a + b, 0);
    const minSector = (2 * Math.PI) / Math.max(1, ring1.length * 1.55);
    const remainingAngle = Math.max(0.1, 2 * Math.PI - minSector * ring1.length);

    let angleCursor = -Math.PI / 2;
    ring1.forEach((cNode, idx) => {
      const sectorSpan = minSector + (remainingAngle * rawWeights[idx]) / rawSum;
      const midAng = angleCursor + sectorSpan / 2;
      positions[cNode.id] = { x: R1 * Math.cos(midAng), y: R1 * Math.sin(midAng) };

      const kids = childrenByParent.get(cNode.id) || [];
      if (kids.length) {
        const R2Base = R1 + 150;
        const stepAng = sectorSpan / Math.max(1, kids.length);
        kids.forEach((kid, kIdx) => {
          const ka = angleCursor + (kIdx + 0.5) * stepAng;
          const rk = R2Base + (kIdx % 2 === 1 && kids.length > 3 ? 65 : 0);
          positions[kid.id] = { x: rk * Math.cos(ka), y: rk * Math.sin(ka) };

          const grandKids = childrenByParent.get(kid.id) || [];
          grandKids.forEach((gk, gIdx) => {
            const ga = ka + ((gIdx - (grandKids.length - 1) / 2) * stepAng) / Math.max(2, grandKids.length);
            const rg = rk + 135;
            positions[gk.id] = { x: rg * Math.cos(ga), y: rg * Math.sin(ga) };
          });
        });
      }
      angleCursor += sectorSpan;
    });

    resolveLabelCollisions(visibleNodes, positions, 18, 64);
    return positions;
  }

  function computeClusteredPositions(visibleNodes) {
    const positions = {};
    if (!visibleNodes.length) return positions;

    const clusters = new Map();
    let rootNode = null;
    for (const n of visibleNodes) {
      if (n.importance === 1) {
        rootNode = n;
        continue;
      }
      const cid = n.cluster_id || n.group || "default";
      if (!clusters.has(cid)) clusters.set(cid, []);
      clusters.get(cid).push(n);
    }

    const clusterEntries = Array.from(clusters.entries());
    const cols = Math.max(1, Math.min(4, Math.ceil(Math.sqrt(clusterEntries.length || 1))));
    const gapX = 56;
    const gapY = 44;

    // Measure each cluster island box
    const islands = clusterEntries.map(([cid, list]) => {
      list.sort((a, b) => (a.level || 2) - (b.level || 2) || (a.importance || 3) - (b.importance || 3));
      const innerCols = list.length > 6 ? 2 : 1;
      const colWidths = new Array(innerCols).fill(0);
      const rowHeights = [];
      list.forEach((n, idx) => {
        const c = idx % innerCols;
        const r = Math.floor(idx / innerCols);
        colWidths[c] = Math.max(colWidths[c], n.nodeW);
        rowHeights[r] = Math.max(rowHeights[r] || 0, n.nodeH);
      });
      const innerW = colWidths.reduce((a, b) => a + b, 0) + (innerCols - 1) * 20;
      const innerH = rowHeights.reduce((a, b) => a + b, 0) + Math.max(0, rowHeights.length - 1) * 16;
      return { cid, list, innerCols, colWidths, rowHeights, w: innerW + 24, h: innerH + 24 };
    });

    const gridColW = new Array(cols).fill(0);
    const gridRowH = [];
    islands.forEach((isl, idx) => {
      const c = idx % cols;
      const r = Math.floor(idx / cols);
      gridColW[c] = Math.max(gridColW[c], isl.w);
      gridRowH[r] = Math.max(gridRowH[r] || 0, isl.h);
    });

    const colX = [];
    let cx = 0;
    for (let c = 0; c < cols; c++) {
      colX[c] = cx;
      cx += gridColW[c] + gapX;
    }
    const rowY = [];
    let ry = rootNode ? rootNode.nodeH + 76 : 0;
    for (let r = 0; r < gridRowH.length; r++) {
      rowY[r] = ry;
      ry += gridRowH[r] + gapY;
    }

    if (rootNode) {
      const totalW = Math.max(200, cx - gapX);
      positions[rootNode.id] = { x: totalW / 2, y: 0 };
    }

    islands.forEach((isl, idx) => {
      const gc = idx % cols;
      const gr = Math.floor(idx / cols);
      const baseX = colX[gc] + (gridColW[gc] - isl.w) / 2 + 12;
      const baseY = rowY[gr] + 12;
      const innerColX = [];
      let ix = baseX;
      for (let c = 0; c < isl.innerCols; c++) {
        innerColX[c] = ix;
        ix += isl.colWidths[c] + 20;
      }
      const innerRowY = [];
      let iy = baseY;
      for (let r = 0; r < isl.rowHeights.length; r++) {
        innerRowY[r] = iy;
        iy += isl.rowHeights[r] + 16;
      }
      isl.list.forEach((n, nIdx) => {
        const c = nIdx % isl.innerCols;
        const r = Math.floor(nIdx / isl.innerCols);
        positions[n.id] = {
          x: innerColX[c] + isl.colWidths[c] / 2,
          y: innerRowY[r] + isl.rowHeights[r] / 2,
        };
      });
    });

    resolveLabelCollisions(visibleNodes, positions, 18, 48);
    return positions;
  }

  function verifyNoOverlaps(visibleNodes, positions, minPad = 2) {
    const overlaps = [];
    for (let i = 0; i < visibleNodes.length; i++) {
      for (let j = i + 1; j < visibleNodes.length; j++) {
        const a = visibleNodes[i];
        const b = visibleNodes[j];
        const pa = positions[a.id];
        const pb = positions[b.id];
        if (!pa || !pb) continue;
        const ox = (a.nodeW + b.nodeW) / 2 + minPad - Math.abs(pb.x - pa.x);
        const oy = (a.nodeH + b.nodeH) / 2 + minPad - Math.abs(pb.y - pa.y);
        if (ox > 0 && oy > 0) {
          overlaps.push({ a: a.id, b: b.id, ox, oy });
        }
      }
    }
    return overlaps;
  }

  window.OctopusKnowledgeGraphEngine = {
    wrapAndMeasureLabel,
    resolveLabelCollisions,
    computeHierarchicalPositions,
    computeRadialPositions,
    computeClusteredPositions,
    verifyNoOverlaps,
  };

  window.OctopusViz.register("knowledge_graph", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const rawNodes = payload.nodes || [];
      const rawEdges = payload.edges || [];

      // Normalize nodes & infer hierarchy if external payload omitted parent_id/cluster_id
      const nodeById = new Map();
      const degreeMap = new Map();
      for (const e of rawEdges) {
        degreeMap.set(e.source, (degreeMap.get(e.source) || 0) + 1);
        degreeMap.set(e.target, (degreeMap.get(e.target) || 0) + 1);
      }

      const nodes = rawNodes.map((n, idx) => {
        const clusterId = String(n.cluster_id || (n.metadata && n.metadata.cluster_id) || n.group || n.category || "default");
        const groupLabel = String(n.category || n.group || clusterId || "General");
        const importance = Number(n.importance || (n.id === "subject_root" ? 1 : idx === 0 && !n.parent_id ? 1 : 3));
        const level = Number(n.level || (importance <= 2 ? 1 : 2));
        const color = semanticColor(clusterId, groupLabel);
        const measured = wrapAndMeasureLabel(n.label || n.id, "", importance);
        const norm = {
          ...n,
          id: String(n.id),
          label: String(n.label || n.id),
          group: groupLabel,
          category: groupLabel,
          cluster_id: clusterId,
          importance,
          level,
          parent_id: n.parent_id || null,
          color,
          ...measured,
        };
        nodeById.set(norm.id, norm);
        return norm;
      });

      // Infer parent_id from directed edges if missing
      for (const e of rawEdges) {
        const tgt = nodeById.get(String(e.target));
        const src = nodeById.get(String(e.source));
        if (tgt && src && !tgt.parent_id && tgt.importance > 1 && src.id !== tgt.id) {
          tgt.parent_id = src.id;
        }
      }

      // Compute child counts per node and per cluster
      const childCountMap = new Map();
      for (const n of nodes) {
        if (n.parent_id && nodeById.has(n.parent_id)) {
          childCountMap.set(n.parent_id, (childCountMap.get(n.parent_id) || 0) + 1);
        }
      }
      const clusterMemberCount = new Map();
      for (const n of nodes) {
        if (n.importance > 1) {
          clusterMemberCount.set(n.cluster_id, (clusterMemberCount.get(n.cluster_id) || 0) + 1);
        }
      }

      // Adaptive initial cluster expansion based on total graph complexity (Phase 8)
      const totalN = nodes.length;
      const densityMode = payload.density_mode || "auto";
      const allClusterIds = Array.from(new Set(nodes.filter((n) => n.cluster_id !== "root").map((n) => n.cluster_id)));
      const expandedClusters = new Set();

      if (densityMode === "full" || (densityMode === "auto" && totalN <= 15)) {
        allClusterIds.forEach((cid) => expandedClusters.add(cid));
      } else if (Array.isArray(payload.initial_expanded_clusters) && payload.initial_expanded_clusters.length && totalN <= 40) {
        payload.initial_expanded_clusters.forEach((cid) => expandedClusters.add(cid));
      } else if (totalN <= 40 && densityMode !== "overview") {
        // Expand only nodes explicitly flagged expanded=true, or first primary cluster
        nodes.filter((n) => n.expanded === true && n.cluster_id !== "root").forEach((n) => expandedClusters.add(n.cluster_id));
        if (!expandedClusters.size && allClusterIds.length) {
          expandedClusters.add(allClusterIds[0]);
        }
      }
      // For 41-100 and 100+ graphs, start cleanly at Level 1 Overview (clusters collapsed)

      // Unique semantic category chips (capped cleanly to 1 horizontal scrollable strip)
      const categories = [];
      const catSeen = new Set();
      for (const n of nodes) {
        if (n.importance === 1) continue;
        if (!catSeen.has(n.group)) {
          catSeen.add(n.group);
          categories.push({ name: n.group, color: n.color, cluster_id: n.cluster_id });
        }
      }

      let activeLayout = payload.layout || "auto";
      if (!["auto", "hierarchical", "radial", "clustered", "breadthfirst", "cose"].includes(activeLayout)) {
        activeLayout = "auto";
      }
      let activeCategory = payload.active_category || null;
      let searchQuery = payload.search_query || "";
      let selectedNodeId = payload.focused_node_id || null;
      let isolateMode = false;
      let isFullscreen = false;

      const layoutChoices = [
        ["auto", "AUTO"],
        ["hierarchical", "TREE"],
        ["radial", "RADIAL"],
        ["clustered", "CLUSTERS"],
        ["cose", "FORCE"],
      ];

      root.innerHTML = `
        <div id="kg-shell" style="position:relative;height:calc(100vh - 20px);min-height:240px;display:flex;flex-direction:column;">
          <div class="hud-toolbar" style="margin-bottom:4px;z-index:4;gap:6px;">
            <div class="hud-toolbar-group">
              <input id="cy-filter" class="hud-input" placeholder="Search concepts (${totalN})..." style="width:155px;font-size:10.5px;padding:3px 7px;" value="${escapeHtml(searchQuery)}" />
              <button id="cy-fit" class="hud-btn" style="padding:2px 7px;" title="Fit Graph to Screen">Fit</button>
              <button id="cy-expand-all" class="hud-btn" style="padding:2px 7px;" title="Expand All Clusters">Expand</button>
              <button id="cy-collapse-all" class="hud-btn" style="padding:2px 7px;" title="Collapse to Overview">Overview</button>
              <button id="cy-clear" class="hud-btn" style="padding:2px 7px;" title="Reset View & Filters">Reset</button>
            </div>
            <div class="hud-toolbar-group">
              ${layoutChoices.map(([id, lbl]) => `<button class="hud-btn ${activeLayout === id ? "active" : ""}" data-kg-layout="${id}" style="padding:2px 6px;font-size:9px;">${lbl}</button>`).join("")}
              <button id="cy-fullscreen" class="hud-btn" style="padding:2px 6px;font-size:9px;" title="Toggle Full-View Exploration">⛶</button>
              <span id="cy-stats" class="hud-pill-stat"><b>${totalN}</b>N</span>
            </div>
          </div>
          ${categories.length > 1 ? `<div id="cy-legend" style="display:flex;gap:5px;overflow-x:auto;padding-bottom:3px;margin-bottom:3px;z-index:3;flex-shrink:0;">${categories.map((c) => `<button class="hud-btn kg-grp-btn" data-group="${escapeHtml(c.name)}" style="white-space:nowrap;padding:2px 7px;font-size:9.5px;border-color:${c.color};color:${c.color};">● ${escapeHtml(c.name)}</button>`).join("")}</div>` : ""}
          <div id="cy-canvas" style="flex:1;width:100%;min-height:180px;background:radial-gradient(circle at center, rgba(0,229,255,0.03) 0%, transparent 74%);border:1px solid rgba(0,229,255,0.14);border-radius:5px;"></div>
          <div id="cy-tooltip" class="hud-panel" style="display:none;position:fixed;pointer-events:none;max-width:260px;z-index:20;font-size:11px;padding:6px 9px;background:rgba(3,18,28,0.95);"></div>
          <div id="cy-inspector" class="hud-panel" style="display:none;position:absolute;right:10px;bottom:10px;width:295px;max-width:calc(100% - 20px);max-height:62%;overflow-y:auto;z-index:6;font-size:11.5px;line-height:1.45;background:rgba(3,18,28,0.92);"></div>
        </div>
      `;

      const shell = document.getElementById("kg-shell");
      const container = document.getElementById("cy-canvas");
      const inspector = document.getElementById("cy-inspector");
      const tooltip = document.getElementById("cy-tooltip");
      const statsEl = document.getElementById("cy-stats");

      if (!window.cytoscape) {
        container.innerHTML = `<pre>${escapeHtml(JSON.stringify(payload, null, 2))}</pre>`;
        return;
      }

      const cy = window.cytoscape({
        container,
        elements: [],
        wheelSensitivity: 0.22,
        minZoom: 0.2,
        maxZoom: 3.0,
        style: [
          {
            selector: "node",
            style: {
              shape: "round-rectangle",
              "background-color": "rgba(4, 21, 32, 0.88)",
              "border-color": "data(color)",
              "border-width": "data(borderW)",
              width: "data(nodeW)",
              height: "data(nodeH)",
              label: "data(displayLabel)",
              color: "#E8FCFF",
              "font-family": "Cascadia Mono, Segoe UI, sans-serif",
              "font-size": "data(fontSize)",
              "font-weight": "600",
              "text-valign": "center",
              "text-halign": "center",
              "text-wrap": "wrap",
              "text-max-width": "data(textMaxW)",
              "line-height": 1.25,
            },
          },
          {
            selector: "node[importance = 1]",
            style: {
              "background-color": "rgba(0, 48, 66, 0.94)",
              "border-width": 2.6,
              "font-weight": "700",
            },
          },
          {
            selector: "node[?isCluster]",
            style: {
              "background-color": "rgba(6, 28, 42, 0.92)",
              "border-width": 2.1,
            },
          },
          {
            selector: "edge",
            style: {
              width: "data(edgeW)",
              "line-style": "data(lineStyle)",
              "line-dash-pattern": [5, 4],
              "line-color": "data(edgeColor)",
              "target-arrow-color": "data(edgeColor)",
              "target-arrow-shape": "triangle",
              "arrow-scale": 0.78,
              "curve-style": "bezier",
              "control-point-step-size": 44,
              label: "data(visibleLabel)",
              color: "#9DD6E0",
              "font-family": "Cascadia Mono, Segoe UI, sans-serif",
              "font-size": 8.5,
              "text-rotation": "autorotate",
              "text-background-color": "rgba(3, 18, 28, 0.88)",
              "text-background-opacity": 0.92,
              "text-background-padding": 2,
            },
          },
          {
            selector: "edge[relation_type = 'bundled']",
            style: {
              "curve-style": "unbundled-bezier",
              "control-point-distances": [-58],
              "control-point-weights": [0.5],
              opacity: 0.42,
              "arrow-scale": 0.65,
            },
          },
          {
            selector: ".dimmed",
            style: { opacity: 0.14 },
          },
          {
            selector: ".highlighted",
            style: {
              opacity: 1,
              "border-color": "#00FFD1",
              "line-color": "#00FFD1",
              "target-arrow-color": "#00FFD1",
              width: 2.2,
              label: "data(label)",
            },
          },
          {
            selector: ".search-hit",
            style: {
              "border-color": "#FF9D35",
              "border-width": 2.8,
              "background-color": "rgba(255, 157, 53, 0.16)",
            },
          },
          {
            selector: ":selected",
            style: {
              "border-color": "#FF9D35",
              "border-width": 2.8,
              "background-color": "rgba(0, 229, 255, 0.22)",
            },
          },
        ],
      });

      function isNodeVisible(n) {
        if (activeCategory && n.group !== activeCategory && n.importance !== 1) {
          return false;
        }
        const q = searchQuery.trim().toLowerCase();
        if (q) {
          const hit =
            n.fullLabel.toLowerCase().includes(q) ||
            String(n.description || "").toLowerCase().includes(q) ||
            n.group.toLowerCase().includes(q);
          if (hit) return true;
          // Also keep ancestors of search hits visible
          let hasDescHit = false;
          for (const cand of nodes) {
            if (cand.cluster_id === n.cluster_id && cand.fullLabel.toLowerCase().includes(q)) {
              hasDescHit = true;
              break;
            }
          }
          if (n.importance === 1 || (n.level === 1 && hasDescHit)) return true;
        }
        if (n.importance === 1 || n.level === 1) return true;
        if (expandedClusters.has(n.cluster_id)) {
          // Level 2 always visible when cluster expanded; Level 3 visible unless > 75 nodes in total and node is leaf
          if (n.level <= 2 || totalN <= 60 || expandedClusters.size <= 2) return true;
        }
        return false;
      }

      function buildVisibleGraph() {
        const visSet = new Set();
        const visNodes = [];
        for (const n of nodes) {
          if (isNodeVisible(n)) {
            visSet.add(n.id);
            const isCluster = Boolean((n.metadata && n.metadata.is_cluster) || (n.level === 1 && n.importance === 2));
            const hiddenChildren = nodes.filter((c) => c.cluster_id === n.cluster_id && c.id !== n.id && !isNodeVisible(c)).length;
            const badge = isCluster && hiddenChildren > 0 ? `[+${hiddenChildren}]` : "";
            const measured = wrapAndMeasureLabel(n.fullLabel, badge, n.importance);
            visNodes.push({
              ...n,
              ...measured,
              isCluster,
              hiddenChildren,
              borderW: n.importance === 1 ? 2.5 : isCluster ? 2.1 : 1.5,
            });
          }
        }

        // Resolve nearest visible ancestor for bundled cross-cluster edges
        function visibleRepresentative(nid) {
          if (visSet.has(nid)) return nid;
          const n = nodeById.get(nid);
          if (!n) return null;
          let cur = n.parent_id;
          let guard = 0;
          while (cur && guard++ < 8) {
            if (visSet.has(cur)) return cur;
            const p = nodeById.get(cur);
            cur = p ? p.parent_id : null;
          }
          const clusterRep = `cluster_${n.cluster_id}`;
          return visSet.has(clusterRep) ? clusterRep : null;
        }

        const visEdges = [];
        const bundledMap = new Map();
        const showStaticEdgeLabels = visNodes.length <= 12;

        for (const e of rawEdges) {
          const s = String(e.source);
          const t = String(e.target);
          if (visSet.has(s) && visSet.has(t)) {
            const rt = String(e.relation_type || (e.label === "enables" ? "prerequisite" : "hierarchy"));
            const lineStyle = rt === "prerequisite" ? "dashed" : rt === "contrast" || rt === "limitation" ? "dotted" : "solid";
            visEdges.push({
              id: `${s}__${t}__${e.label || rt}`,
              source: s,
              target: t,
              label: e.label || "",
              visibleLabel: showStaticEdgeLabels ? e.label || "" : "",
              relation_type: rt,
              edgeColor: EDGE_COLORS[rt] || EDGE_COLORS.hierarchy,
              lineStyle,
              edgeW: rt === "hierarchy" ? 1.5 : 1.8,
            });
          } else {
            const rs = visibleRepresentative(s);
            const rtRep = visibleRepresentative(t);
            if (rs && rtRep && rs !== rtRep) {
              const key = `${rs}__${rtRep}`;
              bundledMap.set(key, (bundledMap.get(key) || 0) + 1);
            }
          }
        }

        for (const [key, count] of bundledMap.entries()) {
          const [rs, rtRep] = key.split("__");
          const alreadyConnected = visEdges.some((ve) => ve.source === rs && ve.target === rtRep);
          if (!alreadyConnected) {
            visEdges.push({
              id: `bundle_${key}`,
              source: rs,
              target: rtRep,
              label: `${count} link${count > 1 ? "s" : ""}`,
              visibleLabel: "",
              relation_type: "bundled",
              edgeColor: EDGE_COLORS.bundled,
              lineStyle: "dashed",
              edgeW: 1.3,
            });
          }
        }

        return { visNodes, visEdges };
      }

      function chooseAutoLayout(visNodes, visEdges) {
        if (activeLayout !== "auto") return activeLayout;
        if (visNodes.length <= 14) {
          const rootCount = visNodes.filter((n) => n.importance === 1 || !n.parent_id).length;
          return rootCount <= 1 ? "radial" : "hierarchical";
        }
        if (visNodes.length <= 42) return "hierarchical";
        return "clustered";
      }

      function applyLayoutAndRender(preserveViewport = false) {
        const prevZoom = cy.zoom();
        const prevPan = cy.pan();
        const { visNodes, visEdges } = buildVisibleGraph();
        const vw = container.clientWidth || 560;
        const vh = container.clientHeight || 420;
        const chosen = chooseAutoLayout(visNodes, visEdges);

        let positions = null;
        if (chosen === "hierarchical" || chosen === "breadthfirst") {
          positions = computeHierarchicalPositions(visNodes, visEdges, vw, vh);
        } else if (chosen === "radial") {
          positions = computeRadialPositions(visNodes, visEdges);
        } else if (chosen === "clustered") {
          positions = computeClusteredPositions(visNodes);
        }

        const elements = [
          ...visNodes.map((n) => ({
            data: n,
            position: positions ? positions[n.id] : undefined,
          })),
          ...visEdges.map((e) => ({ data: e })),
        ];

        cy.batch(() => {
          cy.elements().remove();
          cy.add(elements);
        });

        if (chosen === "cose") {
          const layoutInst = cy.layout({
            name: "cose",
            animate: false,
            nodeDimensionsIncludeLabels: true,
            avoidOverlap: true,
            idealEdgeLength: 140,
            nodeRepulsion: 18000,
            padding: 28,
          });
          layoutInst.run();
          const cosePos = {};
          cy.nodes().forEach((cn) => {
            cosePos[cn.id()] = { x: cn.position("x"), y: cn.position("y") };
          });
          resolveLabelCollisions(visNodes, cosePos, 18, 64);
          cy.batch(() => {
            cy.nodes().forEach((cn) => {
              const p = cosePos[cn.id()];
              if (p) cn.position(p);
            });
          });
        }

        // Highlight search matches
        const q = searchQuery.trim().toLowerCase();
        if (q) {
          cy.nodes().forEach((cn) => {
            const match = String(cn.data("fullLabel") || "").toLowerCase().includes(q);
            cn.toggleClass("search-hit", match);
          });
        }

        if (statsEl) {
          statsEl.innerHTML = `<b>${visNodes.length}</b>/${totalN}N · <b>${visEdges.length}</b>E`;
        }

        if (preserveViewport) {
          cy.zoom(prevZoom);
          cy.pan(prevPan);
        } else {
          cy.fit(cy.elements(), 26);
          if (cy.zoom() > 1.35) {
            cy.zoom(1.15);
            cy.center();
          }
        }

        // Re-apply selection highlight if selectedNodeId is still visible
        if (selectedNodeId) {
          const sel = cy.getElementById(selectedNodeId);
          if (sel && sel.length) {
            sel.select();
            highlightNodeNeighborhood(sel, false);
          }
        }
      }

      function ensureNodeInViewport(node) {
        const ext = cy.extent();
        const bb = node.boundingBox();
        const outOfView =
          bb.x1 < ext.x1 || bb.x2 > ext.x2 || bb.y1 < ext.y1 || bb.y2 > ext.y2;
        if (outOfView) {
          cy.animate({ center: { eles: node } }, { duration: 220 });
        }
      }

      function highlightNodeNeighborhood(node, panIfOutside = true) {
        const hood = node.closedNeighborhood();
        cy.elements().removeClass("highlighted dimmed");
        if (isolateMode) {
          cy.elements().style("display", "element");
          cy.elements().not(hood).style("display", "none");
        } else {
          cy.elements().style("display", "element");
          cy.elements().addClass("dimmed");
          hood.removeClass("dimmed");
          node.connectedEdges().addClass("highlighted");
        }
        if (panIfOutside) {
          ensureNodeInViewport(node);
        }
      }

      function showInspectorForNode(node) {
        const d = node.data();
        const meta = d.metadata || {};
        const isCluster = Boolean(d.isCluster);
        const isExpanded = expandedClusters.has(d.cluster_id);
        const hiddenCnt = Number(d.hiddenChildren || 0);
        const neighbors = node
          .neighborhood("node")
          .map((n) => `<button class="hud-btn kg-nbr-btn" data-nid="${escapeHtml(n.id())}" style="padding:2px 6px;font-size:9.5px;">${escapeHtml(n.data("fullLabel"))}</button>`)
          .join(" ");

        const clusterBtn =
          isCluster || hiddenCnt > 0
            ? `<button id="kg-toggle-cluster" class="hud-btn" style="padding:2px 8px;font-size:9.5px;">${isExpanded && hiddenCnt === 0 ? "COLLAPSE BRANCH" : `EXPAND CLUSTER (+${hiddenCnt})`}</button>`
            : "";
        const canOpenHud = Boolean(meta.plan_id || meta.dimension_id || meta.concept || meta.expandable);
        const nodeSourceUrl = d.source_url || meta.source_url || "";
        const nodeSourceBtn = nodeSourceUrl
          ? `<button id="kg-open-source" class="hud-btn" style="padding:2px 8px;font-size:9.5px;border-color:var(--accent-mint);color:var(--accent-mint);">SOURCE ↗</button>`
          : "";

        inspector.style.display = "block";
        inspector.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
            <span class="hud-tag" style="border-color:${d.color};color:${d.color};">${escapeHtml(d.group)}</span>
            <button id="kg-close-insp" class="hud-btn" style="padding:1px 6px;font-size:9.5px;">×</button>
          </div>
          <div style="color:#E8FCFF;margin:6px 0 3px;font-size:13.5px;font-weight:700;">${escapeHtml(d.fullLabel)}</div>
          <div style="color:#BCEAF2;">${escapeHtml(d.description || "Knowledge graph concept.")}</div>
          ${neighbors ? `<div style="margin-top:6px;"><div class="fact-label" style="margin-bottom:3px;">CONNECTED (${node.neighborhood("node").length})</div><div style="display:flex;flex-wrap:wrap;gap:4px;">${neighbors}</div></div>` : ""}
          <div style="margin-top:8px;display:flex;gap:5px;flex-wrap:wrap;">
            ${clusterBtn}
            <button id="kg-isolate-btn" class="hud-btn ${isolateMode ? "active" : ""}" style="padding:2px 8px;font-size:9.5px;">${isolateMode ? "SHOW ALL" : "HIDE UNRELATED"}</button>
            ${nodeSourceBtn}
            ${canOpenHud ? `<button id="kg-open-hud" class="hud-btn" style="padding:2px 8px;font-size:9.5px;">OPEN HUD ↗</button>` : ""}
            ${canOpenHud && !isCluster ? `<button id="kg-expand-node" class="hud-btn" style="padding:2px 8px;font-size:9.5px;">EXPAND RELATED +</button>` : ""}
          </div>
        `;

        document.getElementById("kg-close-insp").onclick = () => {
          inspector.style.display = "none";
        };
        inspector.querySelectorAll(".kg-nbr-btn").forEach((btn) => {
          btn.onclick = () => {
            const target = cy.getElementById(btn.getAttribute("data-nid"));
            if (target && target.length) {
              selectedNodeId = target.id();
              cy.elements().unselect();
              target.select();
              highlightNodeNeighborhood(target, true);
              showInspectorForNode(target);
            }
          };
        });
        const clBtn = document.getElementById("kg-toggle-cluster");
        if (clBtn) {
          clBtn.onclick = () => {
            if (expandedClusters.has(d.cluster_id) && hiddenCnt === 0) {
              expandedClusters.delete(d.cluster_id);
            } else {
              expandedClusters.add(d.cluster_id);
            }
            applyLayoutAndRender(false);
            const refreshed = cy.getElementById(d.id);
            if (refreshed && refreshed.length) {
              showInspectorForNode(refreshed);
            }
          };
        }
        const isoBtn = document.getElementById("kg-isolate-btn");
        if (isoBtn) {
          isoBtn.onclick = () => {
            isolateMode = !isolateMode;
            const cur = cy.getElementById(d.id);
            if (cur && cur.length) {
              highlightNodeNeighborhood(cur, false);
              showInspectorForNode(cur);
            }
          };
        }
        const srcBtn = document.getElementById("kg-open-source");
        if (srcBtn && nodeSourceUrl) {
          srcBtn.onclick = () => {
            if (window.OctopusViz && window.OctopusViz.openSourceUrl) {
              window.OctopusViz.openSourceUrl(nodeSourceUrl, d.source_name || meta.source_name || d.fullLabel);
            }
          };
        }
        const openBtn = document.getElementById("kg-open-hud");
        if (openBtn) {
          openBtn.onclick = () => {
            if (window.OctopusViz.emitUiEvent) {
              window.OctopusViz.emitUiEvent("open_node_hud", {
                plan_id: meta.plan_id || "",
                node_id: d.id,
                label: d.fullLabel,
                dimension_id: meta.dimension_id || "",
                concept: meta.concept || d.fullLabel,
              });
            }
          };
        }
        const expBtn = document.getElementById("kg-expand-node");
        if (expBtn) {
          expBtn.onclick = () => {
            if (window.OctopusViz.emitUiEvent) {
              window.OctopusViz.emitUiEvent("expand_graph_node", {
                plan_id: meta.plan_id || "",
                node_id: d.id,
                label: d.fullLabel,
                concept: meta.concept || d.fullLabel,
              });
            }
          };
        }
      }

      cy.on("tap", "node", (evt) => {
        const node = evt.target;
        const d = node.data();
        selectedNodeId = d.id;

        // Progressive disclosure Level 2: clicking a collapsed cluster reveals ONLY its children
        if (d.isCluster && !expandedClusters.has(d.cluster_id)) {
          expandedClusters.add(d.cluster_id);
          applyLayoutAndRender(false);
          const refreshed = cy.getElementById(d.id);
          if (refreshed && refreshed.length) {
            refreshed.select();
            highlightNodeNeighborhood(refreshed, false);
            showInspectorForNode(refreshed);
          }
          return;
        }

        highlightNodeNeighborhood(node, true);
        showInspectorForNode(node);
      });

      cy.on("mouseover", "node", (evt) => {
        const d = evt.target.data();
        const oe = evt.originalEvent;
        tooltip.style.display = "block";
        tooltip.innerHTML = `<div style="color:${d.color};font-weight:700;font-size:10px;">${escapeHtml(d.group)}</div><div style="color:#E8FCFF;font-weight:700;">${escapeHtml(d.fullLabel)}</div>${d.description ? `<div style="color:#9DD6E0;font-size:10px;margin-top:2px;">${escapeHtml(d.description.slice(0, 140))}</div>` : ""}`;
        if (oe) {
          tooltip.style.left = `${Math.min(window.innerWidth - 270, oe.clientX + 14)}px`;
          tooltip.style.top = `${Math.min(window.innerHeight - 110, oe.clientY + 14)}px`;
        }
      });

      cy.on("mouseout", "node", () => {
        tooltip.style.display = "none";
      });

      cy.on("tap", "edge", (evt) => {
        const edge = evt.target;
        cy.elements().removeClass("highlighted dimmed");
        cy.elements().addClass("dimmed");
        edge.removeClass("dimmed").addClass("highlighted");
        edge.connectedNodes().removeClass("dimmed");
        const d = edge.data();
        const sLabel = nodeById.get(d.source)?.label || d.source;
        const tLabel = nodeById.get(d.target)?.label || d.target;
        inspector.style.display = "block";
        inspector.innerHTML = `
          <span class="hud-tag amber">${escapeHtml((d.relation_type || "LINK").toUpperCase())}</span>
          <div style="margin-top:5px;color:#E8FCFF;"><b>${escapeHtml(sLabel)}</b> → <b>${escapeHtml(tLabel)}</b></div>
          <div style="color:var(--accent-mint);margin-top:2px;">${escapeHtml(d.label || "connected")}</div>
        `;
      });

      cy.on("tap", (evt) => {
        if (evt.target === cy) {
          selectedNodeId = null;
          isolateMode = false;
          cy.elements().style("display", "element").removeClass("dimmed highlighted");
          inspector.style.display = "none";
        }
      });

      // Category filter pills
      root.querySelectorAll(".kg-grp-btn").forEach((btn) => {
        btn.onclick = () => {
          const grp = btn.getAttribute("data-group");
          activeCategory = activeCategory === grp ? null : grp;
          root.querySelectorAll(".kg-grp-btn").forEach((b) => b.classList.toggle("active", b.getAttribute("data-group") === activeCategory));
          if (activeCategory) {
            const matchCluster = categories.find((c) => c.name === activeCategory)?.cluster_id;
            if (matchCluster) expandedClusters.add(matchCluster);
          }
          applyLayoutAndRender(false);
        };
      });

      // Layout selector buttons
      root.querySelectorAll("[data-kg-layout]").forEach((btn) => {
        btn.onclick = () => {
          activeLayout = btn.getAttribute("data-kg-layout");
          root.querySelectorAll("[data-kg-layout]").forEach((b) => b.classList.toggle("active", b === btn));
          applyLayoutAndRender(false);
        };
      });

      document.getElementById("cy-fit").onclick = () => cy.fit(cy.elements(":visible"), 26);
      document.getElementById("cy-expand-all").onclick = () => {
        allClusterIds.forEach((cid) => expandedClusters.add(cid));
        applyLayoutAndRender(false);
      };
      document.getElementById("cy-collapse-all").onclick = () => {
        expandedClusters.clear();
        selectedNodeId = null;
        inspector.style.display = "none";
        applyLayoutAndRender(false);
      };
      document.getElementById("cy-clear").onclick = () => {
        activeCategory = null;
        searchQuery = "";
        selectedNodeId = null;
        isolateMode = false;
        root.querySelectorAll(".kg-grp-btn").forEach((b) => b.classList.remove("active"));
        const inp = document.getElementById("cy-filter");
        if (inp) inp.value = "";
        inspector.style.display = "none";
        expandedClusters.clear();
        if (totalN <= 15) allClusterIds.forEach((c) => expandedClusters.add(c));
        else if (totalN <= 40 && allClusterIds.length) expandedClusters.add(allClusterIds[0]);
        applyLayoutAndRender(false);
      };

      const searchInput = document.getElementById("cy-filter");
      let searchDebounce = null;
      searchInput.oninput = (ev) => {
        searchQuery = ev.target.value;
        window.clearTimeout(searchDebounce);
        searchDebounce = window.setTimeout(() => applyLayoutAndRender(false), 120);
      };

      const fsBtn = document.getElementById("cy-fullscreen");
      if (fsBtn) {
        fsBtn.onclick = () => {
          isFullscreen = !isFullscreen;
          fsBtn.classList.toggle("active", isFullscreen);
          if (window.OctopusViz.emitUiEvent) {
            window.OctopusViz.emitUiEvent("toggle_maximize", { fullscreen: isFullscreen });
          }
          window.setTimeout(() => cy.fit(cy.elements(":visible"), 28), 160);
        };
      }

      // Debounced ResizeObserver for responsive HUD sizing (Phase 9 & 10)
      let resizeTimer = null;
      if (root._kgResizeObserver) {
        try {
          root._kgResizeObserver.disconnect();
        } catch (_) {}
        root._kgResizeObserver = null;
      }
      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(() => {
          window.clearTimeout(resizeTimer);
          resizeTimer = window.setTimeout(() => {
            cy.resize();
            applyLayoutAndRender(true);
            if (!selectedNodeId) {
              cy.fit(cy.elements(":visible"), 26);
            }
          }, 120);
        });
        ro.observe(shell);
        root._kgResizeObserver = ro;
      }

      // Expose interactive MCP / Filter / Density hooks cleanly
      root._kgApi = {
        applyFilter(filterObj) {
          if (filterObj.query !== undefined) {
            searchQuery = String(filterObj.query || "");
            if (searchInput) searchInput.value = searchQuery;
          }
          const flt = filterObj.filters || {};
          if (flt.category !== undefined) activeCategory = flt.category || null;
          if (flt.layout) activeLayout = flt.layout;
          applyLayoutAndRender(false);
        },
        handleAction(act) {
          const kind = String(act.action || "");
          if (kind === "expand_cluster" && act.cluster_id) {
            expandedClusters.add(String(act.cluster_id));
            applyLayoutAndRender(false);
          } else if (kind === "collapse_cluster" && act.cluster_id) {
            expandedClusters.delete(String(act.cluster_id));
            applyLayoutAndRender(false);
          } else if (kind === "focus_node" && act.node_id) {
            const targetObj = nodeById.get(String(act.node_id));
            if (targetObj && targetObj.cluster_id) expandedClusters.add(targetObj.cluster_id);
            selectedNodeId = String(act.node_id);
            isolateMode = Boolean(act.isolate);
            applyLayoutAndRender(false);
            const node = cy.getElementById(selectedNodeId);
            if (node && node.length) {
              highlightNodeNeighborhood(node, true);
              showInspectorForNode(node);
            }
          } else if (kind === "search") {
            searchQuery = String(act.query || "");
            if (searchInput) searchInput.value = searchQuery;
            applyLayoutAndRender(false);
          } else if (kind === "filter") {
            if (act.category !== undefined) activeCategory = act.category || null;
            if (act.layout) activeLayout = act.layout;
            applyLayoutAndRender(false);
          }
          return {
            visible_nodes: cy.nodes().length,
            visible_edges: cy.edges().length,
            expanded_clusters: Array.from(expandedClusters),
            layout: activeLayout,
          };
        },
        getMetrics() {
          const pos = {};
          const vis = [];
          cy.nodes().forEach((cn) => {
            pos[cn.id()] = cn.position();
            vis.push(cn.data());
          });
          return {
            total_nodes: totalN,
            visible_nodes: vis.length,
            visible_edges: cy.edges().length,
            overlaps: verifyNoOverlaps(vis, pos, 2),
          };
        },
      };

      applyLayoutAndRender(false);
    },
    applyFilter(root, filterObj) {
      if (root && root._kgApi) {
        root._kgApi.applyFilter(filterObj);
      }
    },
    onGraphAction(root, actionPayload) {
      if (root && root._kgApi) {
        return root._kgApi.handleAction(actionPayload);
      }
      return null;
    },
    onDensityChange(root) {
      if (root && root._kgApi) {
        window.setTimeout(() => root._kgApi.handleAction({ action: "filter" }), 60);
      }
    },
  });
})();
