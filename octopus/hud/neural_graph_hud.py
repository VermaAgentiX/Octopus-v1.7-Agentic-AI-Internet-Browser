"""HUD 4 — Interactive Agent Neural Graph HUD (real orchestration & context topology)."""

from __future__ import annotations

import math
import os
from typing import Any, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen, QPolygonF, QWheelEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.hud.base_hud import BaseHoloHud


class _NeuralGraphCanvas(QWidget):
    """GPU-light interactive node-edge canvas with pan, zoom, node selection, and edge pulse."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._nodes: list[dict[str, Any]] = []
        self._edges: list[dict[str, Any]] = []
        self._positions: dict[str, QPointF] = {}
        self._selected_id: Optional[str] = None
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._drag_start: Optional[QPointF] = None
        self._drag_pan_start: Optional[QPointF] = None
        self._pulse_phase = 0.0
        self._on_node_selected = None
        self.setMinimumHeight(250)
        self.setMouseTracking(True)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(70)
        self._pulse_timer.timeout.connect(self._tick)

    def _tick(self) -> None:
        if self.isVisible() and any(n.get("status") == "running" for n in self._nodes):
            self._pulse_phase = (self._pulse_phase + 0.14) % (math.pi * 2)
            self.update()
        elif not any(n.get("status") == "running" for n in self._nodes):
            self._pulse_timer.stop()

    def set_graph(self, nodes: list[dict[str, Any]], edges: list[dict[str, Any]], on_select=None) -> None:
        self._nodes = list(nodes or [])
        self._edges = list(edges or [])
        self._on_node_selected = on_select
        self._compute_layout()
        if (
            any(n.get("status") == "running" for n in self._nodes)
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and not self._pulse_timer.isActive()
        ):
            self._pulse_timer.start()
        self.update()

    def fit_to_view(self) -> None:
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self.update()

    def _compute_layout(self) -> None:
        """Compute clean hierarchical orchestration positions for the agent neural graph."""
        self._positions.clear()
        layer_y = {
            "request": 36.0,
            "intent": 100.0,
            "plan": 164.0,
            "context": 236.0,
            "tools": 236.0,
            "context_item": 304.0,
            "tool_item": 304.0,
            "findings": 374.0,
            "output": 440.0,
        }
        w = max(480.0, float(self.width() or 560))
        cx = w / 2.0

        ctx_items = [n for n in self._nodes if n.get("kind") == "context_item"]
        tool_items = [n for n in self._nodes if n.get("kind") == "tool_item"]

        for n in self._nodes:
            nid = str(n.get("id") or "")
            kind = str(n.get("kind") or "")
            y = layer_y.get(kind, 240.0)
            if kind in {"request", "intent", "plan", "findings", "output"}:
                x = cx
            elif kind == "context":
                x = cx - 135.0
            elif kind == "tools":
                x = cx + 135.0
            elif kind == "context_item":
                idx = ctx_items.index(n)
                spread = max(1, len(ctx_items) - 1)
                x = (cx - 170.0) + (idx - spread / 2.0) * 95.0
            elif kind == "tool_item":
                idx = tool_items.index(n)
                spread = max(1, len(tool_items) - 1)
                x = (cx + 170.0) + (idx - spread / 2.0) * 95.0
            else:
                x = cx
            self._positions[nid] = QPointF(x, y)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._nodes:
            self._compute_layout()

    @staticmethod
    def _status_color(status: str) -> QColor:
        s = (status or "pending").lower()
        if s == "completed":
            return QColor("#00FF91")
        if s == "running":
            return QColor("#00E5FF")
        if s == "failed":
            return QColor("#FF5263")
        return QColor("#FFB547")

    def _to_screen(self, pt: QPointF) -> QPointF:
        cx, cy = self.width() / 2.0, self.height() / 2.0
        return QPointF(
            cx + (pt.x() - cx) * self._zoom + self._pan.x(),
            cy + (pt.y() - cy) * self._zoom + self._pan.y(),
        )

    def _hit_test_node(self, pos: QPointF) -> Optional[dict[str, Any]]:
        for n in self._nodes:
            nid = str(n.get("id") or "")
            p = self._positions.get(nid)
            if p is None:
                continue
            sp = self._to_screen(p)
            hw = 64.0 * self._zoom
            hh = 17.0 * self._zoom
            if abs(pos.x() - sp.x()) <= hw and abs(pos.y() - sp.y()) <= hh:
                return n
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            hit = self._hit_test_node(pos)
            if hit is not None:
                self._selected_id = str(hit.get("id"))
                if self._on_node_selected:
                    self._on_node_selected(hit)
                self.update()
                event.accept()
                return
            self._drag_start = pos
            self._drag_pan_start = QPointF(self._pan)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is not None and self._drag_pan_start is not None:
            delta = event.position() - self._drag_start
            self._pan = self._drag_pan_start + delta
            self.update()
            event.accept()
            return
        hit = self._hit_test_node(event.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.OpenHandCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_start = None
        self._drag_pan_start = None
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta != 0:
            factor = 1.1 if delta > 0 else 0.91
            self._zoom = max(0.45, min(2.2, self._zoom * factor))
            self.update()
            event.accept()
            return
        super().wheelEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect()
        painter.fillRect(r, QColor(4, 14, 22, 215))

        # Subtle blueprint grid
        painter.setPen(QPen(QColor(0, 229, 255, 16), 1.0))
        for gx in range(24, r.width(), 28):
            painter.drawLine(gx, 0, gx, r.height())
        for gy in range(24, r.height(), 28):
            painter.drawLine(0, gy, r.width(), gy)

        if not self._nodes:
            painter.setPen(QColor("#83BFCB"))
            painter.setFont(QFont("Cascadia Mono", 9))
            painter.drawText(r, Qt.AlignmentFlag.AlignCenter, "Awaiting live agent execution graph...")
            return

        # Connected edges for selected highlight
        highlight_edges = set()
        if self._selected_id:
            for e in self._edges:
                if e.get("source") == self._selected_id or e.get("target") == self._selected_id:
                    highlight_edges.add((e.get("source"), e.get("target")))

        # Draw directional edges
        for e in self._edges:
            s_pt = self._positions.get(str(e.get("source")))
            t_pt = self._positions.get(str(e.get("target")))
            if s_pt is None or t_pt is None:
                continue
            p1 = self._to_screen(s_pt)
            p2 = self._to_screen(t_pt)
            is_hi = (e.get("source"), e.get("target")) in highlight_edges
            col = QColor("#00FFD1") if is_hi else QColor(0, 229, 255, 115)
            painter.setPen(QPen(col, 1.8 if is_hi else 1.1))
            painter.drawLine(p1, p2)

            # Arrowhead
            ang = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
            tip = QPointF(p2.x() - math.cos(ang) * 18 * self._zoom, p2.y() - math.sin(ang) * 18 * self._zoom)
            left = QPointF(tip.x() - math.cos(ang - 0.45) * 6, tip.y() - math.sin(ang - 0.45) * 6)
            right = QPointF(tip.x() - math.cos(ang + 0.45) * 6, tip.y() - math.sin(ang + 0.45) * 6)
            painter.setBrush(col)
            painter.drawPolygon(QPolygonF([tip, left, right]))

        # Draw nodes
        for n in self._nodes:
            nid = str(n.get("id") or "")
            p = self._positions.get(nid)
            if p is None:
                continue
            sp = self._to_screen(p)
            col = self._status_color(str(n.get("status") or "pending"))
            is_sel = nid == self._selected_id
            is_run = str(n.get("status")) == "running"
            hw = 62.0 * self._zoom
            hh = 16.0 * self._zoom
            rect = QRectF(sp.x() - hw, sp.y() - hh, hw * 2, hh * 2)

            if is_run:
                glow_alpha = int(50 + 40 * math.sin(self._pulse_phase))
                painter.setPen(QPen(QColor(col.red(), col.green(), col.blue(), glow_alpha), 4.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 7, 7)

            painter.setPen(QPen(QColor("#FFFFFF") if is_sel else col, 2.0 if is_sel else 1.4))
            painter.setBrush(QColor(8, 28, 42, 240) if is_sel else QColor(5, 19, 30, 230))
            painter.drawRoundedRect(rect, 6, 6)

            painter.setPen(QColor("#E8FCFF"))
            painter.setFont(QFont("Cascadia Mono", max(7, int(8 * self._zoom)), QFont.Weight.Bold))
            painter.drawText(rect.adjusted(4, 0, -4, 0), Qt.AlignmentFlag.AlignCenter, str(n.get("label") or "")[:20])


class AgentNeuralGraphHud(BaseHoloHud):
    """Interactive Agent Orchestration Graph HUD with debounced updates and node inspection."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-neural-graph",
        title: str = "AGENT NEURAL GRAPH",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="neural_graph",
            title=title,
            accent_color="#7C8CFF",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(620, 560)
        self._pending_graph: Optional[dict[str, Any]] = None

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self._lbl_stats = QLabel("NODES: 0  ·  EDGES: 0", self._body_host)
        self._lbl_stats.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; background: transparent;"
        )
        bar.addWidget(self._lbl_stats, 1)

        btn_fit = QPushButton("FIT VIEW", self._body_host)
        btn_fit.setStyleSheet(
            "QPushButton { background: rgba(11, 30, 46, 210); color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; }"
        )
        bar.addWidget(btn_fit)
        self._body_layout.addLayout(bar)

        self._canvas = _NeuralGraphCanvas(self._body_host)
        btn_fit.clicked.connect(self._canvas.fit_to_view)
        self._body_layout.addWidget(self._canvas, 1)

        self._lbl_inspector = QLabel("Click any node to inspect state & relationships.", self._body_host)
        self._lbl_inspector.setWordWrap(True)
        self._lbl_inspector.setStyleSheet(
            "color: #DFFCF8; background: rgba(6, 18, 28, 220); border: 1px solid #13475E; "
            "border-left: 3px solid #7C8CFF; border-radius: 5px; padding: 7px 10px; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px;"
        )
        self._body_layout.addWidget(self._lbl_inspector)

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(80)
        self._debounce_timer.timeout.connect(self._flush_graph)

    def update_graph(self, graph: dict[str, Any], *, immediate: bool = False) -> None:
        if not graph:
            return
        self.request_id = str(graph.get("task_id") or self.request_id)
        self._pending_graph = graph
        if immediate or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self._flush_graph()
        else:
            self._debounce_timer.start()

    def _flush_graph(self) -> None:
        graph = self._pending_graph
        if not graph:
            return
        nodes = list(graph.get("nodes") or [])
        edges = list(graph.get("edges") or [])
        self._canvas.set_graph(nodes, edges, on_select=self._on_node_selected)
        self._lbl_stats.setText(f"NODES: {len(nodes)}  ·  EDGES: {len(edges)}")
        self.set_status(f"{len(nodes)} NODES", "#00FFD1")
        self.set_copy_text("\n".join(f"{n.get('label')}: {n.get('status')}" for n in nodes))

    def _on_node_selected(self, node: dict[str, Any]) -> None:
        lbl = str(node.get("label") or "")
        st = str(node.get("status") or "").upper()
        det = str(node.get("detail") or "No extra details.")
        self._lbl_inspector.setText(f"◈ {lbl} [{st}]\n{det}")
