"""Compact J.A.R.V.I.S. KPI / Metric Card widget."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class MetricCardWidget(QFrame):
    """Displays a single numeric or status KPI with delta and trend color."""

    def __init__(
        self,
        label: str,
        value: str | int | float,
        *,
        delta: str | None = None,
        trend: str | None = None,
        accent: str = "#00E5FF",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._accent = accent
        self.setStyleSheet(
            f"MetricCardWidget {{ background-color: rgba(7, 22, 34, 215); "
            f"border: 1px solid #13475E; border-top: 2px solid {accent}; border-radius: 6px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(2)

        top = QHBoxLayout()
        self._lbl_name = QLabel(label.upper(), self)
        self._lbl_name.setStyleSheet(
            f"color: {accent}; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 9px; font-weight: 700; letter-spacing: 0.8px; background: transparent;"
        )
        top.addWidget(self._lbl_name, 1)
        lay.addLayout(top)

        self._lbl_val = QLabel(str(value), self)
        self._lbl_val.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; "
            "font-size: 16px; font-weight: 700; background: transparent;"
        )
        lay.addWidget(self._lbl_val)

        self._lbl_delta = QLabel("", self)
        self._lbl_delta.setAlignment(Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(self._lbl_delta)
        self.update_value(value, delta=delta, trend=trend)

    def update_value(
        self,
        value: str | int | float,
        *,
        delta: str | None = None,
        trend: str | None = None,
    ) -> None:
        self._lbl_val.setText(str(value))
        if delta:
            t = (trend or "neutral").lower()
            col = "#00FF91" if t == "up" else "#FF5263" if t == "down" else "#83BFCB"
            glyph = "▲ " if t == "up" else "▼ " if t == "down" else "◆ "
            self._lbl_delta.setText(f"{glyph}{delta}")
            self._lbl_delta.setStyleSheet(
                f"color: {col}; font-family: 'Cascadia Mono', Consolas, monospace; "
                "font-size: 9.5px; background: transparent;"
            )
            self._lbl_delta.show()
        else:
            self._lbl_delta.hide()
