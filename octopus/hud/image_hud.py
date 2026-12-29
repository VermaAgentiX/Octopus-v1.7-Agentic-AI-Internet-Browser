"""F. Image & Visual HUD — progressive visual gallery with attribution and preview."""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.components.image_gallery import ImageGalleryWidget
from octopus.hud.base_hud import BaseHoloHud


class ImageHud(BaseHoloHud):
    """Specialized visual reference HUD wrapping progressive ImageGalleryWidget."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-image",
        title: str = "VISUAL RECONNAISSANCE",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="image",
            title=title,
            accent_color="#00FFD1",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(620, 340)
        self.gallery = ImageGalleryWidget(
            layout_mode="grid",
            show_attribution=True,
            title="RETRIEVED VISUAL ASSETS",
            parent=self._body_host,
        )
        self._body_layout.addWidget(self.gallery, 1)

    def apply_search_filter(self, query: str) -> None:
        q = (query or "").strip().lower()
        for card in self.gallery._cards_by_key.values():
            hay = f"{card.metadata.title} {card.metadata.alt_text} {card.metadata.source_name}".lower()
            card.setVisible(not q or q in hay)
