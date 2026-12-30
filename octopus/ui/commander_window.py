"""Redesigned floating Commander HUD bar using clean Qt Layouts in Obsidian Neural style."""

from __future__ import annotations

import os
import subprocess
import sys
from threading import Thread
from types import SimpleNamespace
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QSize, QStringListModel, Qt, Slot
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCompleter,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMenuBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from octopus.config import IMAGES_DIR, ROOT_DIR, SCREENSHOTS_DIR
from octopus.ui.about_window import AboutWindow
from octopus.ui.browser_window import BrowserWindow
from octopus.ui.history_window import HistoryWindow
from octopus.ui.icons import make_hud_icon
from octopus.ui.notes_window import NotesWindow
from octopus.ui.widgets.bottom_searchbar import BottomSearchBarWidget

if TYPE_CHECKING:
    from octopus.bridge.qt_bridge import GuiCommandBridge
    from octopus.core.viz_manager import VisualizationManager
    from octopus.core.workspace_manager import WorkspaceManager


def create_pdf_from_images() -> None:
    """Compile captured screenshots into screenshots/omni_docs.pdf."""
    from PIL import Image
    from reportlab.pdfgen import canvas

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    output_pdf = str(SCREENSHOTS_DIR / "omni_docs.pdf")
    aspect_ratio = 16 / 9
    page_width = 800
    page_height = page_width / aspect_ratio
    c = canvas.Canvas(output_pdf, pagesize=(page_width, page_height))

    image_files = sorted(
        f for f in os.listdir(SCREENSHOTS_DIR) if f.endswith(".jpg") or f.endswith(".png")
    )
    for image_file in image_files:
        image_path = str(SCREENSHOTS_DIR / image_file)
        img = Image.open(image_path)
        img_width, img_height = img.size
        img_aspect_ratio = img_width / img_height
        if img_aspect_ratio > aspect_ratio:
            draw_w = page_width
            draw_h = page_width / img_aspect_ratio
        else:
            draw_h = page_height
            draw_w = page_height * img_aspect_ratio
        x_offset = (page_width - draw_w) / 2
        c.drawImage(image_path, x_offset, 0, draw_w, draw_h)
        c.showPage()
    c.save()
    print(f"PDF created successfully: {output_pdf}")


class CommanderWindow(QMainWindow):
    """Floating bottom-center Obsidian Neural HUD dock for multi-search and agent control."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        viz_manager: VisualizationManager,
        bridge: GuiCommandBridge,
        restore_last_urls: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.viz_manager = viz_manager
        self.bridge = bridge

        self.setWindowOpacity(0.92)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        )
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setStyleSheet(
            "QMainWindow { background-color: rgba(4, 16, 26, 238); border: 1px solid rgba(0, 229, 255, 0.58); border-radius: 12px; }"
        )

        self._build_ui()

        self.model = QStringListModel()
        self.completer = QCompleter(self.model)
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._search_edit.setCompleter(self.completer)
        self.completer.popup().setStyleSheet(
            """
            QListView {
                background-color: #071622;
                color: #00FFD1;
                border: 1px solid #00E5FF;
                font-family: "Cascadia Mono", Consolas, monospace;
            }
            QListView::item { padding: 5px 8px; }
            QListView::item:selected {
                background-color: #0B1E2E;
                color: #00E5FF;
            }
            """
        )

        self.bridge.voice_text_ready.connect(self._on_voice_text)
        self.bridge.explore_urls_ready.connect(self._on_explore_urls)
        self.viz_manager.visualizations_changed.connect(self._refresh_viz_menu)
        self.bridge.mcp_status_changed.connect(self._on_mcp_status_changed)

        self._active_req_id: str | None = None
        self._perf_hud = None
        self._agy_auth = None
        self._agy_models = None
        self._agy_controller = None
        self._init_antigravity_bindings()

        self.snap1 = 0
        self.txt3 = ""
        self.min1 = False
        self.border = True

        self.installEventFilter(self)
        self.adjust_window_size()

        if restore_last_urls:
            self.lastsaved()

        self._cleanup_intro()
        self.refresher()
        self._refresh_viz_menu()
        self.refresh_antigravity_state()

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setStyleSheet("background-color: #061019;")
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 4, 8, 6)
        root.setSpacing(4)

        # Row 1: Properly spaced MenuBar
        self._menubar = QMenuBar(central)
        self._menubar.setStyleSheet(
            """
            QMenuBar {
                background-color: #071622;
                color: #83BFCB;
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 10.5px;
                spacing: 6px;
                border: none;
            }
            QMenuBar::item {
                padding: 3px 8px;
                background: transparent;
                border-radius: 4px;
            }
            QMenuBar::item:selected {
                background-color: #0B1E2E;
                color: #00E5FF;
            }
            QMenu {
                background-color: #071622;
                color: #E8FCFF;
                border: 1px solid #13475E;
            }
            QMenu::item:selected {
                background-color: #0B1E2E;
                color: #00FFD1;
            }
            """
        )

        # Build menus preserving all actions
        m_file = self._menubar.addMenu("File")
        self._act_new_browser = m_file.addAction("New Browser (Ctrl+Shift+N)", self.maker)
        self._act_exit = m_file.addAction("Save and Exit (Ctrl+Q)", self.exit)

        m_restore = self._menubar.addMenu("Restore")
        m_restore.addAction("Last Saved (Ctrl+R)", self.lastsaved)
        m_restore.addAction("Reset URLs (Ctrl+D)", self.defaulter)
        m_restore.addAction("Clear Cache/History", self.clear_mem)

        m_edit = self._menubar.addMenu("Edit")
        m_edit.addAction("Google Explore (Ctrl+Return)", self.google_connector)
        m_edit.addAction("Search Without GPT", self.search)

        m_win = self._menubar.addMenu("Window")
        self._act_min = m_win.addAction("Minimize (Ctrl+M)", self.minimiser)
        m_win.addAction("Hide Commander (Ctrl+H)", self.showMinimized)
        self._act_borders = m_win.addAction("Hide Borders (Ctrl+B)", self.hide_border)
        m_win.addAction("Tile Grid", lambda: self.viz_manager.arrange_workspace("grid"))
        m_win.addAction("Focus Left", lambda: self.viz_manager.arrange_workspace("focus_left"))
        m_win.addAction("Columns", lambda: self.viz_manager.arrange_workspace("columns"))

        m_research = self._menubar.addMenu("Research")
        m_research.addAction("Notes Maker (Ctrl+N)", self.notes_maker)
        m_research.addAction("Take Screenshot (Shift+S)", self.taker)
        m_research.addAction("Open Screenshots (Ctrl+O)", self.opener)
        m_research.addAction("Screenshots To PDF", create_pdf_from_images)

        m_tools = self._menubar.addMenu("Plugins")
        m_tools.addAction("PyTester (Ctrl+P)", self.tester)

        m_hist = self._menubar.addMenu("History")
        m_hist.addAction("Open History (Shift+H)", self.history_view)
        m_hist.addAction("Bookmarks (Shift+B)", self.history_view)

        self._agent_menu = self._menubar.addMenu("Agent")
        self._mcp_info_action = QAction(f"MCP: {self.workspace.mcp_url}", self._agent_menu)
        self._mcp_info_action.setEnabled(False)
        self._agent_menu.addAction(self._mcp_info_action)
        self._viz_submenu = QMenu("Active Visualizations (0)", self._agent_menu)
        self._agent_menu.addMenu(self._viz_submenu)
        self._agent_menu.addAction(
            "Close All Visualizations",
            lambda: self.viz_manager.close_visualization(close_all=True),
        )
        self._agent_menu.addAction("Open Control Console", self._show_console)
        self._agent_menu.addAction("Open Performance Profiler HUD", self._show_perf_hud)
        self._agent_menu.addAction("Cancel Active Request", self._cancel_active_request)
        self._agent_menu.addSeparator()
        self._agent_menu.addAction("Toggle Voice Mute", self._toggle_voice_mute)
        self._agent_menu.addAction("Stop Speaking", self._stop_voice)

        m_about = self._menubar.addMenu("About")
        m_about.addAction("Info", self.abouts)

        root.addWidget(self._menubar)

        # Row 2+: Unified Antigravity-aware bottom search bar
        self._search_bar = BottomSearchBarWidget(
            on_mic=self.listener,
            on_search=self.search,
            on_explore=self.google_connector,
            on_tile=lambda: self.viz_manager.arrange_workspace("grid"),
            on_console=self._show_console,
            on_stop_voice=self._stop_voice,
            on_minimize=self.minimiser,
            parent=central,
        )
        self._badge = self._search_bar.badge_label
        self._search_edit = self._search_bar.search_edit
        self._search_edit.textChanged.connect(self.adjust_window_size)
        self._search_bar.ask_requested.connect(self.ask_agent)
        self._search_bar.provider_changed.connect(self._on_provider_selected)
        self._search_bar.model_changed.connect(self._on_model_selected)
        self._search_bar.connect_requested.connect(self._on_connect_antigravity)
        self._search_bar.disconnect_requested.connect(self._on_disconnect_antigravity)
        self._search_bar.refresh_requested.connect(self._on_refresh_antigravity)
        self._search_bar.cancel_requested.connect(self._cancel_active_request)
        self._search_bar.new_session_requested.connect(self._on_new_antigravity_session)
        self._search_bar.layout_size_changed.connect(self.adjust_window_size)

        root.addWidget(self._search_bar)
        self.setCentralWidget(central)

        # Compatibility shim for callers referencing .form7
        self.form7 = SimpleNamespace(
            lineEdit=self._search_edit,
            menubar=self._menubar,
            actionHide_minimise=self._act_min,
            actionHide_Borders=self._act_borders,
        )

    def _init_antigravity_bindings(self) -> None:
        ao = self.workspace.agent_orchestrator
        if ao is not None:
            ao.query_started.connect(self._on_agent_started)
            ao.query_intent_ready.connect(self._on_agent_intent)
            ao.query_status_changed.connect(self._on_agent_status)
            ao.partial_text_received.connect(self._on_agent_partial_text)
            ao.tool_activity_received.connect(self._on_agent_tool_activity)
            ao.query_finished.connect(self._on_agent_done)
            ao.query_failed.connect(self._on_agent_failed)
            ao.query_cancelled.connect(self._on_agent_cancelled)
            ao.settings_changed.connect(self._on_agent_settings_changed)
            self._agy_auth = ao.antigravity_auth
            self._agy_models = ao.antigravity_models
            self._agy_controller = ao.antigravity_controller
        else:
            from octopus.providers.antigravity import (
                AntigravityAuthManager,
                AntigravityCliManager,
                AntigravityModelManager,
            )

            cli = self.workspace.antigravity_cli or AntigravityCliManager()
            self._agy_auth = self.workspace.antigravity_auth or AntigravityAuthManager(cli, parent=self)
            self._agy_models = self.workspace.antigravity_models or AntigravityModelManager(cli, parent=self)
            self._agy_controller = self.workspace.antigravity_controller

        if self._agy_auth is not None:
            self._agy_auth.auth_status_changed.connect(self._on_agy_auth_changed)
            self._agy_auth.login_started.connect(self._on_agy_login_started)
            self._agy_auth.login_finished.connect(self._on_agy_login_finished)
            self._agy_auth.logout_finished.connect(self._on_agy_logout_finished)
        if self._agy_models is not None:
            self._agy_models.models_updated.connect(self._on_agy_models_updated)
        if self._agy_controller is not None:
            self._agy_controller.conversation_updated.connect(self._on_agy_conversation_updated)

    def refresh_antigravity_state(self, *, force_cli_probe: bool = False) -> None:
        settings = self.workspace.agent_orchestrator.settings if self.workspace.agent_orchestrator is not None else self.workspace.agent_settings
        self._search_bar.set_provider(settings.provider)
        if self._agy_models is not None:
            chosen = self._search_bar.set_models(
                self._agy_models.models,
                settings.antigravity_model or settings.model,
            )
            if self._agy_controller is not None and chosen:
                self._agy_controller.set_selected_model(chosen)
        if self._agy_auth is not None:
            self._search_bar.set_auth_status(self._agy_auth.current_status)
        if self._agy_controller is not None:
            self._search_bar.set_conversation_id(self._agy_controller.conversation_id)

        if os.environ.get("OCTOPUS_SKIP_AUTO_CLI_PROBE") == "1" and not force_cli_probe:
            return
        if force_cli_probe or (self._agy_auth is not None and not self._agy_auth.current_status.executable_path):
            if self._agy_auth is not None:
                self._agy_auth.refresh_status_async()
        if force_cli_probe or (self._agy_models is not None and not self._agy_models.discovered_from_cli):
            if self._agy_models is not None:
                self._agy_models.discover_async()

    def _on_provider_selected(self, provider: str) -> None:
        ao = self.workspace.agent_orchestrator
        cur = ao.settings if ao is not None else self.workspace.agent_settings
        updated = cur.model_copy(update={"provider": provider})
        self.workspace.agent_settings = updated
        if ao is not None:
            ao.apply_settings(updated, persist=True)
        else:
            self.workspace.store.save_agent_settings(updated)

    def _on_model_selected(self, model_id: str) -> None:
        ao = self.workspace.agent_orchestrator
        cur = ao.settings if ao is not None else self.workspace.agent_settings
        updated = cur.model_copy(update={"antigravity_model": model_id})
        self.workspace.agent_settings = updated
        if self._agy_controller is not None:
            self._agy_controller.set_selected_model(model_id)
        if ao is not None:
            ao.apply_settings(updated, persist=True)
        else:
            self.workspace.store.save_agent_settings(updated)

    def _on_connect_antigravity(self) -> None:
        if self._agy_auth is not None:
            self._agy_auth.login_async()

    def _on_disconnect_antigravity(self) -> None:
        if self._agy_auth is not None:
            self._agy_auth.logout_async()

    def _on_refresh_antigravity(self) -> None:
        self.refresh_antigravity_state(force_cli_probe=True)

    def _on_new_antigravity_session(self) -> None:
        if self._agy_controller is not None:
            self._agy_controller.reset_conversation()
        ao = self.workspace.agent_orchestrator
        cur = ao.settings if ao is not None else self.workspace.agent_settings
        updated = cur.model_copy(update={"antigravity_conversation_id": ""})
        self.workspace.agent_settings = updated
        if ao is not None:
            ao.apply_settings(updated, persist=True)
        else:
            self.workspace.store.save_agent_settings(updated)
        self._search_bar.set_conversation_id("")
        self._search_bar.set_execution_state("Ready", busy=False)

    @Slot(object)
    def _on_agy_auth_changed(self, status) -> None:
        self._search_bar.set_auth_status(status)
        self.adjust_window_size()

    @Slot()
    def _on_agy_login_started(self) -> None:
        self._search_bar.set_auth_busy(True, "Opening browser sign-in...")

    @Slot(bool, str)
    def _on_agy_login_finished(self, ok: bool, message: str) -> None:
        self._search_bar.set_auth_busy(False)
        if self._agy_auth is not None:
            self._search_bar.set_auth_status(self._agy_auth.current_status)
        if not ok and message:
            self._search_bar.show_error(message)
        elif ok and self._agy_models is not None:
            self._agy_models.discover_async()

    @Slot(bool, str)
    def _on_agy_logout_finished(self, ok: bool, message: str) -> None:
        self._search_bar.set_auth_busy(False)
        if self._agy_auth is not None:
            self._search_bar.set_auth_status(self._agy_auth.current_status)
        if not ok and message:
            self._search_bar.show_error(message)

    @Slot(list, bool, str)
    def _on_agy_models_updated(self, models: list, _from_cli: bool, notice: str) -> None:
        ao = self.workspace.agent_orchestrator
        cur = ao.settings if ao is not None else self.workspace.agent_settings
        preferred = cur.antigravity_model or cur.model
        chosen = self._search_bar.set_models(models, preferred)
        if chosen and chosen != cur.antigravity_model and cur.provider == "antigravity":
            updated = cur.model_copy(update={"antigravity_model": chosen})
            self.workspace.agent_settings = updated
            if ao is not None:
                ao.apply_settings(updated, persist=True)
        if notice and cur.provider == "antigravity" and "unavailable" in notice.lower():
            self._search_bar.show_error(notice)

    @Slot(str)
    def _on_agy_conversation_updated(self, conversation_id: str) -> None:
        self._search_bar.set_conversation_id(conversation_id)

    @Slot(object)
    def _on_agent_settings_changed(self, settings) -> None:
        self._search_bar.set_provider(settings.provider)
        if self._agy_models is not None:
            self._search_bar.set_models(
                self._agy_models.models,
                settings.antigravity_model or settings.model,
            )
        self._search_bar.set_conversation_id(settings.antigravity_conversation_id)

    def _toggle_voice_mute(self) -> None:
        vc = self.workspace.voice_controller
        if vc is not None:
            vc.set_muted(not vc.settings.muted)

    def _stop_voice(self) -> None:
        vc = self.workspace.voice_controller
        if vc is not None:
            vc.stop_speaking()

    def _show_console(self) -> None:
        console = self.workspace.ensure_console_window()
        if console is not None:
            console.showNormal()
            console.raise_()
            console.activateWindow()

    def ask_agent(self) -> None:
        """Send the searchbar prompt to the J.A.R.V.I.S. AgentOrchestrator."""
        if getattr(self._search_bar, "_busy", False):
            return
        query = self._search_edit.text().strip()
        if query.lower() == "close":
            QApplication.exit()
            return
        if not query:
            self._search_edit.setPlaceholderText("Ask J.A.R.V.I.S. anything or search workspace (Enter)...")
            return
        ao = self.workspace.agent_orchestrator
        if ao is not None:
            ao.ask(query, source="commander")
            self.refresher()
        else:
            self.search()

    def _show_perf_hud(self) -> None:
        if self._perf_hud is None and self.workspace.performance_manager is not None:
            from octopus.monitoring.performance_profiler import PerformanceProfilerHud

            self._perf_hud = PerformanceProfilerHud(self.workspace.performance_manager)
        if self._perf_hud is not None:
            self._perf_hud.show()
            self._perf_hud.raise_()

    def _cancel_active_request(self) -> None:
        if self._active_req_id and self.workspace.agent_orchestrator is not None:
            self.workspace.agent_orchestrator.cancel(self._active_req_id)

    @Slot(str, str)
    def _on_agent_started(self, req_id: str, query: str) -> None:
        self._active_req_id = req_id
        self._badge.setText("◈ PROCESSING...")
        self._badge.setStyleSheet(
            "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )
        ao = self.workspace.agent_orchestrator
        if ao is not None and ao.settings.provider == "antigravity":
            model_id = self._search_bar.selected_model_id() or ao.settings.antigravity_model
            self._search_bar.begin_stream(req_id, query, model_id=model_id)
        else:
            self._search_bar.set_execution_state("Thinking", busy=True)

    @Slot(str, dict)
    def _on_agent_intent(self, _req_id: str, intent: dict) -> None:
        cat = str(intent.get("category") or "agent").upper()
        self._badge.setText(f"◈ {cat[:11]}")
        self._badge.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )

    @Slot(str, str, str)
    def _on_agent_status(self, req_id: str, status_msg: str, stage: str) -> None:
        if req_id != self._active_req_id:
            return
        if stage == "thinking":
            self._search_bar.set_execution_state("Thinking", busy=True)
        elif stage in {"tool", "tool_error"}:
            self._search_bar.set_execution_state("Executing Tools", busy=True)
        elif status_msg.startswith("Executing Tools"):
            self._search_bar.set_execution_state("Executing Tools", busy=True)

    @Slot(str, str, str)
    def _on_agent_partial_text(self, req_id: str, _chunk: str, accumulated: str) -> None:
        if req_id != self._active_req_id:
            return
        self._search_bar.append_stream_text(accumulated)

    @Slot(str, dict)
    def _on_agent_tool_activity(self, req_id: str, ev: dict) -> None:
        if req_id != self._active_req_id:
            return
        self._search_bar.add_tool_event(ev)

    @Slot(str, dict)
    def _on_agent_done(self, req_id: str, res: dict) -> None:
        self._badge.setText("◈ J.A.R.V.I.S.")
        self._badge.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )
        if req_id == self._active_req_id:
            self._active_req_id = None
            final_txt = str(res.get("spoken_summary") or "")
            self._search_bar.finish_stream(final_txt)

    @Slot(str, str)
    def _on_agent_failed(self, req_id: str, err: str) -> None:
        self._badge.setText("◈ ERROR")
        self._badge.setStyleSheet(
            "color: #FF5263; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )
        if req_id == self._active_req_id:
            self._active_req_id = None
            self._search_bar.fail_stream(err)

    @Slot(str)
    def _on_agent_cancelled(self, req_id: str) -> None:
        self._badge.setText("◈ J.A.R.V.I.S.")
        self._badge.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )
        if req_id == self._active_req_id:
            self._active_req_id = None
            self._search_bar.cancel_stream()

    def _cleanup_intro(self) -> None:
        if self.workspace.intro_window is not None:
            self.workspace.intro_window.close()
            self.workspace.intro_window.deleteLater()
            self.workspace.intro_window = None

    def _on_mcp_status_changed(self, running: bool, info: str) -> None:
        label = f"MCP ON ({info})" if running else f"MCP OFF ({info})"
        self._mcp_info_action.setText(label)

    def _refresh_viz_menu(self) -> None:
        records = self.viz_manager.list_records()
        self._viz_submenu.setTitle(f"Active Visualizations ({len(records)})")
        self._viz_submenu.clear()
        if not records:
            empty = QAction("(None active)", self._viz_submenu)
            empty.setEnabled(False)
            self._viz_submenu.addAction(empty)
            return
        for rec in records:
            act = QAction(
                f"{rec.title} [{rec.viz_type} · #{rec.viz_id} v{rec.version}]",
                self._viz_submenu,
            )
            vid = rec.viz_id
            act.triggered.connect(
                lambda _chk=False, v=vid: self.viz_manager.focus_visualization(v)
            )
            self._viz_submenu.addAction(act)

    def clear_mem(self) -> None:
        for obx in self.workspace.primary_browsers:
            obx.form_designer.webEngineView_5.page().profile().clearHttpCache()
            obx.form_designer.webEngineView_5.page().profile().cookieStore().deleteAllCookies()
            obx.form_designer.webEngineView_5.page().history().clear()

    def refresher(self) -> None:
        suggestions = self.workspace.store.get_search_history()
        self.model.setStringList([str(s) for s in suggestions])

    def listener(self) -> None:
        if self.workspace.voice_controller is not None:
            self.workspace.voice_controller.pause_for_microphone()
            self.workspace.voice_controller.set_app_state("LISTENING", "Listening for voice input")
        self._search_edit.setText("Say something...")
        Thread(target=self._recognize_speech_worker, daemon=True).start()

    def _recognize_speech_worker(self) -> None:
        import speech_recognition as sr

        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                audio = recognizer.listen(source)
                speech = recognizer.recognize_google(audio)
        except sr.WaitTimeoutError:
            speech = "Timeout: No speech detected."
        except sr.UnknownValueError:
            speech = "Sorry, I couldn't understand your speech."
        except Exception as exc:
            speech = f"Speech error: {exc}"
        self.bridge.voice_text_ready.emit(speech)

    @Slot(str)
    def _on_voice_text(self, text: str) -> None:
        self._search_edit.setText(text)

    def hide_border(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            if self.border
            else Qt.WindowType.Window
        )
        for obj in self.workspace.primary_browsers + self.workspace.extra_browsers:
            obj.setWindowFlags(flags)
            obj.show()
        if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
            self.workspace.chatgpt_window.setWindowFlags(flags)
            self.workspace.chatgpt_window.show()
        self._act_borders.setText("Show Borders (Ctrl+B)" if self.border else "Hide Borders (Ctrl+B)")
        self.border = not self.border

    def adjust_window_size(self) -> None:
        avail = QApplication.primaryScreen().availableGeometry() if QApplication.primaryScreen() else None
        max_w = (avail.width() - 40) if avail else 1360
        max_h = int(avail.height() * 0.60) if avail else 540
        text_width = (
            self._search_edit.fontMetrics().boundingRect(self._search_edit.text()).width() + 740
        )
        new_width = min(max_w, max(980, text_width))
        hint_h = self.centralWidget().sizeHint().height() if self.centralWidget() is not None else 112
        new_height = min(max_h, max(108, hint_h + 6))
        if abs(new_width - self.width()) < 16 and abs(new_height - self.height()) < 4:
            return
        self.setFixedSize(new_width, new_height)
        self.center_window()

    def center_window(self) -> None:
        if QApplication.primaryScreen() is None:
            return
        avail = QApplication.primaryScreen().availableGeometry()
        x = avail.x() + (avail.width() - self.width()) // 2
        y = avail.y() + avail.height() - self.height() - 8
        self.move(x, y)

    def eventFilter(self, source, event) -> bool:
        et = event.type()
        if et in (QEvent.Type.Enter, QEvent.Type.HoverEnter):
            if self.windowOpacity() < 0.96:
                self.setWindowOpacity(0.98)
        elif et == QEvent.Type.Leave:
            if self.windowOpacity() > 0.75:
                self.setWindowOpacity(0.72)
        return super().eventFilter(source, event)

    def tester(self) -> None:
        subprocess.Popen([sys.executable, str(ROOT_DIR / "tester.py")], cwd=str(ROOT_DIR))

    def notes_maker(self) -> None:
        self.workspace.notes_window = NotesWindow()
        self.workspace.notes_window.show()

    def organiser(self) -> None:
        self.viz_manager.arrange_workspace("grid")

    def history_view(self) -> None:
        self.workspace.history_window = HistoryWindow(self.workspace)
        self.workspace.history_window.show()

    def minimiser(self) -> None:
        if self.workspace.window_mode == "docked" and self.workspace.mdi_host is not None:
            if not self.min1:
                self.workspace.mdi_host.hide()
                self.min1 = True
            else:
                self.workspace.mdi_host.show()
                self.min1 = False
            return

        hide = not self.min1
        if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
            self.workspace.chatgpt_window.hide() if hide else self.workspace.chatgpt_window.show()
        for obj in self.workspace.primary_browsers + self.workspace.extra_browsers:
            obj.hide() if hide else obj.show()
        self.viz_manager.minimize_all(hide)
        self._act_min.setText("Maximize (Ctrl+M)" if hide else "Minimize (Ctrl+M)")
        self.min1 = hide

    def maker(self) -> None:
        browser = BrowserWindow(self.workspace)
        browser.configure_runtime_mode(allow_close=True)
        self.workspace.extra_browsers.append(browser)
        browser.show()
        self.viz_manager.arrange_workspace("grid")

    def abouts(self) -> None:
        self.workspace.about_window = AboutWindow()
        self.workspace.about_window.show()

    def defaulter(self) -> None:
        for obj, url in zip(self.workspace.primary_browsers, self.workspace.url_templates):
            obj.navigate_to(url)

    def opener(self) -> None:
        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(SCREENSHOTS_DIR))

    def taker(self) -> None:
        from pyautogui import screenshot as capture_screen

        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        txt2 = self._search_edit.text().strip() or "capture"
        if txt2 == self.txt3:
            self.snap1 += 1
            txt2 = f"{txt2}_{self.snap1}"
        else:
            self.txt3 = txt2
            self.snap1 = 0
        capture_screen().save(str(SCREENSHOTS_DIR / f"{txt2}.jpg"))

    def lastsaved(self) -> None:
        urls = self.workspace.store.load_last_urls()
        for obj, url in zip(self.workspace.primary_browsers, urls):
            obj.navigate_to(url)

    def exit(self) -> None:
        self.save()
        QApplication.exit()

    def save(self) -> None:
        urls = [obj.current_url() for obj in self.workspace.primary_browsers]
        if urls:
            self.workspace.store.save_last_urls(urls)

    def search(self) -> None:
        from urllib.parse import quote_plus

        query = self._search_edit.text()
        if query.lower() == "close":
            QApplication.exit()
            return
        if not query.strip():
            self._search_edit.setPlaceholderText("Broadcast search across workspace or Enter...")
            return

        encoded_query = quote_plus(query.strip())
        for obj, tpl in zip(self.workspace.primary_browsers, self.workspace.url_templates):
            link_new = tpl.replace("{query}", encoded_query)
            if not obj.is_frozen():
                obj.navigate_to(link_new)
                obj.show()
                obj.raise_()

        for extra in self.workspace.extra_browsers:
            tpl = extra.form_designer.lineEdit.text()
            if tpl and not extra.is_frozen():
                extra.navigate_to(tpl.replace("{query}", encoded_query))
                extra.show()
                extra.raise_()

        if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
            self.workspace.chatgpt_window.showNormal()
            self.workspace.chatgpt_window.send_prompt(query)

        self._act_min.setText("Minimize (Ctrl+M)")
        self.min1 = False

        self.workspace.store.add_search_query(query, mode="multi_search")
        self.refresher()
        if self.workspace.voice_controller is not None:
            pane_count = len(self.workspace.primary_browsers) + len(self.workspace.extra_browsers)
            self.workspace.voice_controller.on_ui_search_started(
                query, mode="multi_search", pane_count=pane_count
            )

    def google_connector(self) -> None:
        query = self._search_edit.text().strip()
        if not query:
            return
        limit = max(1, len(self.workspace.primary_browsers) + len(self.workspace.extra_browsers))
        if self.workspace.voice_controller is not None:
            self.workspace.voice_controller.on_ui_search_started(
                query, mode="google_explore", pane_count=limit
            )
        self._last_explore_query = query
        self._explore_pending = True

        def _worker() -> None:
            from googlesearch import search as google_search

            try:
                results = list(google_search(query, num_results=30))[:limit]
            except TypeError:
                results = list(google_search(query, 30))[:limit]
            except Exception as exc:
                print(f"Google Explore error: {exc}")
                results = []
            self.bridge.explore_urls_ready.emit(results)

        Thread(target=_worker, daemon=True).start()
        if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
            self.workspace.chatgpt_window.send_prompt(query)
        self.workspace.store.add_search_query(query, mode="google_explore")
        self.refresher()

    @Slot(list)
    def _on_explore_urls(self, urls: list[str]) -> None:
        all_browsers = self.workspace.primary_browsers + self.workspace.extra_browsers
        for browser, url in zip(all_browsers, urls):
            if not browser.is_frozen():
                browser.navigate_to(url)
                browser.raise_()
        if getattr(self, "_explore_pending", False) and self.workspace.voice_controller is not None:
            self._explore_pending = False
            self.workspace.voice_controller.on_ui_search_completed(
                getattr(self, "_last_explore_query", ""),
                result_count=len(urls),
            )

    def closeEvent(self, event) -> None:
        ao = self.workspace.agent_orchestrator
        if ao is not None:
            for sig, slot in (
                (ao.query_started, self._on_agent_started),
                (ao.query_intent_ready, self._on_agent_intent),
                (ao.query_status_changed, self._on_agent_status),
                (ao.partial_text_received, self._on_agent_partial_text),
                (ao.tool_activity_received, self._on_agent_tool_activity),
                (ao.query_finished, self._on_agent_done),
                (ao.query_failed, self._on_agent_failed),
                (ao.query_cancelled, self._on_agent_cancelled),
                (ao.settings_changed, self._on_agent_settings_changed),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
        if self._agy_auth is not None:
            for sig, slot in (
                (self._agy_auth.auth_status_changed, self._on_agy_auth_changed),
                (self._agy_auth.login_started, self._on_agy_login_started),
                (self._agy_auth.login_finished, self._on_agy_login_finished),
                (self._agy_auth.logout_finished, self._on_agy_logout_finished),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
        if self._agy_models is not None:
            try:
                self._agy_models.models_updated.disconnect(self._on_agy_models_updated)
            except Exception:
                pass
        if self._agy_controller is not None:
            try:
                self._agy_controller.conversation_updated.disconnect(self._on_agy_conversation_updated)
            except Exception:
                pass
        self.workspace.commander_window = None
        self.deleteLater()
        super().closeEvent(event)
