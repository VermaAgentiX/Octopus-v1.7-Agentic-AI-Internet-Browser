"""Lightweight internal performance, FUI latency, and resource telemetry tracker."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional

from PySide6.QtCore import QObject, Signal


def _process_rss_mb() -> float:
    """Read current process working set RAM in MB without external dependencies."""
    if sys.platform == "win32":
        try:
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = wt.HANDLE

            class _PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", wt.DWORD),
                    ("PageFaultCount", wt.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            k32.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
            k32.K32GetProcessMemoryInfo.restype = wt.BOOL
            p = _PMC()
            p.cb = ctypes.sizeof(_PMC)
            if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(p), p.cb):
                return round(p.WorkingSetSize / (1024 * 1024), 2)
        except Exception:
            pass
    return 0.0


@dataclass
class QueryTrace:
    """Per-request timing trace measuring submission feedback through First Useful Information & completion."""

    request_id: str
    query: str
    submitted_at: float = field(default_factory=time.perf_counter)
    submission_feedback_at: Optional[float] = None
    intent_classified_at: Optional[float] = None
    agent_init_at: Optional[float] = None
    first_status_at: Optional[float] = None
    first_useful_info_at: Optional[float] = None
    first_rendered_result_at: Optional[float] = None
    final_response_at: Optional[float] = None
    image_load_ms: Optional[float] = None
    hud_render_ms: Optional[float] = None
    provider: str = ""
    hud_types: list[str] = field(default_factory=list)
    cache_hits: int = 0
    duplicate_searches_avoided: int = 0
    status: str = "running"

    def _ms(self, ts: Optional[float]) -> Optional[float]:
        if ts is None:
            return None
        return round(max(0.0, (ts - self.submitted_at) * 1000.0), 2)

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "query": self.query[:80],
            "provider": self.provider,
            "status": self.status,
            "hud_types": list(self.hud_types),
            "submission_feedback_ms": self._ms(self.submission_feedback_at),
            "intent_ms": self._ms(self.intent_classified_at),
            "agent_init_ms": self._ms(self.agent_init_at),
            "first_status_ms": self._ms(self.first_status_at),
            "first_useful_info_ms": self._ms(self.first_useful_info_at),
            "first_rendered_result_ms": self._ms(self.first_rendered_result_at),
            "final_response_ms": self._ms(self.final_response_at),
            "image_load_ms": self.image_load_ms,
            "hud_render_ms": self.hud_render_ms,
            "cache_hits": self.cache_hits,
            "duplicate_searches_avoided": self.duplicate_searches_avoided,
        }


class PerformanceManager(QObject):
    """Collects startup, FUI, HUD rendering, and host/process resource benchmarks."""

    trace_updated = Signal(str, dict)  # request_id, trace_dict
    startup_recorded = Signal(dict)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.RLock()
        self._process_start = time.perf_counter()
        self._startup_milestones_ms: dict[str, float] = {}
        self._traces: dict[str, QueryTrace] = {}
        self._recent_order: deque[str] = deque(maxlen=40)
        self._total_duplicate_searches_avoided = 0
        self._total_cache_hits = 0

    def mark_startup_milestone(self, name: str, elapsed_ms: float | None = None) -> float:
        ms = round(
            elapsed_ms
            if elapsed_ms is not None
            else (time.perf_counter() - self._process_start) * 1000.0,
            2,
        )
        with self._lock:
            self._startup_milestones_ms[name] = ms
            snap = dict(self._startup_milestones_ms)
        self.startup_recorded.emit(snap)
        return ms

    def begin_query(self, request_id: str, query: str) -> QueryTrace:
        now = time.perf_counter()
        tr = QueryTrace(request_id=request_id, query=query, submitted_at=now)
        with self._lock:
            self._traces[request_id] = tr
            self._recent_order.append(request_id)
            while len(self._traces) > 60:
                oldest = next(iter(self._traces))
                if oldest != request_id:
                    self._traces.pop(oldest, None)
                else:
                    break
        return tr

    def mark_event(
        self,
        request_id: str,
        field_name: str,
        *,
        provider: str | None = None,
        hud_type: str | None = None,
        value_ms: float | None = None,
        status: str | None = None,
    ) -> Optional[dict[str, Any]]:
        now = time.perf_counter()
        with self._lock:
            tr = self._traces.get(request_id)
            if tr is None:
                return None
            if field_name in {
                "submission_feedback_at",
                "intent_classified_at",
                "agent_init_at",
                "first_status_at",
                "first_useful_info_at",
                "first_rendered_result_at",
                "final_response_at",
            }:
                if getattr(tr, field_name) is None or field_name == "final_response_at":
                    setattr(tr, field_name, now)
            elif field_name in {"image_load_ms", "hud_render_ms"} and value_ms is not None:
                setattr(tr, field_name, round(float(value_ms), 2))
            if provider:
                tr.provider = provider
            if hud_type and hud_type not in tr.hud_types:
                tr.hud_types.append(hud_type)
            if status:
                tr.status = status
            snap = tr.to_dict()
        self.trace_updated.emit(request_id, snap)
        return snap

    def record_cache_hit(self, request_id: str | None = None) -> None:
        with self._lock:
            self._total_cache_hits += 1
            if request_id and request_id in self._traces:
                self._traces[request_id].cache_hits += 1

    def record_duplicate_avoided(self, request_id: str | None = None) -> None:
        with self._lock:
            self._total_duplicate_searches_avoided += 1
            if request_id and request_id in self._traces:
                self._traces[request_id].duplicate_searches_avoided += 1

    def get_trace(self, request_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            tr = self._traces.get(request_id)
            return tr.to_dict() if tr else None

    def latest_trace(self) -> Optional[dict[str, Any]]:
        with self._lock:
            if not self._recent_order:
                return None
            rid = self._recent_order[-1]
            tr = self._traces.get(rid)
            return tr.to_dict() if tr else None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            traces = [
                self._traces[rid].to_dict()
                for rid in list(self._recent_order)[-10:]
                if rid in self._traces
            ]
            fuis = [t["first_useful_info_ms"] for t in traces if t["first_useful_info_ms"] is not None]
            finals = [t["final_response_ms"] for t in traces if t["final_response_ms"] is not None]
            avg_fui = round(sum(fuis) / len(fuis), 2) if fuis else None
            avg_final = round(sum(finals) / len(finals), 2) if finals else None
            return {
                "startup_ms": dict(self._startup_milestones_ms),
                "process_rss_mb": _process_rss_mb(),
                "cpu_cores": os.cpu_count() or 1,
                "recent_traces": traces,
                "avg_fui_ms": avg_fui,
                "avg_final_ms": avg_final,
                "total_cache_hits": self._total_cache_hits,
                "total_duplicate_searches_avoided": self._total_duplicate_searches_avoided,
            }
