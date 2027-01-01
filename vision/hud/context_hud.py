"""HUD 3 — Live Context Explorer HUD with expandable source previews and secret safety."""

from __future__ import annotations

from typing import Any, Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from vision.animations.animation_manager import AnimationManager
from vision.hud.base_hud import BaseHoloHud


class _ExpandableContextCard(QFrame):
    """Expandable context item card showing source, type, relevance, status, and preview."""

    def __init__(
        self,
        item: dict[str, Any],
        on_open_url: Optional[Callable[[str, str, str], None]] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.item = item
        self._expanded = False
        active = bool(item.get("active", True))
        accent = "#00FFD1" if active else "#83BFCB"
        self.setStyleSheet(
            f"QFrame {{ background: rgba(7, 22, 34, 215); border: 1px solid #13475E; "
            f"border-left: 3px solid {accent}; border-radius: 6px; }}"
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 7, 9, 7)
        lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(6)
        src_type = str(item.get("source_type") or "document").upper()
        badge = QLabel(src_type, self)
        badge.setStyleSheet(
            f"color: {accent}; background: rgba(0,229,255,0.10); border: 1px solid {accent}; "
            "border-radius: 3px; padding: 1px 5px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.5px; font-weight: 700;"
        )
        top.addWidget(badge)

        title = QLabel(str(item.get("source_name") or "Context"), self)
        title.setWordWrap(True)
        title.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; font-size: 11.5px; font-weight: 700; border: none; background: transparent;"
        )
        top.addWidget(title, 1)

        state_lbl = QLabel("ACTIVE" if active else "INACTIVE", self)
        state_lbl.setStyleSheet(
            f"color: {'#00FF91' if active else '#83BFCB'}; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.5px; border: none; background: transparent;"
        )
        top.addWidget(state_lbl)

        self._btn_expand = QPushButton("INSPECT ▾", self)
        self._btn_expand.setStyleSheet(
            "QPushButton { background: rgba(0,229,255,0.10); color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 1px 6px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.5px; font-weight: 700; }"
        )
        self._btn_expand.clicked.connect(self.toggle_expand)
        top.addWidget(self._btn_expand)
        lay.addLayout(top)

        rel = str(item.get("relevance") or "")
        ver = str(item.get("verification_status") or "")
        meta_txt = f"{rel}{' · ' + ver if ver else ''} · {str(item.get('timestamp') or '')[:19]}"
        meta = QLabel(meta_txt.strip(" ·"), self)
        meta.setWordWrap(True)
        meta.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; border: none; background: transparent;"
        )
        lay.addWidget(meta)

        self._detail_box = QWidget(self)
        dl = QVBoxLayout(self._detail_box)
        dl.setContentsMargins(0, 4, 0, 0)
        dl.setSpacing(4)
        preview = str(item.get("content_preview") or "No preview content available.")
        lbl_prev = QLabel(preview, self._detail_box)
        lbl_prev.setWordWrap(True)
        lbl_prev.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lbl_prev.setStyleSheet(
            "color: #DFFCF8; background: rgba(4, 14, 22, 220); border: 1px solid #13475E; "
            "border-radius: 4px; padding: 6px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px;"
        )
        dl.addWidget(lbl_prev)

        ref = str(item.get("source_ref") or "").strip()
        if ref:
            row_ref = QHBoxLayout()
            lbl_ref = QLabel(f"REF: {ref}", self._detail_box)
            lbl_ref.setWordWrap(True)
            lbl_ref.setStyleSheet(
                "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; border: none; background: transparent;"
            )
            row_ref.addWidget(lbl_ref, 1)
            if ref.lower().startswith(("http://", "https://")):
                b_open = QPushButton("OPEN ↗", self._detail_box)
                b_open.setStyleSheet(
                    "QPushButton { background: rgba(0,229,255,0.14); color: #00FFD1; border: 1px solid #00E5FF; "
                    "border-radius: 4px; padding: 2px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.5px; }"
                )
                src_title = str(item.get("source_name") or "Context Source")
                src_id = str(item.get("context_id") or item.get("source_id") or "")
                b_open.clicked.connect(
                    lambda _c=False, u=ref, t=src_title, sid=src_id: on_open_url(u, t, sid) if callable(on_open_url) else None
                )
                row_ref.addWidget(b_open)
            dl.addLayout(row_ref)

        self._detail_box.hide()
        lay.addWidget(self._detail_box)

    def toggle_expand(self) -> None:
        self._expanded = not self._expanded
        self._detail_box.setVisible(self._expanded)
        self._btn_expand.setText("HIDE ▴" if self._expanded else "INSPECT ▾")


class ContextExplorerHud(BaseHoloHud):
    """Displays active/inactive context items used by the agent with filtering and inspection."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-context",
        title: str = "CONTEXT EXPLORER",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="context",
            title=title,
            accent_color="#00E5FF",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(540, 480)
        self._items: list[dict[str, Any]] = []
        self._cards: list[tuple[dict[str, Any], _ExpandableContextCard]] = []
        self._query = ""

        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)
        self._lbl_counts = QLabel("ACTIVE: 0  ·  TOTAL: 0", self._body_host)
        self._lbl_counts.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; background: transparent;"
        )
        top_bar.addWidget(self._lbl_counts, 1)

        self._combo_state = QComboBox(self._body_host)
        self._combo_state.addItem("All Context", "all")
        self._combo_state.addItem("Active Only", "active")
        self._combo_state.addItem("Inactive / Removed", "inactive")
        self._combo_state.setStyleSheet(
            "QComboBox { background: #061019; color: #83BFCB; border: 1px solid #13475E; border-radius: 4px; padding: 2px 6px; font-size: 9.5px; }"
        )
        self._combo_state.currentIndexChanged.connect(lambda _: self._apply_filters())
        top_bar.addWidget(self._combo_state)
        self._body_layout.addLayout(top_bar)

        self._list_host = QWidget(self._body_host)
        self._list_lay = QVBoxLayout(self._list_host)
        self._list_lay.setContentsMargins(0, 0, 0, 0)
        self._list_lay.setSpacing(6)
        self._body_layout.addWidget(self._list_host)

    def set_context_items(self, items: list[dict[str, Any]], *, task_id: str = "") -> None:
        if task_id:
            self.request_id = task_id
        self._items = list(items or [])
        while self._list_lay.count():
            it = self._list_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self._cards.clear()

        active_count = 0
        for item in self._items:
            if item.get("active", True):
                active_count += 1
            card = _ExpandableContextCard(
                item,
                on_open_url=lambda u, t, sid: self.emit_source_click(u, t, source_id=sid),
                parent=self._list_host,
            )
            self._list_lay.addWidget(card)
            self._cards.append((item, card))

        self._lbl_counts.setText(f"ACTIVE: {active_count}  ·  TOTAL: {len(self._items)}")
        self.set_status(f"{active_count} ACTIVE", "#00FFD1" if active_count else "#83BFCB")
        self.set_copy_text(
            "\n".join(f"[{c.get('source_type')}] {c.get('source_name')}: {c.get('relevance')}" for c in self._items)
        )
        self._apply_filters()

    def _apply_filters(self) -> None:
        state_flt = str(self._combo_state.currentData() or "all")
        q = self._query
        for item, card in self._cards:
            active = bool(item.get("active", True))
            if state_flt == "active" and not active:
                card.hide()
                continue
            if state_flt == "inactive" and active:
                card.hide()
                continue
            if q:
                hay = f"{item.get('source_name', '')} {item.get('source_type', '')} {item.get('relevance', '')} {item.get('content_preview', '')}".lower()
                if q not in hay:
                    card.hide()
                    continue
            card.show()

    def apply_search_filter(self, query: str) -> None:
        self._query = (query or "").strip().lower()
        self._apply_filters()
