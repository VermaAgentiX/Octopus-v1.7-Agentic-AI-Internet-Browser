"""Source attribution widget displaying origin website and clickable link."""

from __future__ import annotations

import webbrowser
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from PySide6.QtCore import QMetaMethod, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class SourceAttributionWidget(QWidget):
    """Displays source domain/name and a clickable action to open the original source."""

    open_requested = Signal(str, str)  # url, source_name

    def __init__(
        self,
        source_name: str = "",
        source_url: str = "",
        on_open: Optional[Callable[[str, str], Any]] = None,
        parent: QWidget | None = None,
        *,
        source_id: str = "",
        originating_hud_id: str = "",
        originating_hud_title: str = "",
        research_session_id: str = "default",
    ) -> None:
        super().__init__(parent)
        self._source_url = ""
        self._source_name = source_name
        self.source_id = (source_id or "").strip()
        self.originating_hud_id = (originating_hud_id or "").strip()
        self.originating_hud_title = (originating_hud_title or "").strip()
        self.research_session_id = (research_session_id or "default").strip() or "default"
        self._on_open = on_open

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        self._lbl_source = QLabel(self)
        self._lbl_source.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 9.5px; background: transparent;"
        )
        self._lbl_source.setMinimumWidth(40)
        lay.addWidget(self._lbl_source, 1)

        self._btn_open = QPushButton("Source ↗", self)
        self._btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_open.setStyleSheet(
            "QPushButton { background: rgba(0, 229, 255, 0.08); color: #00E5FF; "
            "border: 1px solid rgba(0, 229, 255, 0.35); border-radius: 3px; "
            "padding: 1px 6px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; }"
            "QPushButton:hover { background: rgba(0, 255, 209, 0.16); color: #00FFD1; border-color: #00FFD1; }"
        )
        self._btn_open.clicked.connect(self.open_source)
        lay.addWidget(self._btn_open, 0)

        self.set_attribution(source_name, source_url)

    def set_attribution(self, source_name: str, source_url: str) -> None:
        self._source_url = (source_url or "").strip()
        self._source_name = (source_name or "").strip()
        parsed_host = urlparse(self._source_url).netloc if self._source_url else ""
        label = (source_name or parsed_host or "Web Source").strip()
        if len(label) > 26:
            label = label[:23] + "..."
        self._lbl_source.setText(label)
        self._lbl_source.setToolTip(self._source_url or label)
        has_http = self._source_url.lower().startswith(("http://", "https://"))
        self._btn_open.setVisible(has_http)
        self._btn_open.setToolTip(f"Open in Browser HUD: {self._source_url}" if has_http else "")

    def _resolve_parent_hud_context(self) -> tuple[str, str, str]:
        hid = self.originating_hud_id
        htitle = self.originating_hud_title
        sid = self.research_session_id
        cur = self.parentWidget()
        while cur is not None:
            if not hid:
                hid = str(getattr(cur, "hud_id", "") or getattr(cur, "viz_id", "") or "").strip()
            if not htitle:
                htitle = str(getattr(cur, "_title", "") or "").strip()
            if sid == "default" and getattr(cur, "research_session_id", ""):
                sid = str(getattr(cur, "research_session_id", "default")).strip() or "default"
            if hid:
                break
            cur = cur.parentWidget()
        return hid, htitle, sid

    def open_source(self) -> None:
        if not self._source_url.lower().startswith(("http://", "https://")):
            return
        self.open_requested.emit(self._source_url, self._source_name)
        if callable(self._on_open):
            self._on_open(self._source_url, self._source_name)
            return
        if self.isSignalConnected(QMetaMethod.fromSignal(self.open_requested)):
            return
        from octopus.core.workspace_manager import WorkspaceManager

        hid, htitle, sid = self._resolve_parent_hud_context()
        res = WorkspaceManager.dispatch_active_source_url(
            self._source_url,
            title=self._source_name,
            source_viz_id=hid or None,
            originating_hud_id=hid or None,
            originating_hud_title=htitle,
            research_session_id=sid,
            source_id=self.source_id,
        )
        if res is not None and res.get("ok"):
            return
        if not QDesktopServices.openUrl(QUrl(self._source_url)):
            webbrowser.open_new_tab(self._source_url)
