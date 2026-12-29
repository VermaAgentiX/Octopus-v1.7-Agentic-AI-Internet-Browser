"""Native QPainter architecture/flow diagram view parsing Mermaid or nodes/edges."""

from __future__ import annotations

import math
import re
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

_EDGE_RE = re.compile(
    r"^\s*([A-Za-z0-9_-]+)(?:\[([^\]]+)\])?\s*(?:--?>|==?>|-\.->)\s*(?:\|([^|]+)\|)?\s*([A-Za-z0-9_-]+)(?:\[([^\]]+)\])?"
)


def parse_mermaid_graph(mermaid_code: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Extract simple nodes & edges from Mermaid flowchart/graph code for instant native preview."""
    nodes: dict[str, str] = {}
    edges: list[dict[str, str]] = []
    for raw in (mermaid_code or "").splitlines():
        m = _EDGE_RE.match(raw)
        if not m:
            continue
        src, src_lbl, edge_lbl, dst, dst_lbl = m.groups()
        nodes.setdefault(src, src_lbl or src)
        if src_lbl:
            nodes[src] = src_lbl
        nodes.setdefault(dst, dst_lbl or dst)
        if dst_lbl:
            nodes[dst] = dst_lbl
        edges.append({"source": src, "target": dst, "label": (edge_lbl or "").strip()})
    return ([{"id": k, "label": v} for k, v in nodes.items()], edges)


class ArchitectureViewWidget(QWidget):
    """Lightweight QPainter diagram renderer for architecture & process flows."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._nodes: list[dict[str, Any]] = []
        self._edges: list[dict[str, Any]] = []
        self._title = "ARCHITECTURE VIEW"
        self.setMinimumHeight(180)

    def set_graph(
        self,
        *,
        nodes: list[dict[str, Any]] | None = None,
        edges: list[dict[str, Any]] | None = None,
        mermaid_code: str = "",
        title: str = "ARCHITECTURE VIEW",
    ) -> None:
        self._title = title
        if nodes:
            self._nodes = list(nodes)
            self._edges = list(edges or [])
        elif mermaid_code:
            n, e = parse_mermaid_graph(mermaid_code)
            self._nodes = n
            self._edges = e
        else:
            self._nodes = []
            self._edges = []
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(4, 4, -4, -4)
        painter.setPen(QPen(QColor(0, 255, 209, 120), 1.0, Qt.PenStyle.DashLine))
        painter.setBrush(QColor(3, 17, 26, 200))
        painter.drawRoundedRect(rect, 6, 6)

        # Subtle schematic grid
        painter.setPen(QPen(QColor(0, 229, 255, 16), 1.0))
        for gx in range(rect.left() + 28, rect.right(), 28):
            painter.drawLine(gx, rect.top() + 4, gx, rect.bottom() - 4)
        for gy in range(rect.top() + 28, rect.bottom(), 28):
            painter.drawLine(rect.left() + 4, gy, rect.right() - 4, gy)

        painter.setPen(QColor("#00FFD1"))
        painter.setFont(QFont("Cascadia Mono", 8, QFont.Weight.Bold))
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 6, rect.width() - 20, 16),
            Qt.AlignmentFlag.AlignLeft,
            f"◈ {self._title.upper()[:64]}",
        )

        if not self._nodes:
            painter.setPen(QColor("#83BFCB"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "NO ARCHITECTURE NODES")
            return

        # Compute clean layered/grid positions
        n = len(self._nodes)
        cols = min(4, max(2, math.ceil(math.sqrt(n))))
        rows = math.ceil(n / cols)
        area = rect.adjusted(18, 30, -18, -14)
        cell_w = area.width() / max(1, cols)
        cell_h = area.height() / max(1, rows)

        centers: dict[str, QPointF] = {}
        box_rects: dict[str, QRectF] = {}
        bw = min(145.0, cell_w * 0.78)
        bh = min(44.0, cell_h * 0.56)

        for idx, node in enumerate(self._nodes):
            r = idx // cols
            c = idx % cols
            cx = area.left() + (c + 0.5) * cell_w
            cy = area.top() + (r + 0.5) * cell_h
            nid = str(node.get("id") or idx)
            centers[nid] = QPointF(cx, cy)
            box_rects[nid] = QRectF(cx - bw / 2.0, cy - bh / 2.0, bw, bh)

        # Draw edges
        painter.setFont(QFont("Cascadia Mono", 7))
        for edge in self._edges:
            s = centers.get(str(edge.get("source")))
            t = centers.get(str(edge.get("target")))
            if s is None or t is None:
                continue
            painter.setPen(QPen(QColor(0, 255, 209, 175), 1.5))
            painter.drawLine(s, t)
            lbl = str(edge.get("label") or "").strip()
            if lbl:
                mid = QPointF((s.x() + t.x()) / 2.0, (s.y() + t.y()) / 2.0)
                painter.setPen(QColor("#FF9D35"))
                painter.drawText(QRectF(mid.x() - 40, mid.y() - 9, 80, 18), Qt.AlignmentFlag.AlignCenter, lbl[:16])

        # Draw node boxes
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        for idx, node in enumerate(self._nodes):
            nid = str(node.get("id") or idx)
            lbl = str(node.get("label") or nid)
            br = box_rects[nid]
            painter.setPen(QPen(QColor("#00E5FF"), 1.3))
            painter.setBrush(QColor(7, 22, 34, 238))
            painter.drawRoundedRect(br, 5, 5)
            painter.setPen(QColor("#E8FCFF"))
            painter.drawText(br.adjusted(4, 2, -4, -2), Qt.AlignmentFlag.AlignCenter, lbl[:22])
