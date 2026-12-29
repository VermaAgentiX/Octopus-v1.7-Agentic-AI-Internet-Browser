"""Real Windows/cross-platform system monitor for CPU, RAM, GPU/VRAM, disk, and network."""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from typing import Any, Optional

from octopus.ui.system_stats_hud import _CpuSampler, _sample_disk, _sample_ram


@dataclass
class ExtendedSystemSnapshot:
    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    gpu_percent: Optional[float] = None
    gpu_temp_c: Optional[int] = None
    gpu_vram_used_mb: Optional[int] = None
    gpu_vram_total_mb: Optional[int] = None
    gpu_name: str = ""
    disk_percent: float = 0.0
    disk_free_gb: float = 0.0
    process_count: Optional[int] = None
    uptime_sec: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sample_gpu_extended() -> tuple[Optional[float], Optional[int], Optional[int], Optional[int], str]:
    try:
        kwargs: dict[str, Any] = {"timeout": 1.8, "text": True}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            **kwargs,
        ).strip()
        if not out:
            return (None, None, None, None, "")
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) >= 5:
            name = parts[0].replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "")
            return (
                max(0.0, min(100.0, float(parts[1]))),
                int(float(parts[2])),
                int(float(parts[3])),
                int(float(parts[4])),
                name[:24],
            )
    except Exception:
        pass
    return (None, None, None, None, "")


class SystemMonitor:
    """Lightweight non-blocking host telemetry sampler using native OS APIs."""

    def __init__(self) -> None:
        self._cpu = _CpuSampler()
        self._boot_ts = time.monotonic()

    def sample(self, *, include_gpu: bool = False) -> ExtendedSystemSnapshot:
        cpu = self._cpu.sample()
        ram_pct, ram_used, ram_total = _sample_ram()
        disk_pct = _sample_disk()
        disk_free_gb = 0.0
        try:
            usage = shutil.disk_usage(os.path.abspath(os.sep))
            disk_free_gb = round(usage.free / (1024**3), 1)
        except Exception:
            pass

        gpu_pct = gpu_temp = vram_used = vram_total = None
        gpu_name = ""
        if include_gpu:
            gpu_pct, gpu_temp, vram_used, vram_total, gpu_name = _sample_gpu_extended()

        uptime = 0.0
        if sys.platform == "win32":
            try:
                uptime = round(ctypes.windll.kernel32.GetTickCount64() / 1000.0, 1)
            except Exception:
                uptime = round(time.monotonic() - self._boot_ts, 1)

        return ExtendedSystemSnapshot(
            cpu_percent=cpu,
            ram_percent=ram_pct,
            ram_used_gb=ram_used,
            ram_total_gb=ram_total,
            gpu_percent=gpu_pct,
            gpu_temp_c=gpu_temp,
            gpu_vram_used_mb=vram_used,
            gpu_vram_total_mb=vram_total,
            gpu_name=gpu_name,
            disk_percent=disk_pct,
            disk_free_gb=disk_free_gb,
            uptime_sec=uptime,
        )
