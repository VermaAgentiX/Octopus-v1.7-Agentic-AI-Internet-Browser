"""Page 07 — System Monitor & Runtime Resource Telemetry."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import sys
from threading import Thread
from typing import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from octopus.components.chart_widget import NativeChartWidget
from octopus.monitoring.system_monitor import _sample_gpu_extended
from octopus.ui.console_components import (
    MetricCard,
    SectionHeader,
    WorkspaceHeader,
    make_button,
    make_frame,
    make_label,
)


def _sample_process_rss_mb() -> float:
    if sys.platform == "win32":
        try:
            class _ProcMem(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pm = _ProcMem()
            pm.cb = ctypes.sizeof(_ProcMem)
            hproc = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(hproc, ctypes.byref(pm), pm.cb):
                return round(pm.WorkingSetSize / (1024 * 1024), 1)
        except Exception:
            pass
    return 0.0


class SystemMonitorPage(QScrollArea):
    """Host CPU, RAM, GPU, Disk, Application Memory, and Runtime Resource Monitor."""

    _gpu_sampled = Signal(object)

    def __init__(
        self,
        *,
        screen_width: int,
        screen_height: int,
        on_open_perf_hud: Callable[[], None],
        on_toggle_stats_hud: Callable[[], None],
        on_test_alert: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self._cpu_history: list[float] = []
        self._ram_history: list[float] = []
        self._tick_labels: list[str] = []
        self._sample_idx = 0
        self._gpu_polling = False
        self._last_gpu_ts = 0.0
        self._gpu_sampled.connect(self._apply_gpu_sample)

        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(12)

        # Header
        self.header = WorkspaceHeader(
            "System Monitor",
            f"{platform.node()} ({platform.system()} {platform.release()}) · {os.cpu_count() or 1} CPU cores · Display {screen_width}×{screen_height} · Python {platform.python_version()}",
            badge="Live",
        )
        b_perf = make_button("Performance Profiler HUD", "primary", icon="monitor")
        b_perf.clicked.connect(on_open_perf_hud)
        b_stats = make_button("Toggle Floating Stats HUD", "accent", icon="viz")
        b_stats.clicked.connect(on_toggle_stats_hud)
        b_alert = make_button("Test Alert", "ghost")
        b_alert.clicked.connect(on_test_alert)
        for b in (b_perf, b_stats, b_alert):
            self.header.add_action(b)
        lay.addWidget(self.header)

        # Hardware & App Metrics Grid
        grid = QGridLayout()
        grid.setSpacing(10)
        self.card_cpu = MetricCard("Host CPU", "--%", "Windows GetSystemTimes", tone="accent", show_progress=True)
        self.card_ram = MetricCard("System RAM", "--%", "0 / 0 GB", tone="online", show_progress=True)
        self.card_gpu = MetricCard("GPU Telemetry", "Checking...", "NVIDIA / DXGI", tone="idle", show_progress=True)
        self.card_disk = MetricCard("System Disk", "--%", "Free space", tone="accent", show_progress=True)
        self.card_app_mem = MetricCard("App Memory (RSS)", "-- MB", "Octopus process", tone="online")
        self.card_runtime = MetricCard("Active Sessions", "0 HUDs · 0 Browsers", "MCP Standby", tone="idle")

        grid.addWidget(self.card_cpu, 0, 0)
        grid.addWidget(self.card_ram, 0, 1)
        grid.addWidget(self.card_gpu, 0, 2)
        grid.addWidget(self.card_disk, 1, 0)
        grid.addWidget(self.card_app_mem, 1, 1)
        grid.addWidget(self.card_runtime, 1, 2)
        lay.addLayout(grid)

        # Trend Chart
        chart_card = make_frame("card")
        cl = QVBoxLayout(chart_card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(8)
        cl.addWidget(SectionHeader("CPU & Memory Utilization Trend", subtitle="Recent non-blocking host samples"))
        self.trend_chart = NativeChartWidget(chart_card)
        self.trend_chart.setMinimumHeight(220)
        cl.addWidget(self.trend_chart, 1)
        lay.addWidget(chart_card)

        # Compatibility labels
        meta_card = make_frame("subtleCard")
        ml = QHBoxLayout(meta_card)
        ml.setContentsMargins(14, 10, 14, 10)
        self.lbl_ram_monitor = make_label("SYSTEM RAM: --", "online")
        self.lbl_agent_monitor = make_label("MCP LINK: STANDBY", "muted")
        ml.addWidget(self.lbl_ram_monitor, 1)
        ml.addWidget(self.lbl_agent_monitor)
        lay.addWidget(meta_card)

        lay.addStretch(1)
        self.setWidget(container)

    def refresh_metrics(
        self,
        *,
        cpu_pct: float,
        ram_pct: float,
        ram_used_gb: float,
        ram_total_gb: float,
        viz_count: int,
        browser_count: int,
        mcp_running: bool,
        mcp_calls: int,
        last_mcp_tool: str,
        low_gpu_mode: bool,
    ) -> None:
        self.card_cpu.set_data(f"{int(round(cpu_pct))}%", "Logical core load", progress=int(round(cpu_pct)))
        if ram_total_gb > 0:
            self.card_ram.set_data(
                f"{int(round(ram_pct))}%",
                f"{ram_used_gb:.1f} / {ram_total_gb:.1f} GB used",
                progress=int(round(ram_pct)),
            )
            self.lbl_ram_monitor.setText(f"SYSTEM RAM: {ram_used_gb:.1f} / {ram_total_gb:.1f} GB ({int(round(ram_pct))}%)")

        try:
            usage = shutil.disk_usage(os.path.abspath(os.sep))
            disk_pct = round((usage.used / usage.total) * 100.0, 1) if usage.total else 0.0
            free_gb = round(usage.free / (1024**3), 1)
            self.card_disk.set_data(f"{int(round(disk_pct))}%", f"{free_gb:.1f} GB free", progress=int(round(disk_pct)))
        except Exception:
            pass

        rss_mb = _sample_process_rss_mb()
        if rss_mb > 0:
            self.card_app_mem.set_data(f"{rss_mb:.0f} MB", "Current working set")

        self.card_runtime.set_data(
            f"{viz_count} HUDs · {browser_count} Browsers",
            f"MCP {'Online' if mcp_running else 'Offline'} · {mcp_calls} calls",
            tone="online" if mcp_running else "warning",
        )
        self.lbl_agent_monitor.setText(
            f"MCP LINK: {'ONLINE' if mcp_running else 'OFFLINE'} · {mcp_calls} CALLS · LAST: {last_mcp_tool}"
        )

        # Update lightweight trend chart
        self._sample_idx += 1
        self._cpu_history.append(round(cpu_pct, 1))
        self._ram_history.append(round(ram_pct, 1))
        self._tick_labels.append(f"t{self._sample_idx}")
        if len(self._cpu_history) > 16:
            self._cpu_history = self._cpu_history[-16:]
            self._ram_history = self._ram_history[-16:]
            self._tick_labels = self._tick_labels[-16:]

        self.trend_chart.set_data(
            chart_type="line",
            title="Host Utilization (%)",
            series=[
                {"name": "CPU %", "x": self._tick_labels, "y": self._cpu_history},
                {"name": "RAM %", "x": self._tick_labels, "y": self._ram_history},
            ],
        )

        # Non-blocking async GPU poll (rate-limited, skipped in offscreen/low-gpu when already sampled)
        import time

        now = time.monotonic()
        interval = 12.0 if low_gpu_mode else 6.0
        if (
            os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and not self._gpu_polling
            and (now - self._last_gpu_ts) >= interval
        ):
            self._gpu_polling = True
            self._last_gpu_ts = now
            Thread(target=self._gpu_worker, daemon=True).start()

    def _gpu_worker(self) -> None:
        try:
            res = _sample_gpu_extended()
        except Exception:
            res = (None, None, None, None, "")
        self._gpu_sampled.emit(res)

    def _apply_gpu_sample(self, res: object) -> None:
        self._gpu_polling = False
        if not isinstance(res, tuple) or len(res) < 5:
            return
        gpu_pct, gpu_temp, vram_used, vram_total, gpu_name = res
        if gpu_pct is None:
            self.card_gpu.set_data("N/A", "No NVIDIA telemetry", progress=0, tone="idle")
            return
        temp_txt = f"{gpu_temp}°C" if gpu_temp is not None else "—"
        vram_txt = f" · {vram_used}/{vram_total} MB" if vram_used is not None and vram_total else ""
        self.card_gpu.set_data(
            f"{int(round(gpu_pct))}%",
            f"{gpu_name or 'GPU'} · {temp_txt}{vram_txt}",
            progress=int(round(gpu_pct)),
            tone="amber" if (gpu_temp or 0) >= 80 else "online",
        )
