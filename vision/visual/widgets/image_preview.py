"""In-app HUD-styled image preview dialog with full title and source attribution."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from vision.visual.image_search import ImageMetadata
from vision.visual.widgets.source_attribution import SourceAttributionWidget


class ImagePreviewDialog(QDialog):
    """Modal in-app visual preview dialog preserving VISION HUD design language."""

    def __init__(
        self,
        image: QImage,
        metadata: ImageMetadata,
        *,
        show_attribution: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(metadata.title or "VISION Visual Preview")
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMinimumSize(520, 420)
        self.resize(720, 540)
        self.setStyleSheet(
            "QDialog { background-color: #061019; border: 1px solid #00E5FF; border-radius: 8px; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        top = QHBoxLayout()
        tag = QLabel("◈ VISUAL REFERENCE PREVIEW", self)
        tag.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: 700; letter-spacing: 1px; background: transparent;"
        )
        top.addWidget(tag, 1)

        btn_close = QPushButton("CLOSE ×", self)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet(
            "QPushButton { background: #0B1E2E; color: #FF5263; border: 1px solid #FF5263; "
            "border-radius: 4px; padding: 3px 10px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; font-weight: 700; }"
            "QPushButton:hover { background: #FF5263; color: #FFFFFF; }"
        )
        btn_close.clicked.connect(self.close)
        top.addWidget(btn_close)
        root.addLayout(top)

        self._img_label = QLabel(self)
        self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_label.setStyleSheet(
            "background-color: rgba(3, 20, 30, 0.85); border: 1px solid #13475E; border-radius: 6px; padding: 6px;"
        )
        pix = QPixmap.fromImage(image)
        if not pix.isNull():
            scaled = pix.scaled(
                680,
                380,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._img_label.setPixmap(scaled)
        root.addWidget(self._img_label, 1)

        title_lbl = QLabel(metadata.title or "Visual Reference", self)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; font-size: 13px; font-weight: 700; background: transparent;"
        )
        root.addWidget(title_lbl)

        raw_desc = (metadata.alt_text or "").strip()
        if not raw_desc or raw_desc.lower() == (metadata.title or "").strip().lower():
            src_label = (metadata.source_name or "web source").strip()
            dim_txt = f" ({metadata.width}×{metadata.height})" if metadata.width and metadata.height else ""
            raw_desc = f"{metadata.title or 'Visual reference'} — retrieved from {src_label}{dim_txt}."

        desc_hdr = QLabel("IMAGE DESCRIPTION", self)
        desc_hdr.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 9.5px; font-weight: 700; letter-spacing: 0.8px; background: transparent;"
        )
        root.addWidget(desc_hdr)

        desc_lbl = QLabel(raw_desc, self)
        desc_lbl.setWordWrap(True)
        desc_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        desc_lbl.setStyleSheet(
            "color: #CBEBF2; font-family: 'Segoe UI', sans-serif; font-size: 11.5px; "
            "background-color: rgba(3, 20, 30, 0.72); border: 1px solid rgba(0, 229, 255, 0.25); "
            "border-radius: 5px; padding: 8px 10px;"
        )
        root.addWidget(desc_lbl)

        attr = SourceAttributionWidget(
            source_name=metadata.source_name,
            source_url=metadata.source_url or metadata.url,
            parent=self,
        )
        attr.setVisible(show_attribution)
        root.addWidget(attr)
