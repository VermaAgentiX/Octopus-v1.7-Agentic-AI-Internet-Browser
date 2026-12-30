"""Unified Neural Command Center shell components: Sidebar, GlobalCommandBar, and ActivityDrawer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from octopus.ui.console_components import (
    ActivityFeed,
    FilterBar,
    SearchField,
    StatusIndicator,
    make_button,
    make_divider,
    make_label,
)
from octopus.ui.icons import make_hud_icon
from octopus.ui.theme import THEMES


@dataclass(frozen=True)
class NavItemSpec:
    index: int
    section: str
    title: str
    short_title: str
    icon: str
    tooltip: str


NAV_ITEMS: tuple[NavItemSpec, ...] = (
    NavItemSpec(0, "WORKSPACE", "Overview", "01", "overview", "Command Center & Overview"),
    NavItemSpec(1, "WORKSPACE", "Visualizations", "02", "viz", "Visualization HUD Manager & Canvas"),
    NavItemSpec(2, "WORKSPACE", "Multi-Search", "03", "globe", "Multi-Search Workspace & Custom Grids"),
    NavItemSpec(3, "WORKSPACE", "Research && History", "04", "history", "Search History, Sessions, Bookmarks & Exports"),
    NavItemSpec(4, "INTELLIGENCE", "AgentOps", "05", "agent", "Live Agent Intelligence & Execution"),
    NavItemSpec(5, "INTELLIGENCE", "MCP Connections", "06", "mcp", "FastMCP Server, Tools & Diagnostics"),
    NavItemSpec(6, "SYSTEM", "System Monitor", "07", "monitor", "Host CPU, RAM, GPU, Disk & Runtime Telemetry"),
    NavItemSpec(7, "SYSTEM", "HUD && Settings", "08", "settings", "HUD Appearance, Voice, Visual & Agent Preferences"),
)


class NavigationSidebar(QFrame):
    """Compact, collapsible grouped navigation rail with live counts and keyboard access."""

    page_requested = Signal(int)
    collapse_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "sidebar")
        self.setFixedWidth(226)
        self._collapsed = False
        self._section_labels: list[QLabel] = []
        self._nav_buttons: list[tuple[QPushButton, str, str]] = []
        self._badge_labels: dict[int, QLabel] = {}
        self._item_widgets: dict[int, tuple[QPushButton, NavItemSpec]] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(6)

        # Brand Header
        head_row = QHBoxLayout()
        head_row.setSpacing(6)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        self._lbl_brand = make_label("OCTOPUS", "brand")
        self._lbl_brand_sub = make_label("Neural Command Center", "muted")
        brand_col.addWidget(self._lbl_brand)
        brand_col.addWidget(self._lbl_brand_sub)
        head_row.addLayout(brand_col, 1)

        self._btn_collapse = make_button("«", "icon", tooltip="Collapse / Expand Navigation Sidebar")
        self._btn_collapse.setFixedSize(28, 28)
        self._btn_collapse.clicked.connect(self.toggle_collapsed)
        head_row.addWidget(self._btn_collapse)
        lay.addLayout(head_row)
        lay.addSpacing(4)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

        current_section = ""
        for spec in NAV_ITEMS:
            if spec.section != current_section:
                current_section = spec.section
                if self._section_labels:
                    lay.addSpacing(4)
                sec_lbl = make_label(current_section, "tag")
                sec_lbl.setContentsMargins(6, 4, 4, 2)
                lay.addWidget(sec_lbl)
                self._section_labels.append(sec_lbl)

            row_w = QWidget(self)
            row_w.setStyleSheet("background: transparent;")
            row_l = QHBoxLayout(row_w)
            row_l.setContentsMargins(0, 0, 0, 0)
            row_l.setSpacing(4)

            btn = make_button(spec.title, "nav", icon=spec.icon, tooltip=spec.tooltip)
            btn.setCheckable(True)
            btn.setAccessibleName(spec.title)
            if spec.index == 0:
                btn.setChecked(True)
            btn.clicked.connect(lambda _chk=False, idx=spec.index: self.page_requested.emit(idx))
            self._nav_group.addButton(btn, spec.index)
            row_l.addWidget(btn, 1)

            badge = make_label("", "badge")
            badge.setVisible(False)
            row_l.addWidget(badge)

            lay.addWidget(row_w)
            self._nav_buttons.append((btn, spec.title, spec.short_title))
            self._badge_labels[spec.index] = badge
            self._item_widgets[spec.index] = (btn, spec)

        lay.addStretch(1)
        lay.addWidget(make_divider())

        # Compact Telemetry Footer
        self._tele_wrap = QWidget(self)
        self._tele_wrap.setStyleSheet("background: transparent;")
        tlay = QVBoxLayout(self._tele_wrap)
        tlay.setContentsMargins(4, 6, 4, 2)
        tlay.setSpacing(5)

        self._lbl_side_cpu = make_label("CPU: --%", "muted")
        self._bar_side_cpu = QProgressBar()
        self._bar_side_cpu.setTextVisible(False)
        self._bar_side_cpu.setRange(0, 100)
        tlay.addWidget(self._lbl_side_cpu)
        tlay.addWidget(self._bar_side_cpu)

        self._lbl_side_ram = make_label("RAM: --%", "muted")
        self._bar_side_ram = QProgressBar()
        self._bar_side_ram.setTextVisible(False)
        self._bar_side_ram.setRange(0, 100)
        tlay.addWidget(self._lbl_side_ram)
        tlay.addWidget(self._bar_side_ram)

        self._lbl_side_viz = make_label("Active HUDs: 0", "muted")
        self._lbl_side_browsers = make_label("Browsers: 0", "muted")
        tlay.addWidget(self._lbl_side_viz)
        tlay.addWidget(self._lbl_side_browsers)

        self._side_mcp_status = StatusIndicator("MCP Offline", "offline")
        tlay.addWidget(self._side_mcp_status)
        lay.addWidget(self._tele_wrap)

    @property
    def nav_buttons(self) -> list[tuple[QPushButton, str, str]]:
        return self._nav_buttons

    @property
    def collapse_button(self) -> QPushButton:
        return self._btn_collapse

    @property
    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_current_index(self, index: int) -> None:
        if 0 <= index < len(self._nav_buttons):
            self._nav_buttons[index][0].setChecked(True)

    def set_badge(self, index: int, count: int) -> None:
        lbl = self._badge_labels.get(index)
        if lbl is None:
            return
        if count > 0 and not self._collapsed:
            lbl.setText(str(count))
            lbl.setVisible(True)
        else:
            lbl.setVisible(False)

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = bool(collapsed)
        if self._collapsed:
            self.setFixedWidth(64)
            self._btn_collapse.setText("»")
            self._lbl_brand.setVisible(False)
            self._lbl_brand_sub.setVisible(False)
            self._tele_wrap.setVisible(False)
            for lbl in self._section_labels:
                lbl.setVisible(False)
            for badge in self._badge_labels.values():
                badge.setVisible(False)
            for btn, _full, short in self._nav_buttons:
                btn.setText("")
                btn.setIconSize(QSize(18, 18))
        else:
            self.setFixedWidth(226)
            self._btn_collapse.setText("«")
            self._lbl_brand.setVisible(True)
            self._lbl_brand_sub.setVisible(True)
            self._tele_wrap.setVisible(True)
            for lbl in self._section_labels:
                lbl.setVisible(True)
            for btn, full, _short in self._nav_buttons:
                btn.setText(full)
                btn.setIconSize(QSize(15, 15))

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)
        self.collapse_toggled.emit(self._collapsed)

    def update_telemetry(
        self,
        *,
        cpu_pct: int,
        ram_pct: int,
        viz_count: int,
        browser_count: int,
        mcp_running: bool,
        mcp_port: int,
    ) -> None:
        self._lbl_side_cpu.setText(f"Host CPU: {cpu_pct}%")
        self._bar_side_cpu.setValue(max(0, min(100, cpu_pct)))
        self._lbl_side_ram.setText(f"Host RAM: {ram_pct}%")
        self._bar_side_ram.setValue(max(0, min(100, ram_pct)))
        self._lbl_side_viz.setText(f"Active HUDs: {viz_count}")
        self._lbl_side_browsers.setText(f"Browser Panes: {browser_count}")
        self.set_badge(1, viz_count)
        if mcp_running:
            self._side_mcp_status.set_status("online", f"MCP :{mcp_port} Online")
        else:
            self._side_mcp_status.set_status("offline", "MCP Offline")


class GlobalCommandBar(QFrame):
    """Unified header command bar with identity, command input, Ctrl+K palette, status pills, and clock."""

    command_palette_requested = Signal()
    activity_toggled = Signal(bool)
    settings_requested = Signal()
    mcp_clicked = Signal()
    agent_clicked = Signal()

    def __init__(self, *, mcp_port: int, mcp_running: bool, mcp_url: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "topbar")
        self.setFixedHeight(56)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)

        # Workspace identity + current page
        id_col = QVBoxLayout()
        id_col.setSpacing(0)
        self._lbl_page = make_label("Overview", "sectionTitle")
        self._lbl_context = make_label("OCTOPUS // Neural Command Center", "muted")
        id_col.addWidget(self._lbl_page)
        id_col.addWidget(self._lbl_context)
        lay.addLayout(id_col)

        lay.addSpacing(4)

        # Global Command / Search Input
        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText("Ask J.A.R.V.I.S. or search...")
        self.search_input.setMinimumWidth(140)
        self.search_input.setClearButtonEnabled(True)
        lay.addWidget(self.search_input, 2)

        self.btn_palette = make_button("Ctrl+K", "chipFilter", icon="palette", tooltip="Open Command Palette (Ctrl+K)")
        self.btn_palette.clicked.connect(self.command_palette_requested.emit)
        lay.addWidget(self.btn_palette)

        self.btn_ask = make_button("", "icon", icon="spark", icon_color="#14E8C1", tooltip="Ask J.A.R.V.I.S. AI Agent")
        self.btn_ask.setFixedSize(30, 30)
        lay.addWidget(self.btn_ask)

        self.btn_mic = make_button("", "icon", icon="mic", icon_color="#22D3EE", tooltip="Voice Search")
        self.btn_mic.setFixedSize(30, 30)
        lay.addWidget(self.btn_mic)

        self.btn_web = make_button("", "icon", icon="globe", icon_color="#22D3EE", tooltip="Multi-Search across engines")
        self.btn_web.setFixedSize(30, 30)
        lay.addWidget(self.btn_web)

        self.btn_explore = make_button("", "icon", icon="compass", icon_color="#14E8C1", tooltip="Google Explore across panes")
        self.btn_explore.setFixedSize(30, 30)
        lay.addWidget(self.btn_explore)

        # Status Pills
        self.btn_agent_pill = make_button("Agent: Idle", "pill", tooltip="Open AgentOps Live")
        self.btn_agent_pill.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.btn_agent_pill.clicked.connect(self.agent_clicked.emit)
        lay.addWidget(self.btn_agent_pill)

        self.btn_mcp_pill = make_button(
            f"MCP :{mcp_port} · 0" if mcp_running else "MCP Offline",
            "primary" if mcp_running else "danger",
            tooltip=f"FastMCP Uplink ({mcp_url})",
        )
        self.btn_mcp_pill.setProperty("nexusBtn", "pill")
        self.btn_mcp_pill.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.btn_mcp_pill.clicked.connect(self.mcp_clicked.emit)
        lay.addWidget(self.btn_mcp_pill)

        self.btn_voice_toggle = make_button("Voice On", "pill", tooltip="Toggle J.A.R.V.I.S. voice mute")
        self.btn_voice_toggle.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        lay.addWidget(self.btn_voice_toggle)

        self.btn_voice_stop = make_button("", "icon", icon="mute", icon_color="#EF4444", tooltip="Stop active speech")
        self.btn_voice_stop.setFixedSize(30, 30)
        lay.addWidget(self.btn_voice_stop)

        self.btn_activity = make_button("Activity", "chipFilter", icon="activity", tooltip="Toggle Activity Stream Drawer")
        self.btn_activity.setCheckable(True)
        self.btn_activity.toggled.connect(self.activity_toggled.emit)
        lay.addWidget(self.btn_activity)

        self.lbl_clock = make_label("00:00:00", "mono")
        lay.addWidget(self.lbl_clock)

        self.btn_settings = make_button("", "icon", icon="settings", tooltip="HUD & Appearance Settings")
        self.btn_settings.setFixedSize(30, 30)
        self.btn_settings.clicked.connect(self.settings_requested.emit)
        lay.addWidget(self.btn_settings)

    def set_current_page(self, page_title: str, subtitle: str = "OCTOPUS // Neural Command Center") -> None:
        self._lbl_page.setText(page_title.replace("&&", "&"))
        self._lbl_context.setText(subtitle)


class ActivityDrawer(QFrame):
    """Optional, resizable right-hand Activity Stream Drawer with category & search filters."""

    closed_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "panel")
        self.setMinimumWidth(260)
        self.setMaximumWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(make_label("Activity Stream", "sectionTitle"), 1)
        self._lbl_count = make_label("0", "badge")
        head.addWidget(self._lbl_count)
        btn_close = make_button("×", "icon", tooltip="Close Activity Drawer")
        btn_close.setFixedSize(24, 24)
        btn_close.clicked.connect(self.closed_requested.emit)
        head.addWidget(btn_close)
        lay.addLayout(head)

        self._filter_bar = FilterBar(
            [
                ("ALL", "All"),
                ("MCP", "MCP"),
                ("HUD", "HUD"),
                ("AGENT", "Agent"),
                ("VOICE", "Voice"),
                ("SYS", "System"),
            ]
        )
        self._filter_bar.filter_changed.connect(self.set_filter)
        lay.addWidget(self._filter_bar)

        self._search = SearchField("Filter events...")
        self._search.text_changed.connect(lambda t: self.feed.set_search(t))
        lay.addWidget(self._search)

        self.feed = ActivityFeed(max_entries=400, parent=self)
        lay.addWidget(self.feed, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        b_copy = make_button("Copy", "accent", icon="copy")
        b_copy.setProperty("nexusBtn", "pill")
        b_copy.clicked.connect(self.copy_log)
        b_clr = make_button("Clear", "ghost", icon="clear")
        b_clr.setProperty("nexusBtn", "pill")
        b_clr.clicked.connect(self.clear_log)
        btn_row.addWidget(b_copy)
        btn_row.addWidget(b_clr)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)

        self._total = 0

    @property
    def stream_log(self):
        return self.feed.log_widget

    def append_event(self, tag: str, message: str) -> tuple[str, str, str, str]:
        entry = self.feed.append_event(tag, message)
        self._total = len(self.feed._entries)
        self._lbl_count.setText(str(self._total))
        return entry

    def set_filter(self, flt: str) -> None:
        self._filter_bar.set_active(flt)
        self.feed.set_filter(flt)

    def copy_log(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.feed.log_widget.toPlainText())

    def clear_log(self) -> None:
        self.feed.clear()
        self._total = 0
        self._lbl_count.setText("0")
