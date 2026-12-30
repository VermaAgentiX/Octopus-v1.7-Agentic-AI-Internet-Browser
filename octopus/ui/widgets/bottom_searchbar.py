"""Antigravity-integrated bottom search bar widget for CommanderWindow."""

from __future__ import annotations

from typing import Any, Callable, Optional

from PySide6.QtCore import QSize, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from octopus.providers.antigravity.auth_manager import AntigravityAuthStatus
from octopus.providers.antigravity.model_manager import (
    AntigravityModelInfo,
    resolve_model_selection,
)
from octopus.ui.icons import make_hud_icon


class BottomSearchBarWidget(QWidget):
    """Unified bottom search bar with Antigravity provider/model controls, auth status, and live output."""

    ask_requested = Signal()
    provider_changed = Signal(str)
    model_changed = Signal(str)
    connect_requested = Signal()
    disconnect_requested = Signal()
    refresh_requested = Signal()
    cancel_requested = Signal()
    new_session_requested = Signal()
    layout_size_changed = Signal()

    def __init__(
        self,
        *,
        on_mic: Callable[[], None],
        on_search: Callable[[], None],
        on_explore: Callable[[], None],
        on_tile: Callable[[], None],
        on_console: Callable[[], None],
        on_stop_voice: Callable[[], None],
        on_minimize: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._busy = False
        self._expanded_output = False
        self._active_req_id: str | None = None
        self._acc_text: str = ""
        self._tool_items_by_step: dict[str, QListWidgetItem] = {}
        self._syncing_combos = False

        self.setStyleSheet("background-color: transparent;")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(5)

        # Collapsible / expandable live streaming + tool activity drawer (above input row so bar grows upward cleanly)
        self.output_drawer = QFrame(self)
        self.output_drawer.setObjectName("antigravityOutputDrawer")
        self.output_drawer.setStyleSheet(
            """
            #antigravityOutputDrawer {
                background-color: rgba(5, 16, 26, 244);
                border: 1px solid #13475E;
                border-radius: 8px;
            }
            """
        )
        self.output_drawer.setVisible(False)
        drawer_lay = QVBoxLayout(self.output_drawer)
        drawer_lay.setContentsMargins(8, 6, 8, 6)
        drawer_lay.setSpacing(5)

        drawer_head = QHBoxLayout()
        drawer_head.setContentsMargins(0, 0, 0, 0)
        drawer_head.setSpacing(6)
        self.drawer_title_label = QLabel("ANTIGRAVITY STREAM", self.output_drawer)
        self.drawer_title_label.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; font-weight: bold;"
        )
        drawer_head.addWidget(self.drawer_title_label)
        drawer_head.addStretch(1)

        pill_css = (
            "QPushButton { background-color: #0B1E2E; color: #83BFCB; border: 1px solid #13475E; "
            "border-radius: 5px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; }"
            "QPushButton:hover { color: #00FFD1; border-color: #00E5FF; }"
        )
        self.copy_output_btn = QPushButton("Copy", self.output_drawer)
        self.copy_output_btn.setStyleSheet(pill_css)
        self.copy_output_btn.clicked.connect(self._copy_response)
        drawer_head.addWidget(self.copy_output_btn)

        self.expand_output_btn = QPushButton("Expand", self.output_drawer)
        self.expand_output_btn.setStyleSheet(pill_css)
        self.expand_output_btn.clicked.connect(self.toggle_output_expanded)
        drawer_head.addWidget(self.expand_output_btn)

        self.hide_output_btn = QPushButton("Hide", self.output_drawer)
        self.hide_output_btn.setStyleSheet(pill_css)
        self.hide_output_btn.clicked.connect(self.hide_output_drawer)
        drawer_head.addWidget(self.hide_output_btn)
        drawer_lay.addLayout(drawer_head)

        self.error_banner = QLabel("", self.output_drawer)
        self.error_banner.setWordWrap(True)
        self.error_banner.setVisible(False)
        self.error_banner.setStyleSheet(
            "color: #FFD6DC; background-color: rgba(127, 29, 29, 180); border: 1px solid #FF5263; "
            "border-radius: 5px; padding: 5px 8px; font-family: 'Segoe UI', sans-serif; font-size: 11px;"
        )
        drawer_lay.addWidget(self.error_banner)

        self.tool_list = QListWidget(self.output_drawer)
        self.tool_list.setVisible(False)
        self.tool_list.setMaximumHeight(86)
        self.tool_list.setStyleSheet(
            """
            QListWidget {
                background-color: #06131E;
                color: #B8DCE6;
                border: 1px solid #102C3D;
                border-radius: 5px;
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 10.5px;
                padding: 2px;
            }
            QListWidget::item { padding: 2px 6px; }
            """
        )
        drawer_lay.addWidget(self.tool_list)

        self.response_view = QTextBrowser(self.output_drawer)
        self.response_view.setOpenExternalLinks(False)
        self.response_view.setOpenLinks(False)
        self.response_view.setMinimumHeight(110)
        self.response_view.setMaximumHeight(150)
        self.response_view.setStyleSheet(
            """
            QTextBrowser {
                background-color: #040D15;
                color: #E8FCFF;
                border: 1px solid #102C3D;
                border-radius: 6px;
                padding: 6px 8px;
                font-family: "Segoe UI", "Inter", sans-serif;
                font-size: 12px;
            }
            """
        )
        drawer_lay.addWidget(self.response_view, 1)
        root.addWidget(self.output_drawer)

        # Row 1: Provider + Model + Prompt Input + Execute/Cancel + Action Buttons
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.badge_label = QLabel("◈ J.A.R.V.I.S.", self)
        self.badge_label.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; padding: 0 4px;"
        )
        row.addWidget(self.badge_label)

        combo_css = (
            "QComboBox { background-color: #071622; color: #E8FCFF; border: 1px solid #13475E; "
            "border-radius: 7px; padding: 5px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
            "QComboBox:hover { border-color: #00E5FF; }"
            "QComboBox:disabled { color: #547686; border-color: #0E2B3B; }"
            "QComboBox::drop-down { border: none; width: 18px; }"
            "QComboBox QAbstractItemView { background-color: #071622; color: #E8FCFF; "
            "border: 1px solid #00E5FF; selection-background-color: #0B1E2E; selection-color: #00FFD1; }"
        )

        self.provider_combo = QComboBox(self)
        self.provider_combo.setToolTip("Select AI Provider")
        self.provider_combo.setMinimumWidth(116)
        self.provider_combo.setStyleSheet(combo_css)
        for pid, plabel in (
            ("antigravity", "Antigravity"),
            ("auto", "Auto"),
            ("gemini", "Gemini"),
            ("openai", "OpenAI"),
            ("ollama", "Ollama"),
            ("mcp_only", "MCP Queue"),
        ):
            self.provider_combo.addItem(plabel, pid)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_combo_changed)
        row.addWidget(self.provider_combo)

        self.model_combo = QComboBox(self)
        self.model_combo.setToolTip("Select Antigravity Model (`agy models`)")
        self.model_combo.setMinimumWidth(178)
        self.model_combo.setStyleSheet(combo_css)
        self.model_combo.currentIndexChanged.connect(self._on_model_combo_changed)
        row.addWidget(self.model_combo)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Ask anything or search workspace (Enter)...")
        self.search_edit.setStyleSheet(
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
        self.search_edit.returnPressed.connect(self.ask_requested.emit)
        row.addWidget(self.search_edit, 1)

        btn_css = (
            "QPushButton { background-color: rgba(11, 30, 46, 210); color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 8px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(0, 229, 255, 0.18); border-color: #00FFD1; }"
            "QPushButton:pressed { background-color: rgba(0, 255, 209, 0.25); }"
            "QPushButton:disabled { color: #4A6A7A; border-color: #0E2B3B; }"
        )
        ask_btn_css = (
            "QPushButton { background-color: rgba(0, 229, 255, 0.20); color: #00FFD1; border: 1px solid #00E5FF; "
            "border-radius: 8px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(0, 255, 209, 0.28); border-color: #E8FCFF; }"
            "QPushButton:pressed { background-color: rgba(0, 255, 209, 0.36); }"
            "QPushButton:disabled { background-color: rgba(11, 30, 46, 150); color: #4A6A7A; border-color: #13475E; }"
        )

        def _icon_btn(icon_kind: str, tip: str, slot: Callable[[], None], *, primary: bool = False, color: str = "#00E5FF") -> QPushButton:
            b = QPushButton(self)
            b.setFixedSize(34, 34)
            b.setIcon(make_hud_icon(icon_kind, color=color, size=18))
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tip)
            b.setStyleSheet(ask_btn_css if primary else btn_css)
            b.clicked.connect(slot)
            return b

        self.send_btn = _icon_btn("spark", "Send prompt to selected AI provider (Enter)", self.ask_requested.emit, primary=True, color="#00FFD1")
        row.addWidget(self.send_btn)

        self.cancel_btn = _icon_btn("stop", "Cancel active Antigravity/agent request", self.cancel_requested.emit, color="#FF5263")
        self.cancel_btn.setVisible(False)
        row.addWidget(self.cancel_btn)

        row.addWidget(_icon_btn("mic", "Voice Input (Microphone)", on_mic, color="#00E5FF"))
        row.addWidget(_icon_btn("globe", "Web Multi-Search across browsers", on_search, color="#00E5FF"))
        row.addWidget(_icon_btn("compass", "Google Explore across panes", on_explore, color="#00E5FF"))
        row.addWidget(_icon_btn("grid", "Tile all windows to screen", on_tile, color="#00E5FF"))
        row.addWidget(_icon_btn("console", "Open Control Console", on_console, color="#00FFD1"))
        row.addWidget(_icon_btn("mute", "Silence active J.A.R.V.I.S. voice", on_stop_voice, color="#FF9D35"))
        row.addWidget(_icon_btn("hide", "Hide / Restore HUDs (Ctrl+M)", on_minimize, color="#83BFCB"))
        root.addLayout(row)

        # Row 2: Antigravity Authentication, Identity, Execution State, and Output Controls
        status_row = QHBoxLayout()
        status_row.setContentsMargins(2, 0, 2, 0)
        status_row.setSpacing(8)

        self.auth_status_label = QLabel("Antigravity ○ Checking...", self)
        self.auth_status_label.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
        )
        status_row.addWidget(self.auth_status_label)

        self.account_label = QLabel("", self)
        self.account_label.setStyleSheet(
            "color: #B8DCE6; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px;"
        )
        status_row.addWidget(self.account_label)

        self.exec_status_label = QLabel("Ready", self)
        self.exec_status_label.setStyleSheet(
            "color: #00E5FF; background-color: #071622; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 1px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        status_row.addWidget(self.exec_status_label)

        self.session_label = QLabel("", self)
        self.session_label.setVisible(False)
        self.session_label.setStyleSheet(
            "color: #7DA3B3; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        status_row.addWidget(self.session_label)

        status_row.addStretch(1)

        action_btn_css = (
            "QPushButton { background-color: #081C2B; color: #00FFD1; border: 1px solid #13475E; "
            "border-radius: 5px; padding: 2px 9px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; }"
            "QPushButton:hover { background-color: rgba(0, 229, 255, 0.16); border-color: #00E5FF; }"
            "QPushButton:disabled { color: #4A6A7A; border-color: #0E2B3B; }"
        )
        danger_btn_css = (
            "QPushButton { background-color: #181019; color: #FF9D35; border: 1px solid #4A2B2E; "
            "border-radius: 5px; padding: 2px 9px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; }"
            "QPushButton:hover { background-color: rgba(255, 82, 99, 0.18); color: #FFD6DC; border-color: #FF5263; }"
        )

        self.toggle_output_btn = QPushButton("Output", self)
        self.toggle_output_btn.setStyleSheet(action_btn_css)
        self.toggle_output_btn.setVisible(False)
        self.toggle_output_btn.clicked.connect(self._toggle_drawer_visibility)
        status_row.addWidget(self.toggle_output_btn)

        self.new_session_btn = QPushButton("New Chat", self)
        self.new_session_btn.setToolTip("Start a fresh Antigravity conversation")
        self.new_session_btn.setStyleSheet(action_btn_css)
        self.new_session_btn.setVisible(False)
        self.new_session_btn.clicked.connect(self.new_session_requested.emit)
        status_row.addWidget(self.new_session_btn)

        self.connect_btn = QPushButton("Connect Antigravity", self)
        self.connect_btn.setStyleSheet(action_btn_css)
        self.connect_btn.clicked.connect(self.connect_requested.emit)
        status_row.addWidget(self.connect_btn)

        self.disconnect_btn = QPushButton("Disconnect", self)
        self.disconnect_btn.setStyleSheet(danger_btn_css)
        self.disconnect_btn.setVisible(False)
        self.disconnect_btn.clicked.connect(self.disconnect_requested.emit)
        status_row.addWidget(self.disconnect_btn)

        self.refresh_btn = QPushButton(self)
        self.refresh_btn.setFixedSize(22, 22)
        self.refresh_btn.setIcon(make_hud_icon("refresh", color="#83BFCB", size=14))
        self.refresh_btn.setIconSize(QSize(14, 14))
        self.refresh_btn.setToolTip("Refresh Antigravity auth status & models")
        self.refresh_btn.setStyleSheet(btn_css)
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        status_row.addWidget(self.refresh_btn)

        root.addLayout(status_row)

    def _on_provider_combo_changed(self, _index: int) -> None:
        if self._syncing_combos:
            return
        prov = str(self.provider_combo.currentData() or "auto")
        self._update_model_combo_state(prov)
        self.provider_changed.emit(prov)

    def _on_model_combo_changed(self, _index: int) -> None:
        if self._syncing_combos:
            return
        model_id = str(self.model_combo.currentData() or "").strip()
        if model_id:
            self.model_changed.emit(model_id)

    def _update_model_combo_state(self, provider: str) -> None:
        is_agy = provider == "antigravity"
        self.model_combo.setEnabled(is_agy and self.model_combo.count() > 0)

    def set_provider(self, provider: str) -> None:
        self._syncing_combos = True
        try:
            idx = self.provider_combo.findData(provider)
            if idx >= 0:
                self.provider_combo.setCurrentIndex(idx)
            self._update_model_combo_state(provider)
        finally:
            self._syncing_combos = False

    def set_models(self, models: list[AntigravityModelInfo], selected_model_id: str = "") -> str:
        """Populate model QComboBox dynamically while preserving CLI model IDs as itemData."""
        self._syncing_combos = True
        try:
            self.model_combo.clear()
            for m in models:
                self.model_combo.addItem(m.display_name, m.model_id)
            chosen_id, _ = resolve_model_selection(models, selected_model_id)
            idx = self.model_combo.findData(chosen_id)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)
            self._update_model_combo_state(str(self.provider_combo.currentData() or "auto"))
            return chosen_id
        finally:
            self._syncing_combos = False

    def selected_provider(self) -> str:
        return str(self.provider_combo.currentData() or "auto")

    def selected_model_id(self) -> str:
        return str(self.model_combo.currentData() or "").strip()

    @Slot(object)
    def set_auth_status(self, status: AntigravityAuthStatus) -> None:
        if not status.cli_installed:
            self.auth_status_label.setText("Antigravity ✕ CLI Not Found")
            self.auth_status_label.setStyleSheet(
                "color: #FF5263; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
            )
            self.account_label.setText("Install `agy` CLI to enable")
            self.connect_btn.setVisible(True)
            self.connect_btn.setEnabled(False)
            self.connect_btn.setToolTip("Antigravity CLI (`agy`) executable was not found")
            self.disconnect_btn.setVisible(False)
            return

        if status.authenticated:
            self.auth_status_label.setText("Antigravity ● Connected")
            self.auth_status_label.setStyleSheet(
                "color: #00FF91; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
            )
            self.account_label.setText(status.account or "Authenticated")
            self.connect_btn.setVisible(False)
            self.disconnect_btn.setVisible(True)
            self.disconnect_btn.setEnabled(True)
        else:
            self.auth_status_label.setText("Antigravity ○ Disconnected")
            self.auth_status_label.setStyleSheet(
                "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: bold;"
            )
            self.account_label.setText(status.error or "Not signed in")
            self.connect_btn.setVisible(True)
            self.connect_btn.setEnabled(True)
            self.connect_btn.setToolTip("Sign in with Google via `agy login`")
            self.disconnect_btn.setVisible(False)

    def set_auth_busy(self, busy: bool, message: str = "") -> None:
        if busy:
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(False)
            if message:
                self.account_label.setText(message)
        else:
            self.connect_btn.setEnabled(True)
            self.disconnect_btn.setEnabled(True)

    def set_conversation_id(self, conversation_id: str) -> None:
        cid = (conversation_id or "").strip()
        if cid:
            self.session_label.setText(f"Session {cid[:8]}")
            self.session_label.setVisible(True)
            self.new_session_btn.setVisible(True)
        else:
            self.session_label.setVisible(False)
            self.new_session_btn.setVisible(False)

    def set_execution_state(self, state: str, *, busy: bool | None = None) -> None:
        color_map = {
            "Ready": "#00E5FF",
            "Thinking": "#FF9D35",
            "Executing Tools": "#00FFD1",
            "Completed": "#00FF91",
            "Failed": "#FF5263",
            "Cancelled": "#83BFCB",
        }
        col = color_map.get(state, "#00E5FF")
        self.exec_status_label.setText(state)
        self.exec_status_label.setStyleSheet(
            f"color: {col}; background-color: #071622; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 1px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        if busy is not None:
            self._busy = busy
            self.send_btn.setEnabled(not busy)
            self.cancel_btn.setVisible(busy)

    def begin_stream(self, req_id: str, query: str, model_id: str = "") -> None:
        self._active_req_id = req_id
        self._acc_text = ""
        self._tool_items_by_step.clear()
        self.tool_list.clear()
        self.tool_list.setVisible(False)
        self.error_banner.clear()
        self.error_banner.setVisible(False)
        self.response_view.clear()
        self.drawer_title_label.setText(
            f"ANTIGRAVITY // {model_id or 'STREAM'} — {query[:44]}"
        )
        self.toggle_output_btn.setVisible(True)
        self.output_drawer.setVisible(True)
        self.set_execution_state("Thinking", busy=True)
        self.layout_size_changed.emit()

    def append_stream_text(self, accumulated_text: str) -> None:
        self._acc_text = accumulated_text or ""
        self.response_view.setMarkdown(self._acc_text)
        sb = self.response_view.verticalScrollBar()
        sb.setValue(sb.maximum())
        if not self.output_drawer.isVisible():
            self.output_drawer.setVisible(True)
            self.toggle_output_btn.setVisible(True)
            self.layout_size_changed.emit()

    def add_tool_event(self, ev: dict[str, Any]) -> None:
        tool_name = str(ev.get("tool") or "tool")
        status = str(ev.get("status") or "running").lower()
        step_key = f"{ev.get('step_index')}:{tool_name}"

        if status == "running":
            text = f"[TOOL · RUNNING] {tool_name}"
        elif status == "completed":
            dur = ev.get("duration_seconds")
            dur_s = f" ({dur:.1f}s)" if isinstance(dur, (int, float)) else ""
            text = f"[TOOL · DONE] {tool_name}{dur_s}"
        else:
            err = str(ev.get("error") or "Tool execution failed")
            text = f"[TOOL · ERROR] {tool_name} — {err}"

        item = self._tool_items_by_step.get(step_key)
        if item is None:
            item = QListWidgetItem(text)
            self._tool_items_by_step[step_key] = item
            self.tool_list.addItem(item)
        else:
            item.setText(text)

        if status == "error":
            item.setForeground(Qt.GlobalColor.red)
            self.show_error(str(ev.get("error") or f"Tool `{tool_name}` failed."))
        self.tool_list.setVisible(True)
        self.tool_list.scrollToBottom()
        self.output_drawer.setVisible(True)
        self.toggle_output_btn.setVisible(True)
        self.layout_size_changed.emit()

    def show_error(self, error_msg: str) -> None:
        cleaned = (error_msg or "").strip()
        if not cleaned:
            return
        self.error_banner.setText(cleaned)
        self.error_banner.setVisible(True)
        self.output_drawer.setVisible(True)
        self.toggle_output_btn.setVisible(True)
        self.layout_size_changed.emit()

    def finish_stream(self, final_text: str = "") -> None:
        if final_text and not self._acc_text:
            self._acc_text = final_text
            self.response_view.setMarkdown(final_text)
        self.set_execution_state("Completed", busy=False)
        self.layout_size_changed.emit()

    def fail_stream(self, error_msg: str) -> None:
        self.set_execution_state("Failed", busy=False)
        self.show_error(error_msg)

    def cancel_stream(self) -> None:
        self.set_execution_state("Cancelled", busy=False)
        self.layout_size_changed.emit()

    def toggle_output_expanded(self) -> None:
        self._expanded_output = not self._expanded_output
        if self._expanded_output:
            self.response_view.setMinimumHeight(260)
            self.response_view.setMaximumHeight(340)
            self.expand_output_btn.setText("Compact")
        else:
            self.response_view.setMinimumHeight(110)
            self.response_view.setMaximumHeight(150)
            self.expand_output_btn.setText("Expand")
        self.output_drawer.setVisible(True)
        self.layout_size_changed.emit()

    def hide_output_drawer(self) -> None:
        self.output_drawer.setVisible(False)
        self.layout_size_changed.emit()

    def _toggle_drawer_visibility(self) -> None:
        self.output_drawer.setVisible(not self.output_drawer.isVisible())
        self.layout_size_changed.emit()

    def _copy_response(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._acc_text or self.response_view.toPlainText())
