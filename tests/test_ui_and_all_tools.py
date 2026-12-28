"""End-to-end tests for LocalWebAssetServer, all 10 viz MCP tools, and refactored UI windows."""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import threading
from pathlib import Path

import httpx
from fastmcp import Client
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.layout_engine import LayoutEngine
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.mcp_server.server import McpServerRunner
from octopus.ui.about_window import AboutWindow
from octopus.ui.browser_window import BrowserWindow
from octopus.ui.chatgpt_window import ChatGptWindow
from octopus.ui.commander_window import CommanderWindow
from octopus.ui.history_window import HistoryWindow
from octopus.ui.intro_window import IntroWindow
from octopus.ui.mdi_host_window import MdiHostWindow
from octopus.ui.nexus_console import NexusConsoleWindow
from octopus.ui.notes_window import NotesWindow
from octopus.viz.web_server import LocalWebAssetServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_local_web_asset_server_serves_hud_and_vendors():
    server = LocalWebAssetServer(host="127.0.0.1", port=0)
    base_url = server.start()
    try:
        paths = [
            "/viz_shell.html",
            "/styles/hud.css",
            "/vendor/qwebchannel.js",
            "/vendor/plotly.min.js",
            "/vendor/mermaid.min.js",
            "/vendor/cytoscape.min.js",
            "/vendor/marked.min.js",
            "/vendor/purify.min.js",
            "/vendor/highlight.min.js",
            "/renderers/core.js",
            "/renderers/information.js",
            "/renderers/circular_scanner.js",
            "/renderers/dashboard.js",
            "/renderers/chart.js",
            "/renderers/comparison.js",
            "/renderers/diagram.js",
            "/renderers/knowledge_graph.js",
            "/renderers/timeline.js",
            "/renderers/research.js",
            "/renderers/code.js",
            "/renderers/image_gallery.js",
            "/renderers/custom_hud.js",
        ]
        with httpx.Client(timeout=5.0) as client:
            for p in paths:
                resp = client.get(base_url + p)
                assert resp.status_code == 200, f"Failed asset {p}: {resp.status_code}"
    finally:
        server.stop()


def test_ui_windows_instantiate_cleanly(tmp_path: Path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "ui.db")
    ws = WorkspaceManager(cfg, store)
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url="http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    intro_classic = IntroWindow(ws, mgr, bridge, ui_mode="classic")
    intro_resp = IntroWindow(ws, mgr, bridge, ui_mode="responsive")
    console = NexusConsoleWindow(ws, mgr, bridge)
    browser = BrowserWindow(ws)
    browser.configure_runtime_mode()
    commander = CommanderWindow(ws, mgr, bridge, restore_last_urls=False)
    mdi = MdiHostWindow(ws)
    notes = NotesWindow()
    hist = HistoryWindow(ws)
    about = AboutWindow()
    gpt = ChatGptWindow()

    for w in (intro_classic, intro_resp, console, browser, commander, mdi, notes, hist, about, gpt):
        w.close()
    app.processEvents()


def test_all_ten_mcp_visualization_tools(tmp_path: Path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()

    mcp_port = _free_port()
    cfg = OctopusConfig(mcp_host="127.0.0.1", mcp_port=mcp_port)
    store = StateStore(db_path=tmp_path / "all_tools.db")
    ws = WorkspaceManager(cfg, store)
    ws.web_assets_url = web_url
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url=web_url)
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, mgr)

    runner = McpServerRunner(cfg, bridge)
    runner.start()

    errors: list[BaseException] = []
    status_snapshot: dict = {}
    extra_checks: dict = {}

    async def _invoke_all() -> None:
        async with Client(f"http://127.0.0.1:{mcp_port}/mcp") as client:
            await client.call_tool(
                "show_information",
                {"title": "Info", "content": {"overview": "Hello", "key_points": ["A"]}},
            )
            await client.call_tool(
                "show_dashboard",
                {"title": "Dash", "kpis": [{"label": "Users", "value": 42}]},
            )
            await client.call_tool(
                "show_chart",
                {"title": "Chart", "series": [{"name": "S", "x": ["A", "B"], "y": [1, 2]}]},
            )
            await client.call_tool(
                "show_comparison",
                {
                    "title": "Compare",
                    "entities": [{"id": "a", "name": "A"}],
                    "criteria": [{"key": "k", "label": "K"}],
                    "values": {"a": {"k": 10}},
                },
            )
            await client.call_tool(
                "show_diagram",
                {"title": "Diagram", "mermaid_code": "graph TD; A-->B;"},
            )
            await client.call_tool(
                "show_knowledge_graph",
                {
                    "title": "Graph",
                    "nodes": [{"id": "n1", "name": "N1"}, {"id": "n2", "label": "N2"}],
                    "edges": [{"source": "n1", "target": "n2", "label": "links"}],
                },
            )
            await client.call_tool(
                "show_timeline",
                {"title": "Timeline", "events": [{"title": "Init", "year": "2026"}]},
            )
            await client.call_tool(
                "show_research",
                {
                    "title": "Research",
                    "query": "Blackwell",
                    "summary": "Synthesis",
                    "overall_confidence": 0.9,
                    "findings": [{"claim": "FP4 supported", "status": "verified"}],
                    "results": [{"title": "Spec", "url": "https://example.com", "verified": True}],
                },
            )
            await client.call_tool(
                "show_code",
                {"title": "Code", "files": [{"filename": "app.py", "language": "python", "code": "print(1)"}]},
            )
            await client.call_tool(
                "show_image_gallery",
                {"title": "Gallery", "images": [{"url": "https://example.com/a.png", "title": "A"}]},
            )
            await client.call_tool(
                "show_webpage",
                {"title": "Web", "url": "https://example.com"},
            )
            await client.call_tool(
                "show_custom_hud",
                {"title": "Custom", "html": "<div>Holo</div>", "viz_id": "custom-1"},
            )
            await client.call_tool(
                "show_circular_scanner",
                {
                    "title": "Scanner",
                    "core_title": "CORE",
                    "core_value": "OMEGA",
                    "metrics": [{"label": "PWR", "value": "99%"}],
                    "viz_id": "scan-1",
                },
            )
            lst = await client.call_tool("list_visualizations", {})
            extra_checks["list"] = lst.structured_content or lst.data
            st1 = await client.call_tool("get_visualization_status", {"viz_id": "custom-1"})
            extra_checks["single"] = st1.structured_content or st1.data
            agt = await client.call_tool("get_agent_connection_status", {})
            extra_checks["agent"] = agt.structured_content or agt.data
            sysi = await client.call_tool("get_system_information", {})
            extra_checks["sys"] = sysi.structured_content or sysi.data
            note = await client.call_tool("notify_user", {"message": "All HUDs online"})
            extra_checks["notify"] = note.structured_content or note.data
            res = await client.call_tool("get_octopus_status", {})
            status_snapshot.update(res.structured_content or res.data)

            # Verify high-level autonomous present_visualization + prompt + resource
            caps = await client.read_resource("octopus://presentation-capabilities")
            extra_checks["caps"] = str(caps)
            prompt_res = await client.get_prompt("autonomous_presentation_guide", {"user_query": "How does MCP work?"})
            extra_checks["prompt"] = len(prompt_res.messages)

            pres = await client.call_tool(
                "present_visualization",
                {
                    "title": "Autonomous MCP Plan",
                    "plan_summary": "Overview + diagram",
                    "replace_existing": True,
                    "panels": [
                        {
                            "viz_id": "auto-info",
                            "viz_type": "information",
                            "title": "MCP Summary",
                            "emphasis": "primary",
                            "content": {"summary": "Model-independent protocol."},
                            "components": [{"kind": "status", "label": "MCP", "state": "online"}],
                        },
                        {
                            "viz_id": "auto-diag",
                            "viz_type": "diagram",
                            "title": "MCP Flow",
                            "emphasis": "secondary",
                            "content": {"mermaid_code": "graph LR; Agent-->Octopus;"},
                        },
                    ],
                },
            )
            extra_checks["present"] = pres.structured_content or pres.data
            await client.call_tool("close_all_visualizations", {})

    def _run() -> None:
        try:
            asyncio.run(_invoke_all())
        except BaseException as exc:
            errors.append(exc)
        finally:
            QTimer.singleShot(0, app.quit)

    t = threading.Thread(target=_run, daemon=True)
    QTimer.singleShot(150, t.start)
    QTimer.singleShot(25000, app.quit)
    app.exec()

    runner.stop()
    web_server.stop()

    assert not errors, f"Errors: {errors}"
    assert len(status_snapshot["visualizations"]) == 13
    assert extra_checks["list"]["count"] == 13
    assert extra_checks["single"]["viz_id"] == "custom-1"
    assert extra_checks["agent"]["agent_active"] is True
    assert extra_checks["sys"]["cpu_cores"] >= 1
    assert extra_checks["notify"]["notified"] is True
    assert extra_checks["present"]["panel_count"] == 2
    assert extra_checks["present"]["layout"] == "spatial"
    assert extra_checks["prompt"] >= 1
    assert "present_visualization" in extra_checks["caps"]
