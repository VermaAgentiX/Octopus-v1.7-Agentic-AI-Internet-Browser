"""Unified Nexus OS / AgentFlow Studio-inspired Command Console for Octopus."""

from __future__ import annotations

import csv
import ctypes
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime
from threading import Thread
from typing import TYPE_CHECKING

import pandas as pd
from PySide6.QtCore import QTimer, QUrl, Qt, Slot
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMdiArea,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from octopus.config import IMAGES_DIR, ROOT_DIR, SCREENSHOTS_DIR
from octopus.core.models import (
    ChartPayload,
    CircularScannerPayload,
    ComparisonPayload,
    CustomHudPayload,
    DiagramPayload,
    HudSettings,
    InformationPayload,
    KnowledgeGraphPayload,
    ResearchPayload,
    TimelinePayload,
)
from octopus.ui.browser_window import BrowserWindow
from octopus.ui.chatgpt_window import ChatGptWindow
from octopus.ui.commander_window import CommanderWindow, create_pdf_from_images
from octopus.ui.hud_toast import HolographicToast
from octopus.ui.notes_window import NotesWindow
from octopus.ui.theme import THEMES, ThemeSpec, build_nexus_stylesheet

if TYPE_CHECKING:
    from octopus.bridge.qt_bridge import GuiCommandBridge
    from octopus.core.viz_manager import VisualizationManager
    from octopus.core.workspace_manager import WorkspaceManager


def _make_frame(role: str) -> QFrame:
    f = QFrame()
    f.setProperty("nexusRole", role)
    return f


def _make_label(text: str, tone: str | None = None) -> QLabel:
    lbl = QLabel(text)
    if tone:
        lbl.setProperty("nexusTone", tone)
    return lbl


def _make_btn(text: str, kind: str | None = None) -> QPushButton:
    btn = QPushButton(text)
    if kind:
        btn.setProperty("nexusBtn", kind)
    return btn


class NexusConsoleWindow(QMainWindow):
    """Main Octopus Command Console styled identically to Nexus OS & AgentFlow Studio."""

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
        self._sidebar_collapsed = False
        self._saved_layouts = self.workspace.store.load_layouts_list()
        self._active_toasts: list[HolographicToast] = []

        self.setWindowTitle("OCTOPUS // J.A.R.V.I.S. Agentic Visual Intelligence")
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1480, 880)
        self.setMinimumSize(1120, 700)

        self._build_shell()
        self._wire_signals()
        self._apply_theme(self._current_theme.name)
        self._refresh_all_metrics()
        self._append_stream(
            "FASTMCP" if self.workspace.mcp_running else "WARN",
            f"Uplink active at {self.workspace.mcp_url}"
            if self.workspace.mcp_running
            else "MCP server offline",
        )
        self._append_stream("SYS", f"Web HUD assets serving at {self.workspace.web_assets_url}")

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start(1000)
        self._update_clock()

    def _build_shell(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(10)

        # 1. Left Navigation Rail
        self._sidebar = self._build_sidebar()
        outer.addWidget(self._sidebar)

        # 2. Center Main Column (Top Bar + Stacked Pages)
        center_col = QVBoxLayout()
        center_col.setSpacing(10)
        center_col.addWidget(self._build_topbar())

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_command_deck_page())
        self._stack.addWidget(self._build_visual_canvas_page())
        self._stack.addWidget(self._build_layout_designer_page())
        self._stack.addWidget(self._build_research_history_page())
        self._stack.addWidget(self._build_mcp_uplink_page())
        self._stack.addWidget(self._build_system_settings_page())
        self._stack.addWidget(self._build_ai_assistant_page())
        center_col.addWidget(self._stack, 1)
        outer.addLayout(center_col, 1)

        # 3. Right Live HUD & MCP Stream Dock
        self._stream_dock = self._build_stream_dock()
        outer.addWidget(self._stream_dock)

        # Ctrl+K focuses quick search
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._quick_search_input.setFocus)

    def _build_sidebar(self) -> QFrame:
        frame = _make_frame("panel")
        frame.setFixedWidth(220)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        head_row = QHBoxLayout()
        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        self._lbl_brand = _make_label("OCTOPUS HUD", "brand")
        self._lbl_brand_sub = _make_label("// J.A.R.V.I.S. CORE", "muted")
        brand_col.addWidget(self._lbl_brand)
        brand_col.addWidget(self._lbl_brand_sub)
        head_row.addLayout(brand_col, 1)

        self._btn_collapse = _make_btn("«", "accent")
        self._btn_collapse.setFixedSize(28, 28)
        self._btn_collapse.clicked.connect(self._toggle_sidebar)
        head_row.addWidget(self._btn_collapse)
        lay.addLayout(head_row)

        self._lbl_nav_head = _make_label("WORKSPACE", "tag")
        lay.addWidget(self._lbl_nav_head)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        nav_defs = [
            ("01 Command Deck", "01"),
            ("02 Visual HUDs", "02"),
            ("03 Multi-Search Grid", "03"),
            ("04 Research / History", "04"),
            ("05 MCP Uplink", "05"),
            ("06 System & HUD", "06"),
            ("07 Local AI (Qwen2.5)", "07"),
        ]
        self._nav_buttons: list[tuple[QPushButton, str, str]] = []
        for idx, (full_txt, short_txt) in enumerate(nav_defs):
            btn = _make_btn(full_txt, "nav")
            btn.setCheckable(True)
            if idx == 0:
                btn.setChecked(True)
            btn.clicked.connect(lambda _chk=False, i=idx: self._switch_page(i))
            self._nav_group.addButton(btn, idx)
            lay.addWidget(btn)
            self._nav_buttons.append((btn, full_txt, short_txt))

        lay.addStretch(1)

        self._lbl_side_tele = _make_label("LIVE TELEMETRY", "tag")
        lay.addWidget(self._lbl_side_tele)

        self._lbl_side_viz = _make_label("ACTIVE VIZ: 0", "muted")
        self._bar_viz = QProgressBar()
        self._bar_viz.setTextVisible(False)
        self._bar_viz.setRange(0, 10)
        lay.addWidget(self._lbl_side_viz)
        lay.addWidget(self._bar_viz)

        self._lbl_side_browsers = _make_label("BROWSERS: 0", "muted")
        self._bar_browsers = QProgressBar()
        self._bar_browsers.setTextVisible(False)
        self._bar_browsers.setRange(0, 10)
        lay.addWidget(self._lbl_side_browsers)
        lay.addWidget(self._bar_browsers)

        self._lbl_side_mcp = _make_label(
            f"● FASTMCP :{self.workspace.config.mcp_port} ONLINE"
            if self.workspace.mcp_running
            else "● FASTMCP OFFLINE",
            "online",
        )
        lay.addWidget(self._lbl_side_mcp)
        return frame

    def _build_topbar(self) -> QFrame:
        bar = _make_frame("panel")
        bar.setFixedHeight(58)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(8)

        left_col = QVBoxLayout()
        left_col.setSpacing(1)
        self._lbl_sys_online = _make_label("◈ J.A.R.V.I.S. ONLINE // OCTOPUS v2.1", "online")
        host_meta = (
            f"HOST: {platform.node()}  ·  {self.workspace.screen_width}x"
            f"{self.workspace.screen_height}"
        )
        self._lbl_host_meta = _make_label(host_meta, "muted")
        left_col.addWidget(self._lbl_sys_online)
        left_col.addWidget(self._lbl_host_meta)
        lay.addLayout(left_col)

        lay.addSpacing(4)

        self._quick_search_input = QLineEdit()
        self._quick_search_input.setPlaceholderText("Ctrl+K: Ask Qwen2.5 7B AI or search...")
        self._quick_search_input.setMinimumWidth(150)
        self._quick_search_input.returnPressed.connect(self._on_quick_search)
        lay.addWidget(self._quick_search_input, 1)

        self._btn_top_ask_ai = _make_btn("ASK AI", "primary")
        self._btn_top_ask_ai.setToolTip("Ask local Qwen2.5 7B (Ollama) to show info using Octopus HUDs")
        self._btn_top_ask_ai.clicked.connect(self._on_quick_ask_ai)
        lay.addWidget(self._btn_top_ask_ai)

        self._btn_top_ai_mode = _make_btn("AI ON", "accent")
        self._btn_top_ai_mode.setCheckable(True)
        self._btn_top_ai_mode.setChecked(True)
        self._btn_top_ai_mode.setToolTip("When ON, Enter in this bar asks local Qwen2.5 7B AI")
        self._btn_top_ai_mode.toggled.connect(
            lambda checked: self._btn_top_ai_mode.setText("AI ON" if checked else "AI OFF")
        )
        lay.addWidget(self._btn_top_ai_mode)

        btn_mic = _make_btn("MIC", "accent")
        btn_mic.setToolTip("Voice Search")
        btn_mic.clicked.connect(self._on_voice_search)
        lay.addWidget(btn_mic)

        btn_explore = _make_btn("GO", "accent")
        btn_explore.setToolTip("Google Explore across panes")
        btn_explore.clicked.connect(self._on_google_explore)
        lay.addWidget(btn_explore)

        self._btn_mcp_pill = _make_btn(
            f"● MCP :{self.workspace.config.mcp_port} | 0",
            "primary" if self.workspace.mcp_running else "danger",
        )
        self._btn_mcp_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._btn_mcp_pill.clicked.connect(lambda: self._switch_page(4))
        lay.addWidget(self._btn_mcp_pill)

        self._lbl_clock = _make_label("00:00:00", "brand")
        self._lbl_clock.setStyleSheet("font-size: 13px; font-weight: 700; background: transparent;")
        lay.addWidget(self._lbl_clock)

        self._theme_combo = QComboBox()
        self._theme_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        for key, spec in THEMES.items():
            self._theme_combo.addItem(spec.label, key)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_combo_changed)
        lay.addWidget(self._theme_combo)

        self._btn_toggle_stream = _make_btn("STREAM")
        self._btn_toggle_stream.setCheckable(True)
        self._btn_toggle_stream.setChecked(True)
        self._btn_toggle_stream.clicked.connect(
            lambda checked: self._stream_dock.setVisible(checked)
        )
        lay.addWidget(self._btn_toggle_stream)
        return bar

    def _build_command_deck_page(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(0, 0, 4, 0)
        root.setSpacing(12)

        # Hero Card
        hero = _make_frame("hero")
        hero_lay = QHBoxLayout(hero)
        hero_lay.setContentsMargins(22, 18, 22, 18)
        hero_lay.setSpacing(16)

        hero_left = QVBoxLayout()
        hero_left.setSpacing(6)
        hero_left.addWidget(_make_label("◈ J.A.R.V.I.S. ONLINE // HOLOGRAPHIC.INTELLIGENCE", "online"))
        hero_left.addWidget(_make_label("// OCTOPUS VISUAL ENGINE", "tag"))
        hero_left.addWidget(_make_label("OCTOPUS HOLOGRAPHIC CORE", "heroTitle"))
        hero_left.addWidget(
            _make_label(
                "Model-Independent J.A.R.V.I.S. HUD  ·  Floating Translucent Overlays  ·  FastMCP Uplink",
                "muted",
            )
        )
        chips_row = QHBoxLayout()
        for chip_txt in ("FASTMCP :8765", "QT WEBENGINE", "MULTI-SEARCH", "QWEBCHANNEL"):
            chips_row.addWidget(_make_label(chip_txt, "chip"))
        chips_row.addStretch(1)
        hero_left.addLayout(chips_row)
        hero_lay.addLayout(hero_left, 1)

        hero_actions = QVBoxLayout()
        hero_actions.setSpacing(8)
        btn_ai_hero = _make_btn("ASK QWEN 2.5 AI", "primary")
        btn_ai_hero.setMinimumWidth(190)
        btn_ai_hero.clicked.connect(self._open_ai_page)
        hero_actions.addWidget(btn_ai_hero)

        btn_launch = _make_btn("LAUNCH MULTI-SEARCH", "accent")
        btn_launch.setMinimumWidth(190)
        btn_launch.clicked.connect(self.launch_workspace)
        hero_actions.addWidget(btn_launch)

        btn_demo = _make_btn("LAUNCH DEMO VIZ", "accent")
        btn_demo.clicked.connect(self.run_demo_visualization)
        hero_actions.addWidget(btn_demo)

        btn_hud = _make_btn("FLOAT COMMANDER HUD")
        btn_hud.clicked.connect(self.ensure_commander_hud)
        hero_actions.addWidget(btn_hud)
        hero_lay.addLayout(hero_actions)
        root.addWidget(hero)

        # 4 KPI Cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self._kpi_viz_val, self._kpi_viz_sub, k1 = self._make_kpi_card(
            "01 // ACTIVE VISUALIZATIONS", "0", "0 floating · 0 docked"
        )
        self._kpi_br_val, self._kpi_br_sub, k2 = self._make_kpi_card(
            "02 // BROWSER PANES", "0", "0 frozen"
        )
        self._kpi_hist_val, self._kpi_hist_sub, k3 = self._make_kpi_card(
            "03 // SEARCH HISTORY", "0", "SQLite + CSV synced"
        )
        self._kpi_mcp_val, self._kpi_mcp_sub, k4 = self._make_kpi_card(
            "04 // MCP TELEMETRY", "0 CALLS", "LAST: STANDBY"
        )
        for card in (k1, k2, k3, k4):
            kpi_row.addWidget(card)
        root.addLayout(kpi_row)

        # 2x2 Node Control Grid
        grid = QGridLayout()
        grid.setSpacing(12)

        # NODE 01 // ENGINE MATRIX
        n1 = _make_frame("card")
        n1_lay = QVBoxLayout(n1)
        n1_lay.setContentsMargins(16, 14, 16, 14)
        n1_lay.setSpacing(10)
        n1_lay.addWidget(_make_label("NODE 01 // MULTI-SEARCH ENGINE MATRIX", "tag"))

        eng_grid = QGridLayout()
        self._cb_ddg = QCheckBox("DuckDuckGo")
        self._cb_wiki = QCheckBox("Wikipedia")
        self._cb_yt = QCheckBox("YouTube")
        self._cb_bing = QCheckBox("Bing Search")
        self._cb_google = QCheckBox("Google Search")
        self._cb_images = QCheckBox("Google Images")
        self._cb_gpt = QCheckBox("ChatGPT Web")

        # Default to 4 fast, CAPTCHA-free engines in a crisp 2x2 laptop grid
        for cb in (self._cb_ddg, self._cb_wiki, self._cb_yt, self._cb_bing):
            cb.setChecked(True)
        for cb in (self._cb_google, self._cb_images, self._cb_gpt):
            cb.setChecked(False)

        eng_grid.addWidget(self._cb_ddg, 0, 0)
        eng_grid.addWidget(self._cb_wiki, 0, 1)
        eng_grid.addWidget(self._cb_yt, 1, 0)
        eng_grid.addWidget(self._cb_bing, 1, 1)
        eng_grid.addWidget(self._cb_google, 2, 0)
        eng_grid.addWidget(self._cb_images, 2, 1)
        eng_grid.addWidget(self._cb_gpt, 3, 0)
        n1_lay.addLayout(eng_grid)

        n1_btns = QHBoxLayout()
        b_start = _make_btn("CONNECT WORKSPACE", "primary")
        b_start.clicked.connect(self.launch_workspace)
        b_reset = _make_btn("RESET URLS")
        b_reset.clicked.connect(self._reset_browser_urls)
        b_new_br = _make_btn("+ NEW BROWSER", "accent")
        b_new_br.clicked.connect(self._spawn_extra_browser)
        n1_btns.addWidget(b_start)
        n1_btns.addWidget(b_new_br)
        n1_btns.addWidget(b_reset)
        n1_lay.addLayout(n1_btns)
        grid.addWidget(n1, 0, 0)

        # NODE 02 // WORKSPACE & DISPLAY
        n2 = _make_frame("card")
        n2_lay = QVBoxLayout(n2)
        n2_lay.setContentsMargins(16, 14, 16, 14)
        n2_lay.setSpacing(10)
        n2_lay.addWidget(_make_label("NODE 02 // WORKSPACE & DISPLAY CONFIG", "tag"))

        n2_form = QGridLayout()
        n2_form.setColumnStretch(0, 0)
        n2_form.setColumnStretch(1, 1)
        n2_form.setColumnStretch(2, 0)
        n2_form.addWidget(_make_label("Window Mode", "muted"), 0, 0)
        self._mode_combo = QComboBox()
        self._mode_combo.addItem("Floating Windows", "floating")
        self._mode_combo.addItem("Embedded Canvas (Docked)", "docked")
        self._mode_combo.currentIndexChanged.connect(self._on_window_mode_changed)
        n2_form.addWidget(self._mode_combo, 0, 1, 1, 2)

        n2_form.addWidget(_make_label("Saved Layout", "muted"), 1, 0)
        self._layout_combo = QComboBox()
        self._layout_combo.addItem("Default / AutoExplore")
        for ws_name in self._saved_layouts:
            self._layout_combo.addItem(ws_name)
        n2_form.addWidget(self._layout_combo, 1, 1)

        self._btn_del_ws = _make_btn("DEL", "danger")
        self._btn_del_ws.setFixedWidth(72)
        self._btn_del_ws.clicked.connect(self._delete_selected_workspace)
        n2_form.addWidget(self._btn_del_ws, 1, 2)

        n2_form.addWidget(_make_label("DPI Scale", "muted"), 2, 0)
        self._dpi_combo = QComboBox()
        self._dpi_combo.addItems(
            [
                "UHD 3840x2160 (2.5x)",
                "FHD 1920x1080 (1.25x)",
                "FHD 1920x1080 (1.0x Default)",
                "HD 1600x900 (1.04x)",
                "HD 1366x768 (0.89x)",
            ]
        )
        self._dpi_combo.setCurrentIndex(2)
        n2_form.addWidget(self._dpi_combo, 2, 1)
        b_dpi = _make_btn("SET DPI", "accent")
        b_dpi.setFixedWidth(72)
        b_dpi.clicked.connect(self._apply_dpi)
        n2_form.addWidget(b_dpi, 2, 2)
        n2_form.addWidget(_make_label("Tile Preset", "muted"), 3, 0)
        self._tile_combo = QComboBox()
        self._tile_combo.addItem("Auto Grid (Best Fit)", "grid")
        self._tile_combo.addItem("Focus Left (Main + Stack)", "focus_left")
        self._tile_combo.addItem("Focus Right (Stack + Main)", "focus_right")
        self._tile_combo.addItem("Side-by-Side Columns", "columns")
        self._tile_combo.addItem("Stacked Rows", "rows")
        n2_form.addWidget(self._tile_combo, 3, 1)
        b_tile_now = _make_btn("APPLY", "accent")
        b_tile_now.setFixedWidth(72)
        b_tile_now.clicked.connect(
            lambda: self.viz_manager.arrange_workspace(
                self._tile_combo.currentData() or "grid"
            )
        )
        n2_form.addWidget(b_tile_now, 3, 2)
        n2_lay.addLayout(n2_form)
        grid.addWidget(n2, 0, 1)

        # NODE 03 // QUICK VISUALIZATION STUDIO
        n3 = _make_frame("card")
        n3_lay = QVBoxLayout(n3)
        n3_lay.setContentsMargins(16, 14, 16, 14)
        n3_lay.setSpacing(10)
        n3_lay.addWidget(_make_label("NODE 03 // VISUALIZATION STUDIO", "tag"))

        v_grid = QGridLayout()
        viz_buttons = [
            ("INFO HUD", lambda: self._spawn_sample("information")),
            ("SCANNER RING", lambda: self._spawn_sample("circular_scanner")),
            ("COMPARISON", lambda: self._spawn_sample("comparison")),
            ("CHART HUD", lambda: self._spawn_sample("chart")),
            ("DIAGRAM HUD", lambda: self._spawn_sample("diagram")),
            ("KNOWLEDGE GRAPH", lambda: self._spawn_sample("knowledge_graph")),
            ("TIMELINE HUD", lambda: self._spawn_sample("timeline")),
            ("RESEARCH HUD", lambda: self._spawn_sample("research")),
            ("CUSTOM HUD", lambda: self._spawn_sample("custom_hud")),
        ]
        for idx, (label, fn) in enumerate(viz_buttons):
            b = _make_btn(label, "accent")
            b.clicked.connect(fn)
            v_grid.addWidget(b, idx // 3, idx % 3)
        n3_lay.addLayout(v_grid)

        n3_ctrl = QHBoxLayout()
        b_org = _make_btn("ORGANISE")
        b_org.clicked.connect(self._organise_browsers)
        b_min = _make_btn("MINIMIZE ALL")
        b_min.clicked.connect(self._toggle_minimize_all)
        b_cls = _make_btn("CLOSE ALL VIZ", "danger")
        b_cls.clicked.connect(lambda: self.viz_manager.close_visualization(close_all=True))
        n3_ctrl.addWidget(b_org)
        n3_ctrl.addWidget(b_min)
        n3_ctrl.addWidget(b_cls)
        n3_lay.addLayout(n3_ctrl)
        grid.addWidget(n3, 1, 0)

        # NODE 04 // RESEARCH & SYSTEM UTILITIES
        n4 = _make_frame("card")
        n4_lay = QVBoxLayout(n4)
        n4_lay.setContentsMargins(16, 14, 16, 14)
        n4_lay.setSpacing(10)
        n4_lay.addWidget(_make_label("NODE 04 // RESEARCH & CAPTURE TOOLS", "tag"))

        r_grid = QGridLayout()
        util_defs = [
            ("SCREENSHOT", self._take_screenshot, "accent"),
            ("OPEN SHOTS", self._open_screenshots_dir, None),
            ("EXPORT PDF", create_pdf_from_images, None),
            ("NOTES MAKER", self._open_notes, "accent"),
            ("PYTESTER", self._open_pytester, None),
            ("CLEAR CACHE", self._clear_browser_cache, "danger"),
        ]
        for idx, (label, fn, kind) in enumerate(util_defs):
            b = _make_btn(label, kind)
            b.clicked.connect(fn)
            r_grid.addWidget(b, idx // 3, idx % 3)
        n4_lay.addLayout(r_grid)
        grid.addWidget(n4, 1, 1)

        root.addLayout(grid)
        root.addStretch(1)
        scroll.setWidget(container)
        return scroll

    def _make_kpi_card(self, tag: str, val: str, sub: str) -> tuple[QLabel, QLabel, QFrame]:
        card = _make_frame("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)
        lay.addWidget(_make_label(tag, "tag"))
        lbl_val = _make_label(val, "kpi")
        lbl_sub = _make_label(sub, "muted")
        lay.addWidget(lbl_val)
        lay.addWidget(lbl_sub)
        return lbl_val, lbl_sub, card

    def _build_visual_canvas_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        bar = _make_frame("panel")
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(12, 8, 12, 8)
        b_lay.addWidget(_make_label("02 // ACTIVE HOLOGRAPHIC HUDS & EMBEDDED STAGE", "tag"))
        b_lay.addStretch(1)

        b_focus = _make_btn("FOCUS", "accent")
        b_focus.clicked.connect(self._focus_selected_viz)
        b_collapse = _make_btn("COLLAPSE")
        b_collapse.clicked.connect(self._toggle_selected_collapse)
        b_pin = _make_btn("PIN TOP")
        b_pin.clicked.connect(self._toggle_selected_pin)
        b_pass = _make_btn("CLICK-THROUGH")
        b_pass.clicked.connect(self._toggle_selected_click_through)
        b_close_sel = _make_btn("CLOSE", "danger")
        b_close_sel.clicked.connect(self._close_selected_viz)
        b_tile_float = _make_btn("TILE FLOATING", "primary")
        b_tile_float.clicked.connect(
            lambda: self.viz_manager.arrange_workspace("grid", include_browsers=False)
        )
        b_tile = _make_btn("TILE MDI", "accent")
        b_tile.clicked.connect(lambda: self._mdi_area.tileSubWindows())
        b_casc = _make_btn("CASCADE")
        b_casc.clicked.connect(lambda: self._mdi_area.cascadeSubWindows())
        b_close_all = _make_btn("CLOSE ALL", "danger")
        b_close_all.clicked.connect(lambda: self.viz_manager.close_visualization(close_all=True))
        for b in (b_focus, b_collapse, b_pin, b_pass, b_close_sel, b_tile_float, b_tile, b_casc, b_close_all):
            b_lay.addWidget(b)
        lay.addWidget(bar)

        # Active Registry Table
        self._viz_table = QTableWidget(0, 6)
        self._viz_table.setHorizontalHeaderLabels(
            ["VIZ ID", "TYPE", "TITLE", "MODE", "VER", "GEOMETRY"]
        )
        self._viz_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._viz_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._viz_table.setMaximumHeight(200)
        self._viz_table.setAlternatingRowColors(True)
        self._viz_table.cellDoubleClicked.connect(self._on_viz_table_double_click)
        lay.addWidget(self._viz_table)

        # Embedded MDI Canvas
        self._mdi_area = QMdiArea()
        self._mdi_area.setStyleSheet("background-color: #061019; border: 1px solid #13475E; border-radius: 8px;")
        lay.addWidget(self._mdi_area, 1)
        return page

    def _build_layout_designer_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        ctrl = _make_frame("card")
        c_lay = QHBoxLayout(ctrl)
        c_lay.setContentsMargins(14, 10, 14, 10)
        c_lay.addWidget(_make_label("03 // CUSTOM WORKSPACE DESIGNER", "tag"))
        c_lay.addStretch(1)

        self._ws_name_input = QLineEdit()
        self._ws_name_input.setPlaceholderText("New workspace name (e.g. ResearchGrid)...")
        self._ws_name_input.setFixedWidth(250)
        c_lay.addWidget(self._ws_name_input)

        b_create = _make_btn("+ CREATE INSTANCE", "accent")
        b_create.clicked.connect(self.create_layout_instance)
        b_save = _make_btn("SAVE WORKSPACE", "primary")
        b_save.clicked.connect(self._save_custom_layout)
        b_del_row = _make_btn("DEL LAST ROW", "danger")
        b_del_row.clicked.connect(self._delete_layout_row)
        b_clear = _make_btn("CLEAR")
        b_clear.clicked.connect(lambda: self._layout_table.setRowCount(0))
        c_lay.addWidget(b_create)
        c_lay.addWidget(b_save)
        c_lay.addWidget(b_del_row)
        c_lay.addWidget(b_clear)
        lay.addWidget(ctrl)

        self._layout_table = QTableWidget(0, 3)
        self._layout_table.setHorizontalHeaderLabels(
            ["NAME", "URL TEMPLATE ({query})", "GEOMETRY (x,y,w,h)"]
        )
        self._layout_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._layout_table.setAlternatingRowColors(True)
        lay.addWidget(self._layout_table, 1)

        tip = _make_label(
            "TIP: Click '+ CREATE INSTANCE' to position & size a browser visually, enter Name + URL with {query}, then click 'Add' inside the window and 'SAVE WORKSPACE'.",
            "muted",
        )
        lay.addWidget(tip)
        return page

    def _build_research_history_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # History Card
        h_card = _make_frame("card")
        h_lay = QVBoxLayout(h_card)
        h_head = QHBoxLayout()
        h_head.addWidget(_make_label("04 // SEARCH HISTORY (DOUBLE-CLICK TO RUN)", "tag"))
        h_head.addStretch(1)
        b_clr = _make_btn("CLEAR HISTORY", "danger")
        b_clr.clicked.connect(self._clear_history)
        h_head.addWidget(b_clr)
        h_lay.addLayout(h_head)

        self._history_list = QListWidget()
        self._history_list.itemDoubleClicked.connect(
            lambda item: self._run_query(item.text())
        )
        h_lay.addWidget(self._history_list, 1)
        lay.addWidget(h_card, 1)

        # Bookmarks Card
        b_card = _make_frame("card")
        b_lay = QVBoxLayout(b_card)
        b_lay.addWidget(_make_label("04B // SAVED BOOKMARKS", "tag"))
        add_row = QHBoxLayout()
        self._bm_title = QLineEdit()
        self._bm_title.setPlaceholderText("Title...")
        self._bm_url = QLineEdit()
        self._bm_url.setPlaceholderText("https://...")
        b_add_bm = _make_btn("ADD", "primary")
        b_add_bm.clicked.connect(self._add_bookmark)
        add_row.addWidget(self._bm_title)
        add_row.addWidget(self._bm_url, 1)
        add_row.addWidget(b_add_bm)
        b_lay.addLayout(add_row)

        self._bm_list = QListWidget()
        self._bm_list.itemDoubleClicked.connect(self._open_bookmark_item)
        b_lay.addWidget(self._bm_list, 1)
        lay.addWidget(b_card, 1)
        return page

    def _build_mcp_uplink_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        info_card = _make_frame("card")
        i_lay = QVBoxLayout(info_card)
        i_lay.addWidget(_make_label("05 // FASTMCP AGENT UPLINK & CONFIGURATION", "tag"))
        i_lay.addWidget(
            _make_label(
                f"Streamable HTTP Endpoint: {self.workspace.mcp_url}   |   Local Web HUD: {self.workspace.web_assets_url}",
                "online",
            )
        )
        i_lay.addWidget(
            _make_label(
                f"Stdio Proxy Script: {ROOT_DIR / 'octopus_mcp_stdio.py'}",
                "muted",
            )
        )

        btn_row = QHBoxLayout()
        b_copy_stdio = _make_btn("COPY ANTIGRAVITY STDIO CONFIG", "primary")
        b_copy_stdio.clicked.connect(self._copy_stdio_config)
        b_copy_http = _make_btn("COPY HTTP MCP CONFIG", "accent")
        b_copy_http.clicked.connect(self._copy_http_config)
        b_demo = _make_btn("RUN DEMO SHOWCASE", "accent")
        b_demo.clicked.connect(self.run_demo_visualization)
        btn_row.addWidget(b_copy_stdio)
        btn_row.addWidget(b_copy_http)
        btn_row.addWidget(b_demo)
        btn_row.addStretch(1)
        i_lay.addLayout(btn_row)
        lay.addWidget(info_card)

        tool_rows = [
            ("present_visualization", "Orchestrator", "Autonomous single- or multi-panel spatial HUD presentation"),
            ("show_circular_scanner", "HUD", "Frameless concentric rotating J.A.R.V.I.S. telemetry & classification ring"),
            ("show_information", "HUD", "Floating transparent topic summary, specs, facts, and sources"),
            ("show_comparison", "HUD", "Side-by-side comparison matrix, performance bars, pros/cons & verdict"),
            ("show_dashboard", "HUD", "Composable KPI grid + charts + tables + markdown panels"),
            ("show_chart", "Analytics", "Interactive Plotly charts (bar, line, scatter, pie, area, radar, heatmap)"),
            ("show_knowledge_graph", "Graph", "Interactive Cytoscape node-edge explorer with relationship highlighting"),
            ("show_diagram", "Technical", "Mermaid architecture, flowcharts, sequence, class, state, and ER diagrams"),
            ("show_timeline", "Chronology", "Filterable interactive vertical/horizontal chronological explorer"),
            ("show_research", "Research", "Search synthesis, verified findings, confidence meter, and sources"),
            ("show_image_gallery", "Media", "Responsive image grid with source attribution and lightbox navigation"),
            ("show_code", "Engineering", "Multi-tab syntax-highlighted source code with highlighted lines"),
            ("show_webpage", "Browser", "Live webpage inside managed Qt WebEngine window"),
            ("show_custom_hud", "Sandboxed", "Agent-generated HTML/CSS/JS inside isolated sandbox iframe"),
            ("update_visualization", "Lifecycle", "Live merge / append / replace updates by viz_id without duplicate windows"),
            ("close_visualization", "Lifecycle", "Close a specific visualization by viz_id or close all"),
            ("close_all_visualizations", "Lifecycle", "Close every open holographic visualization window"),
            ("list_visualizations", "Lifecycle", "List active visualization IDs, states, and geometries"),
            ("get_visualization_status", "Lifecycle", "Inspect detailed state and geometry for a single viz_id"),
            ("arrange_workspace", "Layout", "Auto-tile or precisely position HUD and browser windows"),
            ("get_octopus_status", "Telemetry", "Full Octopus status, active HUDs, screen bounds, and classic browsers"),
            ("get_active_windows", "Telemetry", "Return active floating/docked HUD and browser windows"),
            ("get_agent_connection_status", "Telemetry", "Inspect FastMCP server uptime, last tool call, and agent activity"),
            ("get_system_information", "Telemetry", "Host OS, CPU cores, memory load, display bounds, and HUD settings"),
            ("notify_user", "Alert", "Display an animated holographic J.A.R.V.I.S. toast notification"),
        ]
        tools_table = QTableWidget(len(tool_rows), 3)
        tools_table.setHorizontalHeaderLabels(["MCP TOOL", "CATEGORY", "VISUAL PRESENTATION CAPABILITY"])
        tools_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for row_idx, (t_name, cat, desc) in enumerate(tool_rows):
            tools_table.setItem(row_idx, 0, QTableWidgetItem(t_name))
            tools_table.setItem(row_idx, 1, QTableWidgetItem(cat))
            tools_table.setItem(row_idx, 2, QTableWidgetItem(desc))
        lay.addWidget(tools_table, 1)
        return page

    def _build_system_settings_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Left: Holographic HUD Settings
        s_card = _make_frame("card")
        s_lay = QVBoxLayout(s_card)
        s_lay.setContentsMargins(16, 14, 16, 14)
        s_lay.setSpacing(10)
        s_lay.addWidget(_make_label("06 // HOLOGRAPHIC HUD SETTINGS", "tag"))

        hs = self.workspace.hud_settings
        op_row = QHBoxLayout()
        op_row.addWidget(_make_label("Glass Opacity", "muted"))
        self._slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self._slider_opacity.setRange(15, 100)
        self._slider_opacity.setValue(int(hs.glass_opacity * 100))
        self._lbl_opacity_val = _make_label(f"{int(hs.glass_opacity * 100)}%", "online")
        self._slider_opacity.valueChanged.connect(
            lambda v: self._lbl_opacity_val.setText(f"{v}%")
        )
        op_row.addWidget(self._slider_opacity, 1)
        op_row.addWidget(self._lbl_opacity_val)
        s_lay.addLayout(op_row)

        self._cb_anim = QCheckBox("Enable Smooth Fade & Reveal Animations")
        self._cb_anim.setChecked(hs.animations_enabled)
        self._cb_scan = QCheckBox("Enable Holographic Scanlines")
        self._cb_scan.setChecked(hs.scanlines_enabled)
        self._cb_particles = QCheckBox("Enable Ambient Particle Backdrop")
        self._cb_particles.setChecked(hs.particles_enabled)
        self._cb_aot = QCheckBox("Default Floating HUDs to Always-on-Top")
        self._cb_aot.setChecked(hs.always_on_top_default)
        self._cb_low_gpu = QCheckBox("Low-GPU / Battery Optimization Mode")
        self._cb_low_gpu.setChecked(hs.low_gpu_mode)

        for cb in (self._cb_anim, self._cb_scan, self._cb_particles, self._cb_aot, self._cb_low_gpu):
            s_lay.addWidget(cb)

        btn_save_cfg = _make_btn("APPLY & SAVE HUD SETTINGS", "primary")
        btn_save_cfg.clicked.connect(self._save_hud_settings)
        s_lay.addWidget(btn_save_cfg)
        s_lay.addStretch(1)
        lay.addWidget(s_card, 1)

        # Right: Live System Activity Monitor
        m_card = _make_frame("card")
        m_lay = QVBoxLayout(m_card)
        m_lay.setContentsMargins(16, 14, 16, 14)
        m_lay.setSpacing(10)
        m_lay.addWidget(_make_label("06B // SYSTEM ACTIVITY MONITOR", "tag"))

        self._lbl_sys_host = _make_label(
            f"HOST: {platform.node()} ({platform.system()} {platform.release()}) · {os.cpu_count() or 1} CORES",
            "muted",
        )
        m_lay.addWidget(self._lbl_sys_host)

        self._lbl_ram_monitor = _make_label("SYSTEM RAM: --", "online")
        self._bar_ram = QProgressBar()
        self._bar_ram.setRange(0, 100)
        m_lay.addWidget(self._lbl_ram_monitor)
        m_lay.addWidget(self._bar_ram)

        self._lbl_agent_monitor = _make_label("MCP LINK: STANDBY", "muted")
        self._lbl_gpu_note = _make_label(
            f"DISPLAY: {self.workspace.screen_width}x{self.workspace.screen_height} · PYTHON {platform.python_version()}",
            "muted",
        )
        m_lay.addWidget(self._lbl_agent_monitor)
        m_lay.addWidget(self._lbl_gpu_note)

        b_toast_test = _make_btn("TEST HOLOGRAPHIC ALERT", "accent")
        b_toast_test.clicked.connect(
            lambda: self._show_toast(
                "J.A.R.V.I.S. TELEMETRY",
                "Holographic HUD diagnostics nominal. All subsystems online.",
                "info",
                4000,
            )
        )
        m_lay.addWidget(b_toast_test)
        m_lay.addStretch(1)
        lay.addWidget(m_card, 1)
        return page

    def _build_ai_assistant_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Header / Model Controls
        hdr = _make_frame("card")
        h_lay = QHBoxLayout(hdr)
        h_lay.setContentsMargins(14, 10, 14, 10)
        h_lay.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(_make_label("07 // LOCAL OLLAMA AI AGENT", "tag"))
        self._lbl_ai_status = _make_label(
            f"● READY · MODEL: {self.workspace.config.ollama_model} @ {self.workspace.config.ollama_url}",
            "online",
        )
        title_col.addWidget(self._lbl_ai_status)
        h_lay.addLayout(title_col, 1)

        h_lay.addWidget(_make_label("MODEL", "muted"))
        self._ai_model_combo = QComboBox()
        self._ai_model_combo.setEditable(True)
        self._ai_model_combo.addItem(self.workspace.config.ollama_model)
        self._ai_model_combo.setMinimumWidth(160)
        self._ai_model_combo.currentTextChanged.connect(self._on_ai_model_changed)
        h_lay.addWidget(self._ai_model_combo)

        b_refresh_models = _make_btn("REFRESH", "accent")
        b_refresh_models.clicked.connect(self._refresh_ollama_models)
        h_lay.addWidget(b_refresh_models)

        b_new_chat = _make_btn("NEW CHAT")
        b_new_chat.clicked.connect(self._reset_ai_chat)
        h_lay.addWidget(b_new_chat)

        b_close_huds = _make_btn("CLOSE HUDS", "danger")
        b_close_huds.clicked.connect(lambda: self.viz_manager.close_visualization(close_all=True))
        h_lay.addWidget(b_close_huds)
        lay.addWidget(hdr)

        # Quick Prompt Suggestions
        chips_bar = _make_frame("panel")
        c_lay = QHBoxLayout(chips_bar)
        c_lay.setContentsMargins(10, 6, 10, 6)
        c_lay.setSpacing(6)
        c_lay.addWidget(_make_label("TRY:", "muted"))
        for label, prompt in (
            ("Solar Panel Flow", "Explain how a solar panel works with an info HUD and diagram."),
            ("RTX 4050 vs 4060", "Compare RTX 4050 vs RTX 4060 specs using Octopus."),
            ("AI Milestones", "Show a timeline of major AI breakthroughs from 2017 to 2025."),
            ("HTTP Lifecycle", "Show a diagram and knowledge graph of how HTTPS works."),
        ):
            chip_btn = _make_btn(label, "accent")
            chip_btn.clicked.connect(lambda _chk=False, p=prompt: self._submit_ai_query(p))
            c_lay.addWidget(chip_btn)
        c_lay.addStretch(1)
        lay.addWidget(chips_bar)

        # Conversation Transcript
        self._ai_chat_log = QPlainTextEdit()
        self._ai_chat_log.setReadOnly(True)
        self._ai_chat_log.setPlainText(
            f"[SYSTEM] Connected to Ollama ({self.workspace.config.ollama_url}) using model '{self.workspace.config.ollama_model}'.\n"
            "[SYSTEM] Ask anything below — Qwen2.5 7B will automatically project interactive Octopus HUDs on your screen.\n"
        )
        lay.addWidget(self._ai_chat_log, 1)

        # Prompt Input Bar
        prompt_bar = _make_frame("card")
        p_lay = QHBoxLayout(prompt_bar)
        p_lay.setContentsMargins(12, 10, 12, 10)
        p_lay.setSpacing(8)

        self._ai_prompt_input = QLineEdit()
        self._ai_prompt_input.setPlaceholderText("Ask Qwen2.5 7B anything to visualize in Octopus...")
        self._ai_prompt_input.returnPressed.connect(self._on_ai_send_clicked)
        p_lay.addWidget(self._ai_prompt_input, 1)

        self._btn_ai_send = _make_btn("ASK OCTOPUS AI", "primary")
        self._btn_ai_send.clicked.connect(self._on_ai_send_clicked)
        p_lay.addWidget(self._btn_ai_send)
        lay.addWidget(prompt_bar)
        return page

    def _build_stream_dock(self) -> QFrame:
        dock = _make_frame("panel")
        dock.setFixedWidth(250)
        lay = QVBoxLayout(dock)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        lay.addWidget(_make_label("LIVE HUD & MCP STREAM", "tag"))
        self._stream_log = QPlainTextEdit()
        self._stream_log.setReadOnly(True)
        self._stream_log.setMaximumBlockCount(400)
        lay.addWidget(self._stream_log, 1)

        b_clr = _make_btn("CLEAR STREAM")
        b_clr.clicked.connect(self._stream_log.clear)
        lay.addWidget(b_clr)
        return dock

    # --- Signal Wiring & State Sync ---

    def _wire_signals(self) -> None:
        self.viz_manager.visualizations_changed.connect(self._refresh_all_metrics)
        self.bridge.mcp_call_recorded.connect(self._on_mcp_call_recorded)
        self.bridge.mcp_status_changed.connect(self._on_mcp_status_changed)
        self.bridge.log_event.connect(self._append_stream)
        self.bridge.voice_text_ready.connect(self._on_voice_text)
        self.bridge.explore_urls_ready.connect(self._on_explore_urls)
        self.bridge.notification_requested.connect(self._show_toast)
        self.bridge.ai_status_changed.connect(self._on_ai_status_changed)
        self.bridge.ai_tool_event.connect(self._on_ai_tool_event)
        self.bridge.ai_response_ready.connect(self._on_ai_response_ready)
        self.bridge.ai_error_ready.connect(self._on_ai_error_ready)
        self.bridge.ai_models_loaded.connect(self._on_ai_models_loaded)

    def _switch_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        if index < len(self._nav_buttons):
            self._nav_buttons[index][0].setChecked(True)
        if index == 3:
            self._refresh_history_lists()
        elif index == 6 and self._ai_model_combo.count() <= 1:
            self._refresh_ollama_models()

    def _toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        if self._sidebar_collapsed:
            self._sidebar.setFixedWidth(62)
            self._btn_collapse.setText("»")
            self._lbl_brand.setVisible(False)
            self._lbl_brand_sub.setVisible(False)
            self._lbl_nav_head.setVisible(False)
            self._lbl_side_tele.setVisible(False)
            for btn, _full, short in self._nav_buttons:
                btn.setText(short)
        else:
            self._sidebar.setFixedWidth(220)
            self._btn_collapse.setText("«")
            self._lbl_brand.setVisible(True)
            self._lbl_brand_sub.setVisible(True)
            self._lbl_nav_head.setVisible(True)
            self._lbl_side_tele.setVisible(True)
            for btn, full, _short in self._nav_buttons:
                btn.setText(full)

    def _on_theme_combo_changed(self, _idx: int) -> None:
        key = self._theme_combo.currentData()
        if key in THEMES:
            self._apply_theme(key)

    def _apply_theme(self, theme_key: str) -> None:
        spec = THEMES[theme_key]
        self._current_theme = spec
        self.setStyleSheet(build_nexus_stylesheet(spec))
        self.bridge.theme_changed.emit(theme_key)

    def _update_clock(self) -> None:
        self._lbl_clock.setText(datetime.now().strftime("%H:%M:%S"))
        if self._stack.currentIndex() == 5:
            self._refresh_system_monitor()

    def _refresh_system_monitor(self) -> None:
        mem_pct = 0
        used_gb = 0.0
        total_gb = 0.0
        if sys.platform == "win32":
            try:
                class _MemStat(ctypes.Structure):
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

                st = _MemStat()
                st.dwLength = ctypes.sizeof(_MemStat)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                    mem_pct = int(st.dwMemoryLoad)
                    total_gb = st.ullTotalPhys / (1024**3)
                    used_gb = (st.ullTotalPhys - st.ullAvailPhys) / (1024**3)
            except Exception:
                pass
        self._bar_ram.setValue(mem_pct)
        if total_gb > 0:
            self._lbl_ram_monitor.setText(
                f"SYSTEM RAM: {used_gb:.1f} / {total_gb:.1f} GB ({mem_pct}%)"
            )
        self._lbl_agent_monitor.setText(
            f"MCP LINK: {'ONLINE' if self.workspace.mcp_running else 'OFFLINE'} · "
            f"{self.bridge.total_mcp_calls} CALLS · LAST: {self.bridge.last_mcp_tool}"
        )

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
        self.viz_manager.apply_hud_settings(updated)
        self._append_stream("HUD", f"Saved holographic settings (opacity={updated.glass_opacity})")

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

    def _selected_viz_id(self) -> str | None:
        row = self._viz_table.currentRow()
        if row < 0:
            return None
        item = self._viz_table.item(row, 0)
        return item.text() if item else None

    def _focus_selected_viz(self) -> None:
        vid = self._selected_viz_id()
        if vid:
            self.viz_manager.focus_visualization(vid)

    def _toggle_selected_collapse(self) -> None:
        vid = self._selected_viz_id()
        if vid:
            status = self.viz_manager.get_visualization_status(vid)
            self.viz_manager.set_window_state(vid, collapsed=not status["collapsed"])

    def _toggle_selected_pin(self) -> None:
        vid = self._selected_viz_id()
        if vid:
            status = self.viz_manager.get_visualization_status(vid)
            self.viz_manager.set_window_state(vid, pinned=not status["pinned"])

    def _toggle_selected_click_through(self) -> None:
        vid = self._selected_viz_id()
        if vid:
            status = self.viz_manager.get_visualization_status(vid)
            self.viz_manager.set_window_state(vid, click_through=not status["click_through"])

    def _close_selected_viz(self) -> None:
        vid = self._selected_viz_id()
        if vid:
            self.viz_manager.close_visualization(viz_id=vid)

    @Slot(str, str)
    def _append_stream(self, tag: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._stream_log.appendPlainText(f"[{ts}] [{tag}] {message}")

    @Slot(str, str, int)
    def _on_mcp_call_recorded(self, action: str, summary: str, total: int) -> None:
        self._btn_mcp_pill.setText(
            f"● MCP :{self.workspace.config.mcp_port} | {total}"
        )
        self._kpi_mcp_val.setText(f"{total} CALLS")
        self._kpi_mcp_sub.setText(f"LAST: {action.upper()}")

    @Slot(bool, str)
    def _on_mcp_status_changed(self, running: bool, info: str) -> None:
        if running:
            self._lbl_side_mcp.setText(f"● FASTMCP :{self.workspace.config.mcp_port} ONLINE")
            self._btn_mcp_pill.setText(
                f"● MCP :{self.workspace.config.mcp_port} | {self.bridge.total_mcp_calls}"
            )
        else:
            self._lbl_side_mcp.setText("● FASTMCP OFFLINE")
            self._btn_mcp_pill.setText("● MCP OFFLINE")

    def _refresh_all_metrics(self) -> None:
        records = self.viz_manager.list_records()
        docked = sum(1 for r in records if r.window_mode == "docked")
        floating = len(records) - docked
        self._kpi_viz_val.setText(str(len(records)))
        self._kpi_viz_sub.setText(f"{floating} floating · {docked} docked")
        self._lbl_side_viz.setText(f"ACTIVE VIZ: {len(records)}")
        self._bar_viz.setValue(min(10, len(records)))

        browsers = self.workspace.primary_browsers + self.workspace.extra_browsers
        frozen = sum(1 for b in browsers if b.is_frozen())
        self._kpi_br_val.setText(str(len(browsers)))
        self._kpi_br_sub.setText(f"{frozen} frozen")
        self._lbl_side_browsers.setText(f"BROWSERS: {len(browsers)}")
        self._bar_browsers.setValue(min(10, len(browsers)))

        hist_count = len(self.workspace.store.get_search_history())
        self._kpi_hist_val.setText(str(hist_count))

        # Refresh active viz table
        self._viz_table.setRowCount(len(records))
        for row_idx, rec in enumerate(records):
            geo = f"{rec.geometry.x},{rec.geometry.y},{rec.geometry.width},{rec.geometry.height}"
            self._viz_table.setItem(row_idx, 0, QTableWidgetItem(rec.viz_id))
            self._viz_table.setItem(row_idx, 1, QTableWidgetItem(rec.viz_type))
            self._viz_table.setItem(row_idx, 2, QTableWidgetItem(rec.title))
            self._viz_table.setItem(row_idx, 3, QTableWidgetItem(rec.window_mode))
            self._viz_table.setItem(row_idx, 4, QTableWidgetItem(f"v{rec.version}"))
            self._viz_table.setItem(row_idx, 5, QTableWidgetItem(geo))

    def _on_viz_table_double_click(self, row: int, _col: int) -> None:
        item = self._viz_table.item(row, 0)
        if item:
            self.viz_manager.focus_visualization(item.text())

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
        self._switch_page(1)

    def launch_workspace(self) -> None:
        self.workspace.editor_active = False
        self.workspace.window_mode = self._mode_combo.currentData() or "floating"

        # Close previous primary browsers cleanly before relaunching
        for old in list(self.workspace.primary_browsers):
            old.close()
        self.workspace.primary_browsers.clear()

        use_custom_csv = self._layout_combo.currentIndex() > 0
        if use_custom_csv:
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
            data1 = pd.DataFrame(defaults)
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
                time.sleep(0.01)

        self.ensure_commander_hud()
        self._refresh_all_metrics()
        self._append_stream(
            "SYS",
            f"Launched {len(self.workspace.primary_browsers)} panes ({self.workspace.window_mode}, preset={tile_preset})",
        )

    def _on_quick_search(self) -> None:
        query = self._quick_search_input.text().strip()
        if not query:
            return
        if self._btn_top_ai_mode.isChecked():
            self._submit_ai_query(query, switch_to_ai_tab=True)
        else:
            self._run_query(query)

    def _on_quick_ask_ai(self) -> None:
        query = self._quick_search_input.text().strip()
        if not query:
            self._open_ai_page()
            return
        self._submit_ai_query(query, switch_to_ai_tab=True)

    def _open_ai_page(self) -> None:
        self._switch_page(6)
        self._ai_prompt_input.setFocus()

    def _on_ai_send_clicked(self) -> None:
        query = self._ai_prompt_input.text().strip()
        if not query:
            return
        self._ai_prompt_input.clear()
        self._submit_ai_query(query, switch_to_ai_tab=False)

    def _submit_ai_query(self, query: str, *, switch_to_ai_tab: bool = False) -> None:
        if switch_to_ai_tab:
            self._switch_page(6)
        model_name = self._ai_model_combo.currentText().strip() or self.workspace.config.ollama_model
        self.workspace.get_ollama_agent(self.bridge).set_model(model_name)
        self._ai_chat_log.appendPlainText(f"\nYOU: {query}")
        self.workspace.ask_ai(query, self.bridge)
        self._refresh_all_metrics()

    def _on_ai_model_changed(self, model_name: str) -> None:
        if self.workspace.ollama_agent is not None and model_name.strip():
            self.workspace.ollama_agent.set_model(model_name.strip())
            self._lbl_ai_status.setText(
                f"● READY · MODEL: {model_name.strip()} @ {self.workspace.config.ollama_url}"
            )

    def _refresh_ollama_models(self) -> None:
        def _worker() -> None:
            from octopus.agent.ollama_agent import list_local_ollama_models

            models = list_local_ollama_models(self.workspace.config.ollama_url)
            self.bridge.ai_models_loaded.emit(models)

        Thread(target=_worker, daemon=True).start()

    @Slot(list)
    def _on_ai_models_loaded(self, models: list) -> None:
        if not models:
            self._append_stream("WARN", "No local Ollama models detected (is Ollama running?)")
            return
        current = self._ai_model_combo.currentText().strip() or self.workspace.config.ollama_model
        self._ai_model_combo.blockSignals(True)
        self._ai_model_combo.clear()
        ordered = [current] + [m for m in models if m != current] if current in models else [current, *models]
        for m in ordered:
            self._ai_model_combo.addItem(m)
        self._ai_model_combo.setCurrentText(current)
        self._ai_model_combo.blockSignals(False)
        self._append_stream("AI", f"Ollama models loaded: {', '.join(models[:6])}")

    def _reset_ai_chat(self) -> None:
        if self.workspace.ollama_agent is not None:
            self.workspace.ollama_agent.reset()
        self._ai_chat_log.clear()
        self._ai_chat_log.appendPlainText("[SYSTEM] Started a fresh conversation with Octopus AI.")

    @Slot(bool, str)
    def _on_ai_status_changed(self, busy: bool, status: str) -> None:
        self._btn_ai_send.setEnabled(not busy)
        self._btn_top_ask_ai.setEnabled(not busy)
        self._btn_ai_send.setText("THINKING..." if busy else "ASK OCTOPUS AI")
        self._btn_top_ask_ai.setText("THINKING..." if busy else "ASK AI")
        model = self._ai_model_combo.currentText().strip() or self.workspace.config.ollama_model
        self._lbl_ai_status.setText(
            f"● {status.upper()}" if busy else f"● READY · MODEL: {model} @ {self.workspace.config.ollama_url}"
        )

    @Slot(str, str)
    def _on_ai_tool_event(self, tool_name: str, summary: str) -> None:
        label = f"{tool_name} ({summary})" if summary else tool_name
        self._ai_chat_log.appendPlainText(f"  [OCTOPUS HUD] -> {label}")

    @Slot(str, str)
    def _on_ai_response_ready(self, model: str, reply: str) -> None:
        self._ai_chat_log.appendPlainText(f"{model}: {reply}")

    @Slot(str)
    def _on_ai_error_ready(self, err: str) -> None:
        self._ai_chat_log.appendPlainText(f"[ERROR] {err}")

    def _run_query(self, query: str) -> None:
        if not self.workspace.primary_browsers:
            self.launch_workspace()
        cmd = self.ensure_commander_hud()
        cmd.form7.lineEdit.setText(query)
        cmd.search()
        self._append_stream("SEARCH", query)
        self._refresh_all_metrics()

    def _on_voice_search(self) -> None:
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
        self._append_stream("VOICE", text)

    def _on_google_explore(self) -> None:
        query = self._quick_search_input.text().strip()
        if not query:
            return
        if not self.workspace.primary_browsers:
            self.launch_workspace()
        limit = max(1, len(self.workspace.primary_browsers) + len(self.workspace.extra_browsers))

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
        all_browsers = self.workspace.primary_browsers + self.workspace.extra_browsers
        for browser, url in zip(all_browsers, urls):
            if not browser.is_frozen():
                browser.navigate_to(url)
                browser.raise_()

    def _spawn_extra_browser(self) -> None:
        browser = BrowserWindow(self.workspace)
        browser.configure_runtime_mode(allow_close=True)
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

    def _take_screenshot(self) -> None:
        from pyautogui import screenshot as capture_screen

        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"octopus_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        capture_screen().save(str(SCREENSHOTS_DIR / fname))
        self._append_stream("SHOT", f"Saved {fname}")

    def _open_screenshots_dir(self) -> None:
        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(SCREENSHOTS_DIR))

    def _open_notes(self) -> None:
        self.workspace.notes_window = NotesWindow()
        self.workspace.notes_window.show()

    def _open_pytester(self) -> None:
        subprocess.Popen([sys.executable, str(ROOT_DIR / "tester.py")], cwd=str(ROOT_DIR))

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
        row = self._layout_table.rowCount()
        self._layout_table.setRowCount(row + 1)
        self._layout_table.setItem(row, 0, QTableWidgetItem(name))
        self._layout_table.setItem(row, 1, QTableWidgetItem(url))
        self._layout_table.setItem(row, 2, QTableWidgetItem(geo))
        self._switch_page(2)

    def _delete_layout_row(self) -> None:
        r = self._layout_table.rowCount()
        if r > 0:
            self._layout_table.removeRow(r - 1)

    def _save_custom_layout(self) -> None:
        ws_title = self._ws_name_input.text().strip()
        if not ws_title:
            self._append_stream("WARN", "Workspace name required to save layout.")
            return
        if ws_title not in self._saved_layouts:
            self._saved_layouts.append(ws_title)
            self.workspace.store.save_layouts_list(self._saved_layouts)
            self._layout_combo.addItem(ws_title)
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
        self._append_stream("SYS", f"Saved custom layout '{ws_title}'")

    def _delete_selected_workspace(self) -> None:
        idx = self._layout_combo.currentIndex()
        if idx <= 0:
            return
        name = self._layout_combo.currentText()
        csv_path = self.workspace.store.layout_csv_path(name)
        if csv_path.exists():
            csv_path.unlink()
        if name in self._saved_layouts:
            self._saved_layouts.remove(name)
            self.workspace.store.save_layouts_list(self._saved_layouts)
        self._layout_combo.removeItem(idx)
        self._append_stream("SYS", f"Deleted workspace '{name}'")

    def _apply_dpi(self) -> None:
        scale_map = {0: 2.5, 1: 1.25, 2: 1.0, 3: 1.042, 4: 0.89}
        dp = scale_map.get(self._dpi_combo.currentIndex(), 1.0)
        env = os.environ.copy()
        env["QT_SCALE_FACTOR"] = str(dp)
        subprocess.Popen([sys.executable, sys.argv[0]], env=env)
        QApplication.quit()

    # --- History & Bookmarks ---

    def _refresh_history_lists(self) -> None:
        self._history_list.clear()
        for q in self.workspace.store.get_search_history():
            self._history_list.addItem(QListWidgetItem(q))

        self._bm_list.clear()
        for bm in self.workspace.store.list_bookmarks():
            it = QListWidgetItem(f"{bm['title']} — {bm['url']}")
            it.setData(256, bm["url"])
            self._bm_list.addItem(it)

    def _clear_history(self) -> None:
        self.workspace.store.clear_search_history()
        self._refresh_history_lists()
        self._refresh_all_metrics()

    def _add_bookmark(self) -> None:
        url = self._bm_url.text().strip()
        if not url:
            return
        title = self._bm_title.text().strip() or url
        self.workspace.store.add_bookmark(title, url)
        self._bm_title.clear()
        self._bm_url.clear()
        self._refresh_history_lists()

    def _open_bookmark_item(self, item: QListWidgetItem) -> None:
        url = item.data(256)
        if url:
            self.viz_manager.create_or_replace(
                viz_type="webpage",
                title=item.text(),
                payload={"url": str(url), "zoom": 0.85, "pinned": False},
            )

    # --- MCP Uplink & Demo Visuals ---

    def _copy_stdio_config(self) -> None:
        snippet = json.dumps(
            {
                "octopus": {
                    "command": sys.executable,
                    "args": [str(ROOT_DIR / "octopus_mcp_stdio.py")],
                    "env": {"OCTOPUS_MCP_URL": self.workspace.mcp_url},
                }
            },
            indent=2,
        )
        QApplication.clipboard().setText(snippet)
        self._append_stream("MCP", "Copied Antigravity Stdio MCP config to clipboard")

    def _copy_http_config(self) -> None:
        snippet = json.dumps({"octopus": {"url": self.workspace.mcp_url}}, indent=2)
        QApplication.clipboard().setText(snippet)
        self._append_stream("MCP", "Copied HTTP MCP config to clipboard")

    def run_demo_visualization(self) -> None:
        self._spawn_sample("comparison")
        self._spawn_sample("diagram")

    def _spawn_sample(self, kind: str) -> None:
        if kind == "information":
            payload = InformationPayload(
                summary="### Octopus Visual Intelligence\nModel-independent desktop HUD driven by external AI agents over **FastMCP**.",
                facts=[
                    {"label": "Transport", "value": "Streamable HTTP + Stdio"},
                    {"label": "Renderer", "value": "Qt WebEngine + QWebChannel"},
                    {"label": "Theme", "value": self._current_theme.label},
                ],
                tags=["FastMCP", "PySide6", "JARVIS-HUD"],
            ).model_dump()
            title = "Octopus Architecture Overview"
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
            title = "Octopus MCP Pipeline"
        elif kind == "knowledge_graph":
            payload = KnowledgeGraphPayload(
                nodes=[
                    {"id": "antigravity", "label": "Antigravity", "group": "Agent"},
                    {"id": "fastmcp", "label": "FastMCP", "group": "Protocol"},
                    {"id": "octopus", "label": "Octopus HUD", "group": "Platform"},
                    {"id": "plotly", "label": "Plotly.js", "group": "Renderer"},
                    {"id": "mermaid", "label": "Mermaid.js", "group": "Renderer"},
                ],
                edges=[
                    {"source": "antigravity", "target": "fastmcp", "label": "invokes"},
                    {"source": "fastmcp", "target": "octopus", "label": "dispatches"},
                    {"source": "octopus", "target": "plotly", "label": "renders"},
                    {"source": "octopus", "target": "mermaid", "label": "renders"},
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
                <div style="border:1px solid rgba(0,229,255,0.4);border-radius:8px;padding:16px;background:rgba(5,20,30,0.75);">
                  <div style="font-family:monospace;color:#00FFD1;font-size:11px;letter-spacing:2px;">◈ CUSTOM HOLOGRAPHIC WIDGET</div>
                  <h2 style="margin:8px 0 4px;color:#E8FCFF;">J.A.R.V.I.S. Telemetry Core</h2>
                  <p style="color:#83BFCB;font-size:13px;">Rendered inside an origin-isolated sandboxed iframe with zero bridge privileges.</p>
                  <div id="pulse-stat" style="margin-top:12px;font-family:monospace;color:#FF9D35;font-size:13px;">CORE EFFICIENCY: 99.4%</div>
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
                    {"id": "v2", "date": "v2.0", "title": "Nexus Console + FastMCP", "category": "Agentic"},
                ]
            ).model_dump()
            title = "Octopus Evolution Timeline"

        self.viz_manager.create_or_replace(
            viz_type=kind,  # type: ignore[arg-type]
            title=title,
            payload=payload,
        )

    def closeEvent(self, event) -> None:
        self.workspace.console_window = None
        super().closeEvent(event)
