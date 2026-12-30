"""H. Navigation HUD — location cards, routes, itineraries, and interactive map links."""

from __future__ import annotations

import webbrowser
from typing import Any, Optional
from urllib.parse import quote_plus

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTextBrowser, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.components.source_card import SourceCardWidget
from octopus.hud.base_hud import BaseHoloHud


class NavigationHud(BaseHoloHud):
    """Displays geographical locations, route summaries, and map launchers."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-navigation",
        title: str = "SPATIAL NAVIGATION",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="navigation",
            title=title,
            accent_color="#00E5FF",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(560, 440)
        self._map_url = ""

        top_row = QHBoxLayout()
        self._lbl_route = QLabel("LOCATION / ROUTE READY", self._body_host)
        self._lbl_route.setWordWrap(True)
        self._lbl_route.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; background: transparent;"
        )
        top_row.addWidget(self._lbl_route, 1)

        self._btn_open_map = QPushButton("OPEN MAP ↗", self._body_host)
        self._btn_open_map.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_open_map.setStyleSheet(
            "QPushButton { background: rgba(0,229,255,0.14); color: #00E5FF; border: 1px solid #00E5FF; "
            "border-radius: 5px; padding: 4px 10px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; }"
        )
        self._btn_open_map.clicked.connect(self._open_map)
        top_row.addWidget(self._btn_open_map)
        self._body_layout.addLayout(top_row)

        self._details = QTextBrowser(self._body_host)
        self._details.setOpenExternalLinks(False)
        self._details.setOpenLinks(False)
        self._details.anchorClicked.connect(lambda url: self.emit_source_click(url.toString(), ""))
        self._details.setStyleSheet(
            "QTextBrowser { background: rgba(5, 18, 28, 215); color: #DFFCF8; border: 1px solid #13475E; "
            "border-radius: 6px; padding: 8px; font-family: 'Segoe UI', sans-serif; font-size: 12.5px; }"
        )
        self._body_layout.addWidget(self._details, 1)

    def set_navigation_data(
        self,
        *,
        destination: str = "",
        origin: str = "",
        summary_markdown: str = "",
        sources: list[dict[str, Any]] | None = None,
    ) -> None:
        if origin and destination:
            self._lbl_route.setText(f"ROUTE: {origin}  →  {destination}")
            self._map_url = (
                f"https://www.openstreetmap.org/directions?from={quote_plus(origin)}&to={quote_plus(destination)}"
            )
        elif destination:
            self._lbl_route.setText(f"TARGET: {destination}")
            self._map_url = f"https://www.openstreetmap.org/search?query={quote_plus(destination)}"
        self._details.setMarkdown(summary_markdown or "")
        self.set_copy_text(summary_markdown or destination)

        for s in (sources or [])[:3]:
            src_id = str(s.get("source_id") or s.get("id") or "").strip()
            self._body_layout.addWidget(
                SourceCardWidget(
                    str(s.get("title") or "Location Reference"),
                    str(s.get("url") or ""),
                    snippet=str(s.get("snippet") or ""),
                    source=str(s.get("source") or ""),
                    verified=bool(s.get("verified", False)),
                    source_id=src_id,
                    originating_hud_id=self.hud_id,
                    originating_hud_title=self._title,
                    research_session_id=self.research_session_id,
                    on_open=lambda u, t, sid=src_id: self.emit_source_click(u, t, source_id=sid),
                    parent=self._body_host,
                )
            )
        self.set_status("MAPPED", "#00FF91")

    def _open_map(self) -> None:
        if not self._map_url:
            return
        self.emit_source_click(self._map_url, self._lbl_route.text())
