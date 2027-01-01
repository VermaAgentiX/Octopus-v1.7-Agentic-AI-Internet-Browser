"""Verification tests for VISION architectural redesign & optimizations."""

from __future__ import annotations

import asyncio
from pathlib import Path
import socket
import time

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QPushButton
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
import httpx

import vision_mcp_stdio
from vision.app import _register_bridge_handlers
from vision.bridge.handlers import register_bridge_handlers
from vision.bridge.qt_bridge import GuiCommandBridge
from vision.config import VisionConfig
from vision.core.agent_intelligence import AgentIntelligenceEngine
from vision.core.event_bus import EventBus
from vision.core.layout_engine import LayoutEngine
from vision.core.models import InformationPreferences
from vision.core.storage import StateStore
from vision.core.viz_manager import VisualizationManager
from vision.core.workspace_manager import WorkspaceManager
from vision.hud.context_hud import ContextExplorerHud
from vision.hud.execution_hud import ExecutionPlanHud
from vision.mcp_server.connection import McpConnectionManager
from vision.mcp_server.server import McpServerRunner
from vision.mcp_server.session_registry import AgentSessionRegistry
from vision.visual.image_cache import ImageCache
from vision.visual.image_search import ImageMetadata
from vision.viz.web_server import LocalWebAssetServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pump(sec: float = 0.05) -> None:
    app = QApplication.instance()
    if app is None:
        return
    deadline = time.monotonic() + sec
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)


def test_mcp_connection_manager_reuse_concurrency_batch_and_recovery(tmp_path: Path) -> None:
    QApplication.instance() or QApplication([])
    cfg = VisionConfig(mcp_port=_free_port(), web_port=_free_port())
    store = StateStore(db_path=tmp_path / "mcp_opt.db")
    ws = WorkspaceManager(cfg, store)
    bus = EventBus()
    reg = AgentSessionRegistry(event_bus=bus)
    ws.session_registry = reg
    web_srv = LocalWebAssetServer(host=cfg.web_host, port=cfg.web_port)
    ws.web_assets_url = web_srv.start()

    le = LayoutEngine(cfg)
    vm = VisualizationManager(ws, le, store, ws.web_assets_url)
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, vm)

    runner = McpServerRunner(cfg, bridge, event_bus=bus, session_registry=reg)
    runner.start(wait=True)
    assert runner.last_error is None

    mcp_url = f"http://{cfg.mcp_host}:{cfg.mcp_port}/mcp"
    mgr = McpConnectionManager(mcp_url, max_sessions=4, request_timeout_sec=15.0)

    async def _run_checks() -> None:
        # 1. Persistent session reuse
        res1 = await mgr.call_tool_structured("get_agent_connection_status", {})
        assert res1["ok"] is True
        res2 = await mgr.call_tool_structured("get_application_status", {"include_payloads": False})
        assert res2["ok"] is True
        m_after_seq = mgr.metrics()
        assert m_after_seq["connections_created"] == 1
        assert m_after_seq["idle_sessions"] >= 1

        # 2. Concurrent tool calls without corruption
        coros = [
            mgr.call_tool_structured("get_application_status", {"include_payloads": False})
            for _ in range(8)
        ]
        results = await asyncio.gather(*coros)
        assert all(r["ok"] is True for r in results)
        assert mgr.metrics()["tools"]["get_application_status"]["call_count"] >= 9

        # 3. Recovery after dropped/invalidated pooled sessions
        await mgr.invalidate_idle()
        res_rec = await mgr.call_tool_structured("get_system_information", {})
        assert res_rec["ok"] is True
        assert mgr.metrics()["connections_created"] > m_after_seq["connections_created"]

        # 4. Batch visualization operations in 1 round-trip
        batch_res = await mgr.call_tool_structured(
            "batch_visualization_ops",
            {
                "operations": [
                    {
                        "op": "create",
                        "viz_id": "batch-1",
                        "viz_type": "information",
                        "title": "Batch HUD",
                        "content": {"summary": "Initial batch summary"},
                    },
                    {
                        "op": "update",
                        "viz_id": "batch-1",
                        "mode": "merge",
                        "payload": {"tags": ["fast", "batch"]},
                    },
                    {"op": "pin", "viz_id": "batch-1", "pinned": True},
                    {"op": "expand", "viz_id": "batch-1", "state": "expanded"},
                    {"op": "close", "viz_id": "batch-1"},
                ]
            },
        )
        assert batch_res["ok"] is True
        assert batch_res["succeeded"] == 5
        assert batch_res["failed"] == 0

        # 5. Stdio proxy parity check (lists all tools and executes live tool call)
        proxy = vision_mcp_stdio.create_stdio_proxy(url=mcp_url, name="test-stdio-proxy")
        async with Client(proxy) as proxy_client:
            tools = await proxy_client.list_tools()
            tool_names = {t.name for t in tools}
            assert len(tool_names) >= 92
            assert "batch_visualization_ops" in tool_names
            assert "present_visualization" in tool_names
            st = await proxy_client.call_tool("get_agent_connection_status", {})
            assert st.structured_content["ok"] is True
            assert len(st.structured_content.get("sessions", [])) >= 1

        await mgr.close_all()

    try:
        # Pump Qt on a background timer while asyncio loop drives HTTP MCP calls
        loop = asyncio.new_event_loop()
        task = loop.create_task(_run_checks())
        while not task.done():
            _pump(0.01)
            loop.run_until_complete(asyncio.sleep(0.01))
        loop.run_until_complete(task)
        loop.close()
    finally:
        vm.close_visualization(close_all=True)
        runner.stop()
        web_srv.stop()
        store.close()


def test_mcp_asgi_bearer_auth_and_size_guard(tmp_path: Path) -> None:
    QApplication.instance() or QApplication([])
    cfg = VisionConfig(
        mcp_port=_free_port(),
        web_port=_free_port(),
        mcp_auth_token="vision-token-987",
    )
    store = StateStore(db_path=tmp_path / "auth.db")
    ws = WorkspaceManager(cfg, store)
    le = LayoutEngine(cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    register_bridge_handlers(bridge, vm)

    runner = McpServerRunner(cfg, bridge)
    runner.start(wait=True)
    mcp_url = f"http://{cfg.mcp_host}:{cfg.mcp_port}/mcp"

    try:
        r_unauth = httpx.post(mcp_url, json={"jsonrpc": "2.0", "method": "initialize", "id": 1})
        assert r_unauth.status_code == 401

        r_bad = httpx.post(
            mcp_url,
            headers={"Authorization": "Bearer wrong"},
            json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        )
        assert r_bad.status_code == 401

        r_big = httpx.post(
            mcp_url,
            headers={"Authorization": "Bearer vision-token-987"},
            content=b"x" * (9 * 1024 * 1024),
        )
        assert r_big.status_code == 413

        async def _authed_call() -> dict:
            transport = StreamableHttpTransport(
                url=mcp_url,
                headers={"Authorization": "Bearer vision-token-987"},
            )
            async with Client(transport) as client:
                res = await client.call_tool("get_application_status", {"include_payloads": False})
                return res.structured_content or {}

        loop = asyncio.new_event_loop()
        task = loop.create_task(_authed_call())
        while not task.done():
            _pump(0.01)
            loop.run_until_complete(asyncio.sleep(0.01))
        out = loop.run_until_complete(task)
        loop.close()
        assert out["ok"] is True
    finally:
        runner.stop()
        store.close()


def test_payload_diff_noop_skips_version_bump(tmp_path: Path) -> None:
    QApplication.instance() or QApplication([])
    cfg = VisionConfig(web_port=_free_port())
    store = StateStore(db_path=tmp_path / "diff.db")
    ws = WorkspaceManager(cfg, store)
    web_srv = LocalWebAssetServer(host=cfg.web_host, port=cfg.web_port)
    base_url = web_srv.start()
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, base_url)
    try:
        r1 = vm.create_or_replace(
            viz_type="information",
            title="Diff HUD",
            payload={"summary": "Hello world", "tags": ["a", "b"]},
            viz_id="diff-hud",
        )
        assert r1.version == 1

        # Identical patch should be treated as no-op without version increment
        r2 = vm.update_visualization(
            viz_id="diff-hud",
            mode="merge",
            payload={"summary": "Hello world"},
            focus=False,
        )
        assert r2.version == 1
        assert "No changes" in r2.message

        # Actual change bumps version to 2
        r3 = vm.update_visualization(
            viz_id="diff-hud",
            mode="merge",
            payload={"summary": "Updated world"},
            focus=False,
        )
        assert r3.version == 2
    finally:
        vm.close_visualization(close_all=True)
        web_srv.stop()
        store.close()


def test_qt_bridge_reentrant_fastpath_event_coalescing_and_in_place_hud(tmp_path: Path) -> None:
    QApplication.instance() or QApplication([])
    bridge = GuiCommandBridge()
    bridge.register_handler("echo", lambda d: {"echo": d.get("val")})

    # Same-thread dispatch_sync must execute directly without deadlocking and track metrics
    out = bridge.dispatch_sync("echo", {"val": 123})
    assert out["echo"] == 123
    snap = bridge.metrics_snapshot()
    assert snap["actions"]["echo"]["count"] == 1

    # EventBus correlation & monotonic sequence numbers
    bus = EventBus()
    reg = AgentSessionRegistry(event_bus=bus)
    bus_events = []
    unsub = bus.subscribe("*", lambda evt: bus_events.append(evt), on_gui_thread=False)
    reg.register_activity("agent-1", action="search")
    reg.register_activity("agent-2", action="chart")
    reg.disconnect("agent-1")
    unsub()
    seqs = [e.seq for e in bus_events]
    assert seqs == sorted(seqs)
    assert any(e.topic == "agent.connected" and e.request_id == "agent-2" for e in bus_events)
    assert any(e.topic == "agent.disconnected" and e.request_id == "agent-1" for e in bus_events)

    # Burst coalescing in AgentIntelligenceEngine + in-place step reuse in ExecutionPlanHud
    ie = AgentIntelligenceEngine(event_bus=bus)
    hud = ExecutionPlanHud()
    received_snaps: list[dict] = []
    ie.task_state_updated.connect(lambda _tid, s: (received_snaps.append(s), hud.update_from_task(s)))

    ie.publish_intent(task_id="t-burst", user_request="Burst test", interpreted_intent="Test")
    ie.publish_execution_plan(
        task_id="t-burst",
        steps=[
            {"step_id": "s1", "title": "Init", "status": "active"},
            {"step_id": "s2", "title": "Finish", "status": "pending"},
        ],
    )
    _pump(0.03)
    card_s1_before = hud._plan_widgets["s1"][0]

    for i in range(80):
        ie.publish_tool_activity(
            task_id="t-burst",
            call_id=f"c-{i % 4}",
            tool_name="fast_tool",
            status="running" if i < 79 else "completed",
            output_summary=f"step {i}",
        )
    ie.publish_execution_plan(
        task_id="t-burst",
        steps=[
            {"step_id": "s1", "title": "Init", "status": "completed"},
            {"step_id": "s2", "title": "Finish", "status": "completed"},
        ],
    )
    _pump(0.06)
    ie.flush_pending()
    _pump(0.02)

    assert len(received_snaps) < 25  # Coalesced 80 bursts aggressively
    assert hud._plan_widgets["s1"][0] is card_s1_before  # Reused exact widget in-place
    hud.close()


def test_context_hud_routes_url_image_alias_cache_and_store_reconnect(tmp_path: Path) -> None:
    QApplication.instance() or QApplication([])
    hud = ContextExplorerHud(hud_id="ctx-hud-1")
    clicked: list[dict] = []
    hud.source_link_clicked.connect(lambda p: clicked.append(p))

    hud.set_context_items(
        [
            {
                "context_id": "ctx-ref",
                "source_name": "Python Docs",
                "source_type": "web",
                "relevance": "Reference",
                "content_preview": "Asyncio reference",
                "source_ref": "https://docs.python.org/3/",
            }
        ]
    )
    btns = [b for b in hud.findChildren(QPushButton) if "OPEN" in b.text()]
    assert len(btns) == 1
    btns[0].click()
    assert len(clicked) == 1
    assert clicked[0]["originating_hud_id"] == "ctx-hud-1"
    assert clicked[0]["source_url"] == "https://docs.python.org/3/"
    hud.close()

    # Duplicate image content alias lookup
    img = QImage(32, 32, QImage.Format.Format_RGBA8888)
    img.fill(0xFF00E5FF)
    cache = ImageCache(cache_dir=tmp_path / "img_alias")
    raw = b"identical-image-payload-bytes"
    e1, dup1 = cache.put("https://a.example.org/pic.png", img, raw, ImageMetadata(url="https://a.example.org/pic.png"))
    e2, dup2 = cache.put("https://b.example.org/mirror.png", img, raw, ImageMetadata(url="https://b.example.org/mirror.png"))
    assert dup1 is False
    assert dup2 is True
    assert e2.content_hash == e1.content_hash
    got_alias = cache.get("https://b.example.org/mirror.png")
    assert got_alias is not None and got_alias.canonical_key == e1.canonical_key

    # LayoutEngine monitor bounds & cache
    le = LayoutEngine(VisionConfig())
    monitors = le.get_all_monitor_bounds()
    assert len(monitors) >= 1
    b1 = le.get_workspace_bounds()
    b2 = le.get_workspace_bounds()
    assert b1 == b2
    le.invalidate_cache()

    # Persistent WAL StateStore close & transparent reconnect
    store = StateStore(db_path=tmp_path / "persist.db")
    store.set_setting("arch_check", {"ok": True})
    store.close()
    assert store.get_setting("arch_check") == {"ok": True}
    store.close()
