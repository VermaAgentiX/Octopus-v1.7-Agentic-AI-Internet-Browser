"""Vector-drawn holographic J.A.R.V.I.S. icons for Octopus UI controls."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def make_hud_icon(kind: str, color: str = "#22D3EE", size: int = 18) -> QIcon:
    """Render a crisp, DPI-clean vector HUD icon onto a QIcon."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = (size * 2) / 24.0
    painter.scale(s, s)

    c = QColor(color)
    pen = QPen(c, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "spark":
        path = QPainterPath()
        path.moveTo(12, 2.5)
        path.quadTo(13.2, 10.8, 21.5, 12)
        path.quadTo(13.2, 13.2, 12, 21.5)
        path.quadTo(10.8, 13.2, 2.5, 12)
        path.quadTo(10.8, 10.8, 12, 2.5)
        painter.setBrush(QColor(c.red(), c.green(), c.blue(), 55))
        painter.drawPath(path)
    elif kind == "mic":
        painter.drawRoundedRect(QRectF(8.5, 3, 7, 11), 3.5, 3.5)
        painter.drawArc(QRectF(5.5, 7.5, 13, 10), 180 * 16, 180 * 16)
        painter.drawLine(QPointF(12, 17.5), QPointF(12, 21))
        painter.drawLine(QPointF(8.5, 21), QPointF(15.5, 21))
    elif kind == "globe":
        painter.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        painter.drawEllipse(QRectF(8.2, 3.5, 7.6, 17))
        painter.drawLine(QPointF(3.8, 12), QPointF(20.2, 12))
    elif kind == "compass":
        painter.drawEllipse(QRectF(4, 4, 14, 14))
        painter.drawLine(QPointF(16.2, 16.2), QPointF(20.8, 20.8))
        painter.drawLine(QPointF(11, 7.8), QPointF(11, 14.2))
        painter.drawLine(QPointF(7.8, 11), QPointF(14.2, 11))
    elif kind == "grid":
        painter.drawRoundedRect(QRectF(4, 4, 6.8, 6.8), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(13.2, 4, 6.8, 6.8), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(4, 13.2, 6.8, 6.8), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(13.2, 13.2, 6.8, 6.8), 1.5, 1.5)
    elif kind == "console":
        painter.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2.5, 2.5)
        painter.drawLine(QPointF(7, 9.5), QPointF(10.5, 12.2))
        painter.drawLine(QPointF(7, 14.8), QPointF(10.5, 12.2))
        painter.drawLine(QPointF(12.2, 14.8), QPointF(16.5, 14.8))
    elif kind == "mute":
        poly = QPainterPath()
        poly.moveTo(4, 9.5)
        poly.lineTo(8, 9.5)
        poly.lineTo(13, 5.5)
        poly.lineTo(13, 18.5)
        poly.lineTo(8, 14.5)
        poly.lineTo(4, 14.5)
        poly.closeSubpath()
        painter.drawPath(poly)
        painter.drawLine(QPointF(16, 9), QPointF(20.5, 15))
        painter.drawLine(QPointF(20.5, 9), QPointF(16, 15))
    elif kind == "hide":
        painter.drawArc(QRectF(3, 6, 18, 12), 15 * 16, 150 * 16)
        painter.drawArc(QRectF(3, 6, 18, 12), 195 * 16, 150 * 16)
        painter.drawEllipse(QRectF(9.5, 9.5, 5, 5))
        painter.drawLine(QPointF(4.5, 19.5), QPointF(19.5, 4.5))
    elif kind == "pdf":
        painter.drawRoundedRect(QRectF(5, 3.5, 14, 17), 2, 2)
        painter.drawLine(QPointF(8.5, 9.5), QPointF(15.5, 9.5))
        painter.drawLine(QPointF(8.5, 13.5), QPointF(15.5, 13.5))
        painter.drawLine(QPointF(8.5, 17), QPointF(12.5, 17))
    elif kind == "html":
        painter.drawLine(QPointF(8.5, 7), QPointF(4, 12))
        painter.drawLine(QPointF(4, 12), QPointF(8.5, 17))
        painter.drawLine(QPointF(15.5, 7), QPointF(20, 12))
        painter.drawLine(QPointF(20, 12), QPointF(15.5, 17))
        painter.drawLine(QPointF(13.5, 5.5), QPointF(10.5, 18.5))
    elif kind == "theme":
        painter.drawEllipse(QRectF(5, 5, 14, 14))
        painter.setBrush(c)
        painter.drawPie(QRectF(5, 5, 14, 14), 90 * 16, 180 * 16)
    elif kind == "clear":
        painter.drawLine(QPointF(5, 6.5), QPointF(19, 6.5))
        painter.drawRoundedRect(QRectF(7, 6.5, 10, 13.5), 1.8, 1.8)
        painter.drawLine(QPointF(9.5, 4), QPointF(14.5, 4))
    elif kind == "overview":
        painter.drawRoundedRect(QRectF(3.5, 3.5, 7.5, 9.5), 1.8, 1.8)
        painter.drawRoundedRect(QRectF(13, 3.5, 7.5, 6.5), 1.8, 1.8)
        painter.drawRoundedRect(QRectF(13, 12, 7.5, 8.5), 1.8, 1.8)
        painter.drawRoundedRect(QRectF(3.5, 15, 7.5, 5.5), 1.8, 1.8)
    elif kind == "viz":
        painter.drawRoundedRect(QRectF(3.5, 4.5, 17, 13), 2.2, 2.2)
        painter.drawLine(QPointF(8, 20), QPointF(16, 20))
        painter.drawLine(QPointF(12, 17.5), QPointF(12, 20))
        painter.drawEllipse(QRectF(8.8, 7.8, 6.4, 6.4))
    elif kind == "history":
        painter.drawArc(QRectF(4, 4, 16, 16), 30 * 16, 300 * 16)
        painter.drawLine(QPointF(4, 6), QPointF(4, 10))
        painter.drawLine(QPointF(4, 10), QPointF(8, 10))
        painter.drawLine(QPointF(12, 8), QPointF(12, 12.5))
        painter.drawLine(QPointF(12, 12.5), QPointF(15.2, 14.2))
    elif kind == "agent":
        painter.drawEllipse(QRectF(8.5, 3.5, 7, 7))
        painter.drawEllipse(QRectF(3.5, 13.5, 6.5, 6.5))
        painter.drawEllipse(QRectF(14, 13.5, 6.5, 6.5))
        painter.drawLine(QPointF(10.2, 10), QPointF(7.8, 14))
        painter.drawLine(QPointF(13.8, 10), QPointF(16.2, 14))
        painter.drawLine(QPointF(10, 16.8), QPointF(14, 16.8))
    elif kind == "mcp":
        painter.drawRoundedRect(QRectF(3.5, 7, 6.5, 10), 2, 2)
        painter.drawRoundedRect(QRectF(14, 7, 6.5, 10), 2, 2)
        painter.drawLine(QPointF(10, 10), QPointF(14, 10))
        painter.drawLine(QPointF(10, 14), QPointF(14, 14))
    elif kind == "monitor":
        painter.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2.2, 2.2)
        path = QPainterPath()
        path.moveTo(5.5, 13)
        path.lineTo(9, 13)
        path.lineTo(10.8, 8.5)
        path.lineTo(13.2, 15.5)
        path.lineTo(15, 11.5)
        path.lineTo(18.5, 11.5)
        painter.drawPath(path)
    elif kind == "settings":
        painter.drawLine(QPointF(4, 7), QPointF(20, 7))
        painter.drawLine(QPointF(4, 12), QPointF(20, 12))
        painter.drawLine(QPointF(4, 17), QPointF(20, 17))
        painter.setBrush(c)
        painter.drawEllipse(QRectF(7.5, 5.2, 3.6, 3.6))
        painter.drawEllipse(QRectF(13.5, 10.2, 3.6, 3.6))
        painter.drawEllipse(QRectF(9, 15.2, 3.6, 3.6))
    elif kind == "activity":
        painter.drawRoundedRect(QRectF(4, 4, 16, 16), 2.2, 2.2)
        painter.drawLine(QPointF(7.5, 9), QPointF(16.5, 9))
        painter.drawLine(QPointF(7.5, 12.5), QPointF(14, 12.5))
        painter.drawLine(QPointF(7.5, 16), QPointF(12, 16))
    elif kind == "palette":
        painter.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2.2, 2.2)
        painter.drawLine(QPointF(3.5, 9), QPointF(20.5, 9))
        painter.drawLine(QPointF(7.5, 13), QPointF(14.5, 13))
        painter.drawLine(QPointF(7.5, 16), QPointF(12, 16))
    elif kind == "plus":
        painter.drawLine(QPointF(12, 5), QPointF(12, 19))
        painter.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif kind == "copy":
        painter.drawRoundedRect(QRectF(8, 8, 11.5, 11.5), 1.8, 1.8)
        painter.drawLine(QPointF(6, 15.5), QPointF(5, 15.5))
        painter.drawLine(QPointF(4.5, 15), QPointF(4.5, 5.5))
        painter.drawLine(QPointF(5, 4.5), QPointF(14.5, 4.5))
        painter.drawLine(QPointF(15.5, 5), QPointF(15.5, 6.5))
    elif kind == "refresh":
        painter.drawArc(QRectF(4.5, 4.5, 15, 15), 35 * 16, 285 * 16)
        painter.drawLine(QPointF(16.5, 4.5), QPointF(19.5, 8))
        painter.drawLine(QPointF(19.5, 8), QPointF(15.2, 9))
    elif kind == "stop":
        painter.drawRoundedRect(QRectF(6, 6, 12, 12), 2, 2)
    elif kind == "play":
        poly = QPainterPath()
        poly.moveTo(7.5, 5.5)
        poly.lineTo(18.5, 12)
        poly.lineTo(7.5, 18.5)
        poly.closeSubpath()
        painter.drawPath(poly)

    painter.end()
    return QIcon(pm)
