"""HUD 7 — Agent Performance & Resource Telemetry HUD (strictly real metrics, never invented)."""

from __future__ import annotations

import time
from typing import Any, Optional

from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from vision.animations.animation_manager import AnimationManager
from vision.components.metric_card import MetricCardWidget
from vision.core.performance_manager import PerformanceManager
from vision.hud.base_hud import BaseHoloHud
from vision.monitoring.system_monitor import SystemMonitor


class AgentPerformanceHud(BaseHoloHud):
    """Displays actual task duration, tool metrics, FUI latency, provider tokens (when reported), and CPU/RAM/GPU."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-agent-performance",
        title: str = "AGENT PERFORMANCE",
        monitor: Optional[SystemMonitor] = None,
        perf: Optional[PerformanceManager] = None,
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="agent_performance",
            title=title,
            accent_color="#FF9D35",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.monitor = monitor or SystemMonitor()
        self.perf = perf
        self._last_sys_snap: Any = None
        self._last_sys_mono: float = 0.0
        self._last_sys_gpu: bool = False
        self.resize(520, 390)

        grid = QGridLayout()
        grid.setSpacing(8)
        self._card_task_dur = MetricCardWidget("Task Duration", "0 ms", accent="#00E5FF", parent=self._body_host)
        self._card_tools = MetricCardWidget("Tool Calls", "0", delta="0 ok · 0 fail", accent="#00FFD1", parent=self._body_host)
        self._card_fui = MetricCardWidget("FUI Latency", "—", delta="0 cache hits", accent="#7C8CFF", parent=self._body_host)
        self._card_tokens = MetricCardWidget("Provider Tokens", "Not reported", accent="#FF9D35", parent=self._body_host)
        self._card_cpu_ram = MetricCardWidget("Host CPU / RAM", "0% / 0%", accent="#00FF91", parent=self._body_host)
        self._card_gpu = MetricCardWidget("GPU Telemetry", "N/A", accent="#FFB547", parent=self._body_host)

        grid.addWidget(self._card_task_dur, 0, 0)
        grid.addWidget(self._card_tools, 0, 1)
        grid.addWidget(self._card_fui, 1, 0)
        grid.addWidget(self._card_tokens, 1, 1)
        grid.addWidget(self._card_cpu_ram, 2, 0)
        grid.addWidget(self._card_gpu, 2, 1)
        self._body_layout.addLayout(grid)

        self._lbl_note = QLabel("Only measured execution and hardware metrics are displayed.", self._body_host)
        self._lbl_note.setWordWrap(True)
        self._lbl_note.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; background: transparent;"
        )
        self._body_layout.addWidget(self._lbl_note)

    def update_from_task(self, task: dict[str, Any], *, include_gpu: bool = False) -> None:
        if task:
            self.request_id = str(task.get("task_id") or self.request_id)
            dur = task.get("duration_ms")
            self._card_task_dur.update_value(f"{float(dur):.0f} ms" if dur is not None else "0 ms")

            total_t = int(task.get("tool_call_count") or 0)
            ok_t = int(task.get("tool_success_count") or 0)
            fail_t = int(task.get("tool_failure_count") or 0)
            retries = int(task.get("retry_count") or 0)
            self._card_tools.update_value(str(total_t), delta=f"{ok_t} ok · {fail_t} fail · {retries} retries")

            tr = task.get("perf_trace") or (self.perf.get_trace(self.request_id) if self.perf else None)
            fui = tr.get("first_useful_info_ms") if tr else None
            cache_hits = int(task.get("cache_hits") or (tr.get("cache_hits") if tr else 0) or 0)
            self._card_fui.update_value(
                f"{float(fui):.1f} ms" if fui is not None else "—",
                delta=f"{cache_hits} cache hits",
            )

            toks = task.get("token_usage") or {}
            if toks:
                total_tok = toks.get("total_tokens") or sum(int(v) for v in toks.values() if isinstance(v, (int, float)))
                self._card_tokens.update_value(
                    str(total_tok),
                    delta=" · ".join(f"{k}:{v}" for k, v in list(toks.items())[:2]),
                )
            else:
                self._card_tokens.update_value("Not reported", delta="Provider did not emit usage")

        now = time.monotonic()
        need_gpu_upgrade = bool(include_gpu and not self._last_sys_gpu)
        if self._last_sys_snap is None or need_gpu_upgrade or (now - self._last_sys_mono) >= 1.0:
            self._last_sys_snap = self.monitor.sample(include_gpu=include_gpu)
            self._last_sys_mono = now
            self._last_sys_gpu = bool(include_gpu)
        snap = self._last_sys_snap
        self._card_cpu_ram.update_value(
            f"{snap.cpu_percent:.0f}% / {snap.ram_percent:.0f}%",
            delta=f"{snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} GB",
        )
        if snap.gpu_percent is not None:
            self._card_gpu.update_value(
                f"{snap.gpu_percent:.0f}% · {snap.gpu_temp_c or '--'}°C",
                delta=f"{snap.gpu_vram_used_mb}/{snap.gpu_vram_total_mb} MB" if snap.gpu_vram_total_mb else None,
            )
        self.set_status("LIVE", "#FF9D35")
