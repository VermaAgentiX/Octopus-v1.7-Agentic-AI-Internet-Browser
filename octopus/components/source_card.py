"""Clickable source card component with credibility indicator and browser launch."""

from __future__ import annotations

import webbrowser
from urllib.parse import urlparse

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class SourceCardWidget(QFrame):
    """Displays a verified search/research source with clickable open action."""

    def __init__(
        self,
        title: str,
        url: str,
        *,
        snippet: str = "",
        source: str = "",
        credibility: str = "web",
        verified: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.url = (url or "").strip()
        domain = source or (urlparse(self.url).netloc.replace("www.", "") if self.url else "source")

        self.setStyleSheet(
            "SourceCardWidget { background-color: rgba(7, 22, 34, 210); "
            "border: 1px solid #13475E; border-left: 2px solid #00E5FF; border-radius: 6px; }"
            "SourceCardWidget:hover { border-color: #00FFD1; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 7, 10, 7)
        lay.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        lbl_title = QLabel(title[:85] or domain, self)
        lbl_title.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; font-size: 11.5px; "
            "font-weight: 600; background: transparent;"
        )
        top.addWidget(lbl_title, 1)

        badge_col = "#00FF91" if verified or credibility in {"official", "encyclopedia"} else "#83BFCB"
        badge_txt = credibility.upper() if not verified else f"✓ {credibility.upper()}"
        lbl_badge = QLabel(badge_txt, self)
        lbl_badge.setStyleSheet(
            f"color: {badge_col}; border: 1px solid {badge_col}; border-radius: 3px; "
            "padding: 1px 5px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.5px;"
        )
        top.addWidget(lbl_badge)

        btn_open = QPushButton("OPEN ↗", self)
        btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open.setStyleSheet(
            "QPushButton { background: rgba(0, 229, 255, 0.10); color: #00E5FF; "
            "border: 1px solid rgba(0, 229, 255, 0.4); border-radius: 4px; "
            "padding: 1px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(0, 255, 209, 0.22); color: #00FFD1; }"
        )
        btn_open.clicked.connect(self.open_source)
        top.addWidget(btn_open)
        lay.addLayout(top)

        if snippet:
            lbl_snip = QLabel(snippet[:180], self)
            lbl_snip.setWordWrap(True)
            lbl_snip.setStyleSheet(
                "color: #98CBD6; font-family: 'Segoe UI', sans-serif; font-size: 10.5px; background: transparent;"
            )
            lay.addWidget(lbl_snip)

        lbl_dom = QLabel(f"{domain} · {self.url[:68]}", self)
        lbl_dom.setStyleSheet(
            "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; background: transparent;"
        )
        lay.addWidget(lbl_dom)

    def open_source(self) -> None:
        if not self.url.lower().startswith(("http://", "https://")):
            return
        if not QDesktopServices.openUrl(QUrl(self.url)):
            webbrowser.open_new_tab(self.url)
