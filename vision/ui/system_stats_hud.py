"""Compact top-right circular J.A.R.V.I.S. computer statistics HUD (CPU, RAM, GPU, Disk)."""

from __future__ import annotations

import ctypes
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QPoint, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QMenu, QToolButton, QWidget


@dataclass
class SystemTelemetrySnapshot:
    """Live host CPU, RAM, GPU, and Disk statistics."""

    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    gpu_percent: Optional[float] = None
    gpu_temp_c: Optional[int] = None
    gpu_name: str = ""
    disk_percent: float = 0.0


class _CpuSampler:
    """Lightweight Windows GetSystemTimes CPU utilization sampler without psutil."""

    def __init__(self) -> None:
        self._prev_idle: Optional[int] = None
        self._prev_total: Optional[int] = None

    def sample(self) -> float:
        if sys.platform != "win32":
            try:
                load1 = os.getloadavg()[0]
                cores = os.cpu_count() or 1
                return max(0.0, min(100.0, (load1 / cores) * 100.0))
            except Exception:
                return 0.0

        class _FileTime(ctypes.Structure):
            _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]

        idle_t = _FileTime()
        kernel_t = _FileTime()
        user_t = _FileTime()
        if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle_t), ctypes.byref(kernel_t), ctypes.byref(user_t)
        ):
            return 0.0

        def _to_int(ft: _FileTime) -> int:
            return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

        idle = _to_int(idle_t)
        total = _to_int(kernel_t) + _to_int(user_t)

        if self._prev_idle is None or self._prev_total is None:
            self._prev_idle = idle
            self._prev_total = total
            return 0.0

        d_idle = idle - self._prev_idle
        d_total = total - self._prev_total
        self._prev_idle = idle
        self._prev_total = total

        if d_total <= 0:
            return 0.0
        busy = max(0.0, min(100.0, (1.0 - (d_idle / d_total)) * 100.0))
        return round(busy, 1)


def _sample_ram() -> tuple[float, float, float]:
    if sys.platform != "win32":
        return (0.0, 0.0, 0.0)
    try:
        class _MemStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = _MemStatus()
        stat.dwLength = ctypes.sizeof(_MemStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            total_gb = stat.ullTotalPhys / (1024 ** 3)
            avail_gb = stat.ullAvailPhys / (1024 ** 3)
            used_gb = max(0.0, total_gb - avail_gb)
            return (float(stat.dwMemoryLoad), round(used_gb, 1), round(total_gb, 1))
    except Exception:
        pass
    return (0.0, 0.0, 0.0)


def _sample_gpu() -> tuple[Optional[float], Optional[int], str]:
    try:
        kwargs: dict = {"timeout": 1.8, "text": True}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            **kwargs,
        ).strip()
        if not out:
            return (None, None, "")
        first_line = out.splitlines()[0]
        parts = [p.strip() for p in first_line.split(",")]
        if len(parts) >= 3:
            name = parts[0].replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "")
            util = float(parts[1])
            temp = int(float(parts[2]))
            return (max(0.0, min(100.0, util)), temp, name[:16])
    except Exception:
        pass
    return (None, None, "")


def _sample_disk() -> float:
    try:
        usage = shutil.disk_usage(os.path.abspath(os.sep))
        if usage.total > 0:
            return round((usage.used / usage.total) * 100.0, 1)
    except Exception:
        pass
    return 0.0


class JarvisSystemStatsHud(QWidget):
    """Compact top-right circular HUD displaying live CPU, RAM, GPU, and Disk stats."""

    metric_selected = Signal(str)
    profiler_requested = Signal()

    _POD_ANGLES: tuple[tuple[float, str], ...] = (
        (-135.0, "CPU"),
        (-45.0, "RAM"),
        (135.0, "GPU"),
        (45.0, "DSK"),
    )

    def __init__(
        self,
        *,
        size: int = 228,
        poll_interval_ms: int = 2500,
        gpu_poll_interval_sec: float = 6.0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._size = int(size)
        self._phase = 0.0
        self._hovered = False
        self._hovered_pod: Optional[str] = None
        self._selected_metric: str = "RAM"
        self._drag_offset: Optional[QPoint] = None
        self._press_pos: Optional[QPoint] = None
        self._dragged = False
        self._cpu_sampler = _CpuSampler()
        self._stats = SystemTelemetrySnapshot()
        self._sampling = False
        self._low_gpu_mode = False
        self._gpu_poll_interval_sec = max(4.0, float(gpu_poll_interval_sec))
        self._last_gpu_poll_ts = 0.0

        self.setWindowTitle("VISION // SYSTEM TELEMETRY")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(self._size, self._size)
        self.setMouseTracking(True)
        self.setToolTip(
            "System Telemetry (Drag to move · Click CPU/RAM/GPU/DSK pod to focus · Double-click to cycle · Right-click for menu)"
        )

        # Subtle hover-only rim micro-controls (refresh, snap top-right, close)
        rim_btn_css = (
            "QToolButton { background: rgba(3,20,30,0.88); color: #00E5FF; "
            "border: 1px solid rgba(0,229,255,0.45); border-radius: 10px; font-weight: 700; font-size: 11px; padding: 0px; }"
            "QToolButton:hover { color: #00FFD1; border-color: #00FFD1; }"
        )
        self._refresh_btn = QToolButton(self)
        self._refresh_btn.setText("↻")
        self._refresh_btn.setToolTip("Refresh Telemetry Now")
        self._refresh_btn.setFixedSize(20, 20)
        self._refresh_btn.move(6, 6)
        self._refresh_btn.setStyleSheet(rim_btn_css)
        self._refresh_btn.clicked.connect(self.force_refresh)
        self._refresh_btn.hide()

        self._snap_btn = QToolButton(self)
        self._snap_btn.setText("⌖")
        self._snap_btn.setToolTip("Snap to Top-Right")
        self._snap_btn.setFixedSize(20, 20)
        self._snap_btn.move(self._size - 50, 6)
        self._snap_btn.setStyleSheet(rim_btn_css)
        self._snap_btn.clicked.connect(self.snap_to_top_right)
        self._snap_btn.hide()

        self._close_btn = QToolButton(self)
        self._close_btn.setText("×")
        self._close_btn.setToolTip("Hide Telemetry HUD")
        self._close_btn.setFixedSize(20, 20)
        self._close_btn.move(self._size - 26, 6)
        self._close_btn.setStyleSheet(
            "QToolButton { background: rgba(3,20,30,0.88); color: #FF5263; "
            "border: 1px solid rgba(0,229,255,0.45); border-radius: 10px; font-weight: 700; padding: 0px; }"
            "QToolButton:hover { color: #FFFFFF; border-color: #FF5263; }"
        )
        self._close_btn.clicked.connect(self.hide)
        self._close_btn.hide()

        self._position_top_right()

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick_anim)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._anim_timer.start(66)  # smooth 15 FPS idle spin without continuous CPU burn

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self.refresh_stats)
        self._poll_interval_ms = max(1500, int(poll_interval_ms))
        self._poll_timer.start(self._poll_interval_ms)
        self.refresh_stats()

    def set_low_gpu_mode(self, enabled: bool) -> None:
        self._low_gpu_mode = bool(enabled)
        if self._low_gpu_mode:
            self._anim_timer.stop()
        elif self.isVisible() and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._anim_timer.start(66)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._poll_timer.isActive():
            self._poll_timer.start(self._poll_interval_ms)
        if not self._low_gpu_mode and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if not self._anim_timer.isActive():
                self._anim_timer.start(66)
        self.refresh_stats()

    def hideEvent(self, event) -> None:
        self._anim_timer.stop()
        self._poll_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        self._anim_timer.stop()
        self._poll_timer.stop()
        super().closeEvent(event)

    def _position_top_right(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.move(14, 14)
            return
        avail = screen.availableGeometry()
        x = avail.x() + max(14, avail.width() - self._size - 14)
        y = avail.y() + 14
        self.move(x, y)

    def snap_to_top_right(self) -> None:
        """Snap the telemetry HUD back to its default top-right anchor."""
        self._position_top_right()
        self.update()

    def force_refresh(self) -> None:
        """Immediately refresh CPU, RAM, Disk, and GPU metrics."""
        self._last_gpu_poll_ts = 0.0
        self.refresh_stats()

    def cycle_selected_metric(self) -> str:
        """Cycle the central core readout across RAM, CPU, GPU, and Disk."""
        order = ("RAM", "CPU", "GPU", "DSK")
        idx = order.index(self._selected_metric) if self._selected_metric in order else 0
        self._selected_metric = order[(idx + 1) % len(order)]
        self.metric_selected.emit(self._selected_metric)
        self.update()
        return self._selected_metric

    def _hit_test_pod(self, pos: QPoint) -> Optional[str]:
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        for deg, label in self._POD_ANGLES:
            rad = math.radians(deg)
            px = cx + math.cos(rad) * 84.0
            py = cy + math.sin(rad) * 84.0
            if math.hypot(pos.x() - px, pos.y() - py) <= 23.0:
                return label
        return None

    def _tick_anim(self) -> None:
        if self.isVisible() and not self._low_gpu_mode:
            self._phase += 0.055
            self.update()

    def refresh_stats(self) -> None:
        """Collect CPU/RAM/Disk immediately and poll GPU off the GUI thread at low frequency."""
        if not self.isVisible() and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            return
        cpu = self._cpu_sampler.sample()
        ram_pct, ram_used, ram_total = _sample_ram()
        disk_pct = _sample_disk()
        self._stats.cpu_percent = cpu
        self._stats.ram_percent = ram_pct
        self._stats.ram_used_gb = ram_used
        self._stats.ram_total_gb = ram_total
        self._stats.disk_percent = disk_pct
        self.update()

        now = time.monotonic()
        if (
            not self._sampling
            and not self._low_gpu_mode
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and (now - self._last_gpu_poll_ts) >= self._gpu_poll_interval_sec
        ):
            self._last_gpu_poll_ts = now
            self._sampling = True
            threading.Thread(target=self._poll_gpu_worker, daemon=True).start()

    def _poll_gpu_worker(self) -> None:
        try:
            gpu_pct, gpu_temp, gpu_name = _sample_gpu()
            self._stats.gpu_percent = gpu_pct
            self._stats.gpu_temp_c = gpu_temp
            self._stats.gpu_name = gpu_name
        finally:
            self._sampling = False

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._refresh_btn.show()
        self._snap_btn.show()
        self._close_btn.show()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._hovered_pod = None
        self._refresh_btn.hide()
        self._snap_btn.hide()
        self._close_btn.hide()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if self._press_pos is not None:
                if (event.position().toPoint() - self._press_pos).manhattanLength() > 4:
                    self._dragged = True
            if self._dragged:
                self.move(event.globalPosition().toPoint() - self._drag_offset)
                event.accept()
                return
        pod = self._hit_test_pod(event.position().toPoint())
        if pod != self._hovered_pod:
            self._hovered_pod = pod
            self.setCursor(
                Qt.CursorShape.PointingHandCursor if pod else Qt.CursorShape.OpenHandCursor
            )
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._dragged:
            pod = self._hit_test_pod(event.position().toPoint())
            if pod is not None:
                self._selected_metric = pod
                self.metric_selected.emit(pod)
                self.update()
        self._drag_offset = None
        self._press_pos = None
        self._dragged = False
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            cx, cy = self.width() / 2.0, self.height() / 2.0
            pos = event.position().toPoint()
            if math.hypot(pos.x() - cx, pos.y() - cy) <= 48.0:
                self.cycle_selected_metric()
                self.profiler_requested.emit()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #071622; color: #E8FCFF; border: 1px solid #00E5FF; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
            "QMenu::item { padding: 5px 14px; }"
            "QMenu::item:selected { background: #0B1E2E; color: #00FFD1; }"
        )
        menu.addAction("↻ Refresh Telemetry", self.force_refresh)
        menu.addAction("⌖ Snap to Top-Right", self.snap_to_top_right)
        focus_menu = menu.addMenu("◈ Core Readout")
        for key, title in (
            ("RAM", "RAM Usage"),
            ("CPU", "CPU Load"),
            ("GPU", "GPU Telemetry"),
            ("DSK", "Disk Usage"),
        ):
            act = focus_menu.addAction(
                f"{'● ' if self._selected_metric == key else '  '}{title}",
                lambda _chk=False, k=key: (
                    setattr(self, "_selected_metric", k),
                    self.metric_selected.emit(k),
                    self.update(),
                ),
            )
            act.setCheckable(False)
        menu.addAction("⚡ Open Performance Profiler", self.profiler_requested.emit)
        menu.addSeparator()
        menu.addAction("× Hide Telemetry HUD", self.hide)
        menu.exec(event.globalPos())

    def _core_readout(self) -> tuple[str, str, str, QColor]:
        focus = self._hovered_pod or self._selected_metric
        if focus == "CPU":
            val = f"CPU {int(round(self._stats.cpu_percent))}%"
            cores = os.cpu_count() or 1
            sub = f"{cores} CORES · LIVE"
            return ("CPU TELEMETRY", val, sub, self._metric_color(self._stats.cpu_percent))
        if focus == "GPU":
            if self._stats.gpu_percent is not None:
                val = f"GPU {int(round(self._stats.gpu_percent))}%"
                temp = f"{self._stats.gpu_temp_c}°C" if self._stats.gpu_temp_c is not None else "ONLINE"
                name = (self._stats.gpu_name or "NVIDIA").strip()
                sub = f"{name[:10]} · {temp}"
            else:
                val = "GPU N/A"
                sub = "NO NVIDIA-SMI"
            return ("GPU TELEMETRY", val, sub, self._metric_color(self._stats.gpu_percent))
        if focus == "DSK":
            val = f"DSK {int(round(self._stats.disk_percent))}%"
            sub = "SYSTEM DRIVE"
            return ("DISK TELEMETRY", val, sub, self._metric_color(self._stats.disk_percent))

        main_val = f"{int(round(self._stats.ram_percent))}%"
        sub_line = (
            f"{self._stats.ram_used_gb:.0f}/{self._stats.ram_total_gb:.0f}G"
            if self._stats.ram_total_gb > 0
            else "ONLINE"
        )
        if self._stats.gpu_temp_c is not None:
            sub_line = f"{sub_line} · {self._stats.gpu_temp_c}°C"
        return ("SYS TELEMETRY", f"RAM {main_val}", sub_line, self._metric_color(self._stats.ram_percent))

    @staticmethod
    def _metric_color(pct: Optional[float]) -> QColor:
        if pct is None:
            return QColor("#83BFCB")
        if pct >= 88.0:
            return QColor("#FF5263")
        if pct >= 68.0:
            return QColor("#FF9D35")
        return QColor("#00FFD1")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        bg_alpha = 216 if self._hovered else 168

        # Radial aura
        grad = QRadialGradient(cx, cy, 108.0)
        grad.setColorAt(0.0, QColor(0, 229, 255, 52 if self._hovered else 34))
        grad.setColorAt(0.62, QColor(3, 18, 28, bg_alpha))
        grad.setColorAt(0.90, QColor(0, 229, 255, 18))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QRectF(cx - 108, cy - 108, 216, 216))

        # Rotating precision ticks
        deg_off = (self._phase * 18.0) % 360.0
        for i in range(40):
            ang = math.radians(i * 9.0 + deg_off)
            major = i % 5 == 0
            r1 = 76.0 if major else 80.0
            r2 = 85.0
            painter.setPen(QPen(QColor(0, 229, 255, 165 if major else 55), 1.4 if major else 0.9))
            painter.drawLine(
                int(cx + math.cos(ang) * r1),
                int(cy + math.sin(ang) * r1),
                int(cx + math.cos(ang) * r2),
                int(cy + math.sin(ang) * r2),
            )

        # Concentric segmented rings
        self._draw_arc_ring(painter, cx, cy, 72.0, self._phase * 28.0, [85, 65, 95], QColor(0, 229, 255, 155), 1.6)
        self._draw_arc_ring(painter, cx, cy, 62.0, -self._phase * 42.0, [105, 75, 80], QColor(0, 255, 209, 175), 1.6)
        self._draw_arc_ring(painter, cx, cy, 53.0, self._phase * 58.0, [55, 45, 65, 45], QColor(255, 157, 53, 150), 1.3)

        # Central double-bevel core
        kicker, core_val, sub_line, core_col = self._core_readout()
        core_r = 44.0
        painter.setPen(QPen(core_col if self._hovered_pod else QColor(0, 229, 255, 215), 1.8 if self._hovered_pod else 1.6))
        painter.setBrush(QColor(3, 18, 28, 228))
        painter.drawEllipse(QRectF(cx - core_r, cy - core_r, core_r * 2, core_r * 2))

        painter.setPen(QColor("#00FFD1"))
        painter.setFont(QFont("Cascadia Mono", 6, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 40, cy - 26, 80, 14), Qt.AlignmentFlag.AlignCenter, kicker)

        painter.setPen(QColor("#E8FCFF"))
        painter.setFont(QFont("Segoe UI", 12 if len(core_val) > 7 else 13, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 42, cy - 11, 84, 22), Qt.AlignmentFlag.AlignCenter, core_val)

        painter.setPen(QColor("#FF9D35"))
        painter.setFont(QFont("Cascadia Mono", 6, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 42, cy + 14, 84, 14), Qt.AlignmentFlag.AlignCenter, sub_line)

        # 4 Peripheral Arc-Gauge Pods (diagonal corners: CPU, RAM, GPU, DSK)
        pods = [
            (-135.0, "CPU", self._stats.cpu_percent, f"{int(round(self._stats.cpu_percent))}%"),
            (-45.0, "RAM", self._stats.ram_percent, f"{int(round(self._stats.ram_percent))}%"),
            (135.0, "GPU", self._stats.gpu_percent, f"{int(round(self._stats.gpu_percent))}%" if self._stats.gpu_percent is not None else "N/A"),
            (45.0, "DSK", self._stats.disk_percent, f"{int(round(self._stats.disk_percent))}%"),
        ]
        active_focus = self._hovered_pod or self._selected_metric
        for deg, label, pct, val_str in pods:
            rad = math.radians(deg)
            sx = cx + math.cos(rad) * 45.0
            sy = cy + math.sin(rad) * 45.0
            px = cx + math.cos(rad) * 84.0
            py = cy + math.sin(rad) * 84.0
            col = self._metric_color(pct)
            is_pod_active = active_focus == label
            is_pod_hovered = self._hovered_pod == label

            painter.setPen(
                QPen(
                    QColor(col.red(), col.green(), col.blue(), 210 if is_pod_active else 120),
                    1.6 if is_pod_active else 1.1,
                    Qt.PenStyle.DashLine,
                )
            )
            painter.drawLine(int(sx), int(sy), int(px), int(py))

            pod_r = 22.0 if is_pod_hovered else 21.0
            pod_rect = QRectF(px - pod_r, py - pod_r, pod_r * 2, pod_r * 2)
            painter.setPen(
                QPen(
                    QColor(0, 255, 209, 200) if is_pod_hovered else QColor(0, 229, 255, 130 if is_pod_active else 70),
                    2.2,
                )
            )
            painter.setBrush(QColor(5, 24, 36, 242) if is_pod_hovered else QColor(3, 18, 28, 232))
            painter.drawEllipse(pod_rect)

            if pct is not None:
                span = int((max(4.0, min(100.0, pct)) / 100.0) * 360.0 * 16.0)
                painter.setPen(QPen(col, 2.6 if is_pod_active else 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawArc(pod_rect.adjusted(1.5, 1.5, -1.5, -1.5), 90 * 16, -span)

            painter.setPen(QColor("#E8FCFF") if is_pod_active else QColor("#83BFCB"))
            painter.setFont(QFont("Cascadia Mono", 6, QFont.Weight.Bold))
            painter.drawText(QRectF(px - 19, py - 13, 38, 12), Qt.AlignmentFlag.AlignCenter, label)

            painter.setPen(col)
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.Bold))
            painter.drawText(QRectF(px - 19, py - 1, 38, 14), Qt.AlignmentFlag.AlignCenter, val_str)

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
