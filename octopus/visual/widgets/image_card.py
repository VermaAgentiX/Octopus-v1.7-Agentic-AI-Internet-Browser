"""Reusable futuristic ImageCardWidget with HUD hover focus, zoom, attribution, and preview."""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap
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
    """Single image card displaying thumbnail, HUD hover focus, loading state, and attribution."""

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
        self._raw_pixmap: Optional[QPixmap] = None
        self._state = "loading"  # loading | loaded | error
        self._hovered = False
        self._zoom = 1.0

        self.setFixedWidth(card_width)
        self.setMouseTracking(True)
        self._apply_card_style(hovered=False)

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

        self._hover_chip = QLabel("◈ PREVIEW ↗", self._thumb)
        self._hover_chip.setStyleSheet(
            "background-color: rgba(3, 20, 30, 225); color: #00FFD1; "
            "border: 1px solid #00E5FF; border-radius: 4px; padding: 2px 6px; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.5px; font-weight: 700;"
        )
        self._hover_chip.adjustSize()
        self._hover_chip.move(6, 6)
        self._hover_chip.hide()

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

        self._zoom_timer = QTimer(self)
        self._zoom_timer.timeout.connect(self._tick_zoom)

    def _apply_card_style(self, *, hovered: bool) -> None:
        if hovered:
            self.setStyleSheet(
                "ImageCardWidget { background-color: rgba(4, 24, 38, 240); "
                "border: 1px solid #00FFD1; border-radius: 6px; }"
            )
        else:
            self.setStyleSheet(
                "ImageCardWidget { background-color: rgba(5, 20, 30, 195); "
                "border: 1px solid rgba(0, 229, 255, 0.36); border-radius: 6px; }"
            )

    def _render_scaled_thumb(self) -> None:
        if self._raw_pixmap is None or self._raw_pixmap.isNull():
            return
        w = max(80, int((self.width() - 16) * self._zoom))
        h = max(60, int(self._thumb_height * self._zoom))
        scaled = self._raw_pixmap.scaled(
            w,
            h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._thumb.setPixmap(scaled)

    def _tick_zoom(self) -> None:
        target = 1.07 if self._hovered else 1.0
        if abs(target - self._zoom) <= 0.005:
            self._zoom = target
            self._zoom_timer.stop()
        else:
            self._zoom += (target - self._zoom) * 0.25
        self._render_scaled_thumb()
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._apply_card_style(hovered=True)
        if self._state == "loaded":
            self._hover_chip.show()
            self._hover_chip.raise_()
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self._zoom = 1.07
            self._render_scaled_thumb()
        elif not self._zoom_timer.isActive():
            self._zoom_timer.start(16)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._apply_card_style(hovered=False)
        self._hover_chip.hide()
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self._zoom = 1.0
            self._render_scaled_thumb()
        elif not self._zoom_timer.isActive():
            self._zoom_timer.start(16)
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._hovered:
            return
        # Holographic lock-on corner brackets on hover
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(2, 2, -2, -2)
        c = 10
        x1, y1, x2, y2 = r.left(), r.top(), r.right(), r.bottom()
        painter.setPen(QPen(QColor("#00FFD1"), 1.8))
        painter.drawLine(x1, y1, x1 + c, y1)
        painter.drawLine(x1, y1, x1, y1 + c)
        painter.drawLine(x1, y2, x1 + c, y2)
        painter.drawLine(x1, y2, x1, y2 - c)
        painter.drawLine(x2, y2, x2 - c, y2)
        painter.drawLine(x2, y2, x2, y2 - c)
        painter.setPen(QPen(QColor("#FF9D35"), 1.8))
        painter.drawLine(x2, y1, x2 - c, y1)
        painter.drawLine(x2, y1, x2, y1 + c)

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
        self._raw_pixmap = QPixmap.fromImage(image)
        self._state = "loaded"
        self._progress.hide()
        self._thumb.setText("")
        self._render_scaled_thumb()
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_error(self, reason: str = "Unavailable") -> None:
        self._state = "error"
        self._qimage = None
        self._raw_pixmap = None
        self._progress.hide()
        self._hover_chip.hide()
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
