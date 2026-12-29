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
        if self.workspace.agent_orchestrator is not None:
            ao = self.workspace.agent_orchestrator
            ao.query_started.connect(self._on_agent_started)
            ao.query_intent_ready.connect(self._on_agent_intent)
            ao.query_finished.connect(self._on_agent_done)
            ao.query_failed.connect(self._on_agent_failed)
            ao.query_cancelled.connect(self._on_agent_cancelled)
        self._active_req_id: str | None = None
        self._perf_hud = None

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

        # Row 2: Search input + crisp HUD control buttons
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self._badge = QLabel("◈ J.A.R.V.I.S.", central)
        self._badge.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )
        row.addWidget(self._badge)

        self._search_edit = QLineEdit(central)
        self._search_edit.setPlaceholderText("Ask J.A.R.V.I.S. anything or search workspace (Enter)...")
        self._search_edit.setStyleSheet(
            """
            QLineEdit {
                background-color: #061019;
                color: #00FFD1;
                border: 1px solid #13475E;
                border-radius: 7px;
                padding: 6px 10px;
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 12.5px;
            }
            QLineEdit:focus { border: 1px solid #00E5FF; }
            """
        )
        self._search_edit.returnPressed.connect(self.ask_agent)
        self._search_edit.textChanged.connect(self.adjust_window_size)
        row.addWidget(self._search_edit, 1)

        btn_css = (
            "QPushButton { background-color: rgba(11, 30, 46, 210); color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 8px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(0, 229, 255, 0.18); border-color: #00FFD1; }"
            "QPushButton:pressed { background-color: rgba(0, 255, 209, 0.25); }"
        )
        ask_btn_css = (
            "QPushButton { background-color: rgba(0, 229, 255, 0.20); color: #00FFD1; border: 1px solid #00E5FF; "
            "border-radius: 8px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(0, 255, 209, 0.28); border-color: #E8FCFF; }"
            "QPushButton:pressed { background-color: rgba(0, 255, 209, 0.36); }"
        )

        def _icon_btn(icon_kind: str, tip: str, slot, *, primary: bool = False, color: str = "#00E5FF") -> QPushButton:
            b = QPushButton(central)
            b.setFixedSize(34, 34)
            b.setIcon(make_hud_icon(icon_kind, color=color, size=18))
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tip)
            b.setStyleSheet(ask_btn_css if primary else btn_css)
            b.clicked.connect(slot)
            return b

        row.addWidget(_icon_btn("spark", "Ask J.A.R.V.I.S. Agent (Enter)", self.ask_agent, primary=True, color="#00FFD1"))
        row.addWidget(_icon_btn("mic", "Voice Input (Microphone)", self.listener, color="#00E5FF"))
        row.addWidget(_icon_btn("globe", "Web Multi-Search across browsers", self.search, color="#00E5FF"))
        row.addWidget(_icon_btn("compass", "Google Explore across panes", self.google_connector, color="#00E5FF"))
        row.addWidget(_icon_btn("grid", "Tile all windows to screen", lambda: self.viz_manager.arrange_workspace("grid"), color="#00E5FF"))
        row.addWidget(_icon_btn("console", "Open Control Console", self._show_console, color="#00FFD1"))
        row.addWidget(_icon_btn("mute", "Silence active J.A.R.V.I.S. voice", self._stop_voice, color="#FF9D35"))
        row.addWidget(_icon_btn("hide", "Hide / Restore HUDs (Ctrl+M)", self.minimiser, color="#83BFCB"))

        root.addLayout(row)
        self.setCentralWidget(central)

        # Compatibility shim for callers referencing .form7
        self.form7 = SimpleNamespace(
            lineEdit=self._search_edit,
            menubar=self._menubar,
            actionHide_minimise=self._act_min,
            actionHide_Borders=self._act_borders,
        )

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
    def _on_agent_started(self, req_id: str, _query: str) -> None:
        self._active_req_id = req_id
        self._badge.setText("◈ PROCESSING...")
        self._badge.setStyleSheet(
            "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )

    @Slot(str, dict)
    def _on_agent_intent(self, _req_id: str, intent: dict) -> None:
        cat = str(intent.get("category") or "agent").upper()
        self._badge.setText(f"◈ {cat[:11]}")
        self._badge.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )

    @Slot(str, dict)
    def _on_agent_done(self, _req_id: str, _res: dict) -> None:
        self._badge.setText("◈ J.A.R.V.I.S.")
        self._badge.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )

    @Slot(str, str)
    def _on_agent_failed(self, _req_id: str, _err: str) -> None:
        self._badge.setText("◈ ERROR")
        self._badge.setStyleSheet(
            "color: #FF5263; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )

    @Slot(str)
    def _on_agent_cancelled(self, _req_id: str) -> None:
        self._badge.setText("◈ J.A.R.V.I.S.")
        self._badge.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )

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
        max_w = (avail.width() - 40) if avail else 1280
        text_width = (
            self._search_edit.fontMetrics().boundingRect(self._search_edit.text()).width() + 450
        )
        new_width = min(max_w, max(820, text_width))
        if abs(new_width - self.width()) < 16 and self.height() == 82:
            return
        self.setFixedSize(new_width, 82)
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
        self.workspace.commander_window = None
        self.deleteLater()
        super().closeEvent(event)
