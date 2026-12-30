"""Comprehensive functional, layout, and persistence tests for the redesigned Octopus Neural Command Center."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.agent_intelligence import AgentIntelligenceEngine
from octopus.core.event_bus import EventBus
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import InformationPreferences
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.hud.hud_coordinator import HudCoordinator
from octopus.ui.command_palette import CommandPaletteDialog, PaletteCommand
from octopus.ui.nexus_console import NexusConsoleWindow


def _pump(sec: float = 0.04) -> None:
    import time

    app = QApplication.instance()
    end = time.perf_counter() + sec
    while time.perf_counter() < end:
        if app is not None:
            app.processEvents()
        time.sleep(0.01)


def _make_console(tmp_path: Path) -> tuple[NexusConsoleWindow, WorkspaceManager, VisualizationManager, GuiCommandBridge, AgentIntelligenceEngine, HudCoordinator]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])
    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "console_redesign.db")
    ws = WorkspaceManager(cfg, store)
    le = LayoutEngine(cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    bus = EventBus()
    ie = AgentIntelligenceEngine(event_bus=bus)
    coord = HudCoordinator(
        event_bus=bus,
        layout_engine=le,
        agent_intelligence=ie,
        info_preferences=InformationPreferences.for_mode("developer"),
    )
    ws.agent_intelligence = ie
    ws.hud_coordinator = coord
    console = NexusConsoleWindow(ws, vm, bridge)
    ws.console_window = console
    return console, ws, vm, bridge, ie, coord


def test_shell_navigation_drawer_and_command_palette(tmp_path: Path) -> None:
    console, ws, vm, _bridge, ie, coord = _make_console(tmp_path)
    console.show()
    _pump(0.03)

    # 8 grouped navigation pages
    titles = [b.text() for b, _f, _s in console._nav_buttons]
    assert titles == [
        "Overview",
        "Visualizations",
        "Multi-Search",
        "Research && History",
        "AgentOps",
        "MCP Connections",
        "System Monitor",
        "HUD && Settings",
    ]
    assert console._stack.count() == 8

    # Navigate across every page
    for idx in range(8):
        console._switch_page(idx)
        assert console._stack.currentIndex() == idx
        assert console._nav_buttons[idx][0].isChecked() is True

    # Sidebar collapse & persistence
    console._toggle_sidebar()
    assert console._sidebar.is_collapsed is True
    assert ws.store.get_setting("console_sidebar_collapsed") is True
    console._toggle_sidebar()
    assert console._sidebar.is_collapsed is False

    # Activity Drawer defaults closed/spacious and persists state
    assert console._stream_dock.isVisible() is False
    console._set_activity_drawer_open(True)
    assert console._stream_dock.isVisible() is True
    assert ws.store.get_setting("console_drawer_open") is True

    console._append_stream("MCP", "mcp_ping_ok")
    console._append_stream("HUD", "hud_spawn_ok")
    console._set_stream_filter("MCP")
    assert "mcp_ping_ok" in console._stream_log.toPlainText()
    assert "hud_spawn_ok" not in console._stream_log.toPlainText()
    console._stream_dock._search.setText("ping")
    assert "mcp_ping_ok" in console._stream_log.toPlainText()
    console._set_activity_drawer_open(False)
    assert ws.store.get_setting("console_drawer_open") is False

    # Command Palette filtering + execution + Ask J.A.R.V.I.S. fallback
    asked: list[str] = []
    ran: list[str] = []
    dlg = CommandPaletteDialog(
        [
            PaletteCommand("viz", "Open Visual HUD Manager", "Manage HUDs", "", "viz", lambda: ran.append("viz")),
            PaletteCommand("mcp", "Inspect MCP Connection", "MCP diagnostics", "", "mcp", lambda: ran.append("mcp")),
        ],
        on_ask_jarvis=asked.append,
    )
    dlg._rebuild_list("mcp")
    assert dlg._list.count() >= 1
    dlg._execute_item(dlg._list.item(0))
    assert ran == ["mcp"]
    dlg._rebuild_list("What is FastMCP?")
    dlg._execute_item(dlg._list.item(dlg._list.count() - 1))
    assert asked == ["What is FastMCP?"]

    console.close()
    coord.shutdown()
    ie.shutdown()


def test_visualizations_and_multisearch_workflows(tmp_path: Path) -> None:
    console, ws, vm, _bridge, ie, coord = _make_console(tmp_path)

    # Visualization Manager empty state initially
    assert console._page_viz.content_stack.currentIndex() == 0
    assert "clear" in console._page_viz.empty_state._lbl_title.text().lower()

    # Creating a visualization switches to active workspace + inspector preview
    res = vm.create_or_replace(
        "information",
        "Test Telemetry Dossier",
        {"summary": "Inspector summary payload"},
        viz_id="viz-inspect-1",
    )
    _pump(0.05)
    assert console._page_viz.content_stack.currentIndex() == 1
    assert console._viz_table.rowCount() == 1
    assert "Test Telemetry Dossier" in console._page_viz.preview_title.text()
    assert "Inspector summary payload" in console._page_viz.preview_body.toPlainText()

    # Filtering works
    console._page_viz.search_field.setText("nonexistent")
    assert console._viz_table.rowCount() == 0
    console._page_viz.search_field.setText("")
    assert console._viz_table.rowCount() == 1

    # Multi-select bulk pin works
    console._page_viz._set_all_checked(True)
    console._page_viz._bulk_pin(False)
    assert vm.get_visualization_status(res.viz_id)["pinned"] is False
    console._page_viz._bulk_pin(True)
    assert vm.get_visualization_status(res.viz_id)["pinned"] is True

    # Multi-Search custom destination + save + edit + delete
    ms = console._page_multisearch
    ms.dest_name_input.setText("PyPI")
    ms.dest_url_input.setText("https://pypi.org/search/?q={query}")
    ms._add_destination_row()
    assert ms.layout_table.rowCount() == 1
    assert ms.layout_table.item(0, 0).text() == "PyPI"

    ws_name = "TestCustomGrid_Temp"
    ms.ws_name_input.setText(ws_name)
    console._save_custom_layout()
    assert ws_name in console._saved_layouts
    assert ms.saved_stack.currentIndex() == 1
    console._delete_workspace_by_name(ws_name)
    assert ws_name not in console._saved_layouts

    vm.close_visualization(close_all=True)
    console.close()
    coord.shutdown()
    ie.shutdown()


def test_research_agentops_mcp_monitor_and_settings(tmp_path: Path) -> None:
    console, ws, vm, bridge, ie, coord = _make_console(tmp_path)

    # Research & History: add search + bookmark + refresh
    ws.store.add_search_query("Quantum error correction", mode="agent")
    console._page_research.bm_title.setText("Python Docs")
    console._page_research.bm_url.setText("https://docs.python.org/3/")
    console._page_research._add_bookmark()
    console._page_research.refresh_all()
    assert console._history_list.count() >= 1
    assert console._bm_list.count() == 1
    assert console._page_research._sessions_table.rowCount() >= 1

    # AgentOps: starts in empty state, switches to live cockpit on task update
    assert console._page_agentops.body_stack.currentIndex() == 0
    ie.publish_intent(
        task_id="ao-99",
        user_request="Audit system",
        interpreted_intent="Run system audit",
        category="system_task",
    )
    ie.publish_execution_plan(
        task_id="ao-99",
        steps=[{"step_id": "s1", "title": "Scan metrics", "status": "completed"}],
    )
    ie.publish_tool_activity(
        task_id="ao-99",
        call_id="c1",
        tool_name="get_system_information",
        status="completed",
        duration_ms=8.5,
    )
    ie.publish_finding(
        task_id="ao-99",
        title="Memory nominal",
        source="system",
        evidence="GlobalMemoryStatusEx",
        verification_status="VERIFIED",
    )
    _pump(0.06)
    assert console._page_agentops.body_stack.currentIndex() == 1
    assert console._page_agentops.plan_table.rowCount() == 1
    assert console._page_agentops.tools_table.rowCount() == 1
    assert console._ao_findings_list.count() >= 1

    # MCP Connections: 86 tools + category filter + error diagnostics
    assert console._mcp_tools_table.rowCount() >= 80
    console._page_mcp._set_category_filter("Voice")
    visible_voice = [
        r for r in range(console._mcp_tools_table.rowCount())
        if not console._mcp_tools_table.isRowHidden(r)
    ]
    assert len(visible_voice) == 6
    console._page_mcp._set_category_filter("ALL")
    console._on_mcp_error_recorded("viz.create", "Sample error")
    assert "ERROR" in console._page_mcp.diag_log.toPlainText()

    # System Monitor & HUD Settings persistence
    console._refresh_system_monitor()
    assert "CPU" in console._page_monitor.card_cpu._lbl_title.text()
    console._slider_opacity.setValue(75)
    console._cb_low_gpu.setChecked(True)
    console._save_hud_settings()
    assert ws.store.load_hud_settings().glass_opacity == 0.75
    assert ws.store.load_hud_settings().low_gpu_mode is True

    console._apply_info_mode_preset("balanced")
    assert ws.store.load_info_preferences().presentation_mode == "balanced"
    console._apply_info_mode_preset("developer")
    assert ws.store.load_info_preferences().presentation_mode == "developer"

    # Responsive sizing check at 1920x1080 and 1366x768
    for w, h in ((1920, 1080), (1366, 768), (1280, 720)):
        console.resize(w, h)
        console.show()
        _pump(0.03)
        assert console._topbar.height() == 56
        assert console._sidebar.width() > 0
        assert console._stack.width() > 400
        assert console._topbar.geometry().right() <= console.width()

    console.close()
    coord.shutdown()
    ie.shutdown()


def test_browser_window_jarvis_hud_and_multi_show_webpages_mcp(tmp_path: Path) -> None:
    import asyncio
    import socket
    import threading
    from PySide6.QtCore import QPoint, QTimer
    from fastmcp import Client
    from octopus.app import _register_bridge_handlers
    from octopus.mcp_server.server import McpServerRunner
    from octopus.ui.browser_window import BrowserWindow
    from octopus.viz.viz_window import _HoloGlassCanvas

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "browser_hud.db")
    ws = WorkspaceManager(cfg, store)
    le = LayoutEngine(cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")

    # 1. Multi-search BrowserWindow has frameless translucent J.A.R.V.I.S. HUD chrome
    br = BrowserWindow(ws)
    br.configure_runtime_mode(allow_close=True)
    br.setWindowTitle("duckduckgo")
    br.resize(640, 420)
    assert isinstance(br._glass, _HoloGlassCanvas)
    assert br._glass._viz_type == "webpage"
    assert bool(br.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert br.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground) is True
    assert br._pane_badge.text() == "DUCKDUCKGO"
    assert br._hit_test_edges(QPoint(2, 2)) == (Qt.Edge.LeftEdge | Qt.Edge.TopEdge)

    br.set_collapsed(True)
    assert br.is_collapsed is True
    assert br.height() == 42
    br.set_collapsed(False)
    assert br.is_collapsed is False
    br.set_frozen(True)
    assert br.is_frozen() is True
    br.close()

    # 2. FastMCP show_webpages launches multiple tiled Browser HUDs cleanly
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])

    mcp_cfg = OctopusConfig(mcp_port=port)
    ws.config = mcp_cfg
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, vm)
    runner = McpServerRunner(mcp_cfg, bridge)
    runner.start()

    results: dict = {}
    errors: list[BaseException] = []

    async def _run() -> None:
        async with Client(f"http://127.0.0.1:{port}/mcp") as client:
            res = (
                await client.call_tool(
                    "show_webpages",
                    {
                        "pages": [
                            {"title": "Example One", "url": "https://example.com", "viz_id": "web-1"},
                            {"title": "Example Two", "url": "https://example.org", "viz_id": "web-2"},
                        ],
                        "layout": "columns",
                    },
                )
            ).data
            results["multi"] = res

    def _worker() -> None:
        try:
            asyncio.run(_run())
        except BaseException as exc:
            errors.append(exc)
        finally:
            QTimer.singleShot(0, app.quit)

    t = threading.Thread(target=_worker, daemon=True)
    QTimer.singleShot(80, t.start)
    QTimer.singleShot(15000, app.quit)
    app.exec()

    runner.stop()
    assert not errors, f"MCP errors: {errors}"
    assert results["multi"]["ok"] is True
    assert results["multi"]["count"] == 2
    g1 = results["multi"]["webpages"][0]["geometry"]
    g2 = results["multi"]["webpages"][1]["geometry"]
    # Side-by-side non-overlapping columns
    assert g1["x"] != g2["x"]
    assert g1["x"] + g1["width"] <= g2["x"] or g2["x"] + g2["width"] <= g1["x"]

    vm.close_visualization(close_all=True)

