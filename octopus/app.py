"""Application bootstrap wiring Qt GUI, VisualizationManager, WebAssetServer, and FastMCP."""

from __future__ import annotations

import argparse
import ctypes
import os
import platform
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import (
    NotificationPayload,
    PatchMode,
    PresentVisualizationRequest,
    VizType,
    WindowGeometry,
    WindowMode,
)
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.mcp_server.server import McpServerRunner
from octopus.ui.commander_window import CommanderWindow
from octopus.ui.hud_toast import HolographicToast
from octopus.ui.intro_window import IntroWindow
from octopus.ui.nexus_console import NexusConsoleWindow
from octopus.viz.web_server import LocalWebAssetServer


def get_system_telemetry(workspace: WorkspaceManager, viz_manager: VisualizationManager) -> dict:
    """Gather lightweight host hardware & Octopus runtime telemetry without extra dependencies."""
    mem_total_mb = 0
    mem_avail_mb = 0
    mem_pct = 0
    if sys.platform == "win32":
        try:
            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                mem_total_mb = int(stat.ullTotalPhys // (1024 * 1024))
                mem_avail_mb = int(stat.ullAvailPhys // (1024 * 1024))
                mem_pct = int(stat.dwMemoryLoad)
        except Exception:
            pass

    bounds = viz_manager.layout_engine.get_workspace_bounds()
    return {
        "ok": True,
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "cpu_cores": os.cpu_count() or 1,
        "python_version": platform.python_version(),
        "memory_total_mb": mem_total_mb,
        "memory_available_mb": mem_avail_mb,
        "memory_load_percent": mem_pct,
        "screen_width": workspace.screen_width,
        "screen_height": workspace.screen_height,
        "available_bounds": {
            "x": bounds.x(),
            "y": bounds.y(),
            "width": bounds.width(),
            "height": bounds.height(),
        },
        "active_visualizations": len(viz_manager.list_records()),
        "active_browsers": len(workspace.primary_browsers) + len(workspace.extra_browsers),
        "hud_settings": workspace.hud_settings.model_dump(),
    }


def _register_bridge_handlers(
    bridge: GuiCommandBridge,
    viz_manager: VisualizationManager,
) -> None:
    """Bind MCP/worker actions to main-thread VisualizationManager methods."""

    def handle_create(data: dict) -> dict:
        viz_type: VizType = data["viz_type"]
        title: str = data["title"]
        payload: dict = data["payload"]
        viz_id: str | None = data.get("viz_id")
        geo_dict = data.get("geometry")
        geometry = WindowGeometry.model_validate(geo_dict) if geo_dict else None
        window_mode: WindowMode | None = data.get("window_mode")
        res = viz_manager.create_or_replace(
            viz_type=viz_type,
            title=title,
            payload=payload,
            viz_id=viz_id,
            geometry=geometry,
            window_mode=window_mode,
        )
        return res.model_dump()

    def handle_update(data: dict) -> dict:
        geo_dict = data.get("geometry")
        geometry = WindowGeometry.model_validate(geo_dict) if geo_dict else None
        mode: PatchMode = data.get("mode", "merge")
        res = viz_manager.update_visualization(
            viz_id=data["viz_id"],
            mode=mode,
            title=data.get("title"),
            payload=data.get("payload"),
            geometry=geometry,
            focus=bool(data.get("focus", True)),
        )
        return res.model_dump()

    def handle_close(data: dict) -> dict:
        return viz_manager.close_visualization(
            viz_id=data.get("viz_id"),
            close_all=bool(data.get("close_all", False)),
        )

    def handle_status(data: dict) -> dict:
        res = viz_manager.get_status(include_payloads=bool(data.get("include_payloads", False)))
        return res.model_dump()

    def handle_arrange(data: dict) -> dict:
        return viz_manager.arrange_workspace(
            layout=data.get("layout", "grid"),
            placements=data.get("placements"),
            include_browsers=bool(data.get("include_browsers", True)),
        )

    def handle_list(data: dict) -> dict:
        items = viz_manager.list_visualizations(
            include_payloads=bool(data.get("include_payloads", False))
        )
        return {"ok": True, "count": len(items), "visualizations": items}

    def handle_viz_status(data: dict) -> dict:
        return viz_manager.get_visualization_status(
            viz_id=data["viz_id"],
            include_payload=bool(data.get("include_payload", False)),
        )

    def handle_viz_state(data: dict) -> dict:
        return viz_manager.set_window_state(
            viz_id=data["viz_id"],
            visible=data.get("visible"),
            minimized=data.get("minimized"),
            collapsed=data.get("collapsed"),
            pinned=data.get("pinned"),
            click_through=data.get("click_through"),
        )

    def handle_present(data: dict) -> dict:
        req = PresentVisualizationRequest.model_validate(data)
        if req.plan_summary:
            bridge.log_event.emit("PLAN", f"{req.title}: {req.plan_summary}")
        return viz_manager.present_visualization(req)

    def handle_notify(data: dict) -> dict:
        note = NotificationPayload.model_validate(data)
        bridge.notification_requested.emit(note.title, note.message, note.level, note.duration_ms)
        if viz_manager.workspace.console_window is None and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            toast = HolographicToast(note.title, note.message, note.level, note.duration_ms)
            toast.show()
        return {"ok": True, "notified": True, "title": note.title, "level": note.level}

    def handle_system_info(_data: dict) -> dict:
        return get_system_telemetry(viz_manager.workspace, viz_manager)

    def handle_agent_status(_data: dict) -> dict:
        ws = viz_manager.workspace
        return {
            "ok": True,
            "mcp_running": ws.mcp_running,
            "mcp_url": ws.mcp_url,
            "web_assets_url": ws.web_assets_url,
            "agent_active": bridge.mcp_connected_ever,
            "total_mcp_calls": bridge.total_mcp_calls,
            "last_mcp_tool": bridge.last_mcp_tool,
            "last_mcp_at": bridge.last_mcp_at,
            "active_visualizations": len(viz_manager.list_records()),
        }

    bridge.register_handler("viz.create", handle_create)
    bridge.register_handler("viz.update", handle_update)
    bridge.register_handler("viz.close", handle_close)
    bridge.register_handler("viz.arrange", handle_arrange)
    bridge.register_handler("viz.list", handle_list)
    bridge.register_handler("viz.status", handle_viz_status)
    bridge.register_handler("viz.state", handle_viz_state)
    bridge.register_handler("viz.present", handle_present)
    bridge.register_handler("app.status", handle_status)
    bridge.register_handler("app.notify", handle_notify)
    bridge.register_handler("app.system_info", handle_system_info)
    bridge.register_handler("app.agent_status", handle_agent_status)


def run_app(ui_mode: str = "nexus", argv: list[str] | None = None) -> int:
    """Launch the Octopus Agentic Visual Intelligence Platform."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--hud", action="store_true", help="Launch directly into Floating Commander HUD")
    parser.add_argument("--legacy", action="store_true", help="Launch legacy IntroWindow UI")
    args, qt_args = parser.parse_known_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication([sys.argv[0], *qt_args])

    config = OctopusConfig()
    store = StateStore()
    store.ensure_legacy_files()

    workspace = WorkspaceManager(config=config, store=store)
    workspace.ui_mode = ui_mode

    screen = app.primaryScreen()
    if screen is not None:
        geom = screen.geometry()
        workspace.screen_width = geom.width()
        workspace.screen_height = geom.height()

    web_server = LocalWebAssetServer(host=config.web_host, port=config.web_port)
    web_base_url = web_server.start()
    workspace.web_assets_url = web_base_url

    layout_engine = LayoutEngine(config=config)
    viz_manager = VisualizationManager(
        workspace=workspace,
        layout_engine=layout_engine,
        store=store,
        web_base_url=web_base_url,
    )
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, viz_manager)

    mcp_runner = McpServerRunner(config=config, bridge=bridge)
    mcp_runner.start()
    workspace.mcp_running = mcp_runner.last_error is None

    def _shutdown() -> None:
        mcp_runner.stop()
        web_server.stop()

    app.aboutToQuit.connect(_shutdown)

    if args.hud:
        workspace.editor_active = False
        commander = CommanderWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
            restore_last_urls=False,
        )
        workspace.commander_window = commander
        commander.show()
    elif args.legacy or ui_mode in {"classic", "responsive"}:
        intro = IntroWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
            ui_mode="responsive" if ui_mode == "responsive" else "classic",
        )
        workspace.intro_window = intro
        intro.show()
    else:
        console = NexusConsoleWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
        )
        workspace.console_window = console
        console.show()

    return app.exec()
