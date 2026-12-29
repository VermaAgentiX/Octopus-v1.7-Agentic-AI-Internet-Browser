"""Animated circular J.A.R.V.I.S. holographic HUDs (startup splash & bottom-right voice HUD)."""

from __future__ import annotations

import math
from typing import Callable, Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget


class _BaseCircularHoloHud(QWidget):
    """Shared frameless translucent circular J.A.R.V.I.S. ring & voice-equalizer renderer."""

    def __init__(
        self,
        *,
        size: int = 420,
        title: str = "OCTOPUS // J.A.R.V.I.S. CORE",
        subtitle: str = "OCTOPUS CORE",
        initial_status: str = "INITIALIZING CORE",
        initial_caption: str = "",
        show_caption: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._size = int(size)
        self._scale = self._size / 420.0
        self._phase = 0.0
        self._speaking = False
        self._energy = 0.22
        self._status_text = initial_status
        self._subtitle_text = subtitle
        self._caption_text = initial_caption
        self._show_caption = show_caption

        self.setWindowTitle(title)
        self.setFixedSize(self._size, self._size)

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)

    def _start_anim(self) -> None:
        if not self._anim_timer.isActive():
            self._anim_timer.start(30)

    def _stop_anim(self) -> None:
        if self._anim_timer.isActive():
            self._anim_timer.stop()

    def _tick(self) -> None:
        self._phase += 0.095 if self._speaking else 0.045
        target_energy = 1.0 if self._speaking else 0.24
        self._energy += (target_energy - self._energy) * 0.18
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        s = self._scale
        cx = self.width() / 2.0
        cy = self.height() / 2.0

        # Radial holographic aura
        aura_r = 195.0 * s
        grad = QRadialGradient(cx, cy, aura_r)
        grad.setColorAt(0.0, QColor(0, 229, 255, int(74 * self._energy + 22)))
        grad.setColorAt(0.55, QColor(3, 20, 32, 185))
        grad.setColorAt(0.85, QColor(0, 229, 255, 22))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QRectF(cx - aura_r, cy - aura_r, aura_r * 2.0, aura_r * 2.0))

        # Outer rotating degree ticks
        deg_offset = (self._phase * 18.0) % 360.0
        tick_count = 48 if self._size >= 260 else 32
        tick_step = 360.0 / tick_count
        for i in range(tick_count):
            ang = math.radians(i * tick_step + deg_offset)
            major = i % 4 == 0
            r1 = (162.0 if major else 168.0) * s
            r2 = 176.0 * s
            alpha = 185 if major else 65
            painter.setPen(
                QPen(
                    QColor(0, 229, 255, alpha),
                    max(1.0, (1.6 if major else 1.0) * s),
                )
            )
            painter.drawLine(
                int(cx + math.cos(ang) * r1),
                int(cy + math.sin(ang) * r1),
                int(cx + math.cos(ang) * r2),
                int(cy + math.sin(ang) * r2),
            )

        # Concentric segmented holographic rings
        self._draw_arc_ring(
            painter, cx, cy, 150.0 * s, self._phase * 28.0, [75, 55, 90],
            QColor(0, 229, 255, 170), max(1.2, 2.0 * s),
        )
        self._draw_arc_ring(
            painter, cx, cy, 134.0 * s, -self._phase * 42.0, [110, 80, 65],
            QColor(0, 255, 209, 195), max(1.3, 2.2 * s),
        )
        self._draw_arc_ring(
            painter, cx, cy, 118.0 * s, self._phase * 64.0, [60, 45, 70, 50],
            QColor(255, 157, 53, 175), max(1.1, 1.8 * s),
        )

        # Radial voice-reactive equalizer bars
        num_bars = 36 if self._size >= 260 else 28
        base_r = 80.0 * s
        for i in range(num_bars):
            ang = (2.0 * math.pi * i) / num_bars
            wave = (
                0.5
                + 0.32 * math.sin(self._phase * 4.2 + i * 0.65)
                + 0.18 * math.cos(self._phase * 6.7 - i * 1.1)
            )
            bar_len = (5.0 + (26.0 * wave * self._energy)) * s
            r_in = base_r
            r_out = base_r + bar_len
            color = QColor(0, 255, 209, 225) if i % 3 == 0 else QColor(0, 229, 255, 195)
            if self._speaking and wave > 0.72:
                color = QColor(255, 157, 53, 225)
            painter.setPen(
                QPen(color, max(1.4, 2.6 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            painter.drawLine(
                int(cx + math.cos(ang) * r_in),
                int(cy + math.sin(ang) * r_in),
                int(cx + math.cos(ang) * r_out),
                int(cy + math.sin(ang) * r_out),
            )

        # Central core circle
        core_r = (72.0 + (3.0 * math.sin(self._phase * 3.0) * self._energy)) * s
        painter.setPen(QPen(QColor(0, 229, 255, 220), max(1.3, 2.0 * s)))
        painter.setBrush(QColor(3, 18, 28, 228))
        painter.drawEllipse(QRectF(cx - core_r, cy - core_r, core_r * 2.0, core_r * 2.0))

        # Core text scaled cleanly
        status_pt = max(6, int(round(8 * max(0.75, s))))
        title_pt = max(8, int(round(16 * max(0.58, s))))
        sub_pt = max(6, int(round(8 * max(0.72, s))))

        painter.setPen(QColor("#00FFD1"))
        painter.setFont(QFont("Cascadia Mono", status_pt, QFont.Weight.Bold))
        painter.drawText(
            QRectF(cx - 66 * s, cy - 42 * s, 132 * s, 20 * s),
            Qt.AlignmentFlag.AlignCenter,
            self._status_text[:24],
        )

        painter.setPen(QColor("#E8FCFF"))
        painter.setFont(QFont("Segoe UI", title_pt, QFont.Weight.Bold))
        painter.drawText(
            QRectF(cx - 68 * s, cy - 16 * s, 136 * s, 32 * s),
            Qt.AlignmentFlag.AlignCenter,
            "J.A.R.V.I.S.",
        )

        painter.setPen(QColor("#FF9D35"))
        painter.setFont(QFont("Cascadia Mono", sub_pt, QFont.Weight.Bold))
        painter.drawText(
            QRectF(cx - 66 * s, cy + 18 * s, 132 * s, 20 * s),
            Qt.AlignmentFlag.AlignCenter,
            self._subtitle_text[:20],
        )

        if self._show_caption and self._caption_text:
            painter.setPen(QColor("#83BFCB"))
            painter.setFont(QFont("Cascadia Mono", max(7, int(round(8 * s)))))
            painter.drawText(
                QRectF(20, self.height() - 28, self.width() - 40, 22),
                Qt.AlignmentFlag.AlignCenter,
                self._caption_text,
            )

    @staticmethod
    def _draw_arc_ring(
        painter: QPainter,
        cx: float,
        cy: float,
        radius: float,
        angle_deg: float,
        spans: list[int],
        color: QColor,
        width: float,
    ) -> None:
        rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)
        painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cur = angle_deg
        step = 360.0 / max(1, len(spans))
        for span in spans:
            painter.drawArc(rect, int(cur * 16), int(span * 16))
            cur += step


class JarvisStartupHud(_BaseCircularHoloHud):
    """Frameless circular holographic AI core shown during Octopus startup."""

    finished = Signal()

    def __init__(
        self,
        *,
        min_duration_ms: int = 2400,
        max_duration_ms: int = 6500,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            size=420,
            title="OCTOPUS // J.A.R.V.I.S. CORE",
            subtitle="OCTOPUS CORE",
            initial_status="INITIALIZING CORE",
            initial_caption="CONNECTING NEURAL & HOLOGRAPHIC SUBSYSTEMS",
            show_caption=True,
            parent=parent,
        )
        self._min_elapsed = False
        self._speech_seen = False
        self._closing = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._center_on_screen()
        self._start_anim()

        self._min_timer = QTimer(self)
        self._min_timer.setSingleShot(True)
        self._min_timer.timeout.connect(self._on_min_elapsed)
        self._min_timer.start(max(400, int(min_duration_ms)))

        self._max_timer = QTimer(self)
        self._max_timer.setSingleShot(True)
        self._max_timer.timeout.connect(self.finish)
        self._max_timer.start(max(1200, int(max_duration_ms)))

        self.setWindowOpacity(0.0)
        self._fade_anim.setDuration(260)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.start()

    def _center_on_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = avail.x() + (avail.width() - self._size) // 2
        y = avail.y() + (avail.height() - self._size) // 2 - 20
        self.move(x, y)

    def set_speaking(self, speaking: bool, caption: str = "") -> None:
        """React to VoiceController speaking_state_changed signal."""
        self._speaking = bool(speaking)
        if speaking:
            self._speech_seen = True
            self._status_text = "J.A.R.V.I.S. // VOICE ACTIVE"
            if caption:
                self._caption_text = caption.strip()[:54]
        else:
            self._status_text = "SYSTEMS ONLINE"
            if self._speech_seen and self._min_elapsed:
                QTimer.singleShot(350, self.finish)

    def _on_min_elapsed(self) -> None:
        self._min_elapsed = True
        if not self._speaking:
            QTimer.singleShot(450 if not self._speech_seen else 250, self.finish)

    def finish(self) -> None:
        """Fade out and close the startup HUD, emitting `finished`."""
        if self._closing:
            return
        self._closing = True
        self._stop_anim()
        self._min_timer.stop()
        self._max_timer.stop()

        self._fade_anim.stop()
        self._fade_anim.setDuration(240)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self._complete_close)
        self._fade_anim.start()

    def _complete_close(self) -> None:
        self.finished.emit()
        self.close()

    def mousePressEvent(self, event) -> None:
        self.finish()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.finish()
            return
        super().keyPressEvent(event)


class JarvisVoiceHud(_BaseCircularHoloHud):
    """Compact bottom-right circular HUD that animates whenever J.A.R.V.I.S. speaks."""

    def __init__(
        self,
        *,
        size: int = 176,
        hide_grace_ms: int = 450,
        on_stop_requested: Optional[Callable[[], None]] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            size=size,
            title="OCTOPUS // J.A.R.V.I.S. VOICE",
            subtitle="VOICE ACTIVE",
            initial_status="SPEAKING",
            initial_caption="",
            show_caption=False,
            parent=parent,
        )
        self._hide_grace_ms = max(0, int(hide_grace_ms))
        self._on_stop_requested = on_stop_requested
        self._suppressed = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setToolTip("J.A.R.V.I.S. Speaking — Click to stop")

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out_and_hide)
        self._fade_anim.finished.connect(self._on_fade_finished)
        self._fading_out = False

        self._position_bottom_right()

    def set_suppressed(self, suppressed: bool) -> None:
        """Suppress popup while the startup splash is active."""
        self._suppressed = bool(suppressed)
        if not self._suppressed and self._speaking:
            self._reveal()

    def _position_bottom_right(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.move(1720, 840)
            return
        avail = screen.availableGeometry()
        x = avail.x() + avail.width() - self._size - 20
        y = avail.y() + avail.height() - self._size - 20
        self.move(x, y)

    def on_speaking_state_changed(self, speaking: bool, _text: str = "") -> None:
        """Show & animate in bottom-right while speaking; fade out & hide when done."""
        self._speaking = bool(speaking)
        if speaking:
            self._hide_timer.stop()
            self._status_text = "SPEAKING"
            self._subtitle_text = "VOICE ACTIVE"
            if not self._suppressed:
                self._reveal()
        else:
            self._status_text = "STANDBY"
            if self.isVisible():
                if self._hide_grace_ms == 0:
                    self._fade_out_and_hide()
                else:
                    self._hide_timer.start(self._hide_grace_ms)

    def _reveal(self) -> None:
        self._fading_out = False
        self._position_bottom_right()
        self._start_anim()
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self._fade_anim.stop()
        self._fade_anim.setDuration(180)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.start()

    def _fade_out_and_hide(self) -> None:
        if self._speaking or not self.isVisible():
            return
        self._fading_out = True
        self._fade_anim.stop()
        self._fade_anim.setDuration(220)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        if self._fading_out and not self._speaking:
            self._fading_out = False
            self._stop_anim()
            self.hide()

    def mousePressEvent(self, event) -> None:
        if self._on_stop_requested is not None:
            self._on_stop_requested()
        self._speaking = False
        self._fade_out_and_hide()
        super().mousePressEvent(event)
