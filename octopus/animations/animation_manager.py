"""Reusable Qt AnimationManager for smooth, non-blocking HUD and component transitions."""

from __future__ import annotations

import os
from typing import Callable, Optional

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, QTimer
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget


class AnimationManager(QObject):
    """Centralized Qt animation helper honoring low_gpu_mode and offscreen test execution."""

    def __init__(self, *, low_gpu_mode: bool = False, animations_enabled: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.low_gpu_mode = low_gpu_mode
        self.animations_enabled = animations_enabled
        self._active_anims: dict[int, QPropertyAnimation] = {}

    def _should_skip(self) -> bool:
        return (
            not self.animations_enabled
            or self.low_gpu_mode
            or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        )

    def set_preferences(self, *, animations_enabled: bool, low_gpu_mode: bool) -> None:
        self.animations_enabled = bool(animations_enabled)
        self.low_gpu_mode = bool(low_gpu_mode)

    def _stop_existing(self, widget: QWidget) -> None:
        key = id(widget)
        anim = self._active_anims.pop(key, None)
        if anim is not None:
            try:
                anim.stop()
                anim.deleteLater()
            except RuntimeError:
                pass

    def fade_in(self, widget: QWidget, duration_ms: int = 160, *, use_window_opacity: bool = True) -> None:
        if self._should_skip():
            if use_window_opacity and widget.isWindow():
                widget.setWindowOpacity(1.0)
            widget.show()
            return

        self._stop_existing(widget)
        if use_window_opacity and widget.isWindow():
            widget.setWindowOpacity(0.0)
            widget.show()
            anim = QPropertyAnimation(widget, b"windowOpacity", self)
            anim.setDuration(max(50, int(duration_ms)))
            anim.setStartValue(0.0)
            anim.setEndValue(0.97)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._active_anims[id(widget)] = anim
            anim.finished.connect(lambda k=id(widget): self._active_anims.pop(k, None))
            anim.start()
        else:
            eff = widget.graphicsEffect()
            if not isinstance(eff, QGraphicsOpacityEffect):
                eff = QGraphicsOpacityEffect(widget)
                widget.setGraphicsEffect(eff)
            eff.setOpacity(0.0)
            widget.show()
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(max(50, int(duration_ms)))
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._active_anims[id(widget)] = anim
            anim.finished.connect(lambda k=id(widget): self._active_anims.pop(k, None))
            anim.start()

    def fade_out(
        self,
        widget: QWidget,
        duration_ms: int = 140,
        *,
        on_done: Optional[Callable[[], None]] = None,
    ) -> None:
        if self._should_skip() or not widget.isWindow():
            widget.hide()
            if on_done:
                on_done()
            return

        self._stop_existing(widget)
        anim = QPropertyAnimation(widget, b"windowOpacity", self)
        anim.setDuration(max(50, int(duration_ms)))
        anim.setStartValue(widget.windowOpacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._active_anims[id(widget)] = anim

        def _finish() -> None:
            self._active_anims.pop(id(widget), None)
            try:
                widget.hide()
            except RuntimeError:
                pass
            if on_done:
                on_done()

        anim.finished.connect(_finish)
        anim.start()

    def animate_height(
        self,
        widget: QWidget,
        target_height: int,
        duration_ms: int = 120,
    ) -> None:
        if self._should_skip():
            widget.setFixedHeight(max(0, int(target_height)))
            return
        self._stop_existing(widget)
        anim = QPropertyAnimation(widget, b"maximumHeight", self)
        anim.setDuration(max(50, int(duration_ms)))
        anim.setStartValue(widget.height())
        anim.setEndValue(max(0, int(target_height)))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._active_anims[id(widget)] = anim
        anim.finished.connect(lambda k=id(widget): self._active_anims.pop(k, None))
        anim.start()

    def reveal_card(self, widget: QWidget, delay_ms: int = 0) -> None:
        if delay_ms <= 0 or self._should_skip():
            self.fade_in(widget, duration_ms=120, use_window_opacity=False)
            return
        widget.hide()
        QTimer.singleShot(
            delay_ms,
            lambda w=widget: self.fade_in(w, duration_ms=130, use_window_opacity=False),
        )
