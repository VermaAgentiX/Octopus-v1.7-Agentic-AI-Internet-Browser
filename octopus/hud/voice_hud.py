"""I. Voice HUD — synchronized voice waveform and application-state indicator."""

from __future__ import annotations

import math
import os
from typing import Literal, Optional

from PySide6.QtCore import QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

VoiceAppState = Literal[
    "IDLE",
    "LISTENING",
    "PROCESSING",
    "AGENT_ACTIVE",
    "TOOL_EXECUTION",
    "RESULT_AVAILABLE",
    "SPEAKING",
    "ERROR",
]

_STATE_COLORS: dict[str, str] = {
    "IDLE": "#83BFCB",
    "LISTENING": "#00FFD1",
    "PROCESSING": "#00E5FF",
    "AGENT_ACTIVE": "#00E5FF",
    "TOOL_EXECUTION": "#FF9D35",
    "RESULT_AVAILABLE": "#00FF91",
    "SPEAKING": "#00FFD1",
    "ERROR": "#FF5263",
}


class _WaveformWidget(QWidget):
    """Animated bars driven strictly by real active voice/listening state."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: VoiceAppState = "IDLE"
        self._phase = 0.0
        self.setFixedHeight(44)
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def set_state(self, state: VoiceAppState) -> None:
        self._state = state
        active = state in {"LISTENING", "PROCESSING", "AGENT_ACTIVE", "TOOL_EXECUTION", "SPEAKING"}
        if active and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._phase += 0.24 if self._state in {"SPEAKING", "LISTENING"} else 0.12
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor(_STATE_COLORS.get(self._state, "#00E5FF"))
        bars = 24
        w = self.width()
        h = self.height()
        bw = max(2.0, (w - 16) / (bars * 1.6))
        gap = (w - 16) / bars
        amp = 1.0 if self._state in {"SPEAKING", "LISTENING"} else 0.45 if self._state in {"PROCESSING", "AGENT_ACTIVE", "TOOL_EXECUTION"} else 0.12

        for i in range(bars):
            val = 0.5 + 0.5 * math.sin(self._phase + i * 0.55)
            bh = max(4.0, (h - 8) * val * amp)
            x = 8 + i * gap
            y = (h - bh) / 2.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(col)
            painter.drawRoundedRect(QRectF(x, y, bw, bh), 1.5, 1.5)


class VoiceHud(QFrame):
    """Compact synchronized Voice & Audio Response HUD panel."""

    stop_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: VoiceAppState = "IDLE"
        self.setWindowTitle("OCTOPUS // VOICE HUD")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(310, 128)
        self.setStyleSheet(
            "VoiceHud { background-color: rgba(4, 16, 26, 236); border: 1px solid #00E5FF; border-radius: 10px; }"
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(4)

        hdr = QHBoxLayout()
        self._lbl_state = QLabel("◈ VOICE // IDLE", self)
        self._lbl_state.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; font-weight: 700; background: transparent;"
        )
        hdr.addWidget(self._lbl_state, 1)

        btn_stop = QPushButton("STOP", self)
        btn_stop.setStyleSheet(
            "QPushButton { background: rgba(255,82,99,0.16); color: #FF5263; border: 1px solid #FF5263; "
            "border-radius: 4px; padding: 1px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; }"
        )
        btn_stop.clicked.connect(self.stop_requested.emit)
        hdr.addWidget(btn_stop)
        lay.addLayout(hdr)

        self._wave = _WaveformWidget(self)
        lay.addWidget(self._wave)

        self._lbl_caption = QLabel("Audio intelligence standby.", self)
        self._lbl_caption.setStyleSheet(
            "color: #DFFCF8; font-family: 'Segoe UI', sans-serif; font-size: 10.5px; background: transparent;"
        )
        lay.addWidget(self._lbl_caption)

    @property
    def state(self) -> VoiceAppState:
        return self._state

    def set_voice_state(self, state: VoiceAppState, caption: str = "") -> None:
        self._state = state
        col = _STATE_COLORS.get(state, "#00E5FF")
        self._lbl_state.setText(f"◈ VOICE // {state}")
        self._lbl_state.setStyleSheet(
            f"color: {col}; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; font-weight: 700; background: transparent;"
        )
        if caption:
            self._lbl_caption.setText(caption[:46])
        self._wave.set_state(state)
