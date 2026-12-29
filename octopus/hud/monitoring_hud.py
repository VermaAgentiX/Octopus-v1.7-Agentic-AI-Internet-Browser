"""E. System Monitoring HUD — live CPU, RAM, GPU, VRAM, Disk, and process health."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.components.metric_card import MetricCardWidget
from octopus.core.performance_manager import PerformanceManager
from octopus.hud.base_hud import BaseHoloHud
from octopus.monitoring.system_monitor import SystemMonitor


class MonitoringHud(BaseHoloHud):
    """Adaptive non-blocking System Telemetry HUD using native OS & GPU APIs."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-monitoring",
        title: str = "SYSTEM TELEMETRY",
        monitor: Optional[SystemMonitor] = None,
        perf: Optional[PerformanceManager] = None,
        poll_ms: int = 3000,
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="monitoring",
            title=title,
            accent_color="#00FFD1",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.monitor = monitor or SystemMonitor()
        self.perf = perf
        self.resize(520, 360)

        grid = QGridLayout()
        grid.setSpacing(8)
        self._card_cpu = MetricCardWidget("CPU Load", "0%", accent="#00E5FF", parent=self._body_host)
        self._card_ram = MetricCardWidget("RAM Usage", "0 GB", accent="#00FFD1", parent=self._body_host)
        self._card_gpu = MetricCardWidget("GPU / VRAM", "N/A", accent="#FF9D35", parent=self._body_host)
        self._card_disk = MetricCardWidget("Disk Used", "0%", accent="#00FF91", parent=self._body_host)
        self._card_rss = MetricCardWidget("Octopus RSS", "0 MB", accent="#7C8CFF", parent=self._body_host)
        self._card_uptime = MetricCardWidget("System Uptime", "0s", accent="#00E5FF", parent=self._body_host)

        grid.addWidget(self._card_cpu, 0, 0)
        grid.addWidget(self._card_ram, 0, 1)
        grid.addWidget(self._card_gpu, 1, 0)
        grid.addWidget(self._card_disk, 1, 1)
        grid.addWidget(self._card_rss, 2, 0)
        grid.addWidget(self._card_uptime, 2, 1)
        self._body_layout.addLayout(grid)

        self._lbl_detail = QLabel("", self._body_host)
        self._lbl_detail.setWordWrap(True)
        self._lbl_detail.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; background: transparent;"
        )
        self._body_layout.addWidget(self._lbl_detail)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(max(1500, int(poll_ms)))
        self._poll_timer.timeout.connect(self.refresh_metrics)
        self._tick_count = 0

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_metrics(include_gpu=True)
        self._poll_timer.start()

    def hideEvent(self, event) -> None:
        self._poll_timer.stop()
        super().hideEvent(event)

    def refresh_metrics(self, *, include_gpu: bool = False) -> None:
        self._tick_count += 1
        query_gpu = include_gpu or (self._tick_count % 3 == 0)
        snap = self.monitor.sample(include_gpu=query_gpu)

        self._card_cpu.update_value(f"{snap.cpu_percent:.1f}%")
        self._card_ram.update_value(
            f"{snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} GB",
            delta=f"{snap.ram_percent:.0f}%",
        )
        if snap.gpu_percent is not None:
            vram = (
                f"{snap.gpu_vram_used_mb}/{snap.gpu_vram_total_mb} MB"
                if snap.gpu_vram_total_mb
                else None
            )
            self._card_gpu.update_value(
                f"{snap.gpu_percent:.0f}% · {snap.gpu_temp_c or '--'}°C",
                delta=vram,
            )
        self._card_disk.update_value(
            f"{snap.disk_percent:.1f}%",
            delta=f"{snap.disk_free_gb:.0f} GB free",
        )
        if self.perf is not None:
            ps = self.perf.snapshot()
            self._card_rss.update_value(f"{ps['process_rss_mb']} MB")
        self._card_uptime.update_value(f"{int(snap.uptime_sec // 3600)}h {int((snap.uptime_sec % 3600) // 60)}m")
        self.set_copy_text(str(snap.to_dict()))
        self.set_status("NOMINAL", "#00FF91")
