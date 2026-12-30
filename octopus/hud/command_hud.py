"""A. JARVIS Command HUD — fast central command, streaming response, and status interface."""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QLabel, QTextBrowser, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.hud.base_hud import BaseHoloHud


class CommandHud(BaseHoloHud):
    """Compact central command HUD displaying immediate intent, mode, and streaming response."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-command",
        title: str = "J.A.R.V.I.S. // COMMAND",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="command",
            title=title,
            accent_color="#00E5FF",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(560, 380)

        self._lbl_meta = QLabel("Standby — awaiting query", self._body_host)
        self._lbl_meta.setWordWrap(True)
        self._lbl_meta.setStyleSheet(
            "color: #00FFD1; background: rgba(7, 22, 34, 210); border: 1px solid #13475E; "
            "border-left: 2px solid #00FFD1; border-radius: 5px; padding: 6px 10px; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        self._body_layout.addWidget(self._lbl_meta)

        self._response_view = QTextBrowser(self._body_host)
        self._response_view.setOpenExternalLinks(False)
        self._response_view.setOpenLinks(False)
        self._response_view.anchorClicked.connect(lambda url: self.emit_source_click(url.toString(), ""))
        self._response_view.setStyleSheet(
            "QTextBrowser { background: rgba(5, 18, 28, 215); color: #DFFCF8; border: 1px solid #13475E; "
            "border-radius: 6px; padding: 10px; font-family: 'Segoe UI', sans-serif; font-size: 13px; }"
        )
        self._body_layout.addWidget(self._response_view, 1)

    def set_query_context(self, query: str, category: str, mode: str) -> None:
        self.set_title(query[:56] or "J.A.R.V.I.S. // COMMAND")
        self._lbl_meta.setText(f"CATEGORY: {category.upper()}  ·  MODE: {mode.upper()}")
        self.set_status("ACTIVE", "#FF9D35")

    def set_streaming_text(self, text: str, *, is_final: bool = False) -> None:
        self._response_view.setMarkdown(text or "")
        self.set_copy_text(text or "")
        if is_final:
            self.set_status("COMPLETE", "#00FF91")
        else:
            self.set_status("STREAMING", "#00E5FF")

    def apply_search_filter(self, query: str) -> None:
        if query.strip():
            self._response_view.find(query.strip())
