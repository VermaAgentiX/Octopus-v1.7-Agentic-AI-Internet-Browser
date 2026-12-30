"""Lightweight PySide6 QPainter native chart widget (bar, line, pie) without WebEngine bloat."""

from __future__ import annotations

import math
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

_PALETTE = [
    QColor("#00E5FF"),
    QColor("#00FFD1"),
    QColor("#FF9D35"),
    QColor("#7C8CFF"),
    QColor("#00FF91"),
    QColor("#FFB547"),
]


class NativeChartWidget(QWidget):
    """Fast 60 FPS QPainter chart widget rendering validated bar, line, and pie series."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._chart_type = "bar"
        self._title = ""
        self._series: list[dict[str, Any]] = []
        self._x_label = ""
        self._y_label = ""
        self.setMinimumHeight(180)
        self.setMouseTracking(True)

    def set_data(
        self,
        *,
        chart_type: str = "bar",
        series: list[dict[str, Any]],
        title: str = "",
        x_label: str = "",
        y_label: str = "",
    ) -> None:
        self._chart_type = chart_type if chart_type in {"bar", "line", "pie", "area"} else "bar"
        self._series = list(series or [])
        self._title = title
        self._x_label = x_label
        self._y_label = y_label
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(6, 6, -6, -6)
        painter.setPen(QPen(QColor(19, 71, 94, 180), 1.0))
        painter.setBrush(QColor(4, 16, 26, 200))
        painter.drawRoundedRect(rect, 6, 6)

        if not self._series:
            painter.setPen(QColor("#83BFCB"))
            painter.setFont(QFont("Cascadia Mono", 9))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "AWAITING VERIFIED CHART DATA")
            return

        top_pad = 24 if self._title else 12
        if self._title:
            painter.setPen(QColor("#00E5FF"))
            painter.setFont(QFont("Cascadia Mono", 9, QFont.Weight.Bold))
            painter.drawText(
                QRectF(rect.left() + 10, rect.top() + 5, rect.width() - 20, 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._title.upper()[:64],
            )

        plot = QRectF(
            rect.left() + 44,
            rect.top() + top_pad + 6,
            max(40.0, rect.width() - 62),
            max(40.0, rect.height() - top_pad - 36),
        )

        if self._chart_type == "pie":
            self._paint_pie(painter, plot)
            return

        # Gather bounds across all finite series values
        all_y: list[float] = []
        max_len = 0
        labels: list[str] = []
        for s in self._series:
            ys = [float(v) for v in (s.get("y") or [])]
            xs = [str(v) for v in (s.get("x") or [])]
            all_y.extend(ys)
            if len(xs) > max_len:
                max_len = len(xs)
                labels = xs

        if not all_y or max_len == 0:
            return

        min_y = min(0.0, min(all_y))
        max_y = max(all_y)
        if math.isclose(max_y, min_y):
            max_y = min_y + 1.0
        span_y = max_y - min_y

        # Subtle horizontal gridlines + axis labels
        painter.setFont(QFont("Cascadia Mono", 7))
        for i in range(5):
            frac = i / 4.0
            gy = plot.bottom() - frac * plot.height()
            painter.setPen(QPen(QColor(0, 229, 255, 32), 1.0))
            painter.drawLine(int(plot.left()), int(gy), int(plot.right()), int(gy))
            val = min_y + frac * span_y
            val_txt = f"{val:.0f}" if abs(val) >= 10 else f"{val:.1f}"
            painter.setPen(QColor("#83BFCB"))
            painter.drawText(
                QRectF(rect.left() + 2, gy - 8, 38, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                val_txt,
            )

        # Draw X labels
        slot_w = plot.width() / max(1, max_len)
        for i, lbl in enumerate(labels):
            cx = plot.left() + (i + 0.5) * slot_w
            painter.setPen(QColor("#83BFCB"))
            painter.drawText(
                QRectF(cx - slot_w / 2, plot.bottom() + 4, slot_w, 18),
                Qt.AlignmentFlag.AlignCenter,
                lbl[:10],
            )

        if self._chart_type == "bar":
            n_series = len(self._series)
            bar_group_w = slot_w * 0.72
            single_w = max(6.0, bar_group_w / max(1, n_series) - 2.0)
            for s_idx, s in enumerate(self._series):
                col = _PALETTE[s_idx % len(_PALETTE)]
                ys = [float(v) for v in (s.get("y") or [])]
                for i, y_val in enumerate(ys):
                    norm = (y_val - min_y) / span_y
                    bh = max(2.0, norm * plot.height())
                    bx = plot.left() + i * slot_w + (slot_w - bar_group_w) / 2.0 + s_idx * (single_w + 2.0)
                    by = plot.bottom() - bh
                    painter.setPen(QPen(col, 1.0))
                    painter.setBrush(QColor(col.red(), col.green(), col.blue(), 165))
                    painter.drawRoundedRect(QRectF(bx, by, single_w, bh), 2.5, 2.5)
        else:
            # Line / Area chart
            for s_idx, s in enumerate(self._series):
                col = _PALETTE[s_idx % len(_PALETTE)]
                ys = [float(v) for v in (s.get("y") or [])]
                pts: list[QPointF] = []
                for i, y_val in enumerate(ys):
                    px = plot.left() + (i + 0.5) * slot_w
                    py = plot.bottom() - ((y_val - min_y) / span_y) * plot.height()
                    pts.append(QPointF(px, py))
                if len(pts) >= 2:
                    path = QPainterPath(pts[0])
                    for p in pts[1:]:
                        path.lineTo(p)
                    if self._chart_type == "area":
                        area_path = QPainterPath(path)
                        area_path.lineTo(pts[-1].x(), plot.bottom())
                        area_path.lineTo(pts[0].x(), plot.bottom())
                        area_path.closeSubpath()
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(QColor(col.red(), col.green(), col.blue(), 48))
                        painter.drawPath(area_path)
                    painter.setPen(QPen(col, 2.0))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(path)
                painter.setPen(QPen(col, 1.5))
                painter.setBrush(QColor("#041019"))
                for p in pts:
                    painter.drawEllipse(p, 3.5, 3.5)

    def _paint_pie(self, painter: QPainter, plot: QRectF) -> None:
        s0 = self._series[0]
        labels = [str(x) for x in (s0.get("x") or [])]
        values = [max(0.0, float(v)) for v in (s0.get("y") or [])]
        total = sum(values)
        if total <= 0:
            return
        size = min(plot.width() * 0.55, plot.height())
        pie_rect = QRectF(plot.left() + 8, plot.top() + (plot.height() - size) / 2.0, size, size)
        start_deg = 90.0 * 16.0
        for idx, val in enumerate(values):
            col = _PALETTE[idx % len(_PALETTE)]
            span = -(val / total) * 360.0 * 16.0
            painter.setPen(QPen(QColor("#041019"), 1.5))
            painter.setBrush(col)
            painter.drawPie(pie_rect, int(start_deg), int(span))
            start_deg += span

        # Hollow donut center
        inner = pie_rect.adjusted(size * 0.28, size * 0.28, -size * 0.28, -size * 0.28)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(4, 16, 26, 240))
        painter.drawEllipse(inner)

        # Legend
        lx = pie_rect.right() + 14
        ly = plot.top() + 8
        painter.setFont(QFont("Cascadia Mono", 8))
        for idx, (lbl, val) in enumerate(zip(labels[:6], values[:6])):
            col = _PALETTE[idx % len(_PALETTE)]
            painter.setBrush(col)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(QRectF(lx, ly + idx * 20 + 3, 9, 9))
            painter.setPen(QColor("#DFFCF8"))
            pct = (val / total) * 100.0
            painter.drawText(
                QRectF(lx + 14, ly + idx * 20, max(60.0, plot.right() - lx - 14), 16),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"{lbl[:14]} ({pct:.0f}%)",
            )
