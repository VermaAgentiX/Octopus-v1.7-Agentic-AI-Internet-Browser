"""Unified Nexus OS / AgentFlow Studio-inspired Command Console for Octopus."""

from __future__ import annotations

import csv
import ctypes
import json
import math
import os
import platform
import subprocess
import sys
import time
from datetime import datetime
from threading import Thread
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QRectF, QSize, QTimer, QUrl, Qt, Slot
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QRadialGradient, QShortcut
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
    VoiceSettings,
)
from octopus.hud.neural_graph_hud import _NeuralGraphCanvas
from octopus.ui.browser_window import BrowserWindow
from octopus.ui.chatgpt_window import ChatGptWindow
from octopus.ui.commander_window import CommanderWindow, create_pdf_from_images
from octopus.ui.hud_toast import HolographicToast
from octopus.ui.icons import make_hud_icon
from octopus.ui.notes_window import NotesWindow
from octopus.ui.system_stats_hud import _CpuSampler, _sample_ram
from octopus.ui.theme import THEMES, ThemeSpec, build_nexus_stylesheet
from octopus.visual.widgets.image_gallery import ImageGalleryWidget
from octopus.voice.tts_engine import AVAILABLE_VOICES, HINDI_VOICES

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


class _HoloBlueprintBackdrop(QWidget):
    """Subtle futuristic coordinate grid & corner telemetry reticles for NexusConsoleWindow."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        painter.setPen(QPen(QColor(0, 229, 255, 11), 1.0))
        for gx in range(40, w, 40):
            painter.drawLine(gx, 0, gx, h)
        for gy in range(40, h, 40):
            painter.drawLine(0, gy, w, gy)

        c = 16
        painter.setPen(QPen(QColor(0, 255, 209, 90), 1.6))
        painter.drawLine(4, 4, 4 + c, 4)
        painter.drawLine(4, 4, 4, 4 + c)
        painter.drawLine(w - 5, h - 5, w - 5 - c, h - 5)
        painter.drawLine(w - 5, h - 5, w - 5, h - 5 - c)


class _HoloConsoleCoreWidget(QWidget):
    """Live 60 FPS rotating holographic Arc Reactor core inside the Command Deck Hero."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self.setFixedSize(132, 132)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._timer.start(30)

    def _tick(self) -> None:
        if self.isVisible():
            self._phase += 0.045
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        grad = QRadialGradient(cx, cy, 62.0)
        grad.setColorAt(0.0, QColor(0, 229, 255, 65))
        grad.setColorAt(0.65, QColor(3, 20, 32, 180))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QRectF(cx - 62, cy - 62, 124, 124))

        for i in range(24):
            ang = math.radians(i * 15.0 + self._phase * 18.0)
            r1 = 52.0 if i % 3 == 0 else 55.0
            painter.setPen(QPen(QColor(0, 229, 255, 160 if i % 3 == 0 else 65), 1.2))
            painter.drawLine(
                int(cx + math.cos(ang) * r1),
                int(cy + math.sin(ang) * r1),
                int(cx + math.cos(ang) * 58.0),
                int(cy + math.sin(ang) * 58.0),
            )

        for r, deg, spans, col in (
            (47.0, self._phase * 32.0, [90, 70, 95], QColor("#00E5FF")),
            (39.0, -self._phase * 48.0, [110, 80, 75], QColor("#00FFD1")),
            (31.0, self._phase * 64.0, [75, 65, 85], QColor("#FF9D35")),
        ):
            rect = QRectF(cx - r, cy - r, r * 2, r * 2)
            painter.setPen(QPen(col, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            cur = deg
            step = 360.0 / len(spans)
            for sp in spans:
                painter.drawArc(rect, int(cur * 16), int(sp * 16))
                cur += step

        painter.setPen(QPen(QColor("#00E5FF"), 1.4))
        painter.setBrush(QColor(3, 18, 28, 230))
        painter.drawEllipse(QRectF(cx - 24, cy - 24, 48, 48))
        painter.setPen(QColor("#00FFD1"))
        painter.setFont(QFont("Cascadia Mono", 6, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 24, cy - 11, 48, 12), Qt.AlignmentFlag.AlignCenter, "CORE")
        painter.setPen(QColor("#E8FCFF"))
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 24, cy + 1, 48, 12), Qt.AlignmentFlag.AlignCenter, "ONLINE")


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
        self._console_hidden_viz_ids: set[str] = set()
        self._console_hidden_native_huds: set[str] = set()
        self._stats_hud_hidden_by_console: bool = False
        self._stream_entries: list[tuple[str, str, str]] = []
        self._stream_filter: str = "ALL"
        self._cpu_sampler = _CpuSampler()
        self._tele_tick: int = 0
        self._clickable_cards: dict[QWidget, object] = {}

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
        if hasattr(self.bridge, "recent_logs"):
            for tag, msg in self.bridge.recent_logs()[-40:]:
                self._append_stream(tag, msg)

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start(1000)
        self._update_clock()

    def _build_shell(self) -> None:
        central = _HoloBlueprintBackdrop(self)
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
        self._stack.addWidget(self._build_agentops_live_page())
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

        self._btn_collapse = _make_btn("«", "icon")
        self._btn_collapse.setFixedSize(28, 28)
        self._btn_collapse.setToolTip("Collapse / Expand Navigation Rail")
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
            ("06 System && HUD", "06"),
            ("07 AgentOps Live", "07"),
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

        self._lbl_side_cpu = _make_label("HOST CPU: --%", "muted")
        self._bar_side_cpu = QProgressBar()
        self._bar_side_cpu.setTextVisible(False)
        self._bar_side_cpu.setRange(0, 100)
        lay.addWidget(self._lbl_side_cpu)
        lay.addWidget(self._bar_side_cpu)

        self._lbl_side_ram = _make_label("HOST RAM: --%", "muted")
        self._bar_side_ram = QProgressBar()
        self._bar_side_ram.setTextVisible(False)
        self._bar_side_ram.setRange(0, 100)
        lay.addWidget(self._lbl_side_ram)
        lay.addWidget(self._bar_side_ram)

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
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(6)

        left_col = QVBoxLayout()
        left_col.setSpacing(1)
        self._lbl_sys_online = _make_label("◈ J.A.R.V.I.S. ONLINE", "online")
        host_meta = (
            f"{platform.node()} · {self.workspace.screen_width}x"
            f"{self.workspace.screen_height}"
        )
        self._lbl_host_meta = _make_label(host_meta, "muted")
        left_col.addWidget(self._lbl_sys_online)
        left_col.addWidget(self._lbl_host_meta)
        lay.addLayout(left_col)

        lay.addSpacing(4)

        self._quick_search_input = QLineEdit()
        self._quick_search_input.setPlaceholderText("Ctrl+K: Ask J.A.R.V.I.S. or multi-search workspace...")
        self._quick_search_input.setMinimumWidth(180)
        self._quick_search_input.returnPressed.connect(self._on_quick_search)
        lay.addWidget(self._quick_search_input, 2)

        btn_ask = _make_btn("", "icon")
        btn_ask.setFixedSize(32, 32)
        btn_ask.setIcon(make_hud_icon("spark", "#00FFD1", 16))
        btn_ask.setIconSize(QSize(16, 16))
        btn_ask.setToolTip("Ask J.A.R.V.I.S. AI Agent")
        btn_ask.clicked.connect(self._on_quick_ask_ai)
        lay.addWidget(btn_ask)

        btn_mic = _make_btn("", "icon")
        btn_mic.setFixedSize(32, 32)
        btn_mic.setIcon(make_hud_icon("mic", "#00E5FF", 16))
        btn_mic.setIconSize(QSize(16, 16))
        btn_mic.setToolTip("Voice Search")
        btn_mic.clicked.connect(self._on_voice_search)
        lay.addWidget(btn_mic)

        btn_web = _make_btn("", "icon")
        btn_web.setFixedSize(32, 32)
        btn_web.setIcon(make_hud_icon("globe", "#00E5FF", 16))
        btn_web.setIconSize(QSize(16, 16))
        btn_web.setToolTip("Run Multi-Search across selected engines")
        btn_web.clicked.connect(self._on_quick_search)
        lay.addWidget(btn_web)

        btn_explore = _make_btn("", "icon")
        btn_explore.setFixedSize(32, 32)
        btn_explore.setIcon(make_hud_icon("compass", "#00FFD1", 16))
        btn_explore.setIconSize(QSize(16, 16))
        btn_explore.setToolTip("Google Explore across panes")
        btn_explore.clicked.connect(self._on_google_explore)
        lay.addWidget(btn_explore)

        self._btn_mcp_pill = _make_btn(
            f"● :{self.workspace.config.mcp_port} · 0",
            "primary" if self.workspace.mcp_running else "danger",
        )
        self._btn_mcp_pill.setProperty("nexusBtn", "pill")
        self._btn_mcp_pill.setToolTip(f"FastMCP Uplink ({self.workspace.mcp_url})")
        self._btn_mcp_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._btn_mcp_pill.clicked.connect(lambda: self._switch_page(4))
        lay.addWidget(self._btn_mcp_pill)

        vs = self.workspace.voice_settings
        self._btn_voice_toggle = _make_btn(
            self._format_voice_pill_text(vs, speaking=False),
            "primary" if (vs.enabled and not vs.muted) else "danger",
        )
        self._btn_voice_toggle.setProperty("nexusBtn", "pill")
        self._btn_voice_toggle.setToolTip("Toggle JARVIS voice mute (or open Voice Settings)")
        self._btn_voice_toggle.clicked.connect(self._on_quick_voice_toggle)
        lay.addWidget(self._btn_voice_toggle)

        self._btn_voice_stop = _make_btn("", "icon")
        self._btn_voice_stop.setFixedSize(32, 32)
        self._btn_voice_stop.setIcon(make_hud_icon("mute", "#FF5263", 16))
        self._btn_voice_stop.setIconSize(QSize(16, 16))
        self._btn_voice_stop.setToolTip("Stop active speech and clear speech queue")
        self._btn_voice_stop.clicked.connect(self._on_stop_speaking)
        lay.addWidget(self._btn_voice_stop)

        self._lbl_clock = _make_label("00:00:00", "brand")
        self._lbl_clock.setStyleSheet("font-size: 13px; font-weight: 700; background: transparent;")
        lay.addWidget(self._lbl_clock)

        self._theme_combo = QComboBox()
        self._theme_combo.setMinimumWidth(168)
        self._theme_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        for key, spec in THEMES.items():
            self._theme_combo.addItem(spec.label, key)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_combo_changed)
        lay.addWidget(self._theme_combo)

        self._btn_toggle_stream = _make_btn("LOG", "pill")
        self._btn_toggle_stream.setToolTip("Toggle Live HUD & MCP Stream dock")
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

        # Hero Card with live holographic core
        hero = _make_frame("hero")
        hero_lay = QHBoxLayout(hero)
        hero_lay.setContentsMargins(22, 18, 22, 18)
        hero_lay.setSpacing(18)

        self._hero_core = _HoloConsoleCoreWidget(hero)
        hero_lay.addWidget(self._hero_core)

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
        btn_launch = _make_btn("LAUNCH MULTI-SEARCH", "primary")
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

        # 4 Interactive KPI Cards (click to jump to relevant workspace tab)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self._kpi_viz_val, self._kpi_viz_sub, k1 = self._make_kpi_card(
            "01 // ACTIVE VISUALIZATIONS", "0", "0 floating · 0 docked", on_click=lambda: self._switch_page(1)
        )
        self._kpi_br_val, self._kpi_br_sub, k2 = self._make_kpi_card(
            "02 // BROWSER PANES", "0", "0 frozen", on_click=lambda: self._switch_page(1)
        )
        self._kpi_hist_val, self._kpi_hist_sub, k3 = self._make_kpi_card(
            "03 // SEARCH HISTORY", "0", "SQLite + CSV synced", on_click=lambda: self._switch_page(3)
        )
        self._kpi_mcp_val, self._kpi_mcp_sub, k4 = self._make_kpi_card(
            "04 // MCP TELEMETRY", "0 CALLS", "LAST: STANDBY", on_click=lambda: self._switch_page(4)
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
        n1_lay.addStretch(1)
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
        n2_lay.addStretch(1)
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
        n3_lay.addStretch(1)
        grid.addWidget(n3, 1, 0)

        # NODE 04 // RESEARCH, TELEMETRY & SYSTEM UTILITIES
        n4 = _make_frame("card")
        n4_lay = QVBoxLayout(n4)
        n4_lay.setContentsMargins(16, 14, 16, 14)
        n4_lay.setSpacing(10)
        n4_lay.addWidget(_make_label("NODE 04 // RESEARCH, TELEMETRY & UTILITIES", "tag"))

        r_grid = QGridLayout()
        util_defs = [
            ("SCREENSHOT", self._take_screenshot, "accent"),
            ("OPEN SHOTS", self._open_screenshots_dir, "accent"),
            ("EXPORT PDF", create_pdf_from_images, "accent"),
            ("NOTES MAKER", self._open_notes, "accent"),
            ("PERF PROFILER", self._open_perf_profiler_hud, "accent"),
            ("STATS HUD", self._toggle_system_stats_hud, "accent"),
            ("COPY MCP CFG", self._copy_stdio_config, "accent"),
            ("PYTESTER", self._open_pytester, "accent"),
            ("TEST AGENT", self._test_agent_query, "accent"),
        ]
        for idx, (label, fn, kind) in enumerate(util_defs):
            b = _make_btn(label, kind)
            b.clicked.connect(fn)
            r_grid.addWidget(b, idx // 3, idx % 3)
        n4_lay.addLayout(r_grid)

        n4_ctrl = QHBoxLayout()
        b_toast = _make_btn("TEST ALERT")
        b_toast.clicked.connect(
            lambda: self._show_toast(
                "J.A.R.V.I.S. TELEMETRY",
                "Holographic HUD diagnostics nominal. All subsystems online.",
                "info",
                3500,
            )
        )
        b_holo_cfg = _make_btn("HUD SETTINGS")
        b_holo_cfg.clicked.connect(lambda: self._switch_page(5))
        b_clr_cache = _make_btn("CLEAR CACHE", "danger")
        b_clr_cache.clicked.connect(self._clear_browser_cache)
        n4_ctrl.addWidget(b_toast)
        n4_ctrl.addWidget(b_holo_cfg)
        n4_ctrl.addWidget(b_clr_cache)
        n4_lay.addLayout(n4_ctrl)
        n4_lay.addStretch(1)
        grid.addWidget(n4, 1, 1)

        root.addLayout(grid)

        vis_s = self.workspace.visual_settings
        self._console_visual_gallery = ImageGalleryWidget(
            layout_mode=vis_s.gallery_layout,
            show_attribution=vis_s.show_attribution,
            title="INTELLIGENT VISUAL REFERENCES",
            parent=container,
        )
        self._console_visual_gallery.hide()
        if self.workspace.visual_engine is not None:
            self.workspace.visual_engine.register_gallery("*", self._console_visual_gallery)
        root.addWidget(self._console_visual_gallery)

        root.addStretch(1)
        scroll.setWidget(container)
        return scroll

    def _make_kpi_card(
        self,
        tag: str,
        val: str,
        sub: str,
        *,
        on_click=None,
    ) -> tuple[QLabel, QLabel, QFrame]:
        card = _make_frame("kpiCard" if on_click is not None else "card")
        if on_click is not None:
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setToolTip("Click to open section")
            card.installEventFilter(self)
            self._clickable_cards[card] = on_click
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
        b_outer = QVBoxLayout(bar)
        b_outer.setContentsMargins(12, 8, 12, 8)
        b_outer.setSpacing(6)

        row_top = QHBoxLayout()
        row_top.setSpacing(6)
        row_top.addWidget(_make_label("02 // ACTIVE HOLOGRAPHIC HUDS & EMBEDDED STAGE", "tag"))
        row_top.addStretch(1)

        b_spatial = _make_btn("SPATIAL ARRANGE", "primary")
        b_spatial.clicked.connect(
            lambda: self.viz_manager.arrange_workspace("spatial", include_browsers=False)
        )
        b_tile_float = _make_btn("TILE FLOATING", "accent")
        b_tile_float.clicked.connect(
            lambda: self.viz_manager.arrange_workspace("grid", include_browsers=False)
        )
        b_tile = _make_btn("TILE MDI")
        b_tile.clicked.connect(lambda: self._mdi_area.tileSubWindows())
        b_casc = _make_btn("CASCADE")
        b_casc.clicked.connect(lambda: self._mdi_area.cascadeSubWindows())
        b_close_all = _make_btn("CLOSE ALL", "danger")
        b_close_all.clicked.connect(lambda: self.viz_manager.close_visualization(close_all=True))
        for b in (b_spatial, b_tile_float, b_tile, b_casc, b_close_all):
            b.setProperty("nexusBtn", "pill")
            row_top.addWidget(b)
        b_outer.addLayout(row_top)

        row_sel = QHBoxLayout()
        row_sel.setSpacing(6)
        row_sel.addWidget(_make_label("SELECTED HUD:", "muted"))
        b_focus = _make_btn("FOCUS", "accent")
        b_focus.clicked.connect(self._focus_selected_viz)
        b_collapse = _make_btn("COLLAPSE")
        b_collapse.clicked.connect(self._toggle_selected_collapse)
        b_pin = _make_btn("PIN TOP")
        b_pin.clicked.connect(self._toggle_selected_pin)
        b_pass = _make_btn("CLICK-THROUGH")
        b_pass.clicked.connect(self._toggle_selected_click_through)
        b_close_sel = _make_btn("CLOSE SELECTED", "danger")
        b_close_sel.clicked.connect(self._close_selected_viz)
        for b in (b_focus, b_collapse, b_pin, b_pass, b_close_sel):
            b.setProperty("nexusBtn", "pill")
            row_sel.addWidget(b)
        row_sel.addStretch(1)
        b_outer.addLayout(row_sel)
        lay.addWidget(bar)

        # Active Registry Table
        self._viz_table = QTableWidget(0, 7)
        self._viz_table.setHorizontalHeaderLabels(
            ["VIZ ID", "TYPE", "TITLE", "MODE", "STATE", "VER", "GEOMETRY"]
        )
        self._viz_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._viz_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._viz_table.setMaximumHeight(210)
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

        self._history_filter = QLineEdit()
        self._history_filter.setPlaceholderText("Filter search history...")
        self._history_filter.textChanged.connect(self._filter_history_list)
        h_lay.addWidget(self._history_filter)

        self._history_list = QListWidget()
        self._history_list.itemDoubleClicked.connect(
            lambda item: self._run_query(item.text())
        )
        h_lay.addWidget(self._history_list, 1)
        lay.addWidget(h_card, 1)

        # Bookmarks Card
        b_card = _make_frame("card")
        b_lay = QVBoxLayout(b_card)
        b_lay.addWidget(_make_label("04B // SAVED BOOKMARKS (DOUBLE-CLICK FOR HUD)", "tag"))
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

        self._bm_filter = QLineEdit()
        self._bm_filter.setPlaceholderText("Filter bookmarks...")
        self._bm_filter.textChanged.connect(self._filter_bookmark_list)
        b_lay.addWidget(self._bm_filter)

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

        self._mcp_filter_edit = QLineEdit()
        self._mcp_filter_edit.setPlaceholderText("Filter MCP tools by name, category, or capability...")
        self._mcp_filter_edit.textChanged.connect(self._filter_mcp_tools)
        lay.addWidget(self._mcp_filter_edit)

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
            ("get_application_status", "Telemetry", "Summary of running state, active visualizations, and workspace bounds"),
            ("get_octopus_status", "Telemetry", "Full Octopus status, active HUDs, screen bounds, and classic browsers"),
            ("get_active_windows", "Telemetry", "Return active floating/docked HUD and browser windows"),
            ("get_agent_connection_status", "Telemetry", "Inspect FastMCP server uptime, last tool call, and agent activity"),
            ("get_system_information", "Telemetry", "Host OS, CPU cores, memory load, display bounds, and HUD settings"),
            ("notify_user", "Alert", "Display an animated holographic J.A.R.V.I.S. toast notification"),
            ("report_task_start", "Voice", "Initialize voice task tracking and announce task start"),
            ("report_task_progress", "Voice", "Emit throttled context-aware progress narration"),
            ("announce_task_summary", "Voice", "Speak intelligent final task completion summary"),
            ("speak_update", "Voice", "Speak a custom status message via bilingual Edge TTS"),
            ("stop_voice", "Voice", "Interrupt active speech and clear pending speech queue"),
            ("get_voice_status", "Voice", "Inspect Edge TTS status, queue length, and voice preferences"),
            ("evaluate_visual_context", "Visual", "Decide and retrieve contextual visual references for a topic"),
            ("get_visual_status", "Visual", "Inspect VisualEngine settings and image cache statistics"),
            ("get_pending_user_requests", "Agent", "Fetch pending user queries submitted from the Commander bar"),
            ("ask_octopus_agent", "Agent", "Submit a query directly to the J.A.R.V.I.S. AgentOrchestrator"),
            ("publish_agent_intent", "AgentIntel", "Publish or revise interpreted intent, objective, and deliverables"),
            ("publish_execution_plan", "AgentIntel", "Publish or update user-facing execution plan steps and dependencies"),
            ("publish_context_selected", "AgentIntel", "Report context items selected for the active task"),
            ("publish_context_updated", "AgentIntel", "Add, update, or deactivate context items during execution"),
            ("publish_tool_activity", "AgentIntel", "Report real MCP tool start, retry, completion, or failure by call_id"),
            ("publish_agent_finding", "AgentIntel", "Publish evidence-backed findings with explicit verification status"),
            ("publish_agent_progress", "AgentIntel", "Report stage transitions, step progress, and actual token usage"),
            ("publish_agent_error", "AgentIntel", "Report execution errors and recovery actions"),
            ("publish_agent_completion", "AgentIntel", "Publish task completion, final summary, and objective status"),
            ("get_agent_activity_state", "AgentIntel", "Inspect live intent, plan, tools, findings, and task status"),
            ("get_agent_context_state", "AgentIntel", "Inspect selected active/inactive context items for a task"),
            ("get_agent_execution_plan", "AgentIntel", "Inspect current execution plan steps and notes for a task"),
        ]
        self._mcp_tools_table = QTableWidget(len(tool_rows), 3)
        self._mcp_tools_table.setHorizontalHeaderLabels(["MCP TOOL", "CATEGORY", "VISUAL PRESENTATION CAPABILITY"])
        self._mcp_tools_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._mcp_tools_table.setAlternatingRowColors(True)
        for row_idx, (t_name, cat, desc) in enumerate(tool_rows):
            self._mcp_tools_table.setItem(row_idx, 0, QTableWidgetItem(t_name))
            self._mcp_tools_table.setItem(row_idx, 1, QTableWidgetItem(cat))
            self._mcp_tools_table.setItem(row_idx, 2, QTableWidgetItem(desc))
        lay.addWidget(self._mcp_tools_table, 1)
        return page

    def _build_system_settings_page(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(12)

        left_col = QVBoxLayout()
        left_col.setSpacing(12)

        # Top-left: Holographic HUD Settings
        s_card = _make_frame("card")
        s_lay = QVBoxLayout(s_card)
        s_lay.setContentsMargins(16, 14, 16, 14)
        s_lay.setSpacing(8)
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
        left_col.addWidget(s_card)

        # Bottom-left: Live System Activity Monitor
        m_card = _make_frame("card")
        m_lay = QVBoxLayout(m_card)
        m_lay.setContentsMargins(16, 14, 16, 14)
        m_lay.setSpacing(8)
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

        b_perf_hud = _make_btn("OPEN DEV PERFORMANCE HUD", "primary")
        b_perf_hud.clicked.connect(self._open_perf_profiler_hud)
        m_lay.addWidget(b_perf_hud)
        m_lay.addStretch(1)
        left_col.addWidget(m_card)

        # 06E: J.A.R.V.I.S. AI Agent Engine Settings
        ag_card = _make_frame("card")
        ag_lay = QVBoxLayout(ag_card)
        ag_lay.setContentsMargins(16, 14, 16, 14)
        ag_lay.setSpacing(8)
        ag_lay.addWidget(_make_label("06E // J.A.R.V.I.S. AI AGENT ENGINE", "tag"))

        ags = self.workspace.agent_settings
        ag_form = QGridLayout()
        ag_form.setSpacing(8)

        ag_form.addWidget(_make_label("Provider", "muted"), 0, 0)
        self._combo_agent_provider = QComboBox()
        for pid, plabel in (
            ("auto", "Auto (Env Keys / MCP)"),
            ("gemini", "Google Gemini API"),
            ("antigravity", "Google Antigravity SDK"),
            ("openai", "OpenAI / Compatible API"),
            ("ollama", "Ollama (Local LLM)"),
            ("mcp_only", "MCP Prompt Queue Only"),
        ):
            self._combo_agent_provider.addItem(plabel, pid)
        idx_ap = self._combo_agent_provider.findData(ags.provider)
        if idx_ap >= 0:
            self._combo_agent_provider.setCurrentIndex(idx_ap)
        ag_form.addWidget(self._combo_agent_provider, 0, 1)

        ag_form.addWidget(_make_label("Model", "muted"), 1, 0)
        self._edit_agent_model = QLineEdit(ags.model)
        self._edit_agent_model.setPlaceholderText("e.g. gemini-2.5-flash, gpt-4o-mini, llama3.2")
        ag_form.addWidget(self._edit_agent_model, 1, 1)

        ag_form.addWidget(_make_label("API Key", "muted"), 2, 0)
        self._edit_agent_key = QLineEdit(ags.api_key)
        self._edit_agent_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._edit_agent_key.setPlaceholderText("Optional (or use GEMINI_API_KEY / OPENAI_API_KEY env)")
        ag_form.addWidget(self._edit_agent_key, 2, 1)

        ag_form.addWidget(_make_label("Base URL", "muted"), 3, 0)
        self._edit_agent_base_url = QLineEdit(ags.base_url)
        self._edit_agent_base_url.setPlaceholderText("Optional (e.g. http://127.0.0.1:11434 for Ollama)")
        ag_form.addWidget(self._edit_agent_base_url, 3, 1)

        ag_lay.addLayout(ag_form)

        self._cb_agent_hud = QCheckBox("Auto-Project Spatial HUDs from Agent Replies")
        self._cb_agent_hud.setChecked(ags.auto_project_hud)
        self._cb_agent_speak = QCheckBox("Speak Agent Replies via J.A.R.V.I.S. Voice")
        self._cb_agent_speak.setChecked(ags.auto_speak_reply)
        self._cb_startup_hud = QCheckBox("Show Circular J.A.R.V.I.S. Talking HUD on Startup")
        self._cb_startup_hud.setChecked(ags.show_startup_hud)
        self._cb_system_hud = QCheckBox("Show Top-Right Circular System Telemetry HUD (CPU/RAM/GPU)")
        self._cb_system_hud.setChecked(ags.show_system_hud)
        for cb in (self._cb_agent_hud, self._cb_agent_speak, self._cb_startup_hud, self._cb_system_hud):
            ag_lay.addWidget(cb)

        ag_btns = QHBoxLayout()
        btn_test_agent = _make_btn("TEST AGENT", "accent")
        btn_test_agent.clicked.connect(self._test_agent_query)
        btn_save_agent = _make_btn("APPLY & SAVE AGENT", "primary")
        btn_save_agent.clicked.connect(self._save_agent_settings)
        ag_btns.addWidget(btn_test_agent)
        ag_btns.addWidget(btn_save_agent)
        ag_lay.addLayout(ag_btns)

        left_col.addWidget(ag_card)
        left_col.addStretch(1)
        lay.addLayout(left_col, 1)

        # Right: J.A.R.V.I.S. Edge TTS Voice Intelligence Settings
        v_card = _make_frame("card")
        v_lay = QVBoxLayout(v_card)
        v_lay.setContentsMargins(16, 14, 16, 14)
        v_lay.setSpacing(10)
        v_lay.addWidget(_make_label("06C // J.A.R.V.I.S. VOICE ENGINE (EDGE TTS)", "tag"))

        vs = self.workspace.voice_settings
        self._lbl_voice_status = _make_label("STATUS: STANDBY", "online")
        v_lay.addWidget(self._lbl_voice_status)

        self._cb_voice_enabled = QCheckBox("Enable J.A.R.V.I.S. Voice Intelligence")
        self._cb_voice_enabled.setChecked(vs.enabled)
        self._cb_voice_muted = QCheckBox("Mute Audio Output")
        self._cb_voice_muted.setChecked(vs.muted)
        self._cb_voice_progress = QCheckBox("Speak Context-Aware HUD Progress Updates")
        self._cb_voice_progress.setChecked(vs.announce_progress)
        self._cb_voice_summary = QCheckBox("Speak Intelligent Final Task Summaries")
        self._cb_voice_summary.setChecked(vs.announce_final_summary)
        self._cb_voice_auto_lang = QCheckBox("Auto-Switch to Natural Hindi Voice (Hindi / Hinglish)")
        self._cb_voice_auto_lang.setChecked(vs.auto_detect_language)

        for cb in (
            self._cb_voice_enabled,
            self._cb_voice_muted,
            self._cb_voice_progress,
            self._cb_voice_summary,
            self._cb_voice_auto_lang,
        ):
            v_lay.addWidget(cb)

        v_form = QGridLayout()
        v_form.setSpacing(8)
        v_form.addWidget(_make_label("English Voice", "muted"), 0, 0)
        self._voice_combo = QComboBox()
        for voice_id, voice_label in AVAILABLE_VOICES:
            self._voice_combo.addItem(voice_label, voice_id)
        idx_v = self._voice_combo.findData(vs.voice)
        if idx_v >= 0:
            self._voice_combo.setCurrentIndex(idx_v)
        else:
            self._voice_combo.addItem(vs.voice, vs.voice)
            self._voice_combo.setCurrentIndex(self._voice_combo.count() - 1)
        v_form.addWidget(self._voice_combo, 0, 1, 1, 2)

        v_form.addWidget(_make_label("Hindi Voice", "muted"), 1, 0)
        self._hindi_voice_combo = QComboBox()
        for voice_id, voice_label in HINDI_VOICES:
            self._hindi_voice_combo.addItem(voice_label, voice_id)
        idx_hv = self._hindi_voice_combo.findData(vs.hindi_voice)
        if idx_hv >= 0:
            self._hindi_voice_combo.setCurrentIndex(idx_hv)
        v_form.addWidget(self._hindi_voice_combo, 1, 1, 1, 2)

        v_form.addWidget(_make_label("Volume", "muted"), 2, 0)
        self._slider_voice_volume = QSlider(Qt.Orientation.Horizontal)
        self._slider_voice_volume.setRange(0, 100)
        self._slider_voice_volume.setValue(int(vs.volume * 100))
        self._lbl_voice_vol_val = _make_label(f"{int(vs.volume * 100)}%", "online")
        self._slider_voice_volume.valueChanged.connect(
            lambda val: self._lbl_voice_vol_val.setText(f"{val}%")
        )
        v_form.addWidget(self._slider_voice_volume, 2, 1)
        v_form.addWidget(self._lbl_voice_vol_val, 2, 2)

        v_form.addWidget(_make_label("Speech Speed", "muted"), 3, 0)
        self._slider_voice_rate = QSlider(Qt.Orientation.Horizontal)
        self._slider_voice_rate.setRange(-30, 30)
        rate_int = self._parse_rate_int(vs.rate)
        self._slider_voice_rate.setValue(rate_int)
        self._lbl_voice_rate_val = _make_label(self._format_rate_str(rate_int), "online")
        self._slider_voice_rate.valueChanged.connect(
            lambda val: self._lbl_voice_rate_val.setText(self._format_rate_str(val))
        )
        v_form.addWidget(self._slider_voice_rate, 3, 1)
        v_form.addWidget(self._lbl_voice_rate_val, 3, 2)

        v_form.addWidget(_make_label("Voice Pitch", "muted"), 4, 0)
        self._combo_voice_pitch = QComboBox()
        for p in ("-6Hz", "-4Hz", "-2Hz", "+0Hz", "+2Hz", "+4Hz"):
            self._combo_voice_pitch.addItem(p, p)
        idx_p = self._combo_voice_pitch.findData(vs.pitch)
        if idx_p >= 0:
            self._combo_voice_pitch.setCurrentIndex(idx_p)
        v_form.addWidget(self._combo_voice_pitch, 4, 1, 1, 2)

        v_form.addWidget(_make_label("Address As", "muted"), 5, 0)
        self._voice_user_name = QLineEdit(vs.user_name)
        self._voice_user_name.setPlaceholderText("Optional name (e.g. Abhishek)")
        v_form.addWidget(self._voice_user_name, 5, 1, 1, 2)

        v_lay.addLayout(v_form)

        # Immediate toggle responsiveness
        self._cb_voice_enabled.toggled.connect(self._on_voice_live_toggle)
        self._cb_voice_muted.toggled.connect(self._on_voice_live_toggle)
        self._cb_voice_auto_lang.toggled.connect(self._on_voice_live_toggle)
        self._slider_voice_volume.valueChanged.connect(self._on_voice_volume_live)

        v_btns = QHBoxLayout()
        btn_test_voice = _make_btn("TEST EN", "accent")
        btn_test_voice.clicked.connect(self._on_test_voice)
        btn_test_hi = _make_btn("TEST HINDI", "accent")
        btn_test_hi.clicked.connect(self._on_test_hindi_voice)
        btn_stop_voice = _make_btn("STOP", "danger")
        btn_stop_voice.clicked.connect(self._on_stop_speaking)
        btn_save_voice = _make_btn("APPLY & SAVE", "primary")
        btn_save_voice.clicked.connect(self._save_voice_settings)
        v_btns.addWidget(btn_test_voice)
        v_btns.addWidget(btn_test_hi)
        v_btns.addWidget(btn_stop_voice)
        v_btns.addWidget(btn_save_voice)
        v_lay.addLayout(v_btns)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)
        right_col.addWidget(v_card)

        # Bottom-right: Intelligent Visual Engine Settings (06D)
        vis_card = _make_frame("card")
        vis_lay = QVBoxLayout(vis_card)
        vis_lay.setContentsMargins(16, 14, 16, 14)
        vis_lay.setSpacing(8)
        vis_lay.addWidget(_make_label("06D // INTELLIGENT VISUAL ENGINE", "tag"))

        vis_s = self.workspace.visual_settings
        self._cb_vis_enabled = QCheckBox("Enable Context-Aware Visual Rendering")
        self._cb_vis_enabled.setChecked(vis_s.enabled)
        self._cb_vis_autoload = QCheckBox("Automatically Load Verified Images")
        self._cb_vis_autoload.setChecked(vis_s.auto_load)
        self._cb_vis_attr = QCheckBox("Show Source Website Attribution")
        self._cb_vis_attr.setChecked(vis_s.show_attribution)
        for cb in (self._cb_vis_enabled, self._cb_vis_autoload, self._cb_vis_attr):
            vis_lay.addWidget(cb)

        vis_form = QGridLayout()
        vis_form.setSpacing(8)

        vis_form.addWidget(_make_label("Gallery Layout", "muted"), 0, 0)
        self._combo_vis_layout = QComboBox()
        self._combo_vis_layout.addItem("Horizontal Strip", "horizontal")
        self._combo_vis_layout.addItem("Responsive Grid", "grid")
        idx_gl = self._combo_vis_layout.findData(vis_s.gallery_layout)
        if idx_gl >= 0:
            self._combo_vis_layout.setCurrentIndex(idx_gl)
        vis_form.addWidget(self._combo_vis_layout, 0, 1, 1, 2)

        vis_form.addWidget(_make_label("Max Images", "muted"), 1, 0)
        self._slider_vis_max = QSlider(Qt.Orientation.Horizontal)
        self._slider_vis_max.setRange(1, 8)
        self._slider_vis_max.setValue(vis_s.max_images)
        self._lbl_vis_max_val = _make_label(str(vis_s.max_images), "online")
        self._slider_vis_max.valueChanged.connect(
            lambda v: self._lbl_vis_max_val.setText(str(v))
        )
        vis_form.addWidget(self._slider_vis_max, 1, 1)
        vis_form.addWidget(self._lbl_vis_max_val, 1, 2)

        vis_form.addWidget(_make_label("Cache Size", "muted"), 2, 0)
        self._slider_vis_cache = QSlider(Qt.Orientation.Horizontal)
        self._slider_vis_cache.setRange(8, 256)
        self._slider_vis_cache.setValue(vis_s.cache_size_mb)
        self._lbl_vis_cache_val = _make_label(f"{vis_s.cache_size_mb} MB", "online")
        self._slider_vis_cache.valueChanged.connect(
            lambda v: self._lbl_vis_cache_val.setText(f"{v} MB")
        )
        vis_form.addWidget(self._slider_vis_cache, 2, 1)
        vis_form.addWidget(self._lbl_vis_cache_val, 2, 2)

        vis_form.addWidget(_make_label("Load Timeout", "muted"), 3, 0)
        self._slider_vis_timeout = QSlider(Qt.Orientation.Horizontal)
        self._slider_vis_timeout.setRange(2, 30)
        self._slider_vis_timeout.setValue(int(vis_s.timeout_sec))
        self._lbl_vis_timeout_val = _make_label(f"{int(vis_s.timeout_sec)}s", "online")
        self._slider_vis_timeout.valueChanged.connect(
            lambda v: self._lbl_vis_timeout_val.setText(f"{v}s")
        )
        vis_form.addWidget(self._slider_vis_timeout, 3, 1)
        vis_form.addWidget(self._lbl_vis_timeout_val, 3, 2)

        vis_lay.addLayout(vis_form)

        vis_btns = QHBoxLayout()
        btn_vis_clear = _make_btn("CLEAR IMAGE CACHE", "danger")
        btn_vis_clear.clicked.connect(self._clear_visual_cache)
        btn_vis_save = _make_btn("APPLY & SAVE VISUALS", "primary")
        btn_vis_save.clicked.connect(self._save_visual_settings)
        vis_btns.addWidget(btn_vis_clear)
        vis_btns.addWidget(btn_vis_save)
        vis_lay.addLayout(vis_btns)

        right_col.addWidget(vis_card)

        # 06F // Information Preferences & Presentation Modes
        pref_card = _make_frame("card")
        pref_lay = QVBoxLayout(pref_card)
        pref_lay.setContentsMargins(16, 14, 16, 14)
        pref_lay.setSpacing(8)
        pref_lay.addWidget(_make_label("06F // INFORMATION PREFERENCES & MODES", "tag"))

        ip = self.workspace.info_preferences
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self._pref_mode_group = QButtonGroup(self)
        self._pref_mode_group.setExclusive(True)
        self._pref_mode_btns: dict[str, QPushButton] = {}
        for m_key, m_label in (("focus", "FOCUS MODE"), ("balanced", "BALANCED MODE"), ("developer", "DEVELOPER MODE")):
            mb = _make_btn(m_label, "chipFilter")
            mb.setCheckable(True)
            mb.setChecked(ip.presentation_mode == m_key)
            mb.clicked.connect(lambda _chk=False, mk=m_key: self._apply_info_mode_preset(mk))
            self._pref_mode_group.addButton(mb)
            mode_row.addWidget(mb)
            self._pref_mode_btns[m_key] = mb
        pref_lay.addLayout(mode_row)

        pref_grid = QGridLayout()
        pref_grid.setSpacing(6)
        self._pref_cbs: dict[str, QCheckBox] = {}
        pref_defs = [
            ("show_intent", "Show Agent Intent"),
            ("show_execution_plan", "Show Execution Plan"),
            ("show_context", "Show Selected Context"),
            ("show_tool_activity", "Show MCP Tool Activity"),
            ("show_tool_inputs", "Show Tool Input Summaries"),
            ("show_tool_outputs", "Show Tool Output Summaries"),
            ("show_findings", "Show Discovered Findings"),
            ("show_sources", "Show Sources & Citations"),
            ("show_performance_metrics", "Show Performance Metrics"),
            ("show_terminal_logs", "Show Detailed Terminal Logs"),
            ("auto_show_final_results", "Auto-Show Final Results"),
            ("auto_open_huds", "Auto-Open Relevant HUDs"),
            ("auto_arrange_spatial", "Auto-Arrange HUDs Spatially"),
            ("animations_enabled", "Enable HUD Animations"),
            ("compact_mode", "Compact Presentation"),
        ]
        for idx, (field_name, label) in enumerate(pref_defs):
            cb = QCheckBox(label)
            cb.setChecked(bool(getattr(ip, field_name, False)))
            self._pref_cbs[field_name] = cb
            pref_grid.addWidget(cb, idx // 2, idx % 2)
        pref_lay.addLayout(pref_grid)

        btn_save_prefs = _make_btn("APPLY & SAVE PREFERENCES", "primary")
        btn_save_prefs.clicked.connect(self._save_info_preferences)
        pref_lay.addWidget(btn_save_prefs)

        right_col.addWidget(pref_card)
        right_col.addStretch(1)
        lay.addLayout(right_col, 1)
        scroll.setWidget(page)
        return scroll

    def _build_agentops_live_page(self) -> QWidget:
        """3-column AgentOps cockpit: Left metrics & status | Center live graph & intent | Right terminal & findings."""
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # LEFT PANEL: Resource & Agent Metrics + Connected MCP Servers + HUD Launchers
        left_card = _make_frame("card")
        left_card.setFixedWidth(280)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(12, 12, 12, 12)
        ll.setSpacing(8)
        ll.addWidget(_make_label("07A // AGENT & RESOURCE TELEMETRY", "tag"))

        self._ao_lbl_task = _make_label("TASK: STANDBY", "online")
        self._ao_lbl_task.setWordWrap(True)
        ll.addWidget(self._ao_lbl_task)

        self._ao_lbl_stage = _make_label("STAGE: IDLE · MODE: BALANCED", "muted")
        self._ao_lbl_stage.setWordWrap(True)
        ll.addWidget(self._ao_lbl_stage)

        self._ao_lbl_metrics = _make_label("TOOLS: 0 (0 ok · 0 fail)\nFINDINGS: 0 · CONTEXT: 0", "muted")
        self._ao_lbl_metrics.setWordWrap(True)
        ll.addWidget(self._ao_lbl_metrics)

        self._ao_lbl_servers = _make_label("MCP SERVERS: octopus (:8765)", "online")
        self._ao_lbl_servers.setWordWrap(True)
        ll.addWidget(self._ao_lbl_servers)

        ctrl_row = QHBoxLayout()
        self._ao_btn_pause = _make_btn("PAUSE UI", "accent")
        self._ao_btn_pause.setCheckable(True)
        self._ao_btn_pause.setProperty("nexusBtn", "pill")
        self._ao_btn_pause.toggled.connect(self._toggle_agentops_pause)
        self._ao_btn_cancel = _make_btn("STOP TASK", "danger")
        self._ao_btn_cancel.setProperty("nexusBtn", "pill")
        self._ao_btn_cancel.clicked.connect(self._cancel_active_agent_task)
        ctrl_row.addWidget(self._ao_btn_pause)
        ctrl_row.addWidget(self._ao_btn_cancel)
        ll.addLayout(ctrl_row)

        ll.addWidget(_make_label("FLOAT SPECIALIZED HUDS", "tag"))
        for cat, lbl in (
            ("intent", "OPEN INTENT HUD"),
            ("execution", "OPEN EXECUTION HUD"),
            ("context", "OPEN CONTEXT EXPLORER"),
            ("neural_graph", "OPEN NEURAL GRAPH HUD"),
            ("terminal", "OPEN TERMINAL HUD"),
            ("agent_performance", "OPEN PERFORMANCE HUD"),
        ):
            b = _make_btn(lbl, "accent")
            b.setProperty("nexusBtn", "pill")
            b.clicked.connect(lambda _c=False, c=cat: self._open_intel_hud(c))
            ll.addWidget(b)
        ll.addStretch(1)
        lay.addWidget(left_card)

        # CENTER PANEL: Live Agent Orchestration Graph + Intent/Plan Summary
        center_card = _make_frame("card")
        cl = QVBoxLayout(center_card)
        cl.setContentsMargins(12, 12, 12, 12)
        cl.setSpacing(8)
        ch = QHBoxLayout()
        ch.addWidget(_make_label("07B // LIVE AGENT ORCHESTRATION GRAPH", "tag"))
        ch.addStretch(1)
        b_fit = _make_btn("FIT GRAPH", "accent")
        b_fit.setProperty("nexusBtn", "pill")
        ch.addWidget(b_fit)
        cl.addLayout(ch)

        self._ao_intent_box = _make_label("INTENT: Awaiting live agent task...", "muted")
        self._ao_intent_box.setWordWrap(True)
        cl.addWidget(self._ao_intent_box)

        self._ao_graph = _NeuralGraphCanvas(center_card)
        b_fit.clicked.connect(self._ao_graph.fit_to_view)
        cl.addWidget(self._ao_graph, 1)

        self._ao_node_detail = _make_label("Click any graph node to inspect its live state.", "muted")
        self._ao_node_detail.setWordWrap(True)
        cl.addWidget(self._ao_node_detail)
        lay.addWidget(center_card, 1)

        # RIGHT PANEL: Real-Time Execution Terminal + Findings Summary
        right_card = _make_frame("card")
        right_card.setFixedWidth(340)
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(12, 12, 12, 12)
        rl.setSpacing(8)
        rl.addWidget(_make_label("07C // REAL-TIME EXECUTION TERMINAL", "tag"))

        self._ao_terminal = QPlainTextEdit()
        self._ao_terminal.setReadOnly(True)
        self._ao_terminal.setMaximumBlockCount(300)
        rl.addWidget(self._ao_terminal, 2)

        rl.addWidget(_make_label("DISCOVERED FINDINGS & CONTEXT", "tag"))
        self._ao_findings_list = QListWidget()
        rl.addWidget(self._ao_findings_list, 1)
        lay.addWidget(right_card)

        return page

    def _build_stream_dock(self) -> QFrame:
        dock = _make_frame("panel")
        dock.setFixedWidth(275)
        lay = QVBoxLayout(dock)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        lay.addWidget(_make_label("LIVE HUD & MCP STREAM", "tag"))

        filter_row = QHBoxLayout()
        filter_row.setSpacing(4)
        self._stream_filter_group = QButtonGroup(self)
        self._stream_filter_group.setExclusive(True)
        for cat in ("ALL", "MCP", "HUD", "VOICE", "AGENT", "SYS"):
            fb = _make_btn(cat, "chipFilter")
            fb.setCheckable(True)
            if cat == "ALL":
                fb.setChecked(True)
            fb.clicked.connect(lambda _chk=False, c=cat: self._set_stream_filter(c))
            self._stream_filter_group.addButton(fb)
            filter_row.addWidget(fb)
        lay.addLayout(filter_row)

        self._stream_log = QPlainTextEdit()
        self._stream_log.setReadOnly(True)
        self._stream_log.setMaximumBlockCount(400)
        lay.addWidget(self._stream_log, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        b_copy = _make_btn("COPY LOG", "accent")
        b_copy.setProperty("nexusBtn", "pill")
        b_copy.clicked.connect(self._copy_stream_log)
        b_clr = _make_btn("CLEAR STREAM")
        b_clr.setProperty("nexusBtn", "pill")
        b_clr.clicked.connect(self._clear_stream_log)
        btn_row.addWidget(b_copy)
        btn_row.addWidget(b_clr)
        lay.addLayout(btn_row)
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
        if self.workspace.voice_controller is not None:
            vc = self.workspace.voice_controller
            vc.speaking_state_changed.connect(self._on_voice_speaking_state)
            vc.voice_settings_changed.connect(self._on_voice_settings_synced)
        ie = getattr(self.workspace, "agent_intelligence", None)
        if ie is not None:
            ie.task_state_updated.connect(self._on_ao_task_updated)
            ie.terminal_entry_added.connect(self._on_ao_terminal_entry)
            ie.neural_graph_updated.connect(self._on_ao_graph_updated)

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
        mode_key = "balanced"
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
        hc = getattr(self.workspace, "hud_coordinator", None)
        if hc is not None and hasattr(hc, "apply_preferences"):
            hc.apply_preferences(prefs)
        self._append_stream("HUD", f"Saved information preferences (mode={prefs.presentation_mode})")

    def _toggle_agentops_pause(self, paused: bool) -> None:
        self._ao_btn_pause.setText("RESUME UI" if paused else "PAUSE UI")
        ie = getattr(self.workspace, "agent_intelligence", None)
        if ie is not None:
            ie.set_paused(paused)

    def _cancel_active_agent_task(self) -> None:
        ie = getattr(self.workspace, "agent_intelligence", None)
        ao = self.workspace.agent_orchestrator
        tid = ie.active_task_id if ie is not None else ""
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

    @Slot(str, dict)
    def _on_ao_task_updated(self, task_id: str, task: dict) -> None:
        status = str(task.get("status") or "running").upper()
        stage = str(task.get("stage") or "running").upper()
        mode = self.workspace.info_preferences.presentation_mode.upper()
        self._ao_lbl_task.setText(f"TASK: {task_id} [{status}]")
        self._ao_lbl_stage.setText(f"STAGE: {stage} · MODE: {mode}")
        tools = task.get("tool_calls") or []
        ctx = [c for c in (task.get("context_items") or []) if c.get("active", True)]
        finds = task.get("findings") or []
        self._ao_lbl_metrics.setText(
            f"TOOLS: {len(tools)} ({task.get('tool_success_count', 0)} ok · {task.get('tool_failure_count', 0)} fail)\n"
            f"FINDINGS: {len(finds)} · ACTIVE CONTEXT: {len(ctx)}"
        )
        srvs = ", ".join(task.get("connected_servers") or ["octopus"])
        self._ao_lbl_servers.setText(f"MCP SERVERS: {srvs}")

        intent = task.get("intent") or {}
        if intent:
            self._ao_intent_box.setText(
                f"INTENT [{str(intent.get('category', '')).upper()}]: {intent.get('interpreted_intent', '')} "
                f"· OBJECTIVE: {intent.get('main_objective', '')}"
            )
        self._ao_findings_list.clear()
        for f in finds[-10:]:
            self._ao_findings_list.addItem(f"[{f.get('verification_status')}] {f.get('title')}")
        for c in ctx[-6:]:
            self._ao_findings_list.addItem(f"[CTX:{c.get('source_type')}] {c.get('source_name')}")

    @Slot(str, dict)
    def _on_ao_terminal_entry(self, _task_id: str, entry: dict) -> None:
        self._ao_terminal.appendPlainText(
            f"{entry.get('timestamp', '')}  {str(entry.get('level', 'INFO')):<7} {entry.get('message', '')}"
        )

    @Slot(str, dict)
    def _on_ao_graph_updated(self, _task_id: str, graph: dict) -> None:
        self._ao_graph.set_graph(
            graph.get("nodes") or [],
            graph.get("edges") or [],
            on_select=lambda n: self._ao_node_detail.setText(
                f"◈ {n.get('label')} [{str(n.get('status', '')).upper()}]: {n.get('detail', '')}"
            ),
        )

    def _switch_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        if index < len(self._nav_buttons):
            self._nav_buttons[index][0].setChecked(True)
        if index == 3:
            self._refresh_history_lists()

    def _toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        if self._sidebar_collapsed:
            self._sidebar.setFixedWidth(62)
            self._btn_collapse.setText("»")
            self._lbl_brand.setVisible(False)
            self._lbl_brand_sub.setVisible(False)
            self._lbl_nav_head.setVisible(False)
            self._lbl_side_tele.setVisible(False)
            self._lbl_side_cpu.setVisible(False)
            self._lbl_side_ram.setVisible(False)
            self._lbl_side_viz.setVisible(False)
            self._lbl_side_browsers.setVisible(False)
            self._lbl_side_mcp.setVisible(False)
            for btn, _full, short in self._nav_buttons:
                btn.setText(short)
        else:
            self._sidebar.setFixedWidth(220)
            self._btn_collapse.setText("«")
            self._lbl_brand.setVisible(True)
            self._lbl_brand_sub.setVisible(True)
            self._lbl_nav_head.setVisible(True)
            self._lbl_side_tele.setVisible(True)
            self._lbl_side_cpu.setVisible(True)
            self._lbl_side_ram.setVisible(True)
            self._lbl_side_viz.setVisible(True)
            self._lbl_side_browsers.setVisible(True)
            self._lbl_side_mcp.setVisible(True)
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
        self._tele_tick += 1
        if self._tele_tick % 2 == 1:
            cpu = self._cpu_sampler.sample()
            ram_pct, _used_gb, _total_gb = _sample_ram()
            self._lbl_side_cpu.setText(f"HOST CPU: {int(round(cpu))}%")
            self._bar_side_cpu.setValue(int(round(cpu)))
            self._lbl_side_ram.setText(f"HOST RAM: {int(round(ram_pct))}%")
            self._bar_side_ram.setValue(int(round(ram_pct)))
        if self._stack.currentIndex() == 5:
            self._refresh_system_monitor()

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

    def eventFilter(self, watched, event) -> bool:
        cb = self._clickable_cards.get(watched)
        if cb is not None and event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                cb()
                return True
        return super().eventFilter(watched, event)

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

    def _open_perf_profiler_hud(self) -> None:
        if getattr(self, "_dev_perf_hud", None) is None:
            from octopus.core.performance_manager import PerformanceManager
            from octopus.monitoring.performance_profiler import PerformanceProfilerHud

            pm = self.workspace.performance_manager or PerformanceManager()
            self._dev_perf_hud = PerformanceProfilerHud(pm)
        self._dev_perf_hud.show()
        self._dev_perf_hud.raise_()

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

    def _save_agent_settings(self) -> None:
        settings = AgentSettings(
            provider=str(self._combo_agent_provider.currentData() or "auto"),  # type: ignore[arg-type]
            api_key=self._edit_agent_key.text().strip(),
            model=self._edit_agent_model.text().strip(),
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

    # --- Voice Engine Controls & Handlers ---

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
            return "VOICE OFF"
        if vs.muted:
            return "MUTED"
        return "SPEAKING" if speaking else "VOICE ON"

    def _build_voice_settings_from_ui(self) -> VoiceSettings:
        return VoiceSettings(
            enabled=self._cb_voice_enabled.isChecked(),
            muted=self._cb_voice_muted.isChecked(),
            voice=str(self._voice_combo.currentData() or "en-US-GuyNeural"),
            hindi_voice=str(self._hindi_voice_combo.currentData() or "hi-IN-MadhurNeural"),
            auto_detect_language=self._cb_voice_auto_lang.isChecked(),
            rate=self._format_rate_str(self._slider_voice_rate.value()),
            pitch=str(self._combo_voice_pitch.currentData() or "-2Hz"),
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
            self._switch_page(5)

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
                f"{name}all Octopus holographic systems and voice intelligence are online.",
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
                f"{name}नमस्ते, ऑक्टोपस के सभी होलोग्राफिक सिस्टम और हिंदी वॉयस इंटेलिजेंस तैयार हैं।",
                allow_duplicate=True,
                bypass_preferences=True,
                language="hi",
                voice_override=vc.settings.hindi_voice,
            )

    @Slot(bool, str)
    def _on_voice_speaking_state(self, speaking: bool, text: str) -> None:
        vs = self.workspace.voice_controller.settings if self.workspace.voice_controller else self.workspace.voice_settings
        self._btn_voice_toggle.setText(self._format_voice_pill_text(vs, speaking=speaking))
        if hasattr(self, "_lbl_voice_status"):
            if speaking:
                preview = text[:64] + ("..." if len(text) > 64 else "")
                self._lbl_voice_status.setText(f"STATUS: SPEAKING — {preview}")
            elif not vs.enabled:
                self._lbl_voice_status.setText("STATUS: DISABLED")
            elif vs.muted:
                self._lbl_voice_status.setText("STATUS: MUTED")
            else:
                self._lbl_voice_status.setText("STATUS: STANDBY")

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
        self._lbl_voice_vol_val.setText(f"{int(settings.volume * 100)}%")

        rate_int = self._parse_rate_int(settings.rate)
        self._slider_voice_rate.blockSignals(True)
        self._slider_voice_rate.setValue(rate_int)
        self._slider_voice_rate.blockSignals(False)
        self._lbl_voice_rate_val.setText(self._format_rate_str(rate_int))

        self._combo_voice_pitch.blockSignals(True)
        idx_p = self._combo_voice_pitch.findData(settings.pitch)
        if idx_p >= 0:
            self._combo_voice_pitch.setCurrentIndex(idx_p)
        self._combo_voice_pitch.blockSignals(False)

        self._voice_combo.blockSignals(True)
        idx_v = self._voice_combo.findData(settings.voice)
        if idx_v >= 0:
            self._voice_combo.setCurrentIndex(idx_v)
        self._voice_combo.blockSignals(False)

        self._hindi_voice_combo.blockSignals(True)
        idx_hv = self._hindi_voice_combo.findData(settings.hindi_voice)
        if idx_hv >= 0:
            self._hindi_voice_combo.setCurrentIndex(idx_hv)
        self._hindi_voice_combo.blockSignals(False)

        self._on_voice_speaking_state(
            bool(self.workspace.voice_controller and self.workspace.voice_controller.engine.is_busy()),
            "",
        )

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

    @staticmethod
    def _stream_matches_filter(tag: str, flt: str) -> bool:
        if flt == "ALL":
            return True
        up = tag.upper()
        if flt == "MCP":
            return up in {"FASTMCP", "MCP", "PLAN"}
        if flt == "HUD":
            return up in {"HUD", "VISUAL", "SHOT"}
        if flt == "VOICE":
            return up == "VOICE"
        if flt == "AGENT":
            return up in {"AGENT", "SEARCH", "EXPLORE"}
        if flt == "SYS":
            return up in {"SYS", "WARN", "ERROR", "INFO"}
        return up == flt

    def _set_stream_filter(self, flt: str) -> None:
        self._stream_filter = flt
        self._stream_log.clear()
        for ts, tag, message in self._stream_entries:
            if self._stream_matches_filter(tag, flt):
                self._stream_log.appendPlainText(f"[{ts}] [{tag}] {message}")

    def _copy_stream_log(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._stream_log.toPlainText())

    def _clear_stream_log(self) -> None:
        self._stream_entries.clear()
        self._stream_log.clear()

    @Slot(str, str)
    def _append_stream(self, tag: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._stream_entries.append((ts, tag, message))
        if len(self._stream_entries) > 400:
            self._stream_entries = self._stream_entries[-400:]
        if self._stream_matches_filter(tag, self._stream_filter):
            self._stream_log.appendPlainText(f"[{ts}] [{tag}] {message}")

    @Slot(str, str, int)
    def _on_mcp_call_recorded(self, action: str, summary: str, total: int) -> None:
        self._btn_mcp_pill.setText(
            f"● :{self.workspace.config.mcp_port} · {total}"
        )
        self._kpi_mcp_val.setText(f"{total} CALLS")
        self._kpi_mcp_sub.setText(f"LAST: {action.upper()}")

    @Slot(bool, str)
    def _on_mcp_status_changed(self, running: bool, info: str) -> None:
        if running:
            self._lbl_side_mcp.setText(f"● FASTMCP :{self.workspace.config.mcp_port} ONLINE")
            self._btn_mcp_pill.setText(
                f"● :{self.workspace.config.mcp_port} · {self.bridge.total_mcp_calls}"
            )
        else:
            self._lbl_side_mcp.setText("● FASTMCP OFFLINE")
            self._btn_mcp_pill.setText("● OFFLINE")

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
            flags = []
            if rec.pinned:
                flags.append("PIN")
            if rec.click_through:
                flags.append("PASS")
            if getattr(self.viz_manager._windows.get(rec.viz_id), "is_collapsed", False):
                flags.append("MIN")
            state_str = " · ".join(flags) if flags else "ACTIVE"
            self._viz_table.setItem(row_idx, 0, QTableWidgetItem(rec.viz_id))
            self._viz_table.setItem(row_idx, 1, QTableWidgetItem(rec.viz_type))
            self._viz_table.setItem(row_idx, 2, QTableWidgetItem(rec.title))
            self._viz_table.setItem(row_idx, 3, QTableWidgetItem(rec.window_mode))
            self._viz_table.setItem(row_idx, 4, QTableWidgetItem(state_str))
            self._viz_table.setItem(row_idx, 5, QTableWidgetItem(f"v{rec.version}"))
            self._viz_table.setItem(row_idx, 6, QTableWidgetItem(geo))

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
        ao = self.workspace.agent_orchestrator
        if ao is not None:
            ao.ask(query, source="console")
            self.workspace.store.add_search_query(query, mode="agent")
            self._append_stream("AGENT", query)
            self._refresh_all_metrics()
        else:
            self._run_query(query)

    def _filter_history_list(self, text: str) -> None:
        needle = text.strip().lower()
        for i in range(self._history_list.count()):
            item = self._history_list.item(i)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _filter_bookmark_list(self, text: str) -> None:
        needle = text.strip().lower()
        for i in range(self._bm_list.count()):
            item = self._bm_list.item(i)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _filter_mcp_tools(self, text: str) -> None:
        needle = text.strip().lower()
        for row in range(self._mcp_tools_table.rowCount()):
            match = not needle
            if needle:
                for col in range(3):
                    it = self._mcp_tools_table.item(row, col)
                    if it and needle in it.text().lower():
                        match = True
                        break
            self._mcp_tools_table.setRowHidden(row, not match)

    def _run_query(self, query: str) -> None:
        if not self.workspace.primary_browsers:
            self.launch_workspace()
        cmd = self.ensure_commander_hud()
        cmd.form7.lineEdit.setText(query)
        cmd.search()
        if self.workspace.visual_engine is not None:
            self.workspace.visual_engine.process_request(
                target_id="*",
                user_request=query,
            )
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
        self._append_stream("VOICE", text)

    def _on_google_explore(self) -> None:
        query = self._quick_search_input.text().strip()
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
        if self.workspace.voice_controller is not None:
            self.workspace.voice_controller.on_hud_event(
                "viz.create",
                {"viz_type": kind, "title": title, "payload": payload},
            )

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
        self._hide_huds_for_console()

    def hideEvent(self, event) -> None:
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
            # Keep Console reusable from Commander's CONSOLE button; hiding restores HUDs
            event.ignore()
            self.hide()
            return
        self._restore_huds_from_console()
        if self.workspace.visual_engine is not None and hasattr(self, "_console_visual_gallery"):
            self.workspace.visual_engine.unregister_gallery("*", self._console_visual_gallery)
        self.workspace.console_window = None
        super().closeEvent(event)
