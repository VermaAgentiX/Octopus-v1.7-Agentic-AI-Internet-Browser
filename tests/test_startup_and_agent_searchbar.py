"""Tests for JarvisStartupHud splash flow, AgentOrchestrator, and CommanderWindow agent searchbar."""

from __future__ import annotations

import json
import time

from PySide6.QtWidgets import QApplication

from vision.bridge.qt_bridge import GuiCommandBridge
from vision.config import VisionConfig
from vision.core.agent_orchestrator import AgentOrchestrator
from vision.core.layout_engine import LayoutEngine
from vision.core.models import AgentSettings
from vision.core.storage import StateStore
from vision.core.viz_manager import VisualizationManager
from vision.core.workspace_manager import WorkspaceManager
from vision.ui.commander_window import CommanderWindow
from vision.ui.jarvis_startup_hud import JarvisStartupHud, JarvisVoiceHud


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
    cfg = VisionConfig()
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
    cfg = VisionConfig()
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
    from vision.core.models import CircularScannerPayload
    from vision.viz.viz_window import VisualizationWindow

    diagram_js = Path("vision/assets/web/renderers/diagram.js").read_text(encoding="utf-8")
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
    from vision.viz.viz_window import VisualizationWindow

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


def test_system_stats_hud_top_right_and_circular_scanner_upgrade() -> None:
    from pathlib import Path
    from PySide6.QtCore import QPoint
    from vision.ui.system_stats_hud import JarvisSystemStatsHud

    scanner_js = Path("vision/assets/web/renderers/circular_scanner.js").read_text(encoding="utf-8")
    assert "0 0 520 520" in scanner_js
    assert 'rx="10"' in scanner_js
    assert "metric_selected" in scanner_js
    assert "scanner-detail-bar" in scanner_js

    hud = JarvisSystemStatsHud(size=228, poll_interval_ms=5000)
    hud.show()
    hud.refresh_stats()
    _pump_qt(0.05)

    assert hud.isVisible()
    assert hud.width() == 228
    assert hud.height() == 228
    screen = QApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        expected_x = avail.x() + max(14, avail.width() - hud.width() - 14)
        assert hud.x() == expected_x
        assert hud.y() == avail.y() + 14
    assert hud._stats.disk_percent >= 0.0

    # Test pod hit-testing, metric cycling, and snap-back
    assert hud._selected_metric == "RAM"
    assert hud.cycle_selected_metric() == "CPU"
    assert hud._hit_test_pod(QPoint(55, 55)) == "CPU"
    hud.move(40, 40)
    hud.snap_to_top_right()
    if screen is not None:
        avail = screen.availableGeometry()
        assert hud.x() == avail.x() + max(14, avail.width() - hud.width() - 14)
        assert hud.y() == avail.y() + 14

    hud.close()
    _pump_qt(0.05)


def test_console_open_hides_huds_and_close_restores(tmp_path) -> None:
    from vision.ui.nexus_console import NexusConsoleWindow
    from vision.ui.system_stats_hud import JarvisSystemStatsHud

    store = StateStore(db_path=tmp_path / "console_hide_test.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    cmd = CommanderWindow(ws, vm, bridge)
    ws.commander_window = cmd
    stats = JarvisSystemStatsHud(size=228, poll_interval_ms=5000)
    ws.system_stats_hud = stats
    stats.show()

    res = vm.create_or_replace("information", "Test Info", {"summary": "hello"}, viz_id="hud-1")
    win = vm._windows[res.viz_id]
    assert win.isVisible()
    assert stats.isVisible()

    console = NexusConsoleWindow(ws, vm, bridge)
    ws.console_window = console
    console.show()
    _pump_qt(0.05)

    # Opening Console hides floating HUDs & top-left system telemetry HUD
    assert not win.isVisible()
    assert not stats.isVisible()

    # Closing Console with active Commander hides Console (keeping it reusable) & restores HUDs
    console.close()
    _pump_qt(0.05)
    assert not console.isVisible()
    assert ws.console_window is console
    assert win.isVisible()
    assert stats.isVisible()

    vm.close_visualization(close_all=True)
    stats.close()
    cmd.close()
    ws.commander_window = None
    console.close()
    _pump_qt(0.05)


def test_auto_images_for_general_topics_and_scifi_hud_animations() -> None:
    from pathlib import Path
    from vision.visual.visual_decision import VisualDecisionEngine
    from vision.viz.viz_window import VisualizationWindow

    vde = VisualDecisionEngine()
    d_general = vde.decide("How to create a company", max_images=3)
    assert d_general.should_show_images is True
    assert d_general.search_queries == ["create a company"] or len(d_general.search_queries) >= 1

    d_code = vde.decide("What is the difference between a list and tuple in Python?")
    assert d_code.should_show_images is False

    hud_css = Path("vision/assets/web/styles/hud.css").read_text(encoding="utf-8")
    core_js = Path("vision/assets/web/renderers/core.js").read_text(encoding="utf-8")
    assert "holoMaterialize" in hud_css
    assert "hud-ripple" in core_js

    win = VisualizationWindow(
        viz_id="anim-test",
        viz_type="information",
        title="SciFi Anim Test",
        web_base_url="http://127.0.0.1:8766",
        initial_payload={"summary": "Testing sci-fi animations"},
    )
    win.animated_show()
    _pump_qt(0.04)
    assert win.isVisible()
    win.animated_hide()
    _pump_qt(0.04)
    assert not win.isVisible()
    win.close()
    _pump_qt(0.04)


def test_hud_styled_windows_and_vector_icons(tmp_path) -> None:
    from pathlib import Path
    from vision.ui.about_window import AboutWindow
    from vision.ui.history_window import HistoryWindow
    from vision.ui.icons import make_hud_icon
    from vision.ui.notes_window import NotesWindow

    hud_css = Path("vision/assets/web/styles/hud.css").read_text(encoding="utf-8")
    assert "height: 160px;" in hud_css
    assert "14s linear infinite" in hud_css

    for name in ("spark", "mic", "globe", "compass", "grid", "console", "mute", "hide"):
        icon = make_hud_icon(name)
        assert not icon.isNull()

    notes = NotesWindow()
    about = AboutWindow()
    store = StateStore(db_path=tmp_path / "hist_ui.db")
    ws = WorkspaceManager(config=VisionConfig(), store=store)
    hist = HistoryWindow(ws)

    assert notes.windowTitle().startswith("VISION")
    assert about.windowTitle().startswith("VISION")
    assert hist.windowTitle().startswith("VISION")

    notes.close()
    about.close()
    hist.close()
    _pump_qt(0.05)


def test_image_hover_focus_distinct_huds_and_futuristic_console(tmp_path) -> None:
    from pathlib import Path
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent, QColor, QImage
    from vision.ui.nexus_console import NexusConsoleWindow, _HoloConsoleCoreWidget
    from vision.visual.image_search import ImageMetadata
    from vision.visual.widgets.image_card import ImageCardWidget
    from vision.viz.viz_window import VisualizationWindow

    # 1. ImageCardWidget HUD hover focus
    card = ImageCardWidget(ImageMetadata(url="https://example.com/gpu.jpg", title="RTX 5090"))
    img = QImage(200, 120, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 229, 255))
    card.set_image(img)
    card.show()
    card.enterEvent(QEnterEvent(QPointF(10, 10), QPointF(10, 10), QPointF(10, 10)))
    assert card._hovered is True
    assert card._zoom > 1.0
    card.leaveEvent(QEvent(QEvent.Type.Leave))
    assert card._hovered is False
    assert card._zoom == 1.0
    card.close()

    # 2. Distinct HUD frame silhouettes & CSS rules
    hud_css = Path("vision/assets/web/styles/hud.css").read_text(encoding="utf-8")
    assert 'data-viz-type="chart"' in hud_css
    assert 'data-viz-type="comparison"' in hud_css
    for vt in ("information", "chart", "diagram", "comparison", "timeline"):
        win = VisualizationWindow(
            viz_id=f"sil-{vt}",
            viz_type=vt,  # type: ignore[arg-type]
            title=vt,
            web_base_url="http://127.0.0.1:8766",
            initial_payload={"summary": "x"} if vt == "information" else {},
        )
        assert win._glass._viz_type == vt
        win.close()

    # 3. Futuristic NexusConsoleWindow with live HoloCoreWidget
    store = StateStore(db_path=tmp_path / "futuristic_console.db")
    ws = WorkspaceManager(config=VisionConfig(), store=store)
    le = LayoutEngine(config=VisionConfig())
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    console = NexusConsoleWindow(ws, vm, bridge)
    assert isinstance(console._hero_core, _HoloConsoleCoreWidget)
    console.close()
    _pump_qt(0.05)


def test_hud_top_bar_always_visible_above_webview_and_hud_variety() -> None:
    from pathlib import Path
    from vision.visual.visual_decision import VisualDecisionEngine
    from vision.viz.viz_window import VisualizationWindow

    # 1. Top bar must sit strictly ABOVE _web_view (no overlap / never hidden behind WebEngine)
    win = VisualizationWindow(
        viz_id="topbar-layout-test",
        viz_type="information",
        title="J.A.R.V.I.S. // Agent Uplink Ready",
        web_base_url="http://127.0.0.1:8766",
        initial_payload={"summary": "Testing top bar placement"},
    )
    win.setGeometry(120, 120, 560, 420)
    win.show()
    _pump_qt(0.05)

    assert win._top_bar.isVisible()
    assert win._top_bar.geometry().bottom() < win._web_view.geometry().top()
    assert not win._top_bar.geometry().intersects(win._web_view.geometry())
    assert win._type_badge is not None and win._type_badge.text() == "INFORMATION"
    assert win._version_badge is not None and win._version_badge.text() == "v1"

    # Remains visible even after un-hovering
    win._show_hover_controls()
    _pump_qt(0.03)
    win._hide_hover_controls()
    _pump_qt(0.03)
    assert win._top_bar.isVisible()
    assert not win._top_bar.geometry().intersects(win._web_view.geometry())
    win.close()

    # Circular scanner also keeps its compact top pill above _web_view
    circ = VisualizationWindow(
        viz_id="circ-topbar-test",
        viz_type="circular_scanner",
        title="Core Scanner",
        web_base_url="http://127.0.0.1:8766",
        initial_payload={"core_title": "CORE", "core_value": "99%"},
    )
    circ.setGeometry(120, 120, 440, 470)
    circ.show()
    _pump_qt(0.05)
    assert circ._top_bar.isVisible()
    assert circ._top_bar.geometry().bottom() < circ._web_view.geometry().top()
    circ.close()

    # 2. Verify embedded-mode deduplication and upgraded HUD variety in web assets
    hud_css = Path("vision/assets/web/styles/hud.css").read_text(encoding="utf-8")
    core_js = Path("vision/assets/web/renderers/core.js").read_text(encoding="utf-8")
    assert "embedded-mode" in core_js
    assert "body.embedded-mode .holo-topline" in hud_css
    assert "hud-duel-bar" in hud_css

    assert "cmp-mode-radar" in Path("vision/assets/web/renderers/comparison.js").read_text(encoding="utf-8")
    assert "data-chart-mode" in Path("vision/assets/web/renderers/chart.js").read_text(encoding="utf-8")
    assert "kg-grp-btn" in Path("vision/assets/web/renderers/knowledge_graph.js").read_text(encoding="utf-8")
    assert "code-copy-btn" in Path("vision/assets/web/renderers/code.js").read_text(encoding="utf-8")
    assert "data-rf" in Path("vision/assets/web/renderers/research.js").read_text(encoding="utf-8")
    assert "tl-orient" in Path("vision/assets/web/renderers/timeline.js").read_text(encoding="utf-8")
    assert "data-cols" in Path("vision/assets/web/renderers/image_gallery.js").read_text(encoding="utf-8")

    # 3. Trivial greetings do not trigger unrelated image retrieval
    vde = VisualDecisionEngine()
    assert vde.decide("hi").should_show_images is False
    _pump_qt(0.05)


def test_console_improvements_and_hud_interactions(tmp_path) -> None:
    from PySide6.QtCore import QPoint, Qt
    from vision.hud.command_hud import CommandHud
    from vision.ui.nexus_console import NexusConsoleWindow
    from vision.viz.viz_window import VisualizationWindow

    store = StateStore(db_path=tmp_path / "console_interactions.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    console = NexusConsoleWindow(ws, vm, bridge)
    # Sidebar fixes: collapse icon button and redesigned System/Settings navigation
    assert console._btn_collapse.property("nexusBtn") == "icon"
    assert console._nav_buttons[7][0].text() == "HUD && Settings"
    assert console._viz_table.columnCount() == 7

    # Stream filtering works
    console._append_stream("MCP", "tool_call_ok")
    console._append_stream("VOICE", "speaking_ok")
    console._set_stream_filter("MCP")
    assert "tool_call_ok" in console._stream_log.toPlainText()
    assert "speaking_ok" not in console._stream_log.toPlainText()

    # MCP tools filter works
    console._filter_mcp_tools("circular_scanner")
    visible_rows = [
        r for r in range(console._mcp_tools_table.rowCount())
        if not console._mcp_tools_table.isRowHidden(r)
    ]
    assert len(visible_rows) == 1

    # WebEngine HUD copy, opacity cycle, and JS UI event handling
    win = VisualizationWindow(
        viz_id="interact-viz",
        viz_type="information",
        title="Interactive Info HUD",
        web_base_url="http://127.0.0.1:8766",
        initial_payload={"summary": "Copyable summary text"},
    )
    assert win._copy_btn is not None
    assert win._opacity_btn is not None
    win.copy_content()
    assert "Copyable summary text" in QApplication.clipboard().text()
    win._on_js_ui_event({"event": "copy_text", "data": {"text": "Fact: 42"}})
    assert QApplication.clipboard().text() == "Fact: 42"
    old_op = win._hud_settings.glass_opacity
    win._cycle_glass_opacity()
    assert win._hud_settings.glass_opacity != old_op
    win.close()

    # Native BaseHoloHud resize edge hit-testing & maximize/restore
    cmd_hud = CommandHud()
    cmd_hud.resize(480, 320)
    assert cmd_hud._hit_test_edges(QPoint(2, 2)) == (Qt.Edge.LeftEdge | Qt.Edge.TopEdge)
    assert cmd_hud._hit_test_edges(QPoint(478, 318)) == (Qt.Edge.RightEdge | Qt.Edge.BottomEdge)
    assert cmd_hud._hit_test_edges(QPoint(200, 150)) == Qt.Edge(0)
    cmd_hud.toggle_maximized()
    assert cmd_hud._is_maximized is True
    cmd_hud.toggle_maximized()
    assert cmd_hud._is_maximized is False
    cmd_hud.close()

    console.close()
    _pump_qt(0.05)


def test_bottom_searchbar_hover_shows_summary_and_stays_topmost(tmp_path, monkeypatch) -> None:
    from PySide6.QtCore import QPoint, Qt

    monkeypatch.setenv("VISION_SKIP_AUTO_CLI_PROBE", "1")
    store = StateStore(db_path=tmp_path / "cmd_hover_summary.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    cmd = CommanderWindow(ws, vm, bridge)
    ws.commander_window = cmd
    cmd.show()
    _pump_qt(0.05)

    raised_calls: list[bool] = []
    orig_raise = cmd.raise_

    def _track_raise() -> None:
        raised_calls.append(True)
        orig_raise()

    monkeypatch.setattr(cmd, "raise_", _track_raise)

    # 1. Workspace / active HUD summary appears on hover when no direct query ran
    vm.create_or_replace(
        viz_type="information",
        title="BLDC Motor Overview",
        payload={"summary": "Brushless DC motors use electronic commutation for high efficiency."},
        viz_id="bldc-hover-info",
    )
    _pump_qt(0.05)
    assert not cmd._search_bar.output_drawer.isVisible()
    base_height = cmd.height()

    cmd._on_hover_enter()
    _pump_qt(0.05)

    assert cmd.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert len(raised_calls) >= 1
    assert cmd._search_bar.output_drawer.isVisible()
    assert "BLDC Motor Overview" in cmd._search_bar.response_view.toPlainText()
    assert cmd.height() > base_height

    # Leaving hover collapses hover-opened summary panel (mock cursor outside window)
    monkeypatch.setattr("vision.ui.commander_window.QCursor.pos", lambda: QPoint(-9999, -9999))
    cmd._on_hover_leave_timeout()
    _pump_qt(0.05)
    assert not cmd._search_bar.output_drawer.isVisible()

    # 2. Direct non-streaming AgentOrchestrator completion summary stays hidden when unhovered,
    #    appears on hover, and collapses downward when Hide is clicked or hover leaves.
    cmd._on_agent_started("req-1", "Explain BLDC torque")
    assert not cmd._search_bar.output_drawer.isVisible()
    cmd._on_agent_done(
        "req-1",
        {
            "title": "BLDC Torque",
            "spoken_summary": "BLDC torque scales with phase current and stator magnetic flux.",
        },
    )
    _pump_qt(0.05)
    assert not cmd._search_bar.output_drawer.isVisible()

    cmd._on_hover_enter()
    _pump_qt(0.05)
    assert cmd._search_bar.output_drawer.isVisible()
    assert "BLDC torque scales with phase current" in cmd._search_bar.response_view.toPlainText()
    assert "#00FFD1" in cmd._search_bar.search_edit.styleSheet()
    assert "#B2D2F2" in cmd._search_bar.response_view.styleSheet()
    assert "#00C2CB" in cmd._search_bar.response_view.document().defaultStyleSheet()

    # Sci-fi colorful summary markup + VS Code Dark Modern code highlighting from Image 2 palette
    cmd._search_bar.set_summary(
        "## Telemetry Ready\n"
        "- **Efficiency**: 94% **VERIFIED**\n"
        "- Engine: `BLDC_Core`\n\n"
        "```python\n"
        "from vision.config import IMAGES_DIR\n"
        "def run_check(limit: int = 5) -> None:\n"
        "    # sample comment\n"
        "    print(\"ok\")\n"
        "```\n",
        title="SCIFI SUMMARY",
        show_drawer=True,
    )
    rendered_html = cmd._search_bar.response_view.toHtml()
    assert "Telemetry Ready" in cmd._search_bar.response_view.toPlainText()
    assert "#00c2cb" in rendered_html.lower()  # headings / constants
    assert "#ffc75f" in rendered_html.lower()  # bold labels
    assert "#8effc1" in rendered_html.lower()  # numeric metrics / code numbers
    assert "#6cffb5" in rendered_html.lower()  # status / types
    assert "#ec6fff" in rendered_html.lower()  # control/import keywords (from/import)
    assert "#678fd9" in rendered_html.lower()  # def/None keywords
    assert "#ffde7d" in rendered_html.lower()  # function names / inline code
    assert "#ff9671" in rendered_html.lower()  # strings
    assert "#008e9b" in rendered_html.lower()  # comments

    # Clicking Hide (or Window -> Hide Summary Panel) collapses summary panel downward
    assert cmd._search_bar._drawer_anim is not None
    assert cmd._search_bar._drawer_anim.propertyName() == b"maximumHeight"
    cmd.hide_summary_panel()
    _pump_qt(0.05)
    assert not cmd._search_bar.output_drawer.isVisible()

    # Moving cursor away and hovering again reveals the summary panel again
    cmd._on_hover_leave_timeout()
    cmd._on_hover_enter()
    _pump_qt(0.05)
    assert cmd._search_bar.output_drawer.isVisible()

    # Leaving hover collapses the panel even if Expand was toggled
    cmd._search_bar.toggle_output_expanded()
    cmd._on_hover_leave_timeout()
    _pump_qt(0.05)
    assert not cmd._search_bar.output_drawer.isVisible()

    vm.close_visualization(close_all=True)
    cmd.close()
    _pump_qt(0.05)


def test_intelligence_huds_embedded_tabbed_in_searchbar_panel(tmp_path, monkeypatch) -> None:
    from vision.animations.animation_manager import AnimationManager
    from vision.core.agent_intelligence import AgentIntelligenceEngine
    from vision.core.event_bus import EventBus
    from vision.core.models import InformationPreferences
    from vision.core.performance_manager import PerformanceManager
    from vision.hud.hud_coordinator import HudCoordinator

    monkeypatch.setenv("VISION_SKIP_AUTO_CLI_PROBE", "1")
    store = StateStore(db_path=tmp_path / "tabbed_huds.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    bus = EventBus()
    perf = PerformanceManager()
    ie = AgentIntelligenceEngine(event_bus=bus, performance_manager=perf)
    ws.agent_intelligence = ie
    ao = AgentOrchestrator(store=store, bridge=bridge, event_bus=bus, performance_manager=perf)
    ws.agent_orchestrator = ao

    coord = HudCoordinator(
        event_bus=bus,
        layout_engine=le,
        agent_orchestrator=ao,
        agent_intelligence=ie,
        info_preferences=InformationPreferences.for_mode("developer"),
        animation_manager=AnimationManager(animations_enabled=False),
    )
    ws.hud_coordinator = coord

    cmd = CommanderWindow(ws, vm, bridge)
    ws.commander_window = cmd
    cmd.show()
    _pump_qt(0.05)

    ie.publish_intent(
        task_id="tab-task-1",
        user_request="show how engine works",
        interpreted_intent="Explain 4-stroke engine",
        category="factual",
        recommended_huds=["command"],
    )
    ie.publish_context(
        task_id="tab-task-1",
        items=[{"context_id": "ctx-1", "source_name": "User Prompt", "source_type": "user_request"}],
    )
    ie.publish_progress(task_id="tab-task-1", stage="synthesizing", message="Engine briefing ready")
    ie.publish_completion(task_id="tab-task-1", final_summary="4-stroke cycle summary", status="completed")
    cmd._search_bar.add_tool_event({"tool": "search_web", "status": "completed", "step_index": 1, "duration_seconds": 0.4})
    _pump_qt(0.10)

    tabs = cmd._search_bar.drawer_tabs
    tab_labels = [tabs.tabText(i) for i in range(tabs.count())]
    assert tab_labels == [
        "Summary",
        "Intent",
        "Agent Performance",
        "Terminal",
        "Context",
        "Neural Graph",
        "Tools",
    ]
    assert cmd._search_bar.tool_list.parent() is cmd._search_bar._tools_tab
    assert cmd._search_bar.response_view.parent() is cmd._search_bar._summary_tab

    # Must not pop up as floating top-level windows, and drawer stays hidden until hovered
    for cat in ("intent", "agent_performance", "terminal", "context", "neural_graph"):
        hud = coord.get_hud(cat, create=False)
        assert hud is not None
        assert not hud.isWindow()
    # CommandHud must not be shown as a floating window when searchbar tab host is active
    cmd_hud = coord.get_hud("command", create=False)
    assert cmd_hud is None or not cmd_hud.isVisible()
    assert not cmd._search_bar.output_drawer.isVisible()

    # Hovering reveals the tabbed summary panel
    cmd._on_hover_enter()
    _pump_qt(0.05)
    assert cmd._search_bar.output_drawer.isVisible()
    cmd._search_bar.focus_intel_hud_tab("neural_graph")
    assert tabs.tabText(tabs.currentIndex()) == "Neural Graph"

    coord.shutdown()
    ie.shutdown()
    cmd.close()
    _pump_qt(0.05)


def test_browser_hud_hover_raises_and_commander_stays_topmost(tmp_path, monkeypatch) -> None:
    from vision.ui.browser_window import BrowserWindow

    monkeypatch.setenv("VISION_SKIP_AUTO_CLI_PROBE", "1")
    store = StateStore(db_path=tmp_path / "browser_hover_topmost.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    cmd = CommanderWindow(ws, vm, bridge)
    ws.commander_window = cmd
    cmd.show()
    _pump_qt(0.05)

    cmd_raises: list[bool] = []
    orig_cmd_raise = cmd.raise_

    def _track_cmd_raise() -> None:
        cmd_raises.append(True)
        orig_cmd_raise()

    monkeypatch.setattr(cmd, "raise_", _track_cmd_raise)

    br = BrowserWindow(ws, viz_id="br-hover-1")
    br._is_pinned = False
    ws.attach_window(br, mode="floating")
    _pump_qt(0.05)
    assert len(cmd_raises) >= 1  # attach_window keeps CommanderWindow on top

    br_raises: list[bool] = []
    orig_br_raise = br.raise_

    def _track_br_raise() -> None:
        br_raises.append(True)
        orig_br_raise()

    monkeypatch.setattr(br, "raise_", _track_br_raise)

    before_cmd = len(cmd_raises)
    br._show_hover_controls()
    _pump_qt(0.05)
    assert br._is_hover_topmost is True
    assert len(br_raises) >= 1
    assert len(cmd_raises) > before_cmd  # CommanderWindow stays on top even when browser HUD hovers

    br._hide_hover_controls()
    _pump_qt(0.05)
    assert br._is_hover_topmost is False

    br.close()
    cmd.close()
    _pump_qt(0.05)


def test_new_search_from_searchbar_and_agent_closes_previous_huds(tmp_path, monkeypatch) -> None:
    from vision.app import _register_bridge_handlers
    from vision.core.agent_intelligence import AgentIntelligenceEngine
    from vision.core.event_bus import EventBus
    from vision.hud.hud_coordinator import HudCoordinator
    from vision.viz.web_server import LocalWebAssetServer

    monkeypatch.setenv("VISION_SKIP_AUTO_CLI_PROBE", "1")
    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()
    store = StateStore(db_path=tmp_path / "close_prev_huds.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    ws.web_assets_url = web_url
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, web_url)
    bridge = GuiCommandBridge()
    bus = EventBus()
    ie = AgentIntelligenceEngine(event_bus=bus)
    ws.agent_intelligence = ie

    store.save_agent_settings(
        AgentSettings(provider="gemini", api_key="test-key", auto_project_hud=True, auto_speak_reply=False)
    )
    ao = AgentOrchestrator(store=store, bridge=bridge, event_bus=bus, viz_manager=vm)
    ws.agent_orchestrator = ao

    coord = HudCoordinator(
        event_bus=bus,
        layout_engine=le,
        agent_orchestrator=ao,
        agent_intelligence=ie,
    )
    ws.hud_coordinator = coord
    _register_bridge_handlers(bridge, vm)

    cmd = CommanderWindow(ws, vm, bridge)
    ws.commander_window = cmd
    cmd.show()
    _pump_qt(0.05)

    # 1. Seed previous WebEngine HUDs, a floating native HUD, and an embedded tab HUD
    vm.create_or_replace(
        viz_type="information",
        title="Old HUD 1",
        payload={"summary": "Old data 1"},
        viz_id="old-hud-1",
    )
    vm.create_or_replace(
        viz_type="information",
        title="Old HUD 2",
        payload={"summary": "Old data 2"},
        viz_id="old-hud-2",
    )
    old_research = coord.get_hud("research", create=True)
    assert old_research is not None
    old_research.show()
    old_monitoring = coord.get_hud("monitoring", create=True)
    assert old_monitoring is not None
    old_monitoring.show()
    old_analytics = coord.get_hud("analytics", create=True)
    assert old_analytics is not None
    old_analytics.show()
    old_intent = coord.get_hud("intent", create=True)
    assert old_intent is not None
    assert len(vm._windows) == 2

    observed_during_thinking: list[tuple[int, bool]] = []
    observed_before_create: list[int] = []
    orig_create = vm.create_or_replace

    def _spy_create(*args, **kwargs):
        res = orig_create(*args, **kwargs)
        observed_before_create.append(len(vm._windows))
        return res

    monkeypatch.setattr(vm, "create_or_replace", _spy_create)

    def _fake_llm(_sys: str, user_q: str, _cfg: AgentSettings) -> str:
        # While the agent is thinking, previous HUDs must STILL be open!
        observed_during_thinking.append((len(vm._windows), coord.get_hud("monitoring", create=False) is old_monitoring))
        return json.dumps(
            {
                "title": "New Topic",
                "spoken_summary": "New answer.",
                "panels": [
                    {
                        "viz_type": "information",
                        "viz_id": "new-hud-1",
                        "title": "New HUD 1",
                        "zone": "center",
                        "content": {"summary": f"Result for {user_q}"},
                    },
                    {
                        "viz_type": "information",
                        "viz_id": "new-hud-2",
                        "title": "New HUD 2",
                        "zone": "right",
                        "content": {"summary": "Second panel in same response"},
                    },
                ],
            }
        )

    ao.set_llm_caller(_fake_llm)
    done: list[dict] = []
    ao.query_finished.connect(lambda _id, res: done.append(res))

    # Search from bottom search bar
    cmd.form7.lineEdit.setText("What is quantum computing?")
    cmd.ask_agent()
    # Immediately after ask_agent() (during thinking/intent), previous HUDs must NOT be closed yet
    assert "old-hud-1" in vm._windows
    assert "old-hud-2" in vm._windows
    assert coord.get_hud("monitoring", create=False) is old_monitoring

    deadline = time.monotonic() + 3.0
    while not done and time.monotonic() < deadline:
        _pump_qt(0.02)

    assert len(done) == 1
    assert observed_during_thinking == [(2, True)]  # still open while agent was thinking!
    assert observed_before_create == [1, 2]  # closed before 1st new HUD, then 2nd panel kept alongside 1st
    assert "old-hud-1" not in vm._windows
    assert "old-hud-2" not in vm._windows
    assert "new-hud-1" in vm._windows
    assert "new-hud-2" in vm._windows
    assert coord.get_hud("monitoring", create=False) is None  # old floating native HUD closed
    assert coord.get_hud("analytics", create=False) is not old_analytics  # previous analytics HUD was closed
    assert coord.get_hud("research", create=False) is not old_research  # previous research HUD was closed
    assert coord.get_hud("intent", create=False) is old_intent  # embedded tab preserved

    # 2. New MCP/external agent task via bridge keeps old HUDs during thinking, then closes right before new HUD shows
    observed_before_create.clear()
    bridge._handlers["intel.envelope"](
        {
            "task_id": "ext-task-2",
            "event_type": "intent",
            "payload": {
                "user_request": "Explain black holes",
                "interpreted_intent": "Explain black holes",
                "category": "factual",
            },
        }
    )
    # Still open right after intent (thinking phase)
    assert "new-hud-1" in vm._windows
    assert "new-hud-2" in vm._windows

    # As soon as the new task creates its 1st HUD, old HUDs close right before it; 2nd HUD stays alongside 1st
    bridge._handlers["viz.create"](
        {
            "viz_type": "information",
            "viz_id": "task2-hud-1",
            "title": "Task 2 HUD 1",
            "payload": {"summary": "Black holes"},
        }
    )
    assert "new-hud-1" not in vm._windows
    assert "new-hud-2" not in vm._windows
    assert "task2-hud-1" in vm._windows

    bridge._handlers["viz.create"](
        {
            "viz_type": "information",
            "viz_id": "task2-hud-2",
            "title": "Task 2 HUD 2",
            "payload": {"summary": "Event horizon"},
        }
    )
    assert "task2-hud-1" in vm._windows
    assert "task2-hud-2" in vm._windows

    # Revision on the SAME task_id must NOT close HUDs created during that task
    bridge._handlers["intel.envelope"](
        {
            "task_id": "ext-task-2",
            "event_type": "intent",
            "payload": {
                "user_request": "Explain black holes",
                "interpreted_intent": "Revised intent",
                "category": "research",
            },
        }
    )
    bridge._handlers["viz.create"](
        {
            "viz_type": "information",
            "viz_id": "task2-hud-3",
            "title": "Task 2 HUD 3",
            "payload": {"summary": "Hawking radiation"},
        }
    )
    assert "task2-hud-1" in vm._windows
    assert "task2-hud-2" in vm._windows
    assert "task2-hud-3" in vm._windows

    # 3. Direct web search from bottom search bar also closes previous HUDs
    cmd.form7.lineEdit.setText("python docs")
    cmd.search()
    assert len(vm._windows) == 0

    vm.close_visualization(close_all=True)
    coord.shutdown()
    ie.shutdown()
    cmd.close()
    web_server.stop()
    _pump_qt(0.05)
