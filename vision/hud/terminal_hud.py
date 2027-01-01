"""HUD 5 — Live Event-Driven Agent Terminal HUD."""

from __future__ import annotations

import json
from typing import Any, Optional

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QWidget,
)

from vision.animations.animation_manager import AnimationManager
from vision.hud.base_hud import BaseHoloHud


class LiveAgentTerminalHud(BaseHoloHud):
    """Real event-driven execution stream with filters, pause/resume, search, and detail view."""

    pause_toggled = Signal(bool)

    def __init__(
        self,
        *,
        hud_id: str = "hud-terminal",
        title: str = "LIVE AGENT TERMINAL",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="terminal",
            title=title,
            accent_color="#00FF91",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(560, 480)
        self._entries: list[dict[str, Any]] = []
        self._paused = False
        self._search_q = ""
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setSingleShot(True)
        self._scroll_timer.setInterval(20)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self._combo_level = QComboBox(self._body_host)
        for lvl in ("ALL", "INTENT", "PLAN", "CONTEXT", "TOOL", "SUCCESS", "FINDING", "INFO", "WARN", "ERROR"):
            self._combo_level.addItem(lvl, lvl)
        self._combo_level.setStyleSheet(
            "QComboBox { background: #061019; color: #00FFD1; border: 1px solid #13475E; border-radius: 4px; padding: 2px 6px; font-size: 9.5px; }"
        )
        self._combo_level.currentIndexChanged.connect(lambda _: self._rebuild_list())
        bar.addWidget(self._combo_level)

        self._cb_autoscroll = QCheckBox("Auto-scroll", self._body_host)
        self._cb_autoscroll.setChecked(True)
        self._cb_autoscroll.setStyleSheet("color: #83BFCB; font-size: 9.5px; background: transparent;")
        bar.addWidget(self._cb_autoscroll)

        bar.addStretch(1)

        btn_css = (
            "QPushButton { background: rgba(11, 30, 46, 210); color: #83BFCB; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; }"
            "QPushButton:checked { color: #FFB547; border-color: #FFB547; }"
        )
        self._btn_pause = QPushButton("PAUSE", self._body_host)
        self._btn_pause.setCheckable(True)
        self._btn_pause.setStyleSheet(btn_css)
        self._btn_pause.toggled.connect(self._on_pause)
        bar.addWidget(self._btn_pause)

        btn_copy = QPushButton("COPY LOGS", self._body_host)
        btn_copy.setStyleSheet(btn_css)
        btn_copy.clicked.connect(self._copy_logs)
        bar.addWidget(btn_copy)

        btn_clr = QPushButton("CLEAR", self._body_host)
        btn_clr.setStyleSheet(btn_css)
        btn_clr.clicked.connect(self.clear_terminal)
        bar.addWidget(btn_clr)
        self._body_layout.addLayout(bar)

        self._list = QListWidget(self._body_host)
        self._list.setStyleSheet(
            "QListWidget { background: rgba(4, 13, 20, 230); color: #DFFCF8; border: 1px solid #13475E; "
            "border-radius: 6px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; padding: 4px; }"
            "QListWidget::item { padding: 3px 5px; }"
            "QListWidget::item:selected { background: rgba(0, 229, 255, 0.16); color: #00FFD1; }"
        )
        self._list.itemClicked.connect(self._on_item_clicked)
        self._scroll_timer.timeout.connect(self._list.scrollToBottom)
        self._body_layout.addWidget(self._list, 1)

        self._lbl_detail = QLabel("Click a log entry to inspect its structured event payload.", self._body_host)
        self._lbl_detail.setWordWrap(True)
        self._lbl_detail.setStyleSheet(
            "color: #83BFCB; background: rgba(5, 16, 26, 220); border: 1px solid #13475E; "
            "border-radius: 5px; padding: 6px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px;"
        )
        self._body_layout.addWidget(self._lbl_detail)

    def _on_pause(self, checked: bool) -> None:
        self._paused = bool(checked)
        self._btn_pause.setText("RESUME" if checked else "PAUSE")
        self.pause_toggled.emit(self._paused)

    def _copy_logs(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            lines = [f"{e.get('timestamp')}  {e.get('level'):<7} {e.get('message')}" for e in self._entries]
            cb.setText("\n".join(lines))

    def copy_response(self) -> None:
        self.set_copy_text(
            "\n".join(
                f"{e.get('timestamp')} {e.get('level')} {e.get('message')}"
                for e in self._entries
            )
        )
        super().copy_response()

    def clear_terminal(self) -> None:
        self._entries.clear()
        self._list.clear()
        self._lbl_detail.setText("Terminal history cleared.")

    def set_entries(self, entries: list[dict[str, Any]], *, task_id: str = "") -> None:
        if task_id:
            self.request_id = task_id
        if self._paused:
            return
        self._entries = list(entries or [])[-250:]
        self._rebuild_list()

    def _prune_list_widget(self) -> None:
        while self._list.count() > 250:
            item = self._list.takeItem(0)
            del item

    def _schedule_scroll(self) -> None:
        if self._cb_autoscroll.isChecked() and not self._scroll_timer.isActive():
            self._scroll_timer.start()

    def append_entry(self, entry: dict[str, Any]) -> None:
        self._entries.append(dict(entry))
        if len(self._entries) > 250:
            self._entries = self._entries[-250:]
        if self._paused:
            return
        if self._matches(entry):
            self._add_item_widget(entry)
            self._prune_list_widget()
            self._schedule_scroll()

    def append_entries(self, entries: list[dict[str, Any]]) -> None:
        """Append a coalesced batch of terminal entries with a single layout/scroll pass."""
        if not entries:
            return
        for raw in entries:
            self._entries.append(dict(raw))
        if len(self._entries) > 250:
            self._entries = self._entries[-250:]
        if self._paused:
            return
        matching = [dict(raw) for raw in entries if self._matches(raw)]
        if not matching:
            return
        self._list.setUpdatesEnabled(False)
        try:
            for e in matching:
                self._add_item_widget(e)
            self._prune_list_widget()
        finally:
            self._list.setUpdatesEnabled(True)
        self._schedule_scroll()

    def closeEvent(self, event) -> None:
        self._scroll_timer.stop()
        super().closeEvent(event)

    def _matches(self, entry: dict[str, Any]) -> bool:
        lvl_flt = str(self._combo_level.currentData() or "ALL")
        lvl = str(entry.get("level") or "INFO").upper()
        if lvl_flt != "ALL" and lvl != lvl_flt:
            return False
        if self._search_q:
            hay = f"{lvl} {entry.get('message', '')} {entry.get('detail', '')}".lower()
            if self._search_q not in hay:
                return False
        return True

    def _add_item_widget(self, entry: dict[str, Any]) -> None:
        ts = str(entry.get("timestamp") or "")
        lvl = str(entry.get("level") or "INFO").upper()
        msg = str(entry.get("message") or "")
        it = QListWidgetItem(f"{ts}  {lvl:<7} {msg}")
        it.setData(256, entry)
        self._list.addItem(it)

    def _rebuild_list(self) -> None:
        self._list.clear()
        for e in self._entries:
            if self._matches(e):
                self._add_item_widget(e)
        if self._cb_autoscroll.isChecked():
            self._list.scrollToBottom()

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        entry = item.data(256) or {}
        det = entry.get("detail") or {}
        if det:
            self._lbl_detail.setText(json.dumps(det, indent=2, ensure_ascii=False)[:600])
        else:
            self._lbl_detail.setText(f"[{entry.get('level')}] {entry.get('message')}")

    def apply_search_filter(self, query: str) -> None:
        self._search_q = (query or "").strip().lower()
        self._rebuild_list()
