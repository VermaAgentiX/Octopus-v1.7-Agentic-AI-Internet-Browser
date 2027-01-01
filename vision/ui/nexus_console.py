"""Unified Neural Command Center Main Console for VISION."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from datetime import datetime
from threading import Thread
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QTimer, Qt, Slot
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vision.config import IMAGES_DIR, ROOT_DIR, SCREENSHOTS_DIR
from vision.core.models import (
    AgentSettings,
    ChartPayload,
    CircularScannerPayload,
    ComparisonPayload,
    CustomHudPayload,
    DiagramPayload,
    HudSettings,
    InformationPayload,
    InformationPreferences,
    KnowledgeGraphPayload,
    ResearchPayload,
    TimelinePayload,
    VisualSettings,
    VisualizationRecord,
    VoiceSettings,
)
from vision.ui.browser_window import BrowserWindow
from vision.ui.chatgpt_window import ChatGptWindow
from vision.ui.command_palette import CommandPaletteDialog, PaletteCommand
from vision.ui.commander_window import CommanderWindow, create_pdf_from_images
from vision.ui.console_components import ConfirmationDialog, SplitPane
from vision.ui.console_pages import (
    AgentOpsPage,
    HudSettingsPage,
    McpConnectionsPage,
    MultiSearchPage,
    OverviewPage,
    ResearchHistoryPage,
    SystemMonitorPage,
    VisualizationsPage,
)
from vision.ui.console_pages.overview_page import HoloConsoleCoreWidget
from vision.ui.console_shell import ActivityDrawer, GlobalCommandBar, NAV_ITEMS, NavigationSidebar
from vision.ui.hud_toast import HolographicToast
from vision.ui.notes_window import NotesWindow
from vision.ui.system_stats_hud import _CpuSampler, _sample_ram
from vision.ui.theme import THEMES, ThemeSpec, build_nexus_stylesheet
from vision.visual.widgets.image_gallery import ImageGalleryWidget

if TYPE_CHECKING:
    from vision.bridge.qt_bridge import GuiCommandBridge
    from vision.core.viz_manager import VisualizationManager
    from vision.core.workspace_manager import WorkspaceManager

# Backward-compatible export expected by existing tests
_HoloConsoleCoreWidget = HoloConsoleCoreWidget


class _HoloBlueprintBackdrop(QWidget):
    """Subtle technical coordinate backdrop for the Neural Command Center."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        painter.setPen(QPen(QColor(34, 211, 238, 7), 1.0))
        for gx in range(48, w, 48):
            painter.drawLine(gx, 0, gx, h)
        for gy in range(48, h, 48):
            painter.drawLine(0, gy, w, gy)


class NexusConsoleWindow(QMainWindow):
    """Main VISION Neural Command Center console window."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        viz_manager: VisualizationManager,
        bridge: GuiCommandBridge,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.viz_manager = viz_manager
        self.bridge = bridge
        self._current_theme: ThemeSpec = THEMES.get(
            workspace.hud_settings.theme, THEMES["jarvis_hud"]
        )
        self._saved_layouts = self.workspace.store.load_layouts_list()
        self._active_toasts: list[HolographicToast] = []
        self._console_hidden_viz_ids: set[str] = set()
        self._console_hidden_native_huds: set[str] = set()
        self._stats_hud_hidden_by_console: bool = False
        self._cpu_sampler = _CpuSampler()
        self._tele_tick: int = 0
        self._active_agent_req_id: str | None = None
        self._palette_dlg: CommandPaletteDialog | None = None

        self.setWindowTitle("VISION // Neural Command Center")
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1460, 860)
        self.setMinimumSize(1024, 660)

        self._build_shell()
        self._wire_signals()
        self._apply_theme(self._current_theme.name)
        self._restore_shell_preferences()
        self._refresh_all_metrics()

        self._append_stream(
            "FASTMCP" if self.workspace.mcp_running else "WARN",
            f"Uplink active at {self.workspace.mcp_url}"
            if self.workspace.mcp_running
            else "MCP server offline",
        )
        self._append_stream("SYS", f"Web HUD assets serving at {self.workspace.web_assets_url}")
        if hasattr(self.bridge, "recent_logs"):
            for tag, msg in self.bridge.recent_logs()[-40:]:
                self._append_stream(tag, msg)

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start(1000)
        self._update_clock()

    # --- Shell Construction ---

    def _build_shell(self) -> None:
        central = _HoloBlueprintBackdrop(self)
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(10)

        # 1. Left Navigation Sidebar
        self._sidebar = NavigationSidebar(self)
        self._sidebar.page_requested.connect(self._switch_page)
        self._sidebar.collapse_toggled.connect(
            lambda c: self.workspace.store.set_setting("console_sidebar_collapsed", bool(c))
        )
        outer.addWidget(self._sidebar)

        # Expose sidebar compatibility references
        self._btn_collapse = self._sidebar.collapse_button
        self._nav_buttons = self._sidebar.nav_buttons

        # 2. Right-of-Sidebar Main Area (TopBar + Split[Workspace, ActivityDrawer])
        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        self._topbar = GlobalCommandBar(
            mcp_port=self.workspace.config.mcp_port,
            mcp_running=self.workspace.mcp_running,
            mcp_url=self.workspace.mcp_url,
            parent=self,
        )
        self._quick_search_input = self._topbar.search_input
        self._btn_mcp_pill = self._topbar.btn_mcp_pill
        self._btn_voice_toggle = self._topbar.btn_voice_toggle
        self._btn_voice_stop = self._topbar.btn_voice_stop
        self._lbl_clock = self._topbar.lbl_clock

        self._topbar.search_input.returnPressed.connect(self._on_quick_search)
        self._topbar.btn_ask.clicked.connect(self._on_quick_ask_ai)
        self._topbar.btn_mic.clicked.connect(self._on_voice_search)
        self._topbar.btn_web.clicked.connect(self._on_quick_search)
        self._topbar.btn_explore.clicked.connect(self._on_google_explore)
        self._topbar.btn_voice_toggle.clicked.connect(self._on_quick_voice_toggle)
        self._topbar.btn_voice_stop.clicked.connect(self._on_stop_speaking)
        self._topbar.command_palette_requested.connect(self.open_command_palette)
        self._topbar.activity_toggled.connect(self._set_activity_drawer_open)
        self._topbar.settings_requested.connect(lambda: self._switch_page(7))
        self._topbar.mcp_clicked.connect(lambda: self._switch_page(5))
        self._topbar.agent_clicked.connect(lambda: self._switch_page(4))

        vs = self.workspace.voice_settings
        self._btn_voice_toggle.setText(self._format_voice_pill_text(vs, speaking=False))
        right_col.addWidget(self._topbar)

        # Workspace + Optional Resizable Activity Drawer Splitter
        self._workspace_splitter = SplitPane(Qt.Orientation.Horizontal, self)
        self._stack = QStackedWidget()

        vis_s = self.workspace.visual_settings
        self._console_visual_gallery = ImageGalleryWidget(
            layout_mode=vis_s.gallery_layout,
            show_attribution=vis_s.show_attribution,
            title="Visual References",
            parent=self,
        )
        self._console_visual_gallery.hide()
        if self.workspace.visual_engine is not None:
            self.workspace.visual_engine.register_gallery("*", self._console_visual_gallery)

        # Page 0: Overview
        self._page_overview = OverviewPage(
            on_navigate=self._switch_page,
            on_ask_ai=self._ask_ai_query,
            on_multi_search=self._run_query,
            on_explore=self._run_google_explore_query,
            on_voice_search=self._on_voice_search,
            on_cancel_task=self._cancel_active_agent_task,
            on_launch_workspace=self.launch_workspace,
            on_spawn_sample=self._spawn_sample,
            on_float_commander=self.ensure_commander_hud,
            on_demo=self.run_demo_visualization,
            visual_gallery=self._console_visual_gallery,
        )
        self._hero_core = self._page_overview.hero_core

        # Page 1: Visualizations
        self._page_viz = VisualizationsPage(
            on_spawn_sample=self._spawn_sample,
            on_demo=self.run_demo_visualization,
            on_arrange=lambda preset: self.viz_manager.arrange_workspace(preset, include_browsers=False),
            on_minimize_all=self._toggle_minimize_all,
            on_close_all=lambda: self.viz_manager.close_visualization(close_all=True),
            on_focus=self.viz_manager.focus_visualization,
            on_expand=self.viz_manager.set_density_state,
            on_toggle_collapse=self._toggle_viz_collapse,
            on_toggle_pin=self._toggle_viz_pin,
            on_toggle_click_through=self._toggle_viz_click_through,
            on_refresh_viz=self.viz_manager.focus_visualization,
            on_close_ids=self._close_viz_ids,
        )
        self._viz_table = self._page_viz.viz_table
        self._mdi_area = self._page_viz.mdi_area

        # Page 2: Multi-Search
        self._page_multisearch = MultiSearchPage(
            saved_layouts=self._saved_layouts,
            layout_csv_resolver=self.workspace.store.layout_csv_path,
            on_launch=self.launch_workspace,
            on_run_query=self._run_query,
            on_explore_query=self._run_google_explore_query,
            on_spawn_browser=self._spawn_extra_browser,
            on_reset_urls=self._reset_browser_urls,
            on_organise=self._organise_browsers,
            on_create_instance=self.create_layout_instance,
            on_save_workspace=self._save_custom_layout,
            on_open_workspace=self._open_saved_workspace,
            on_delete_workspace=self._delete_workspace_by_name,
            on_window_mode_changed=self._on_window_mode_changed,
        )
        self._layout_table = self._page_multisearch.layout_table
        self._ws_name_input = self._page_multisearch.ws_name_input
        self._layout_combo = self._page_multisearch.layout_combo
        self._mode_combo = self._page_multisearch.mode_combo
        self._tile_combo = self._page_multisearch.tile_combo
        self._cb_ddg = self._page_multisearch.cb_ddg
        self._cb_wiki = self._page_multisearch.cb_wiki
        self._cb_yt = self._page_multisearch.cb_yt
        self._cb_bing = self._page_multisearch.cb_bing
        self._cb_google = self._page_multisearch.cb_google
        self._cb_images = self._page_multisearch.cb_images
        self._cb_gpt = self._page_multisearch.cb_gpt

        # Page 3: Research & History
        self._page_research = ResearchHistoryPage(
            store=self.workspace.store,
            on_run_query=self._run_query,
            on_ask_ai=self._ask_ai_query,
            on_open_webpage_hud=self._open_webpage_hud,
            on_reopen_viz=self._reopen_saved_viz,
            on_take_screenshot=self._take_screenshot,
            on_open_screenshots_dir=self._open_screenshots_dir,
            on_export_pdf=create_pdf_from_images,
            on_open_notes=self._open_notes,
            on_metrics_changed=self._refresh_all_metrics,
        )
        self._history_list = self._page_research.history_list
        self._bm_list = self._page_research.bm_list
        self._bm_title = self._page_research.bm_title
        self._bm_url = self._page_research.bm_url

        # Page 4: AgentOps
        self._page_agentops = AgentOpsPage(
            presentation_mode=self.workspace.info_preferences.presentation_mode,
            on_toggle_pause=self._toggle_agentops_pause,
            on_cancel_task=self._cancel_active_agent_task,
            on_open_intel_hud=self._open_intel_hud,
            on_open_mcp=lambda: self._switch_page(5),
            on_run_test_task=self._test_agent_query,
        )
        self._ao_lbl_task = self._page_agentops.lbl_task
        self._ao_lbl_stage = self._page_agentops.lbl_stage
        self._ao_lbl_metrics = self._page_agentops.lbl_metrics
        self._ao_lbl_servers = self._page_agentops.lbl_servers
        self._ao_intent_box = self._page_agentops.intent_box
        self._ao_graph = self._page_agentops.graph_canvas
        self._ao_node_detail = self._page_agentops.node_detail
        self._ao_terminal = self._page_agentops.terminal
        self._ao_findings_list = self._page_agentops.findings_list
        self._ao_btn_pause = self._page_agentops.btn_pause
        self._ao_btn_cancel = self._page_agentops.btn_cancel

        # Page 5: MCP Connections
        self._page_mcp = McpConnectionsPage(
            mcp_url=self.workspace.mcp_url,
            web_assets_url=self.workspace.web_assets_url,
            mcp_port=self.workspace.config.mcp_port,
            mcp_running=self.workspace.mcp_running,
            on_copy_stdio=self._copy_stdio_config,
            on_copy_http=self._copy_http_config,
            on_run_demo=self.run_demo_visualization,
        )
        self._mcp_tools_table = self._page_mcp.mcp_tools_table
        self._mcp_filter_edit = self._page_mcp.mcp_filter_edit

        # Page 6: System Monitor
        self._page_monitor = SystemMonitorPage(
            screen_width=self.workspace.screen_width,
            screen_height=self.workspace.screen_height,
            on_open_perf_hud=self._open_perf_profiler_hud,
            on_toggle_stats_hud=self._toggle_system_stats_hud,
            on_test_alert=lambda: self._show_toast(
                "J.A.R.V.I.S. Telemetry",
                "Holographic HUD diagnostics nominal. All subsystems online.",
                "info",
                3500,
            ),
        )
        self._lbl_ram_monitor = self._page_monitor.lbl_ram_monitor
        self._lbl_agent_monitor = self._page_monitor.lbl_agent_monitor

        # Page 7: HUD & Settings
        self._page_settings = HudSettingsPage(
            hud_settings=self.workspace.hud_settings,
            voice_settings=self.workspace.voice_settings,
            visual_settings=self.workspace.visual_settings,
            agent_settings=self.workspace.agent_settings,
            info_preferences=self.workspace.info_preferences,
            on_theme_selected=self._apply_theme,
            on_save_hud=self._save_hud_settings,
            on_apply_dpi=self._apply_dpi,
            on_clear_browser_cache=self._clear_browser_cache,
            on_apply_info_mode=self._apply_info_mode_preset,
            on_save_info_prefs=self._save_info_preferences,
            on_save_agent=self._save_agent_settings,
            on_test_agent=self._test_agent_query,
            on_voice_live_toggle=self._on_voice_live_toggle,
            on_voice_volume_live=self._on_voice_volume_live,
            on_test_en_voice=self._on_test_voice,
            on_test_hi_voice=self._on_test_hindi_voice,
            on_stop_voice=self._on_stop_speaking,
            on_save_voice=self._save_voice_settings,
            on_save_visuals=self._save_visual_settings,
            on_clear_visual_cache=self._clear_visual_cache,
            antigravity_auth=self.workspace.antigravity_auth,
            antigravity_models=self.workspace.antigravity_models,
            on_antigravity_model_changed=self._on_antigravity_model_changed,
            on_antigravity_reset_conversation=self._on_antigravity_reset_conversation,
        )
        # Compatibility aliases for settings widgets
        self._theme_combo = self._page_settings.theme_combo
        self._slider_opacity = self._page_settings.slider_opacity
        self._cb_anim = self._page_settings.cb_anim
        self._cb_scan = self._page_settings.cb_scan
        self._cb_particles = self._page_settings.cb_particles
        self._cb_aot = self._page_settings.cb_aot
        self._cb_low_gpu = self._page_settings.cb_low_gpu
        self._dpi_combo = self._page_settings.dpi_combo

        self._pref_mode_btns = self._page_settings.pref_mode_btns
        self._pref_cbs = self._page_settings.pref_cbs

        self._combo_agent_provider = self._page_settings.combo_agent_provider
        self._edit_agent_model = self._page_settings.edit_agent_model
        self._edit_agent_key = self._page_settings.edit_agent_key
        self._edit_agent_base_url = self._page_settings.edit_agent_base_url
        self._cb_agent_hud = self._page_settings.cb_agent_hud
        self._cb_agent_speak = self._page_settings.cb_agent_speak
        self._cb_startup_hud = self._page_settings.cb_startup_hud
        self._cb_system_hud = self._page_settings.cb_system_hud

        self._combo_tts_provider = self._page_settings.combo_tts_provider
        self._combo_studio_voice = self._page_settings.combo_studio_voice
        self._edit_tts_api_key = self._page_settings.edit_tts_api_key
        self._cb_voice_enabled = self._page_settings.cb_voice_enabled
        self._cb_voice_muted = self._page_settings.cb_voice_muted
        self._cb_voice_progress = self._page_settings.cb_voice_progress
        self._cb_voice_summary = self._page_settings.cb_voice_summary
        self._cb_voice_auto_lang = self._page_settings.cb_voice_auto_lang
        self._voice_combo = self._page_settings.voice_combo
        self._hindi_voice_combo = self._page_settings.hindi_voice_combo
        self._slider_voice_volume = self._page_settings.slider_voice_volume
        self._slider_voice_rate = self._page_settings.slider_voice_rate
        self._combo_voice_pitch = self._page_settings.combo_voice_pitch
        self._voice_user_name = self._page_settings.voice_user_name
        self._lbl_voice_status = self._page_settings.lbl_voice_status

        self._cb_vis_enabled = self._page_settings.cb_vis_enabled
        self._cb_vis_autoload = self._page_settings.cb_vis_autoload
        self._cb_vis_attr = self._page_settings.cb_vis_attr
        self._combo_vis_layout = self._page_settings.combo_vis_layout
        self._slider_vis_max = self._page_settings.slider_vis_max
        self._slider_vis_cache = self._page_settings.slider_vis_cache
        self._slider_vis_timeout = self._page_settings.slider_vis_timeout

        for page in (
            self._page_overview,
            self._page_viz,
            self._page_multisearch,
            self._page_research,
            self._page_agentops,
            self._page_mcp,
            self._page_monitor,
            self._page_settings,
        ):
            self._stack.addWidget(page)

        self._workspace_splitter.addWidget(self._stack)

        # Optional Activity Drawer
        self._stream_dock = ActivityDrawer(self)
        self._stream_log = self._stream_dock.stream_log
        self._stream_dock.closed_requested.connect(lambda: self._set_activity_drawer_open(False))
        self._workspace_splitter.addWidget(self._stream_dock)
        self._workspace_splitter.splitterMoved.connect(self._on_drawer_resized)

        right_col.addWidget(self._workspace_splitter, 1)
        outer.addLayout(right_col, 1)

        # Shortcuts
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.open_command_palette)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self._quick_search_input.setFocus)

    def _restore_shell_preferences(self) -> None:
        sb_collapsed = bool(self.workspace.store.get_setting("console_sidebar_collapsed", False))
        self._sidebar.set_collapsed(sb_collapsed)

        drawer_open = bool(self.workspace.store.get_setting("console_drawer_open", False))
        drawer_w = int(self.workspace.store.get_setting("console_drawer_width", 310) or 310)
        drawer_w = max(260, min(500, drawer_w))
        self._workspace_splitter.setSizes([max(700, 1180 - drawer_w), drawer_w])
        self._set_activity_drawer_open(drawer_open, persist=False)

    def _set_activity_drawer_open(self, opened: bool, *, persist: bool = True) -> None:
        self._stream_dock.setVisible(bool(opened))
        self._topbar.btn_activity.blockSignals(True)
        self._topbar.btn_activity.setChecked(bool(opened))
        self._topbar.btn_activity.blockSignals(False)
        if persist:
            self.workspace.store.set_setting("console_drawer_open", bool(opened))

    def _on_drawer_resized(self, _pos: int, _idx: int) -> None:
        if self._stream_dock.isVisible():
            sizes = self._workspace_splitter.sizes()
            if len(sizes) >= 2 and sizes[1] >= 240:
                self.workspace.store.set_setting("console_drawer_width", int(sizes[1]))

    def open_command_palette(self) -> None:
        commands = [
            PaletteCommand("ask", "Ask J.A.R.V.I.S.", "Focus Overview command input", "Ctrl+L", "spark", self._focus_overview_prompt),
            PaletteCommand("search", "Launch Multi-Search", "Open configured search grid", "", "globe", self.launch_workspace),
            PaletteCommand("viz", "Open Visual HUD Manager", "Manage active holographic HUDs", "", "viz", lambda: self._switch_page(1)),
            PaletteCommand("agentops", "Open AgentOps", "Inspect live agent intent, graph & logs", "", "agent", lambda: self._switch_page(4)),
            PaletteCommand("mcp", "Inspect MCP Connection", "View FastMCP endpoint, tools & diagnostics", "", "mcp", lambda: self._switch_page(5)),
            PaletteCommand("monitor", "Open System Monitor", "Inspect CPU, RAM, GPU & process metrics", "", "monitor", lambda: self._switch_page(6)),
            PaletteCommand("settings", "Open HUD & Settings", "Themes, voice, visuals & preferences", "", "settings", lambda: self._switch_page(7)),
            PaletteCommand("voice", "Toggle Voice Mute", "Mute or unmute J.A.R.V.I.S. speech", "", "mic", self._on_quick_voice_toggle),
            PaletteCommand("drawer", "Toggle Activity Drawer", "Show or hide live event drawer", "", "activity", lambda: self._set_activity_drawer_open(not self._stream_dock.isVisible())),
            PaletteCommand("arrange", "Spatial Arrange HUDs", "Arrange floating HUDs without overlap", "", "grid", lambda: self.viz_manager.arrange_workspace("spatial", include_browsers=False)),
            PaletteCommand("min_all", "Minimize All HUDs", "Minimize floating windows", "", "hide", self._toggle_minimize_all),
            PaletteCommand("close_all", "Close All HUDs", "Close every open holographic visualization", "", "clear", lambda: self.viz_manager.close_visualization(close_all=True)),
        ]
        if self._palette_dlg is None:
            self._palette_dlg = CommandPaletteDialog(
                commands,
                on_ask_jarvis=self._ask_ai_query,
                parent=self,
            )
            self._palette_dlg.setStyleSheet(self.styleSheet())
        self._palette_dlg.show()
        self._palette_dlg.raise_()

    def _focus_overview_prompt(self) -> None:
        self._switch_page(0)
        self._page_overview.command_input.setFocus()

    # --- Signal Wiring ---

    def _wire_signals(self) -> None:
        self.viz_manager.visualizations_changed.connect(self._refresh_all_metrics)
        self.bridge.mcp_call_recorded.connect(self._on_mcp_call_recorded)
        self.bridge.mcp_status_changed.connect(self._on_mcp_status_changed)
        self.bridge.tool_error_recorded.connect(self._on_mcp_error_recorded)
        self.bridge.log_event.connect(self._append_stream)
        self.bridge.voice_text_ready.connect(self._on_voice_text)
        self.bridge.explore_urls_ready.connect(self._on_explore_urls)
        self.bridge.notification_requested.connect(self._show_toast)

        if self.workspace.voice_controller is not None:
            vc = self.workspace.voice_controller
            vc.speaking_state_changed.connect(self._on_voice_speaking_state)
            vc.voice_settings_changed.connect(self._on_voice_settings_synced)

        ie = getattr(self.workspace, "agent_intelligence", None)
        if ie is not None:
            ie.task_state_updated.connect(self._on_ao_task_updated)
            ie.terminal_entry_added.connect(self._on_ao_terminal_entry)
            if hasattr(ie, "terminal_entries_batched"):
                ie.terminal_entries_batched.connect(self._on_ao_terminal_batch)
            ie.neural_graph_updated.connect(self._on_ao_graph_updated)

        ao = getattr(self.workspace, "agent_orchestrator", None)
        if ao is not None:
            ao.query_started.connect(self._on_orch_started)
            ao.query_finished.connect(self._on_orch_finished)
            ao.query_failed.connect(self._on_orch_failed)
            ao.query_cancelled.connect(self._on_orch_cancelled)

    # --- Navigation & Theme ---

    def _switch_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        self._sidebar.set_current_index(index)
        if 0 <= index < len(NAV_ITEMS):
            spec = NAV_ITEMS[index]
            self._topbar.set_current_page(spec.title, spec.tooltip)
        if index == 3:
            self._page_research.refresh_all()
        elif index == 6:
            self._refresh_system_monitor()

    def _toggle_sidebar(self) -> None:
        self._sidebar.toggle_collapsed()

    def _on_theme_combo_changed(self, _idx: int) -> None:
        key = self._theme_combo.currentData()
        if key in THEMES:
            self._apply_theme(key)

    def _apply_theme(self, theme_key: str) -> None:
        spec = THEMES[theme_key]
        self._current_theme = spec
        qss = build_nexus_stylesheet(spec)
        self.setStyleSheet(qss)
        if self._palette_dlg is not None:
            self._palette_dlg.setStyleSheet(qss)
        for combo in (self._page_settings.theme_combo,):
            idx = combo.findData(theme_key)
            if idx >= 0 and combo.currentIndex() != idx:
                combo.blockSignals(True)
                combo.setCurrentIndex(idx)
                combo.blockSignals(False)
        self.bridge.theme_changed.emit(theme_key)

    # --- Clock & Telemetry ---

    def _update_clock(self) -> None:
        self._lbl_clock.setText(datetime.now().strftime("%H:%M:%S"))
        self._tele_tick += 1
        if self._tele_tick % 2 == 1:
            cpu = self._cpu_sampler.sample()
            ram_pct, used_gb, total_gb = _sample_ram()
            browsers = self.workspace.primary_browsers + self.workspace.extra_browsers
            records = self.viz_manager.list_records()
            self._sidebar.update_telemetry(
                cpu_pct=int(round(cpu)),
                ram_pct=int(round(ram_pct)),
                viz_count=len(records),
                browser_count=len(browsers),
                mcp_running=self.workspace.mcp_running,
                mcp_port=self.workspace.config.mcp_port,
            )
            if self._stack.currentIndex() == 6:
                self._page_monitor.refresh_metrics(
                    cpu_pct=cpu,
                    ram_pct=ram_pct,
                    ram_used_gb=used_gb,
                    ram_total_gb=total_gb,
                    viz_count=len(records),
                    browser_count=len(browsers),
                    mcp_running=self.workspace.mcp_running,
                    mcp_calls=self.bridge.total_mcp_calls,
                    last_mcp_tool=self.bridge.last_mcp_tool,
                    low_gpu_mode=self.workspace.hud_settings.low_gpu_mode,
                )

    def _refresh_system_monitor(self) -> None:
        cpu = self._cpu_sampler.sample()
        ram_pct, used_gb, total_gb = _sample_ram()
        browsers = self.workspace.primary_browsers + self.workspace.extra_browsers
        records = self.viz_manager.list_records()
        self._page_monitor.refresh_metrics(
            cpu_pct=cpu,
            ram_pct=ram_pct,
            ram_used_gb=used_gb,
            ram_total_gb=total_gb,
            viz_count=len(records),
            browser_count=len(browsers),
            mcp_running=self.workspace.mcp_running,
            mcp_calls=self.bridge.total_mcp_calls,
            last_mcp_tool=self.bridge.last_mcp_tool,
            low_gpu_mode=self.workspace.hud_settings.low_gpu_mode,
        )

    # --- AgentOps & Orchestrator Events ---

    @Slot(str, str)
    def _on_orch_started(self, req_id: str, query: str) -> None:
        self._active_agent_req_id = req_id
        self._topbar.btn_agent_pill.setText("Agent: Running")
        self._page_overview.update_active_operation(
            {"task_id": req_id, "user_request": query, "status": "running", "stage": "thinking", "progress_percent": 20}
        )
        self._refresh_all_metrics()

    @Slot(str, str)
    def _on_orch_finished(self, req_id: str, reply: str) -> None:
        if self._active_agent_req_id == req_id:
            self._active_agent_req_id = None
        self._topbar.btn_agent_pill.setText("Agent: Ready")
        self._page_overview.set_reply_preview(reply)
        self._refresh_all_metrics()

    @Slot(str, str)
    def _on_orch_failed(self, req_id: str, err: str) -> None:
        if self._active_agent_req_id == req_id:
            self._active_agent_req_id = None
        self._topbar.btn_agent_pill.setText("Agent: Error")
        self._page_overview.set_reply_preview(f"Error: {err}")
        self._refresh_all_metrics()

    @Slot(str)
    def _on_orch_cancelled(self, req_id: str) -> None:
        if self._active_agent_req_id == req_id:
            self._active_agent_req_id = None
        self._topbar.btn_agent_pill.setText("Agent: Cancelled")
        self._refresh_all_metrics()

    @Slot(str, dict)
    def _on_ao_task_updated(self, task_id: str, task: dict) -> None:
        self._page_agentops.on_task_updated(task_id, task)
        self._page_overview.update_active_operation(task)
        st = str(task.get("status") or "running").lower()
        self._topbar.btn_agent_pill.setText(f"Agent: {st.title()}")
        if st in {"running", "active"}:
            self._active_agent_req_id = task_id
        elif self._active_agent_req_id == task_id:
            self._active_agent_req_id = None
        self._refresh_all_metrics()

    @Slot(str, dict)
    @Slot(str, dict)
    def _on_ao_terminal_entry(self, _task_id: str, entry: dict) -> None:
        self._page_agentops.on_terminal_entry(entry)

    @Slot(str, list)
    def _on_ao_terminal_batch(self, _task_id: str, entries: list) -> None:
        for e in entries:
            self._page_agentops.on_terminal_entry(e)

    @Slot(str, dict)
    def _on_ao_graph_updated(self, _task_id: str, graph: dict) -> None:
        self._page_agentops.on_graph_updated(graph)

    def _toggle_agentops_pause(self, paused: bool) -> None:
        ie = getattr(self.workspace, "agent_intelligence", None)
        if ie is not None:
            ie.set_paused(paused)

    def _cancel_active_agent_task(self) -> None:
        ie = getattr(self.workspace, "agent_intelligence", None)
        ao = self.workspace.agent_orchestrator
        tid = self._active_agent_req_id or (ie.active_task_id if ie is not None else "")
        if ao is not None and tid:
            ao.cancel(tid)
            self._append_stream("AGENT", f"Requested cancellation for {tid}")

    def _open_intel_hud(self, category: str) -> None:
        hc = getattr(self.workspace, "hud_coordinator", None)
        if hc is None:
            return
        hud = hc.get_hud(category, create=True)
        if hud is not None:
            ie = getattr(self.workspace, "agent_intelligence", None)
            if ie is not None:
                snap = ie.get_task_snapshot()
                if snap:
                    if category == "intent" and snap.get("intent"):
                        hud.update_intent(snap["intent"], task_status=str(snap.get("status") or "running"))
                    elif category == "execution":
                        hud.update_from_task(snap)
                    elif category == "context":
                        hud.set_context_items(snap.get("context_items") or [], task_id=snap["task_id"])
                    elif category == "neural_graph":
                        g = ie.build_neural_graph()
                        if g:
                            hud.update_graph(g, immediate=True)
                    elif category == "terminal":
                        hud.set_entries(ie.get_terminal_entries(), task_id=snap["task_id"])
                    elif category == "agent_performance":
                        hud.update_from_task(snap, include_gpu=True)
            hud.animated_show()
            hud.raise_()

    # --- Settings & Preferences ---

    def _apply_info_mode_preset(self, mode_key: str) -> None:
        if mode_key in self._pref_mode_btns:
            self._pref_mode_btns[mode_key].setChecked(True)
        preset = InformationPreferences.for_mode(mode_key)  # type: ignore[arg-type]
        for field_name, cb in self._pref_cbs.items():
            cb.blockSignals(True)
            cb.setChecked(bool(getattr(preset, field_name, False)))
            cb.blockSignals(False)
        self._save_info_preferences()

    def _save_info_preferences(self) -> None:
        mode_key = self.workspace.info_preferences.presentation_mode or "developer"
        for k, b in self._pref_mode_btns.items():
            if b.isChecked():
                mode_key = k
                break
        data: dict[str, object] = {"presentation_mode": mode_key}
        for field_name, cb in self._pref_cbs.items():
            data[field_name] = cb.isChecked()
        prefs = InformationPreferences.model_validate(data)
        self.workspace.info_preferences = prefs
        self.workspace.store.save_info_preferences(prefs)
        self._page_agentops.set_presentation_mode(prefs.presentation_mode)
        hc = getattr(self.workspace, "hud_coordinator", None)
        if hc is not None and hasattr(hc, "apply_preferences"):
            hc.apply_preferences(prefs)
        self._append_stream("HUD", f"Saved information preferences (mode={prefs.presentation_mode})")

    def _save_hud_settings(self) -> None:
        updated = HudSettings(
            theme=self._current_theme.name,
            glass_opacity=round(self._slider_opacity.value() / 100.0, 2),
            animations_enabled=self._cb_anim.isChecked(),
            scanlines_enabled=self._cb_scan.isChecked(),
            particles_enabled=self._cb_particles.isChecked(),
            always_on_top_default=self._cb_aot.isChecked(),
            low_gpu_mode=self._cb_low_gpu.isChecked(),
        )
        self._hero_core.set_animations_enabled(updated.animations_enabled and not updated.low_gpu_mode)
        if self.workspace.system_stats_hud is not None:
            self.workspace.system_stats_hud.set_low_gpu_mode(updated.low_gpu_mode)
        self.viz_manager.apply_hud_settings(updated)
        self._append_stream("HUD", f"Saved holographic settings (opacity={updated.glass_opacity})")

    def _save_visual_settings(self) -> None:
        settings = VisualSettings(
            enabled=self._cb_vis_enabled.isChecked(),
            max_images=self._slider_vis_max.value(),
            auto_load=self._cb_vis_autoload.isChecked(),
            gallery_layout=str(self._combo_vis_layout.currentData() or "horizontal"),  # type: ignore[arg-type]
            cache_size_mb=self._slider_vis_cache.value(),
            timeout_sec=float(self._slider_vis_timeout.value()),
            show_attribution=self._cb_vis_attr.isChecked(),
        )
        self.workspace.visual_settings = settings
        if self.workspace.visual_engine is not None:
            self.workspace.visual_engine.apply_settings(settings, persist=True)
        else:
            self.workspace.store.save_visual_settings(settings)
            self._console_visual_gallery.set_layout_mode(settings.gallery_layout)
            self._console_visual_gallery.set_show_attribution(settings.show_attribution)
        self._append_stream(
            "VISUAL",
            f"Saved visual settings (enabled={settings.enabled}, max={settings.max_images}, layout={settings.gallery_layout})",
        )

    def _clear_visual_cache(self) -> None:
        if self.workspace.visual_engine is not None:
            self.workspace.visual_engine.clear_cache()
        self._console_visual_gallery.clear_cards()
        self._console_visual_gallery.hide()
        self._append_stream("VISUAL", "Cleared intelligent image cache")

    def _on_antigravity_model_changed(self, model_id: str) -> None:
        ao = self.workspace.agent_orchestrator
        cur = ao.settings if ao is not None else self.workspace.agent_settings
        updated = cur.model_copy(update={"antigravity_model": model_id})
        self.workspace.agent_settings = updated
        if ao is not None:
            ao.apply_settings(updated, persist=True)
        else:
            self.workspace.store.save_agent_settings(updated)

    def _on_antigravity_reset_conversation(self) -> None:
        if self.workspace.antigravity_controller is not None:
            self.workspace.antigravity_controller.reset_conversation()
        ao = self.workspace.agent_orchestrator
        cur = ao.settings if ao is not None else self.workspace.agent_settings
        updated = cur.model_copy(update={"antigravity_conversation_id": ""})
        self.workspace.agent_settings = updated
        if ao is not None:
            ao.apply_settings(updated, persist=True)
        else:
            self.workspace.store.save_agent_settings(updated)
        if hasattr(self._page_settings, "antigravity_section"):
            self._page_settings.antigravity_section.set_conversation_id("")

    def _save_agent_settings(self) -> None:
        cur = self.workspace.agent_settings
        agy_sec = getattr(self._page_settings, "antigravity_section", None)
        agy_model = agy_sec.selected_model_id() if agy_sec is not None else cur.antigravity_model
        agy_timeout = int(agy_sec.spin_timeout.value()) if agy_sec is not None else cur.antigravity_timeout_sec
        settings = AgentSettings(
            provider=str(self._combo_agent_provider.currentData() or "auto"),  # type: ignore[arg-type]
            api_key=self._edit_agent_key.text().strip(),
            model=self._edit_agent_model.text().strip(),
            antigravity_model=agy_model or cur.antigravity_model,
            antigravity_conversation_id=cur.antigravity_conversation_id,
            antigravity_timeout_sec=agy_timeout,
            base_url=self._edit_agent_base_url.text().strip(),
            auto_project_hud=self._cb_agent_hud.isChecked(),
            auto_speak_reply=self._cb_agent_speak.isChecked(),
            show_startup_hud=self._cb_startup_hud.isChecked(),
            show_system_hud=self._cb_system_hud.isChecked(),
        )
        self.workspace.agent_settings = settings
        if self.workspace.system_stats_hud is not None:
            if settings.show_system_hud:
                self.workspace.system_stats_hud.show()
            else:
                self.workspace.system_stats_hud.hide()
        if self.workspace.agent_orchestrator is not None:
            self.workspace.agent_orchestrator.apply_settings(settings, persist=True)
        else:
            self.workspace.store.save_agent_settings(settings)
        self._append_stream("AGENT", f"Saved AI agent settings (provider={settings.provider})")

    def _test_agent_query(self) -> None:
        self._save_agent_settings()
        ao = self.workspace.agent_orchestrator
        if ao is not None:
            ao.ask("Introduce yourself briefly as J.A.R.V.I.S. and confirm systems are online.", source="console_test")
            self._append_stream("AGENT", "Dispatched test query to AI Agent Orchestrator")

    # --- Voice Engine ---

    @staticmethod
    def _parse_rate_int(rate: str) -> int:
        try:
            return max(-30, min(30, int(str(rate).replace("%", "").strip())))
        except ValueError:
            return -5

    @staticmethod
    def _format_rate_str(val: int) -> str:
        return f"{val:+d}%"

    @staticmethod
    def _format_voice_pill_text(vs: VoiceSettings, *, speaking: bool) -> str:
        if not vs.enabled:
            return "Voice Off"
        if vs.muted:
            return "Muted"
        return "Speaking" if speaking else "Voice On"

    def _build_voice_settings_from_ui(self) -> VoiceSettings:
        return VoiceSettings(
            tts_provider=str(self._combo_tts_provider.currentData() or "auto"),  # type: ignore[arg-type]
            tts_api_key=self._edit_tts_api_key.text().strip(),
            studio_voice=str(self._combo_studio_voice.currentData() or ""),
            enabled=self._cb_voice_enabled.isChecked(),
            muted=self._cb_voice_muted.isChecked(),
            voice=str(self._voice_combo.currentData() or "en-US-AndrewNeural"),
            hindi_voice=str(self._hindi_voice_combo.currentData() or "hi-IN-SwaraNeural"),
            auto_detect_language=self._cb_voice_auto_lang.isChecked(),
            rate=self._format_rate_str(self._slider_voice_rate.value()),
            pitch=str(self._combo_voice_pitch.currentData() or "+0Hz"),
            volume=round(self._slider_voice_volume.value() / 100.0, 2),
            announce_progress=self._cb_voice_progress.isChecked(),
            announce_final_summary=self._cb_voice_summary.isChecked(),
            user_name=self._voice_user_name.text().strip(),
        )

    def _save_voice_settings(self) -> None:
        settings = self._build_voice_settings_from_ui()
        self.workspace.voice_settings = settings
        if self.workspace.voice_controller is not None:
            self.workspace.voice_controller.apply_settings(settings, persist=True)
        else:
            self.workspace.store.save_voice_settings(settings)
        self._append_stream(
            "VOICE",
            f"Saved voice settings ({settings.voice}, rate={settings.rate}, vol={int(settings.volume * 100)}%)",
        )

    def _on_voice_live_toggle(self) -> None:
        vc = self.workspace.voice_controller
        if vc is not None:
            vc.apply_settings(self._build_voice_settings_from_ui(), persist=True)

    def _on_voice_volume_live(self, val: int) -> None:
        vc = self.workspace.voice_controller
        if vc is not None:
            vc.set_volume(val / 100.0)

    def _on_quick_voice_toggle(self) -> None:
        vc = self.workspace.voice_controller
        if vc is not None:
            if not vc.settings.enabled:
                vc.set_enabled(True)
            else:
                vc.set_muted(not vc.settings.muted)
        else:
            self._switch_page(7)

    def _on_stop_speaking(self) -> None:
        vc = self.workspace.voice_controller
        if vc is not None:
            vc.stop_speaking()

    def _on_test_voice(self) -> None:
        self._save_voice_settings()
        vc = self.workspace.voice_controller
        if vc is not None:
            if not vc.settings.enabled:
                vc.set_enabled(True)
            if vc.settings.muted:
                vc.set_muted(False)
            name = f"{vc.settings.user_name}, " if vc.settings.user_name else ""
            vc.speak_text(
                f"{name}all VISION holographic systems and voice intelligence are online.",
                allow_duplicate=True,
                bypass_preferences=True,
                language="en",
            )

    def _on_test_hindi_voice(self) -> None:
        self._save_voice_settings()
        vc = self.workspace.voice_controller
        if vc is not None:
            if not vc.settings.enabled:
                vc.set_enabled(True)
            if vc.settings.muted:
                vc.set_muted(False)
            name = f"{vc.settings.user_name}, " if vc.settings.user_name else ""
            vc.speak_text(
                f"{name}नमस्ते, विज़न के सभी होलोग्राफिक सिस्टम और हिंदी वॉयस इंटेलिजेंस तैयार हैं।",
                allow_duplicate=True,
                bypass_preferences=True,
                language="hi",
                voice_override=vc.settings.hindi_voice,
            )

    @Slot(bool, str)
    def _on_voice_speaking_state(self, speaking: bool, text: str) -> None:
        vs = self.workspace.voice_controller.settings if self.workspace.voice_controller else self.workspace.voice_settings
        self._btn_voice_toggle.setText(self._format_voice_pill_text(vs, speaking=speaking))
        if speaking:
            preview = text[:64] + ("..." if len(text) > 64 else "")
            self._lbl_voice_status.setText(f"Status: Speaking — {preview}")
        elif not vs.enabled:
            self._lbl_voice_status.setText("Status: Disabled")
        elif vs.muted:
            self._lbl_voice_status.setText("Status: Muted")
        else:
            self._lbl_voice_status.setText("Status: Standby")

    @Slot(object)
    def _on_voice_settings_synced(self, settings: VoiceSettings) -> None:
        self.workspace.voice_settings = settings
        self._btn_voice_toggle.setText(
            self._format_voice_pill_text(
                settings,
                speaking=bool(
                    self.workspace.voice_controller
                    and self.workspace.voice_controller.engine.is_busy()
                ),
            )
        )
        for widget, val in (
            (self._cb_voice_enabled, settings.enabled),
            (self._cb_voice_muted, settings.muted),
            (self._cb_voice_progress, settings.announce_progress),
            (self._cb_voice_summary, settings.announce_final_summary),
            (self._cb_voice_auto_lang, settings.auto_detect_language),
        ):
            widget.blockSignals(True)
            widget.setChecked(val)
            widget.blockSignals(False)

        self._slider_voice_volume.blockSignals(True)
        self._slider_voice_volume.setValue(int(settings.volume * 100))
        self._slider_voice_volume.blockSignals(False)
        self._page_settings.lbl_voice_vol_val.setText(f"{int(settings.volume * 100)}%")

        rate_int = self._parse_rate_int(settings.rate)
        self._slider_voice_rate.blockSignals(True)
        self._slider_voice_rate.setValue(rate_int)
        self._slider_voice_rate.blockSignals(False)
        self._page_settings.lbl_voice_rate_val.setText(self._format_rate_str(rate_int))

        self._edit_tts_api_key.blockSignals(True)
        self._edit_tts_api_key.setText(settings.tts_api_key)
        self._edit_tts_api_key.blockSignals(False)

        for combo, val in (
            (self._combo_tts_provider, settings.tts_provider),
            (self._combo_studio_voice, settings.studio_voice),
            (self._combo_voice_pitch, settings.pitch),
            (self._voice_combo, settings.voice),
            (self._hindi_voice_combo, settings.hindi_voice),
        ):
            combo.blockSignals(True)
            idx = combo.findData(val)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)

        self._on_voice_speaking_state(
            bool(self.workspace.voice_controller and self.workspace.voice_controller.engine.is_busy()),
            "",
        )

    # --- Toast & Stream ---

    @Slot(str, str, str, int)
    def _show_toast(self, title: str, message: str, level: str, duration_ms: int) -> None:
        self._append_stream(level.upper(), f"{title}: {message}")
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        toast = HolographicToast(title, message, level=level, duration_ms=duration_ms)
        alive: list[HolographicToast] = []
        for t in self._active_toasts:
            try:
                if t.isVisible():
                    alive.append(t)
            except RuntimeError:
                pass
        self._active_toasts = alive
        self._active_toasts.append(toast)
        toast.show()

    def _set_stream_filter(self, flt: str) -> None:
        self._stream_dock.set_filter(flt)

    def _copy_stream_log(self) -> None:
        self._stream_dock.copy_log()

    def _clear_stream_log(self) -> None:
        self._stream_dock.clear_log()

    @Slot(str, str)
    def _append_stream(self, tag: str, message: str) -> None:
        ts, t, _sev, msg = self._stream_dock.append_event(tag, message)
        self._page_overview.push_recent_activity(ts, t, msg)

    # --- MCP Telemetry ---

    @Slot(str, str, int)
    def _on_mcp_call_recorded(self, action: str, summary: str, total: int) -> None:
        self._btn_mcp_pill.setText(f"MCP :{self.workspace.config.mcp_port} · {total}")
        self._page_mcp.record_mcp_call(action, summary, total)
        self._page_agentops.update_connection_hint(agent_active=True, mcp_running=self.workspace.mcp_running)
        self._refresh_all_metrics()

    @Slot(str, str)
    def _on_mcp_error_recorded(self, action: str, err: str) -> None:
        self._page_mcp.record_mcp_error(action, err, self.bridge.total_mcp_calls)

    @Slot(bool, str)
    def _on_mcp_status_changed(self, running: bool, info: str) -> None:
        self.workspace.mcp_running = running
        self._btn_mcp_pill.setText(
            f"MCP :{self.workspace.config.mcp_port} · {self.bridge.total_mcp_calls}"
            if running
            else "MCP Offline"
        )
        self._page_mcp.set_mcp_status(running, info, self.bridge.total_mcp_calls)
        self._page_agentops.update_connection_hint(
            agent_active=self.bridge.mcp_connected_ever, mcp_running=running
        )
        self._refresh_all_metrics()

    def _filter_mcp_tools(self, text: str) -> None:
        self._page_mcp.filter_tools(text)

    # --- Visualization Management ---

    def _toggle_viz_collapse(self, vid: str) -> None:
        status = self.viz_manager.get_visualization_status(vid)
        self.viz_manager.set_window_state(vid, collapsed=not status["collapsed"])

    def _toggle_viz_pin(self, vid: str, pinned: bool | None = None) -> None:
        if pinned is None:
            status = self.viz_manager.get_visualization_status(vid)
            pinned = not status["pinned"]
        self.viz_manager.set_window_state(vid, pinned=pinned)

    def _toggle_viz_click_through(self, vid: str) -> None:
        status = self.viz_manager.get_visualization_status(vid)
        self.viz_manager.set_window_state(vid, click_through=not status["click_through"])

    def _close_viz_ids(self, ids: list[str]) -> None:
        for vid in ids:
            self.viz_manager.close_visualization(viz_id=vid)

    def _refresh_all_metrics(self) -> None:
        records = self.viz_manager.list_records()
        docked = sum(1 for r in records if r.window_mode == "docked")
        floating = len(records) - docked

        collapsed_map = {
            r.viz_id: bool(getattr(self.viz_manager._windows.get(r.viz_id), "is_collapsed", False))
            for r in records
        }
        self._page_viz.refresh_records(records, collapsed_map)

        browsers = self.workspace.primary_browsers + self.workspace.extra_browsers
        frozen = sum(1 for b in browsers if b.is_frozen())
        self._page_multisearch.update_active_sessions(len(browsers))

        task_running = self._active_agent_req_id is not None
        self._page_overview.update_overview_metrics(
            mcp_running=self.workspace.mcp_running,
            mcp_port=self.workspace.config.mcp_port,
            mcp_calls=self.bridge.total_mcp_calls,
            agent_active=self.bridge.mcp_connected_ever or task_running,
            viz_total=len(records),
            viz_floating=floating,
            viz_docked=docked,
            browser_total=len(browsers),
            browser_frozen=frozen,
            active_task_label=self._active_agent_req_id or "No active task",
            task_running=task_running,
        )

    # --- Workspace / Multi-Search Actions ---

    def _on_window_mode_changed(self) -> None:
        self.workspace.window_mode = self._mode_combo.currentData() or "floating"

    def ensure_commander_hud(self) -> CommanderWindow:
        if self.workspace.commander_window is None:
            cmd = CommanderWindow(
                self.workspace,
                self.viz_manager,
                self.bridge,
                restore_last_urls=False,
            )
            self.workspace.commander_window = cmd
        self.workspace.commander_window.show()
        self.workspace.commander_window.raise_()
        return self.workspace.commander_window

    def attach_to_embedded_canvas(self, widget: QWidget) -> None:
        self._mdi_area.addSubWindow(widget)
        widget.show()
        self._page_viz.show_docked_tab()
        self._switch_page(1)

    def _open_saved_workspace(self, name: str) -> None:
        idx = self._layout_combo.findText(name)
        if idx >= 0:
            self._layout_combo.setCurrentIndex(idx)
            self.launch_workspace()

    def launch_workspace(self) -> None:
        self.workspace.editor_active = False
        self.workspace.window_mode = self._mode_combo.currentData() or "floating"

        for old in list(self.workspace.primary_browsers):
            old.close()
        self.workspace.primary_browsers.clear()

        use_custom_csv = self._layout_combo.currentIndex() > 0
        if use_custom_csv:
            import pandas as pd

            csv_path = self.workspace.store.layout_csv_path(self._layout_combo.currentText())
            data1 = pd.read_csv(csv_path)
            has_explicit_csv_geo = True
        else:
            defaults: dict[str, list[str]] = {"name": [], "url": [], "geometry": []}
            if self._cb_ddg.isChecked():
                defaults["name"].append("duckduckgo")
                defaults["url"].append("https://duckduckgo.com/?q={query}")
                defaults["geometry"].append("auto")
            if self._cb_wiki.isChecked():
                defaults["name"].append("wikipedia")
                defaults["url"].append(
                    "https://en.wikipedia.org/w/index.php?fulltext=1&search={query}&title=Special%3ASearch&ns0=1"
                )
                defaults["geometry"].append("auto")
            if self._cb_yt.isChecked():
                defaults["name"].append("youtube")
                defaults["url"].append("https://www.youtube.com/results?search_query={query}")
                defaults["geometry"].append("auto")
            if self._cb_bing.isChecked():
                defaults["name"].append("bing")
                defaults["url"].append("https://www.bing.com/search?q={query}")
                defaults["geometry"].append("auto")
            if self._cb_google.isChecked():
                defaults["name"].append("google")
                defaults["url"].append("https://www.google.com/search?q={query}")
                defaults["geometry"].append("auto")
            if self._cb_images.isChecked():
                defaults["name"].append("g-images")
                defaults["url"].append("https://www.google.com/search?tbm=isch&q={query}")
                defaults["geometry"].append("auto")
            data1 = defaults
            has_explicit_csv_geo = False

        self.workspace.url_templates = [str(u).strip() for u in data1["url"]]
        self.workspace.geometries = [str(g).strip() for g in data1["geometry"]]

        if self._cb_gpt.isChecked():
            self.workspace.gpt_enabled = True
            if self.workspace.chatgpt_window is None:
                self.workspace.chatgpt_window = ChatGptWindow()

        for url0, nam in zip(self.workspace.url_templates, data1["name"]):
            browser = BrowserWindow(self.workspace)
            browser.configure_runtime_mode(allow_close=True)
            browser.apply_hud_settings(self.workspace.hud_settings)
            browser.setWindowTitle(str(nam))
            browser.navigate_to(url0)
            self.workspace.primary_browsers.append(browser)

        tile_preset = self._tile_combo.currentData() or "grid"

        if self.workspace.window_mode == "docked":
            for browser in self.workspace.primary_browsers:
                self.attach_to_embedded_canvas(browser)
            if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
                self.attach_to_embedded_canvas(self.workspace.chatgpt_window)
            self._mdi_area.tileSubWindows()
        else:
            widgets: list[QWidget] = list(self.workspace.primary_browsers)
            if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
                widgets.append(self.workspace.chatgpt_window)

            if has_explicit_csv_geo:
                bounds = self.viz_manager.layout_engine.get_workspace_bounds()
                for browser, geo0 in zip(self.workspace.primary_browsers, self.workspace.geometries):
                    parts = [int(r) for r in geo0.split(",")]
                    if len(parts) == 4:
                        px = max(bounds.x(), min(parts[0], bounds.x() + bounds.width() - 300))
                        py = max(bounds.y(), min(parts[1], bounds.y() + bounds.height() - 220))
                        pw = min(parts[2], bounds.width())
                        ph = min(parts[3], bounds.height())
                        browser.setGeometry(px, py, pw, ph)
                if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
                    self.workspace.chatgpt_window.show()
            else:
                self.viz_manager.layout_engine.tile_widgets(widgets, layout=tile_preset)

            for w in widgets:
                w.show()
                w.raise_()
                w.activateWindow()

        self.ensure_commander_hud()
        self._refresh_all_metrics()
        self._append_stream(
            "SYS",
            f"Launched {len(self.workspace.primary_browsers)} panes ({self.workspace.window_mode}, preset={tile_preset})",
        )

    def _on_quick_search(self) -> None:
        query = self._quick_search_input.text().strip()
        if query:
            self._run_query(query)

    def _on_quick_ask_ai(self) -> None:
        query = self._quick_search_input.text().strip()
        if not query:
            self._quick_search_input.setFocus()
            return
        self._ask_ai_query(query)

    def _ask_ai_query(self, query: str) -> None:
        ao = self.workspace.agent_orchestrator
        if ao is not None:
            ao.ask(query, source="console")
            self.workspace.store.add_search_query(query, mode="agent")
            self._append_stream("AGENT", query)
            self._refresh_all_metrics()
        else:
            self._run_query(query)

    def _run_query(self, query: str) -> None:
        if not self.workspace.primary_browsers:
            self.launch_workspace()
        cmd = self.ensure_commander_hud()
        cmd.form7.lineEdit.setText(query)
        cmd.search()
        if self.workspace.visual_engine is not None:
            self.workspace.visual_engine.process_request(target_id="*", user_request=query)
        self._append_stream("SEARCH", query)
        self._refresh_all_metrics()

    def _on_voice_search(self) -> None:
        if self.workspace.voice_controller is not None:
            self.workspace.voice_controller.pause_for_microphone()
        self._quick_search_input.setText("Listening...")
        Thread(target=self._recognize_speech_worker, daemon=True).start()

    def _recognize_speech_worker(self) -> None:
        import speech_recognition as sr

        rec = sr.Recognizer()
        try:
            with sr.Microphone() as src:
                audio = rec.listen(src)
                text = rec.recognize_google(audio)
        except Exception as exc:
            text = f"Voice error: {exc}"
        self.bridge.voice_text_ready.emit(text)

    @Slot(str)
    def _on_voice_text(self, text: str) -> None:
        self._quick_search_input.setText(text)
        self._page_overview.command_input.setText(text)
        self._append_stream("VOICE", text)

    def _on_google_explore(self) -> None:
        query = self._quick_search_input.text().strip()
        if query:
            self._run_google_explore_query(query)

    def _run_google_explore_query(self, query: str) -> None:
        if not query:
            return
        if not self.workspace.primary_browsers:
            self.launch_workspace()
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
            except Exception:
                results = []
            self.bridge.explore_urls_ready.emit(results)

        Thread(target=_worker, daemon=True).start()
        self.workspace.store.add_search_query(query, mode="google_explore")
        self._append_stream("EXPLORE", query)

    @Slot(list)
    def _on_explore_urls(self, urls: list[str]) -> None:
        if self.viz_manager is not None and getattr(self.viz_manager, "_windows", None):
            self.viz_manager.close_visualization(close_all=True)
        hc = self.workspace.hud_coordinator
        if hc is not None and hasattr(hc, "close_floating_huds"):
            hc.close_floating_huds()
        all_browsers = self.workspace.primary_browsers + self.workspace.extra_browsers
        for browser, url in zip(all_browsers, urls):
            if not browser.is_frozen():
                browser.navigate_to(url)
                browser.raise_()
        if getattr(self, "_explore_pending", False):
            self._explore_pending = False
            q = getattr(self, "_last_explore_query", "")
            if self.workspace.voice_controller is not None:
                self.workspace.voice_controller.on_ui_search_completed(
                    q,
                    result_count=len(urls),
                )
            if self.workspace.visual_engine is not None and q:
                self.workspace.visual_engine.process_request(
                    target_id="*",
                    user_request=q,
                    page_urls=urls,
                )

    def _spawn_extra_browser(self) -> None:
        browser = BrowserWindow(self.workspace)
        browser.configure_runtime_mode(allow_close=True)
        browser.apply_hud_settings(self.workspace.hud_settings)
        self.workspace.extra_browsers.append(browser)
        if self.workspace.window_mode == "docked":
            self.attach_to_embedded_canvas(browser)
        else:
            browser.show()
        self._refresh_all_metrics()

    def _reset_browser_urls(self) -> None:
        for obj, url in zip(self.workspace.primary_browsers, self.workspace.url_templates):
            obj.navigate_to(url)

    def _organise_browsers(self) -> None:
        preset = self._tile_combo.currentData() or "grid"
        if self.workspace.window_mode == "docked":
            self._mdi_area.tileSubWindows()
        else:
            self.viz_manager.arrange_workspace(preset)

    def _toggle_minimize_all(self) -> None:
        if self.workspace.commander_window is not None:
            self.workspace.commander_window.minimiser()
        else:
            self.viz_manager.minimize_all()

    def _take_screenshot(self) -> None:
        from pyautogui import screenshot as capture_screen

        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"vision_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        capture_screen().save(str(SCREENSHOTS_DIR / fname))
        self._append_stream("SHOT", f"Saved {fname}")

    def _open_screenshots_dir(self) -> None:
        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(SCREENSHOTS_DIR))

    def _open_notes(self) -> None:
        self.workspace.notes_window = NotesWindow()
        self.workspace.notes_window.show()

    def _open_perf_profiler_hud(self) -> None:
        if getattr(self, "_dev_perf_hud", None) is None:
            from vision.core.performance_manager import PerformanceManager
            from vision.monitoring.performance_profiler import PerformanceProfilerHud

            pm = self.workspace.performance_manager or PerformanceManager()
            self._dev_perf_hud = PerformanceProfilerHud(pm)
        self._dev_perf_hud.show()
        self._dev_perf_hud.raise_()

    def _toggle_system_stats_hud(self) -> None:
        sh = self.workspace.system_stats_hud
        if sh is None:
            return
        if sh.isVisible():
            sh.hide()
            self._append_stream("HUD", "Hid top-right system telemetry HUD")
        else:
            sh.snap_to_top_right()
            sh.show()
            sh.raise_()
            self._append_stream("HUD", "Shown top-right system telemetry HUD")

    def _clear_browser_cache(self) -> None:
        for b in self.workspace.primary_browsers + self.workspace.extra_browsers:
            b.form_designer.webEngineView_5.page().profile().clearHttpCache()
            b.form_designer.webEngineView_5.page().history().clear()
        self._append_stream("SYS", "Cleared browser HTTP cache & history")

    # --- Layout Designer ---

    def create_layout_instance(self) -> None:
        self.workspace.editor_active = True
        b = BrowserWindow(self.workspace)
        b.configure_draft_mode()
        self.workspace.designer_drafts.append(b)
        b.show()

    def append_layout_row(self, name: str, url: str, geo: str) -> None:
        self._page_multisearch.append_row(name, url, geo)
        self._switch_page(2)

    def _save_custom_layout(self) -> None:
        ws_title = self._ws_name_input.text().strip()
        if not ws_title:
            self._append_stream("WARN", "Workspace name required to save layout.")
            self._ws_name_input.setFocus()
            return
        if ws_title not in self._saved_layouts:
            self._saved_layouts.append(ws_title)
            self.workspace.store.save_layouts_list(self._saved_layouts)
        csv_path = self.workspace.store.layout_csv_path(ws_title)
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["name", "url", "geometry"])
            for row in range(self._layout_table.rowCount()):
                writer.writerow(
                    [
                        (self._layout_table.item(row, c).text() if self._layout_table.item(row, c) else "")
                        for c in range(3)
                    ]
                )
        self._page_multisearch.refresh_saved_workspaces(self._saved_layouts)
        self._append_stream("SYS", f"Saved custom layout '{ws_title}'")

    def _delete_workspace_by_name(self, name: str) -> None:
        csv_path = self.workspace.store.layout_csv_path(name)
        if csv_path.exists():
            csv_path.unlink()
        if name in self._saved_layouts:
            self._saved_layouts.remove(name)
            self.workspace.store.save_layouts_list(self._saved_layouts)
        self._page_multisearch.refresh_saved_workspaces(self._saved_layouts)
        self._append_stream("SYS", f"Deleted workspace '{name}'")

    def _apply_dpi(self) -> None:
        if not ConfirmationDialog.ask(
            self,
            "Apply DPI Scaling",
            "Changing Qt DPI scaling restarts VISION. Continue?",
            confirm_label="Restart Now",
            danger=False,
        ):
            return
        scale_map = {0: 2.5, 1: 1.25, 2: 1.0, 3: 1.042, 4: 0.89}
        dp = scale_map.get(self._dpi_combo.currentIndex(), 1.0)
        env = os.environ.copy()
        env["QT_SCALE_FACTOR"] = str(dp)
        subprocess.Popen([sys.executable, sys.argv[0]], env=env)
        QApplication.quit()

    # --- Research & History Helpers ---

    def _refresh_history_lists(self) -> None:
        self._page_research.refresh_all()

    def _open_webpage_hud(self, title: str, url: str) -> None:
        self.viz_manager.create_or_replace(
            viz_type="webpage",
            title=title,
            payload={"url": url, "zoom": 0.85, "pinned": False},
        )

    def _reopen_saved_viz(self, rec: VisualizationRecord) -> None:
        self.viz_manager.create_or_replace(
            viz_type=rec.viz_type,
            title=rec.title,
            payload=rec.payload,
            viz_id=rec.viz_id,
            geometry=rec.geometry,
            window_mode=rec.window_mode,
        )

    # --- MCP Config & Demo Visuals ---

    def _copy_stdio_config(self) -> None:
        snippet = json.dumps(
            {
                "vision": {
                    "command": sys.executable,
                    "args": [str(ROOT_DIR / "vision_mcp_stdio.py")],
                    "env": {"VISION_MCP_URL": self.workspace.mcp_url},
                }
            },
            indent=2,
        )
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(snippet)
        self._append_stream("MCP", "Copied Antigravity Stdio MCP config to clipboard")

    def _copy_http_config(self) -> None:
        snippet = json.dumps({"vision": {"url": self.workspace.mcp_url}}, indent=2)
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(snippet)
        self._append_stream("MCP", "Copied HTTP MCP config to clipboard")

    def run_demo_visualization(self) -> None:
        self._spawn_sample("comparison")
        self._spawn_sample("diagram")

    def _spawn_sample(self, kind: str) -> None:
        if kind == "information":
            payload = InformationPayload(
                summary="### VISION Visual Intelligence\nModel-independent desktop HUD driven by external AI agents over **FastMCP**.",
                facts=[
                    {"label": "Transport", "value": "Streamable HTTP + Stdio"},
                    {"label": "Renderer", "value": "Qt WebEngine + QWebChannel"},
                    {"label": "Theme", "value": self._current_theme.label},
                ],
                tags=["FastMCP", "PySide6", "JARVIS-HUD"],
            ).model_dump()
            title = "VISION Architecture Overview"
        elif kind == "circular_scanner":
            payload = CircularScannerPayload(
                core_title="POWER CORE",
                core_value="CLASS-OMEGA",
                core_subtitle="J.A.R.V.I.S. SCAN",
                status="ACTIVE SCAN",
                scan_mode="orbit",
                metrics=[
                    {"label": "INTELLECT", "value": "99%", "status": "active"},
                    {"label": "SORCERY", "value": "94%", "status": "nominal"},
                    {"label": "ARMOR", "value": "96%", "status": "nominal"},
                    {"label": "THREAT", "value": "HIGH", "status": "warning"},
                ],
            ).model_dump()
            title = "Circular Telemetry Scanner"
        elif kind == "comparison":
            payload = ComparisonPayload(
                entities=[
                    {"id": "4050", "name": "RTX 4050", "badge": "Ada"},
                    {"id": "4060", "name": "RTX 4060", "badge": "Ada"},
                    {"id": "7600", "name": "RX 7600", "badge": "RDNA3"},
                ],
                criteria=[
                    {"key": "vram", "label": "VRAM", "unit": "GB", "higher_is_better": True},
                    {"key": "tdp", "label": "TDP", "unit": "W", "higher_is_better": False},
                    {"key": "bus", "label": "Memory Bus", "unit": "bit", "higher_is_better": True},
                ],
                values={
                    "4050": {"vram": 6, "tdp": 115, "bus": 96},
                    "4060": {"vram": 8, "tdp": 115, "bus": 128},
                    "7600": {"vram": 8, "tdp": 165, "bus": 128},
                },
                verdict="RTX 4060 leads on efficiency; RX 7600 matches 8 GB VRAM at higher TDP.",
            ).model_dump()
            title = "GPU Architecture Comparison"
        elif kind == "chart":
            payload = ChartPayload(
                chart_type="bar",
                x_label="Model",
                y_label="Tokens / sec",
                series=[
                    {"name": "FP16", "x": ["Llama-8B", "Qwen-14B", "Mistral-7B"], "y": [112, 68, 124]},
                    {"name": "INT4", "x": ["Llama-8B", "Qwen-14B", "Mistral-7B"], "y": [215, 134, 238]},
                ],
            ).model_dump()
            title = "Local Inference Throughput"
        elif kind == "diagram":
            payload = DiagramPayload(
                diagram_type="flowchart",
                mermaid_code=(
                    "flowchart LR\n"
                    "  Agent[Antigravity / Gemini / Claude] -->|FastMCP| Bridge[GuiCommandBridge]\n"
                    "  Bridge -->|Queued Signal| VM[VisualizationManager]\n"
                    "  VM --> Web[QWebEngineView + QWebChannel]\n"
                    "  VM --> Store[(SQLite StateStore)]"
                ),
                caption="Thread-safe FastMCP to PySide6 Visual Pipeline",
            ).model_dump()
            title = "VISION MCP Pipeline"
        elif kind == "knowledge_graph":
            payload = KnowledgeGraphPayload(
                nodes=[
                    {"id": "antigravity", "label": "Antigravity", "group": "Agent"},
                    {"id": "fastmcp", "label": "FastMCP", "group": "Protocol"},
                    {"id": "vision", "label": "VISION HUD", "group": "Platform"},
                    {"id": "plotly", "label": "Plotly.js", "group": "Renderer"},
                    {"id": "mermaid", "label": "Mermaid.js", "group": "Renderer"},
                ],
                edges=[
                    {"source": "antigravity", "target": "fastmcp", "label": "invokes"},
                    {"source": "fastmcp", "target": "vision", "label": "dispatches"},
                    {"source": "vision", "target": "plotly", "label": "renders"},
                    {"source": "vision", "target": "mermaid", "label": "renders"},
                ],
            ).model_dump()
            title = "Agentic Visual Topology"
        elif kind == "research":
            payload = ResearchPayload(
                query="NVIDIA Blackwell Architecture Improvements",
                summary="Blackwell introduces dual-reticle 208B-transistor dies connected via 10 TB/s NV-HBI, FP4 Tensor Cores, and 5th-gen NVLink.",
                overall_confidence=0.92,
                findings=[
                    {
                        "claim": "Up to 20 petaFLOPS FP4 AI performance per GPU",
                        "status": "verified",
                        "confidence": 0.95,
                        "evidence": "2nd-Gen Transformer Engine with micro-tensor scaling.",
                    },
                    {
                        "claim": "192 GB HBM3e with 8 TB/s memory bandwidth per B200",
                        "status": "verified",
                        "confidence": 0.94,
                        "evidence": "Confirmed across NVIDIA Blackwell architecture brief.",
                    },
                ],
                results=[
                    {
                        "title": "NVIDIA Blackwell Architecture Technical Brief",
                        "url": "https://www.nvidia.com/en-us/data-center/technologies/blackwell-architecture/",
                        "source": "nvidia.com",
                        "snippet": "208 billion transistors, dual-die 10 TB/s chip-to-chip interconnect, and 1.8 TB/s NVLink.",
                        "verified": True,
                        "confidence": 0.97,
                    }
                ],
                related_topics=["NVLink 5", "FP4 Quantization", "GB200 NVL72", "Hopper H100"],
            ).model_dump()
            title = "Research Synthesis // Blackwell"
        elif kind == "custom_hud":
            payload = CustomHudPayload(
                html="""
                <div style="border:1px solid rgba(34,211,238,0.4);border-radius:8px;padding:16px;background:rgba(5,20,30,0.75);">
                  <div style="font-family:monospace;color:#14E8C1;font-size:11px;letter-spacing:2px;">CUSTOM HOLOGRAPHIC WIDGET</div>
                  <h2 style="margin:8px 0 4px;color:#ECF8FC;">J.A.R.V.I.S. Telemetry Core</h2>
                  <p style="color:#7DA3B3;font-size:13px;">Rendered inside an origin-isolated sandboxed iframe with zero bridge privileges.</p>
                </div>
                """,
                css="",
                js="",
            ).model_dump()
            title = "Custom Holographic Telemetry"
        else:
            payload = TimelinePayload(
                events=[
                    {"id": "v1", "date": "v1.1", "title": "Multi-Search Grid", "category": "Legacy"},
                    {"id": "v17", "date": "v1.71", "title": "Responsive & Notes", "category": "Core"},
                    {"id": "v2", "date": "v1.72", "title": "Neural Command Center", "category": "Agentic"},
                ]
            ).model_dump()
            title = "VISION Evolution Timeline"

        self.viz_manager.create_or_replace(
            viz_type=kind,  # type: ignore[arg-type]
            title=title,
            payload=payload,
        )
        if self.workspace.voice_controller is not None:
            self.workspace.voice_controller.on_hud_event(
                "viz.create",
                {"viz_type": kind, "title": title, "payload": payload},
            )

    # --- Floating HUD Hide/Restore Lifecycle ---

    def _hide_huds_for_console(self) -> None:
        """Hide active floating HUDs and top-right system telemetry while Console is open."""
        for vid, win in list(self.viz_manager._windows.items()):
            rec = self.viz_manager._records.get(vid)
            if rec is not None and rec.window_mode != "floating":
                continue
            try:
                if win.isVisible():
                    self._console_hidden_viz_ids.add(vid)
                    if hasattr(win, "animated_hide"):
                        win.animated_hide()
                    else:
                        win.hide()
            except RuntimeError:
                pass
        hc = getattr(self.workspace, "hud_coordinator", None)
        if hc is not None:
            for cat, hud in list(getattr(hc, "_huds", {}).items()):
                try:
                    if hud.isVisible():
                        self._console_hidden_native_huds.add(cat)
                        hud.hide()
                except RuntimeError:
                    pass
        stats_hud = self.workspace.system_stats_hud
        if stats_hud is not None:
            try:
                if stats_hud.isVisible():
                    self._stats_hud_hidden_by_console = True
                    stats_hud.hide()
            except RuntimeError:
                pass

    def _restore_huds_from_console(self) -> None:
        """Restore floating HUDs that were hidden when the Console was opened."""
        for vid in list(self._console_hidden_viz_ids):
            win = self.viz_manager._windows.get(vid)
            if win is not None:
                try:
                    if hasattr(win, "animated_show"):
                        win.animated_show()
                    else:
                        win.show()
                except RuntimeError:
                    pass
        self._console_hidden_viz_ids.clear()
        hc = getattr(self.workspace, "hud_coordinator", None)
        if hc is not None:
            for cat in list(self._console_hidden_native_huds):
                hud = getattr(hc, "_huds", {}).get(cat)
                if hud is not None:
                    try:
                        hud.show()
                    except RuntimeError:
                        pass
        self._console_hidden_native_huds.clear()
        if self._stats_hud_hidden_by_console:
            self._stats_hud_hidden_by_console = False
            stats_hud = self.workspace.system_stats_hud
            if stats_hud is not None and self.workspace.agent_settings.show_system_hud:
                try:
                    stats_hud.show()
                except RuntimeError:
                    pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if hasattr(self, "_clock_timer") and not self._clock_timer.isActive():
            self._update_clock()
            self._clock_timer.start(1000)
        self._hide_huds_for_console()

    def hideEvent(self, event) -> None:
        if hasattr(self, "_clock_timer") and self._clock_timer.isActive():
            self._clock_timer.stop()
        self._restore_huds_from_console()
        super().hideEvent(event)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                self._restore_huds_from_console()
            elif self.isVisible():
                self._hide_huds_for_console()
        super().changeEvent(event)

    def closeEvent(self, event) -> None:
        if self.workspace.commander_window is not None:
            event.ignore()
            self.hide()
            return
        self._restore_huds_from_console()
        if self.workspace.visual_engine is not None and hasattr(self, "_console_visual_gallery"):
            self.workspace.visual_engine.unregister_gallery("*", self._console_visual_gallery)
        self.workspace.console_window = None
        super().closeEvent(event)
