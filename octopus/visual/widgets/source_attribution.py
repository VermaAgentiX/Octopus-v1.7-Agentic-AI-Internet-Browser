"""Source attribution widget displaying origin website and clickable link."""

from __future__ import annotations

import webbrowser
from urllib.parse import urlparse

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class SourceAttributionWidget(QWidget):
    """Displays source domain/name and a clickable action to open the original source."""

    def __init__(
        self,
        source_name: str = "",
        source_url: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._source_url = ""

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
        parsed_host = urlparse(self._source_url).netloc if self._source_url else ""
        label = (source_name or parsed_host or "Web Source").strip()
        if len(label) > 26:
            label = label[:23] + "..."
        self._lbl_source.setText(label)
        self._lbl_source.setToolTip(self._source_url or label)
        has_http = self._source_url.lower().startswith(("http://", "https://"))
        self._btn_open.setVisible(has_http)
        self._btn_open.setToolTip(f"Open original source: {self._source_url}" if has_http else "")

    def open_source(self) -> None:
        if not self._source_url.lower().startswith(("http://", "https://")):
            return
        if not QDesktopServices.openUrl(QUrl(self._source_url)):
            webbrowser.open_new_tab(self._source_url)
