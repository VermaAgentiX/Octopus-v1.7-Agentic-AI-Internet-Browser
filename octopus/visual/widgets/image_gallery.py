"""Scrollable horizontal/grid ImageGalleryWidget supporting progressive updates."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from octopus.visual.image_search import ImageMetadata, canonical_image_key
from octopus.visual.widgets.image_card import ImageCardWidget


class ImageGalleryWidget(QFrame):
    """Progressive horizontal or grid visual panel integrated inside Octopus HUDs."""

    def __init__(
        self,
        *,
        layout_mode: Literal["horizontal", "grid"] = "horizontal",
        show_attribution: bool = True,
        title: str = "CONTEXTUAL VISUAL REFERENCES",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout_mode: Literal["horizontal", "grid"] = layout_mode
        self._show_attribution = show_attribution
        self._cards_by_key: dict[str, ImageCardWidget] = {}
        self._ordered_keys: list[str] = []

        self.setStyleSheet(
            "ImageGalleryWidget { background-color: rgba(3, 18, 28, 175); "
            "border: 1px solid rgba(0, 229, 255, 0.32); border-radius: 6px; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        self._lbl_header = QLabel(f"◈ {title}", self)
        self._lbl_header.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 9.5px; font-weight: 700; letter-spacing: 1px; background: transparent;"
        )
        hdr.addWidget(self._lbl_header, 1)

        self._lbl_status = QLabel("", self)
        self._lbl_status.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 9px; background: transparent;"
        )
        hdr.addWidget(self._lbl_status)
        root.addLayout(hdr)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setStyleSheet("background: transparent;")

        self._container = QWidget(self._scroll)
        self._container.setStyleSheet("background: transparent;")
        self._grid: QGridLayout | None = None
        self._hbox: QHBoxLayout | None = None
        self._build_inner_layout()

        self._scroll.setWidget(self._container)
        root.addWidget(self._scroll, 1)

    def _build_inner_layout(self) -> None:
        old = self._container.layout()
        if old is not None:
            while old.count():
                item = old.takeAt(0)
                if item.widget() is not None:
                    item.widget().setParent(None)
            QWidget().setLayout(old)

        if self._layout_mode == "grid":
            self._hbox = None
            self._grid = QGridLayout(self._container)
            self._grid.setContentsMargins(0, 0, 0, 0)
            self._grid.setSpacing(8)
            self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setMinimumHeight(210)
        else:
            self._grid = None
            self._hbox = QHBoxLayout(self._container)
            self._hbox.setContentsMargins(0, 0, 0, 0)
            self._hbox.setSpacing(8)
            self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.setMinimumHeight(185)
            self.setMaximumHeight(225)

    def set_layout_mode(self, mode: Literal["horizontal", "grid"]) -> None:
        if mode == self._layout_mode:
            return
        v_pos = self._scroll.verticalScrollBar().value()
        h_pos = self._scroll.horizontalScrollBar().value()
        self._layout_mode = mode
        self._build_inner_layout()
        self._relayout_cards()
        self._scroll.verticalScrollBar().setValue(v_pos)
        self._scroll.horizontalScrollBar().setValue(h_pos)

    def set_show_attribution(self, visible: bool) -> None:
        self._show_attribution = visible
        for card in self._cards_by_key.values():
            card.set_show_attribution(visible)

    def set_header_status(self, text: str) -> None:
        self._lbl_status.setText(text)

    def clear_cards(self) -> None:
        for card in self._cards_by_key.values():
            card.setParent(None)
            card.deleteLater()
        self._cards_by_key.clear()
        self._ordered_keys.clear()
        self._relayout_cards()
        self._lbl_status.setText("")

    def set_loading_placeholders(self, items: list[ImageMetadata]) -> None:
        """Populate placeholder cards cleanly while preserving existing scroll position."""
        v_pos = self._scroll.verticalScrollBar().value()
        h_pos = self._scroll.horizontalScrollBar().value()

        self.clear_cards()
        for meta in items:
            key = canonical_image_key(meta.url)
            if key in self._cards_by_key:
                continue
            card = ImageCardWidget(
                meta,
                show_attribution=self._show_attribution,
                card_width=192 if self._layout_mode == "horizontal" else 184,
                thumb_height=104,
                parent=self._container,
            )
            self._cards_by_key[key] = card
            self._ordered_keys.append(key)

        self._relayout_cards()
        self._lbl_status.setText(f"LOADING {len(self._ordered_keys)}...")
        self._scroll.verticalScrollBar().setValue(v_pos)
        self._scroll.horizontalScrollBar().setValue(h_pos)

    def update_image(self, url: str, image: QImage, metadata: ImageMetadata) -> bool:
        """Progressively fill a single card without rebuilding the gallery or resetting scroll."""
        key = canonical_image_key(url)
        card = self._cards_by_key.get(key)
        if card is None:
            card = ImageCardWidget(
                metadata,
                show_attribution=self._show_attribution,
                card_width=192 if self._layout_mode == "horizontal" else 184,
                thumb_height=104,
                parent=self._container,
            )
            self._cards_by_key[key] = card
            self._ordered_keys.append(key)
            self._append_card_to_layout(card, len(self._ordered_keys) - 1)

        card.set_image(image, metadata)
        self._refresh_count_badge()
        return True

    def mark_failed(self, url: str, reason: str) -> None:
        key = canonical_image_key(url)
        card = self._cards_by_key.get(key)
        if card is not None:
            card.set_error(reason)
        self._refresh_count_badge()

    def remove_duplicate(self, url: str) -> None:
        key = canonical_image_key(url)
        card = self._cards_by_key.pop(key, None)
        if card is not None:
            if key in self._ordered_keys:
                self._ordered_keys.remove(key)
            card.setParent(None)
            card.deleteLater()
            self._relayout_cards()
        self._refresh_count_badge()

    def card_count(self) -> int:
        return len(self._ordered_keys)

    def loaded_count(self) -> int:
        return sum(1 for c in self._cards_by_key.values() if c.state == "loaded")

    def _refresh_count_badge(self) -> None:
        loaded = self.loaded_count()
        total = len(self._ordered_keys)
        if total == 0:
            self._lbl_status.setText("")
        elif loaded == total:
            self._lbl_status.setText(f"{loaded} VISUALS")
        else:
            self._lbl_status.setText(f"{loaded}/{total} READY")

    def _append_card_to_layout(self, card: ImageCardWidget, idx: int) -> None:
        if self._layout_mode == "grid" and self._grid is not None:
            cols = max(2, min(4, max(1, self.width() // 205)))
            self._grid.addWidget(card, idx // cols, idx % cols)
        elif self._hbox is not None:
            # Keep trailing stretch at the end
            if self._hbox.count() > 0:
                last = self._hbox.itemAt(self._hbox.count() - 1)
                if last and last.spacerItem() is not None:
                    self._hbox.takeAt(self._hbox.count() - 1)
            self._hbox.addWidget(card)
            self._hbox.addStretch(1)

    def _relayout_cards(self) -> None:
        if self._layout_mode == "grid" and self._grid is not None:
            while self._grid.count():
                self._grid.takeAt(0)
            cols = max(2, min(4, max(1, self.width() // 205)))
            for idx, key in enumerate(self._ordered_keys):
                self._grid.addWidget(self._cards_by_key[key], idx // cols, idx % cols)
        elif self._hbox is not None:
            while self._hbox.count():
                self._hbox.takeAt(0)
            for key in self._ordered_keys:
                self._hbox.addWidget(self._cards_by_key[key])
            self._hbox.addStretch(1)
