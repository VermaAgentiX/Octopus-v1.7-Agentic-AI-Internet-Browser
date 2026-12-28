"""Reusable futuristic ImageCardWidget with loading state, fallback, attribution, and preview."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from octopus.visual.image_search import ImageMetadata
from octopus.visual.widgets.image_preview import ImagePreviewDialog
from octopus.visual.widgets.source_attribution import SourceAttributionWidget


class ImageCardWidget(QFrame):
    """Single image card displaying thumbnail, title, loading/error state, and source attribution."""

    preview_requested = Signal(object, object)  # QImage, ImageMetadata

    def __init__(
        self,
        metadata: ImageMetadata,
        *,
        show_attribution: bool = True,
        card_width: int = 200,
        thumb_height: int = 112,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.metadata = metadata
        self._show_attribution = show_attribution
        self._thumb_height = thumb_height
        self._qimage: Optional[QImage] = None
        self._state = "loading"  # loading | loaded | error

        self.setFixedWidth(card_width)
        self.setStyleSheet(
            "ImageCardWidget { background-color: rgba(5, 20, 30, 215); "
            "border: 1px solid rgba(0, 229, 255, 0.38); border-radius: 6px; }"
            "ImageCardWidget:hover { border: 1px solid #00FFD1; }"
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(7, 7, 7, 7)
        lay.setSpacing(4)

        self._thumb = QLabel("LOADING...", self)
        self._thumb.setFixedHeight(thumb_height)
        self._thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb.setStyleSheet(
            "background-color: rgba(3, 14, 22, 220); color: #00E5FF; "
            "border: 1px solid rgba(19, 71, 94, 0.8); border-radius: 4px; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px;"
        )
        lay.addWidget(self._thumb)

        self._progress = QProgressBar(self)
        self._progress.setRange(0, 0)
        self._progress.setFixedHeight(3)
        self._progress.setTextVisible(False)
        self._progress.setStyleSheet(
            "QProgressBar { background: #061019; border: none; border-radius: 1px; }"
            "QProgressBar::chunk { background: #00FFD1; }"
        )
        lay.addWidget(self._progress)

        title_txt = (metadata.title or "Visual Reference").strip()
        self._lbl_title = QLabel(title_txt, self)
        self._lbl_title.setWordWrap(False)
        self._lbl_title.setToolTip(metadata.alt_text or title_txt)
        self._lbl_title.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; font-size: 11px; "
            "font-weight: 600; background: transparent;"
        )
        self._lbl_title.setText(self._elide(title_txt, 28))
        lay.addWidget(self._lbl_title)

        if metadata.alt_text and metadata.alt_text != metadata.title:
            self._lbl_desc = QLabel(self._elide(metadata.alt_text, 34), self)
            self._lbl_desc.setStyleSheet(
                "color: #83BFCB; font-family: 'Segoe UI', sans-serif; font-size: 9.5px; background: transparent;"
            )
            lay.addWidget(self._lbl_desc)
        else:
            self._lbl_desc = None

        self._attr = SourceAttributionWidget(
            source_name=metadata.source_name,
            source_url=metadata.source_url or metadata.url,
            parent=self,
        )
        self._attr.setVisible(show_attribution)
        lay.addWidget(self._attr)

    @staticmethod
    def _elide(text: str, limit: int) -> str:
        t = " ".join((text or "").split())
        return t if len(t) <= limit else t[: limit - 3] + "..."

    @property
    def state(self) -> str:
        return self._state

    def set_show_attribution(self, visible: bool) -> None:
        self._show_attribution = visible
        self._attr.setVisible(visible)

    def set_image(self, image: QImage, metadata: ImageMetadata | None = None) -> None:
        """Update thumbnail on the GUI thread using QPixmap.fromImage."""
        if metadata is not None:
            self.metadata = metadata
            title_txt = (metadata.title or "Visual Reference").strip()
            self._lbl_title.setText(self._elide(title_txt, 28))
            self._lbl_title.setToolTip(metadata.alt_text or title_txt)
            self._attr.set_attribution(metadata.source_name, metadata.source_url or metadata.url)

        if image.isNull():
            self.set_error("Invalid decoded image")
            return

        self._qimage = image
        self._state = "loaded"
        self._progress.hide()

        pix = QPixmap.fromImage(image)
        scaled = pix.scaled(
            max(80, self.width() - 16),
            self._thumb_height,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._thumb.setText("")
        self._thumb.setPixmap(scaled)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_error(self, reason: str = "Unavailable") -> None:
        self._state = "error"
        self._qimage = None
        self._progress.hide()
        self._thumb.setPixmap(QPixmap())
        self._thumb.setText("IMAGE UNAVAILABLE")
        self._thumb.setStyleSheet(
            "background-color: rgba(20, 8, 12, 210); color: #FF5263; "
            "border: 1px solid rgba(255, 82, 99, 0.45); border-radius: 4px; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px;"
        )
        self._thumb.setToolTip(reason)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def open_preview(self) -> None:
        if self._qimage is None or self._qimage.isNull():
            return
        self.preview_requested.emit(self._qimage, self.metadata)
        dlg = ImagePreviewDialog(
            self._qimage,
            self.metadata,
            show_attribution=self._show_attribution,
            parent=self.window(),
        )
        dlg.show()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._state == "loaded":
            self.open_preview()
            event.accept()
            return
        super().mousePressEvent(event)
