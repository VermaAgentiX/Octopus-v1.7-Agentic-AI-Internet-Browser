"""Tests for JarvisStartupHud splash flow, AgentOrchestrator, and CommanderWindow agent searchbar."""

from __future__ import annotations

import json
import time

from PySide6.QtWidgets import QApplication

from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.agent_orchestrator import AgentOrchestrator
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import AgentSettings
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.ui.commander_window import CommanderWindow
from octopus.ui.jarvis_startup_hud import JarvisStartupHud, JarvisVoiceHud


def _pump_qt(duration_sec: float = 0.05) -> None:
    app = QApplication.instance()
    if app is None:
        return
    deadline = time.monotonic() + duration_sec
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


def test_agent_settings_persistence(tmp_path) -> None:
    store = StateStore(db_path=tmp_path / "agent_test.db")
    custom = AgentSettings(
        provider="gemini",
        api_key="AIzaDummyKey",
        model="gemini-2.5-flash",
        auto_project_hud=True,
        auto_speak_reply=False,
        show_startup_hud=True,
    )
    store.save_agent_settings(custom)
    loaded = store.load_agent_settings()
    assert loaded.provider == "gemini"
    assert loaded.api_key == "AIzaDummyKey"
    assert loaded.model == "gemini-2.5-flash"
    assert loaded.auto_speak_reply is False
    assert loaded.show_startup_hud is True


def test_jarvis_startup_hud_transitions_to_commander(tmp_path) -> None:
    store = StateStore(db_path=tmp_path / "startup_test.db")
    cfg = OctopusConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    commander = CommanderWindow(ws, vm, bridge)
    ws.commander_window = commander
    assert not commander.isVisible()

    splash = JarvisStartupHud(min_duration_ms=120, max_duration_ms=1000)
    revealed: list[bool] = []

    def _reveal() -> None:
        revealed.append(True)
        commander.show()

    splash.finished.connect(_reveal)
    splash.show()
    splash.set_speaking(True, "J.A.R.V.I.S. online")
    _pump_qt(0.08)
    splash.set_speaking(False)
    splash.finish()
    _pump_qt(0.35)

    assert revealed == [True]
    assert commander.isVisible()
    commander.close()
    _pump_qt(0.05)


def test_agent_orchestrator_llm_and_mcp_queue(tmp_path) -> None:
    store = StateStore(db_path=tmp_path / "orch_test.db")
    bridge = GuiCommandBridge()

    presented: list[dict] = []
    spoken: list[dict] = []
    notified: list[dict] = []

    bridge.register_handler("viz.present", lambda d: (presented.append(d) or {"ok": True, "panel_count": len(d.get("panels", []))}))
    bridge.register_handler("voice.task_complete", lambda d: (spoken.append(d) or {"ok": True}))
    bridge.register_handler("voice.speak", lambda d: (spoken.append(d) or {"ok": True}))
    bridge.register_handler("app.notify", lambda d: (notified.append(d) or {"ok": True}))

    # 1. MCP-only queue mode
    store.save_agent_settings(AgentSettings(provider="mcp_only", auto_project_hud=True, auto_speak_reply=True))
    ao = AgentOrchestrator(store=store, bridge=bridge)
    done_results: list[dict] = []
    ao.query_finished.connect(lambda _id, res: done_results.append(res))

    ao.ask("What is quantum entanglement?", source="commander")
    deadline = time.monotonic() + 2.0
    while not done_results and time.monotonic() < deadline:
        _pump_qt(0.02)

    assert len(done_results) == 1
    assert done_results[0]["mode"] == "mcp_queued"
    pending = ao.get_pending_requests(clear=True)
    assert len(pending) == 1
    assert pending[0]["query"] == "What is quantum entanglement?"
    assert ao.get_pending_requests(clear=False) == []
    assert len(notified) >= 1

    # 2. Direct LLM structured JSON HUD projection + voice reply
    def _fake_llm(_sys: str, user_q: str, _cfg: AgentSettings) -> str:
        return json.dumps(
            {
                "title": "Black Holes Explained",
                "plan_summary": "1 info HUD",
                "spoken_summary": f"Here is a concise summary for {user_q}.",
                "panels": [
                    {
                        "viz_type": "information",
                        "title": "Event Horizon",
                        "zone": "center",
                        "emphasis": "primary",
                        "content": {"summary": "A region of spacetime where gravity is extreme."},
                    }
                ],
            }
        )

    presented.clear()
    spoken.clear()
    done_results.clear()
    ao.apply_settings(AgentSettings(provider="gemini", api_key="test-key"))
    ao.set_llm_caller(_fake_llm)
    ao.ask("How do black holes form?", source="commander")

    deadline = time.monotonic() + 2.0
    while not done_results and time.monotonic() < deadline:
        _pump_qt(0.02)

    assert len(done_results) == 1
    assert done_results[0]["title"] == "Black Holes Explained"
    assert len(presented) == 1
    assert presented[0]["panels"][0]["viz_type"] == "information"
    assert len(spoken) == 1
    assert "Here is a concise summary" in spoken[0]["spoken_summary"]


def test_commander_searchbar_triggers_agent_ask(tmp_path) -> None:
    store = StateStore(db_path=tmp_path / "cmd_ask_test.db")
    cfg = OctopusConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    bridge.register_handler("viz.present", lambda d: {"ok": True})
    bridge.register_handler("voice.speak", lambda d: {"ok": True})
    bridge.register_handler("app.notify", lambda d: {"ok": True})

    store.save_agent_settings(AgentSettings(provider="mcp_only", auto_project_hud=False, auto_speak_reply=False))
    ao = AgentOrchestrator(store=store, bridge=bridge)
    ws.agent_orchestrator = ao

    done_results: list[dict] = []
    ao.query_finished.connect(lambda _id, res: done_results.append(res))

    cmd = CommanderWindow(ws, vm, bridge)
    cmd.form7.lineEdit.setText("Explain superconductors")
    cmd.ask_agent()

    deadline = time.monotonic() + 2.0
    while not done_results and time.monotonic() < deadline:
        _pump_qt(0.02)

    pending = ao.get_pending_requests(clear=True)
    assert len(pending) == 1
    assert pending[0]["query"] == "Explain superconductors"
    cmd.close()
    _pump_qt(0.05)


def test_jarvis_voice_hud_bottom_right_lifecycle() -> None:
    stopped: list[bool] = []
    voice_hud = JarvisVoiceHud(size=176, hide_grace_ms=40, on_stop_requested=lambda: stopped.append(True))

    assert not voice_hud.isVisible()

    # Suppressed during startup splash
    voice_hud.set_suppressed(True)
    voice_hud.on_speaking_state_changed(True, "Startup greeting")
    _pump_qt(0.05)
    assert not voice_hud.isVisible()

    # Unsuppressed after startup splash -> reveals at bottom-right
    voice_hud.set_suppressed(False)
    _pump_qt(0.24)
    assert voice_hud.isVisible()
    assert voice_hud.width() == 176
    assert voice_hud.height() == 176

    screen = QApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        assert voice_hud.x() >= avail.x() + avail.width() - 240
        assert voice_hud.y() >= avail.y() + avail.height() - 240

    # Hides automatically after speech ends
    voice_hud.on_speaking_state_changed(False, "")
    _pump_qt(0.35)
    assert not voice_hud.isVisible()
    voice_hud.close()
    _pump_qt(0.05)


def test_diagram_mouse_pan_zoom_and_circular_auto_close(tmp_path) -> None:
    from pathlib import Path
    from octopus.core.models import CircularScannerPayload
    from octopus.viz.viz_window import VisualizationWindow

    diagram_js = Path("octopus/assets/web/renderers/diagram.js").read_text(encoding="utf-8")
    assert "wheel" in diagram_js
    assert "pointerdown" in diagram_js
    assert "pointermove" in diagram_js

    payload = CircularScannerPayload(core_title="BOOT", auto_close_ms=500).model_dump()
    win = VisualizationWindow(
        viz_id="boot-scan",
        viz_type="circular_scanner",
        title="Boot Scanner",
        web_base_url="http://127.0.0.1:8766",
        initial_payload=payload,
    )
    closed: list[str] = []
    win.closed_with_id.connect(closed.append)
    win.show()
    _pump_qt(0.70)
    assert closed == ["boot-scan"]


def test_hud_hover_expands_area_15_percent_and_restores() -> None:
    from octopus.viz.viz_window import VisualizationWindow

    win = VisualizationWindow(
        viz_id="hover-test",
        viz_type="information",
        title="Hover Expansion Test",
        web_base_url="http://127.0.0.1:8766",
        initial_payload={"summary": "Testing hover behavior"},
    )
    win.setGeometry(200, 200, 400, 300)
    win.show()
    _pump_qt(0.05)

    base_area = win.width() * win.height()
    assert base_area == 120000

    # Hover -> expands area ~15% and activates hovered glass state
    win._show_hover_controls()
    _pump_qt(0.05)
    hover_area = win.width() * win.height()
    ratio = hover_area / base_area
    assert 1.13 <= ratio <= 1.17
    assert win._glass._hovered is True

    # Un-hover -> restores original geometry and glass state
    win._hide_hover_controls()
    _pump_qt(0.05)
    assert win.width() == 400
    assert win.height() == 300
    assert win._glass._hovered is False

    win.close()
    _pump_qt(0.05)
