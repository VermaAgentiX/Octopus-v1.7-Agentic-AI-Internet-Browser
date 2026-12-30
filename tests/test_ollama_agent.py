"""Tests for Ollama (Qwen2.5 7B) agent integration and Octopus HUD dispatch."""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from octopus.agent.ollama_agent import (
    OllamaOctopusAgent,
    build_compact_ollama_tools,
    normalize_tool_arguments,
)
from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.layout_engine import LayoutEngine
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.viz.web_server import LocalWebAssetServer


def test_compact_ollama_tools_are_concise():
    tools = build_compact_ollama_tools()
    names = {t["function"]["name"] for t in tools}
    assert "show_information" in names
    assert "show_diagram" in names
    assert "show_comparison" in names
    assert "show_chart" in names
    assert len(json.dumps(tools)) < 6500


def test_normalize_tool_arguments_handles_llm_quirks():
    norm_info = normalize_tool_arguments(
        "show_information",
        {
            "title": "Solar",
            "summary": "Photovoltaic conversion.",
            "facts": {"Type": "Silicon", "Output": "DC"},
            "sources": [
                {"title": "Good", "url": "https://example.com"},
                {"title": "Bad", "url": "not-a-url"},
            ],
        },
    )
    assert norm_info["facts"] == [
        {"label": "Type", "value": "Silicon"},
        {"label": "Output", "value": "DC"},
    ]
    assert len(norm_info["sources"]) == 1

    norm_diag = normalize_tool_arguments(
        "show_diagram",
        {"title": "Flow", "diagram_type": "graph", "mermaid_code": "graph LR; A-->B;"},
    )
    assert norm_diag["diagram_type"] == "flowchart"


def test_ollama_agent_dispatches_to_octopus_bridge_with_vram_fallback(tmp_path: Path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "ollama_test.db")
    ws = WorkspaceManager(cfg, store)
    ws.web_assets_url = web_url
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url=web_url)
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, mgr)

    seen_num_ctx: list[int] = []
    call_count = 0

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def chat(self, *, model, messages, tools, stream, options):
            nonlocal call_count
            seen_num_ctx.append(options["num_ctx"])
            if options["num_ctx"] == 4096:
                raise RuntimeError("cudaMalloc failed: out of memory")

            call_count += 1
            if call_count == 1:
                tc = SimpleNamespace(
                    function=SimpleNamespace(
                        name="show_information",
                        arguments={
                            "title": "Black Holes",
                            "summary": "Regions of spacetime with extreme gravity.",
                            "facts": [{"label": "Boundary", "value": "Event Horizon"}],
                        },
                    ),
                    model_dump=lambda: {
                        "function": {
                            "name": "show_information",
                            "arguments": {"title": "Black Holes", "summary": "Regions of spacetime with extreme gravity."},
                        }
                    },
                )
                return SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))
            return SimpleNamespace(
                message=SimpleNamespace(content="Displayed black hole overview in Octopus.", tool_calls=[])
            )

    import ollama

    monkeypatch.setattr(ollama, "Client", FakeClient)

    agent = OllamaOctopusAgent(model="qwen2.5:7b", bridge=bridge)
    result_box: dict = {}
    records_during_run: list = []
    errors: list[BaseException] = []

    class _DoneNotifier(QObject):
        finished = Signal()

    notifier = _DoneNotifier()

    def _finish() -> None:
        records_during_run.extend(mgr.list_records())
        mgr.close_visualization(close_all=True)
        app.quit()

    notifier.finished.connect(_finish)

    def _worker() -> None:
        try:
            result_box.update(agent.ask("Explain black holes"))
        except BaseException as exc:
            errors.append(exc)
        finally:
            notifier.finished.emit()

    t = threading.Thread(target=_worker, daemon=True)
    QTimer.singleShot(50, t.start)
    QTimer.singleShot(10000, app.quit)
    app.exec()

    try:
        assert not errors, f"Agent errors: {errors}"
        assert result_box["ok"] is True
        assert result_box["num_ctx"] == 3072
        assert 4096 in seen_num_ctx and 3072 in seen_num_ctx
        assert len(result_box["tool_events"]) == 1
        assert result_box["tool_events"][0]["tool"] == "show_information"
        assert len(records_during_run) == 1
        assert records_during_run[0].title == "Black Holes"
    finally:
        mgr.close_visualization(close_all=True)
        web_server.stop()


def test_ui_ai_controls_exist_and_wire(tmp_path: Path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    from octopus.ui.commander_window import CommanderWindow
    from octopus.ui.nexus_console import NexusConsoleWindow

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "ui_ai.db")
    ws = WorkspaceManager(cfg, store)
    mgr = VisualizationManager(ws, LayoutEngine(cfg), store, web_base_url="http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    console = NexusConsoleWindow(ws, mgr, bridge)
    commander = CommanderWindow(ws, mgr, bridge, restore_last_urls=False)
    try:
        assert console._stack.count() == 7
        assert console._ai_model_combo.currentText() == cfg.ollama_model
        assert commander._btn_ai.text() == "ASK AI"
        assert commander._btn_ai_mode.isChecked() is True
    finally:
        commander.close()
        console.close()
        app.processEvents()
