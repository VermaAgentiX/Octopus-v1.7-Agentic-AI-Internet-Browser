"""Thread-safe FastMCP + GuiCommandBridge round-trip integration tests."""

from __future__ import annotations

import asyncio
import os
import socket
import sys
from pathlib import Path

import pytest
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


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_mcp_http_roundtrip_thread_safe(tmp_path: Path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    port = _free_port()
    cfg = OctopusConfig(mcp_host="127.0.0.1", mcp_port=port)
    store = StateStore(db_path=tmp_path / "mcp_test.db")
    ws = WorkspaceManager(cfg, store)
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url="http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, mgr)

    runner = McpServerRunner(cfg, bridge)
    runner.start()
    assert runner.last_error is None

    errors: list[BaseException] = []
    observed: dict[str, object] = {}

    async def _run_client() -> None:
        url = f"http://127.0.0.1:{port}/mcp"
        async with Client(url) as client:
            tools = await client.list_tools()
            observed["tool_names"] = {t.name for t in tools}

            r_info = await client.call_tool(
                "show_information",
                {
                    "viz_id": "langgraph-card",
                    "title": "What is LangGraph?",
                    "summary": "Stateful multi-actor agent orchestration library.",
                    "tags": ["agents", "graphs"],
                },
            )
            observed["r_info"] = r_info.structured_content or r_info.data

            r_upd = await client.call_tool(
                "update_visualization",
                {
                    "viz_id": "langgraph-card",
                    "mode": "merge",
                    "payload": {"facts": [{"label": "Runtime", "value": "Python"}]},
                    "focus": False,
                },
            )
            observed["r_upd"] = r_upd.structured_content or r_upd.data

            r_status = await client.call_tool("get_application_status", {})
            observed["r_status"] = r_status.structured_content or r_status.data

            r_arr = await client.call_tool(
                "arrange_workspace",
                {
                    "placements": [
                        {
                            "viz_id": "langgraph-card",
                            "x_pct": 0.0,
                            "y_pct": 0.0,
                            "w_pct": 0.5,
                            "h_pct": 1.0,
                        }
                    ]
                },
            )
            observed["r_arr"] = r_arr.structured_content or r_arr.data

            r_close = await client.call_tool(
                "close_visualization", {"viz_id": "langgraph-card"}
            )
            observed["r_close"] = r_close.structured_content or r_close.data

    import threading

    def _thread_main() -> None:
        try:
            asyncio.run(_run_client())
        except BaseException as exc:
            errors.append(exc)
        finally:
            QTimer.singleShot(0, app.quit)

    t = threading.Thread(target=_thread_main, daemon=True)
    QTimer.singleShot(150, t.start)
    QTimer.singleShot(15000, app.quit)
    app.exec()

    runner.stop()
    assert not errors, f"Client errors: {errors}"
    expected_tools = {
        "show_information",
        "show_dashboard",
        "show_chart",
        "show_comparison",
        "show_diagram",
        "show_knowledge_graph",
        "show_timeline",
        "show_code",
        "show_image_gallery",
        "show_webpage",
        "update_visualization",
        "close_visualization",
        "arrange_workspace",
        "get_application_status",
    }
    assert expected_tools.issubset(observed["tool_names"])
    assert "available_bounds" in observed["r_status"]
    assert observed["r_arr"]["ok"] is True
    assert len(observed["r_status"]["visualizations"]) == 1
    assert observed["r_status"]["visualizations"][0]["version"] == 2
    assert observed["r_close"]["remaining_count"] == 0
