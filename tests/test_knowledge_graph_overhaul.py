"""Comprehensive Phase 12 tests for Knowledge Graph layout, collision resolution, density, and MCP tools."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

from fastmcp import Client
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.contextual_knowledge import ContextualKnowledgeEngine
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import validate_viz_payload
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.mcp_server.server import McpServerRunner
from octopus.viz.viz_window import VisualizationWindow
from octopus.viz.web_server import LocalWebAssetServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _make_synthetic_graph(node_count: int, *, long_labels: bool = False, dense: bool = False) -> dict[str, Any]:
    """Build a deterministic clustered hierarchical graph of `node_count` nodes."""
    clusters = [
        ("fundamentals", "Fundamentals & Core Theory"),
        ("structure", "Construction & Internal Architecture"),
        ("working", "Working Principle & Mechanisms"),
        ("classification", "Types & Classification"),
        ("equations", "Characteristics & Equations"),
        ("applications", "Industrial & Practical Applications"),
        ("tradeoffs", "Advantages, Risks & Limitations"),
        ("broader_context", "Broader Context & Dependencies"),
    ]
    nodes: list[dict[str, Any]] = [
        {
            "id": "subject_root",
            "label": "Electromechanical Propulsion System" if long_labels else "DC Motor",
            "group": "Root",
            "category": "Engineering",
            "importance": 1,
            "level": 1,
            "cluster_id": "root",
            "parent_id": None,
            "expanded": True,
        }
    ]
    edges: list[dict[str, Any]] = []

    if node_count <= 15:
        c_count = min(4, max(2, (node_count - 1) // 3))
    else:
        c_count = len(clusters)

    cluster_ids: list[str] = []
    for cid, clabel in clusters[:c_count]:
        if len(nodes) >= node_count:
            break
        node_id = f"cluster_{cid}"
        cluster_ids.append(cid)
        nodes.append(
            {
                "id": node_id,
                "label": clabel if long_labels else clabel.split("&")[0].strip(),
                "group": clabel,
                "category": clabel,
                "importance": 2,
                "level": 1,
                "cluster_id": cid,
                "parent_id": "subject_root",
                "expanded": False,
                "metadata": {"is_cluster": True},
            }
        )
        edges.append(
            {
                "source": "subject_root",
                "target": node_id,
                "label": cid,
                "relation_type": "hierarchy",
            }
        )

    rel_types = ["mechanism", "component", "prerequisite", "contrast", "related"]
    idx = 0
    while len(nodes) < node_count:
        cid = cluster_ids[idx % len(cluster_ids)]
        clabel = dict(clusters)[cid]
        nid = f"n_{idx}"
        lbl = (
            f"Adaptive High-Torque Component Parameterization Module {idx}"
            if long_labels
            else f"{cid.title()} Concept {idx}"
        )
        nodes.append(
            {
                "id": nid,
                "label": lbl,
                "group": clabel,
                "category": clabel,
                "importance": 3 if idx < c_count * 2 else 4,
                "level": 2 if idx < c_count * 3 else 3,
                "cluster_id": cid,
                "parent_id": f"cluster_{cid}",
                "description": f"Detailed technical concept {idx} under {clabel}.",
            }
        )
        edges.append(
            {
                "source": f"cluster_{cid}",
                "target": nid,
                "label": rel_types[idx % len(rel_types)],
                "relation_type": rel_types[idx % len(rel_types)],
            }
        )
        if dense and idx >= 2:
            other = f"n_{idx - 2}"
            edges.append(
                {
                    "source": other,
                    "target": nid,
                    "label": "enables",
                    "relation_type": "prerequisite",
                }
            )
        idx += 1

    return {"nodes": nodes, "edges": edges, "layout": "auto", "density_mode": "auto"}


def _eval_js_sync(page, expr: str, app: QApplication, timeout_sec: float = 5.0) -> Any:
    holder: dict[str, Any] = {"done": False, "val": None}

    def _cb(val: Any) -> None:
        holder["val"] = val
        holder["done"] = True

    wrapped = f"JSON.stringify((function(){{ return ({expr}); }})())"
    page.runJavaScript(wrapped, _cb)
    deadline = time.monotonic() + timeout_sec
    while not holder["done"] and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    raw = holder["val"]
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return raw


def _wait_for_kg_ready(win: VisualizationWindow, app: QApplication, timeout_sec: float = 8.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        app.processEvents()
        if win._is_ready:
            res = _eval_js_sync(
                win._page,
                "document.getElementById('hud-root') && document.getElementById('hud-root')._kgApi ? document.getElementById('hud-root')._kgApi.getMetrics() : null",
                app,
                timeout_sec=1.5,
            )
            if isinstance(res, dict) and res.get("visible_nodes", 0) > 0:
                return res
        time.sleep(0.04)
    raise TimeoutError("Timed out waiting for knowledge_graph renderer readiness")


def test_knowledge_graph_schema_clustering_and_dc_motor_hierarchy() -> None:
    ke = ContextualKnowledgeEngine()
    plan = ke.plan_knowledge("What is a DC motor?")
    graph = plan.relationship_graph

    validated = validate_viz_payload("knowledge_graph", graph)
    assert len(validated["nodes"]) >= 30

    root_nodes = [n for n in validated["nodes"] if n["importance"] == 1]
    cluster_nodes = [n for n in validated["nodes"] if n.get("metadata", {}).get("is_cluster")]
    assert len(root_nodes) == 1
    assert root_nodes[0]["label"] == "DC motor"
    assert len(cluster_nodes) >= 6

    # Expanding one cluster updates only that cluster
    exp_res = ke.expand_cluster(plan.plan_id, "structure")
    assert "structure" in exp_res["expanded_clusters"]
    assert "classification" not in exp_res["expanded_clusters"] or len(validated["nodes"]) <= 15

    # Search finds deep leaf concepts (e.g. Armature)
    s_res = ke.search_nodes(plan.plan_id, "Armature")
    assert s_res["match_count"] >= 1
    assert any("Armature" in m["label"] for m in s_res["matches"])


def test_knowledge_graph_renderer_layouts_collisions_and_sizes(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()

    try:
        scenarios = [
            ("simple_10", _make_synthetic_graph(10), (540, 420), (1, 10)),
            ("medium_35", _make_synthetic_graph(35, dense=True), (560, 440), (8, 22)),
            ("complex_80", _make_synthetic_graph(80, dense=True), (560, 440), (8, 12)),
            ("large_150", _make_synthetic_graph(150, dense=True), (600, 460), (8, 12)),
            ("long_labels", _make_synthetic_graph(14, long_labels=True), (500, 380), (1, 14)),
            ("small_hud", _make_synthetic_graph(24), (360, 280), (6, 20)),
        ]

        win = VisualizationWindow(
            viz_id="kg-suite",
            viz_type="knowledge_graph",
            title="KG Suite",
            web_base_url=web_url,
            initial_payload=scenarios[0][1],
        )
        win.resize(*scenarios[0][2])
        win.show()
        _wait_for_kg_ready(win, app)

        for idx, (name, payload, (w, h), (min_vis, max_vis)) in enumerate(scenarios):
            win.resize(w, h)
            if idx > 0:
                win.apply_update(f"KG {name}", idx + 1, "replace", payload)
                deadline = time.monotonic() + 0.25
                while time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)

            metrics = _wait_for_kg_ready(win, app)

            assert min_vis <= metrics["visible_nodes"] <= max_vis, f"{name}: visible_nodes={metrics['visible_nodes']}"
            assert metrics["overlaps"] == [], f"{name}: detected label overlaps: {metrics['overlaps']}"

            # Verify every explicit layout mode produces zero overlaps
            if name in ("simple_10", "medium_35"):
                for ly in ("hierarchical", "radial", "clustered", "cose"):
                    act_res = _eval_js_sync(
                        win._page,
                        f"(function(){{ var r = document.getElementById('hud-root'); r._kgApi.handleAction({{action:'filter', layout:'{ly}'}}); return r._kgApi.getMetrics(); }})()",
                        app,
                    )
                    assert act_res["overlaps"] == [], f"{name} layout={ly} overlaps: {act_res['overlaps']}"

            # Verify expanding ONE cluster does NOT expand other clusters in medium/complex graphs
            if name == "complex_80":
                exp_one = _eval_js_sync(
                    win._page,
                    "document.getElementById('hud-root')._kgApi.handleAction({action:'expand_cluster', cluster_id:'structure'})",
                    app,
                )
                assert exp_one["expanded_clusters"] == ["structure"]
                after_m = _eval_js_sync(
                    win._page,
                    "document.getElementById('hud-root')._kgApi.getMetrics()",
                    app,
                )
                assert after_m["overlaps"] == []
                assert after_m["visible_nodes"] < 25  # Did not dump all 80 nodes!

                # Search reveals hidden node in another cluster
                _eval_js_sync(
                    win._page,
                    "document.getElementById('hud-root')._kgApi.handleAction({action:'search', query:'Concept 55'})",
                    app,
                )
                search_m = _eval_js_sync(
                    win._page,
                    "document.getElementById('hud-root')._kgApi.getMetrics()",
                    app,
                )
                assert search_m["overlaps"] == []

            # Verify resizing to expanded HUD keeps zero overlaps
            if name == "small_hud":
                win.resize(940, 700)
                deadline = time.monotonic() + 0.35
                while time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.02)
                exp_m = _eval_js_sync(
                    win._page,
                    "document.getElementById('hud-root')._kgApi.getMetrics()",
                    app,
                )
                assert exp_m["overlaps"] == []

        win.close()
        app.processEvents()
    finally:
        web_server.stop()


def test_fastmcp_knowledge_graph_operations_roundtrip(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()
    mcp_port = _free_port()
    cfg = OctopusConfig(mcp_host="127.0.0.1", mcp_port=mcp_port)
    store = StateStore(db_path=tmp_path / "kg_mcp.db")
    ws = WorkspaceManager(cfg, store)
    ws.web_assets_url = web_url
    layout = LayoutEngine(cfg)
    vm = VisualizationManager(ws, layout, store, web_base_url=web_url)
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, vm)

    runner = McpServerRunner(cfg, bridge)
    runner.start()

    errors: list[BaseException] = []
    out: dict[str, Any] = {}

    async def _run() -> None:
        async with Client(f"http://127.0.0.1:{mcp_port}/mcp") as client:
            tools = {t.name for t in await client.list_tools()}
            out["tools"] = tools

            plan_res = (await client.call_tool("plan_contextual_knowledge", {"query": "What is a DC motor?"})).data
            pid = plan_res["plan_id"]
            await client.call_tool("get_knowledge_briefing", {"query_or_plan_id": pid, "project_huds": True})

            exp = (await client.call_tool("expand_knowledge_cluster", {"plan_id": pid, "cluster_id": "structure"})).data
            col = (await client.call_tool("collapse_knowledge_cluster", {"plan_id": pid, "cluster_id": "structure"})).data
            foc = (await client.call_tool("focus_knowledge_node", {"plan_id": pid, "node_id": "dim_components", "isolate": True})).data
            srch = (await client.call_tool("search_knowledge_nodes", {"plan_id": pid, "query": "Commutator"})).data
            flt = (await client.call_tool("filter_knowledge_graph", {"plan_id": pid, "layout": "radial", "category": "Structure & Components"})).data
            st = (await client.call_tool("get_knowledge_graph_state", {"plan_id": pid})).data

            out.update({"exp": exp, "col": col, "foc": foc, "srch": srch, "flt": flt, "st": st})
            await client.call_tool("close_all_visualizations", {})

    def _thread() -> None:
        try:
            asyncio.run(_run())
        except BaseException as exc:
            errors.append(exc)
        finally:
            QTimer.singleShot(0, app.quit)

    t = threading.Thread(target=_thread, daemon=True)
    QTimer.singleShot(80, t.start)
    QTimer.singleShot(25000, app.quit)
    app.exec()

    runner.stop()
    web_server.stop()

    assert not errors, f"MCP errors: {errors}"
    assert {
        "expand_knowledge_cluster",
        "collapse_knowledge_cluster",
        "focus_knowledge_node",
        "search_knowledge_nodes",
        "filter_knowledge_graph",
        "get_knowledge_graph_state",
    }.issubset(out["tools"])
    assert out["exp"]["ok"] is True and "structure" in out["exp"]["expanded_clusters"]
    assert out["col"]["ok"] is True and "structure" not in out["col"]["expanded_clusters"]
    assert out["foc"]["ok"] is True and out["foc"]["node"]["id"] == "dim_components"
    assert out["srch"]["match_count"] >= 1
    assert out["flt"]["layout"] == "radial"
    assert out["st"]["total_nodes"] >= 30 and len(out["st"]["clusters"]) >= 6
