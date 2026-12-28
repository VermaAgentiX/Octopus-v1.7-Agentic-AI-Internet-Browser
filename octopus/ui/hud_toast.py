"""Floating translucent J.A.R.V.I.S.-style holographic notification banner."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


_LEVEL_COLORS = {
    "info": "#00E5FF",
    "success": "#00FF91",
    "warning": "#FFB547",
    "error": "#FF5263",
}


class HolographicToast(QWidget):
    """Frameless translucent HUD notification toast with cyan/amber corner brackets."""

    def __init__(
        self,
        title: str,
        message: str,
        level: str = "info",
        duration_ms: int = 4500,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._accent = _LEVEL_COLORS.get(level, "#00E5FF")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setFixedWidth(380)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 14, 12)
        root.setSpacing(4)

        top = QHBoxLayout()
        tag = QLabel(f"● {title.upper()}", self)
        tag.setStyleSheet(
            f"color: {self._accent}; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: 700; letter-spacing: 1px; background: transparent;"
        )
        top.addWidget(tag, 1)

        close_btn = QPushButton("×", self)
        close_btn.setFixedSize(20, 20)
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #83BFCB; border: none; font-size: 14px; font-weight: 700; }"
            "QPushButton:hover { color: #00E5FF; }"
        )
        close_btn.clicked.connect(self._fade_out)
        top.addWidget(close_btn)
        root.addLayout(top)

        body = QLabel(message, self)
        body.setWordWrap(True)
        body.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; font-size: 12px; background: transparent;"
        )
        root.addWidget(body)

        self.adjustSize()
        self._position_top_right()

        self.setWindowOpacity(0.0)
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(200)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(0.95)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.start()

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self._timer.start(max(1000, duration_ms))

    def _position_top_right(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.move(1480, 48)
            return
        avail = screen.availableGeometry()
        x = avail.x() + avail.width() - self.width() - 20
        y = avail.y() + 20
        self.move(x, y)

    def _fade_out(self) -> None:
        self._fade_anim.stop()
        self._fade_anim.setDuration(180)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self.close)
        self._fade_anim.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(2, 2, -2, -2)
        painter.fillRect(rect, QColor(5, 20, 30, 220))
        painter.setPen(QPen(QColor(0, 229, 255, 130), 1.0))
        painter.drawRoundedRect(rect, 6, 6)

        # Corner brackets
        painter.setPen(QPen(QColor(self._accent), 2.0))
        c = 12
        x1, y1, x2, y2 = rect.left(), rect.top(), rect.right(), rect.bottom()
        painter.drawLine(x1, y1, x1 + c, y1)
        painter.drawLine(x1, y1, x1, y1 + c)
        painter.drawLine(x2, y1, x2 - c, y1)
        painter.drawLine(x2, y1, x2, y1 + c)
        painter.drawLine(x1, y2, x1 + c, y2)
        painter.drawLine(x1, y2, x1, y2 - c)
        painter.drawLine(x2, y2, x2 - c, y2)
        painter.drawLine(x2, y2, x2, y2 - c)
