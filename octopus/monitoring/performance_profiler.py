"""Optional Developer Performance HUD displaying real startup, FUI, and resource telemetry."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from octopus.core.performance_manager import PerformanceManager
from octopus.monitoring.system_monitor import SystemMonitor


class PerformanceProfilerHud(QFrame):
    """Lightweight frameless developer HUD displaying live FUI, latency, and RAM/CPU/GPU metrics."""

    def __init__(
        self,
        perf: PerformanceManager,
        monitor: Optional[SystemMonitor] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.perf = perf
        self.monitor = monitor or SystemMonitor()

        self.setWindowTitle("OCTOPUS // PERFORMANCE PROFILER")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.resize(620, 360)
        self.setStyleSheet(
            "PerformanceProfilerHud { background-color: rgba(4, 16, 26, 240); "
            "border: 1px solid #00E5FF; border-radius: 10px; color: #E8FCFF; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        title = QLabel("◈ DEV PERFORMANCE PROFILER // FUI & LATENCY", self)
        title.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 11px; font-weight: 700; background: transparent;"
        )
        hdr.addWidget(title, 1)

        btn_refresh = QPushButton("REFRESH", self)
        btn_refresh.setStyleSheet(
            "QPushButton { background: #0B1E2E; color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 3px 8px; font-size: 10px; }"
        )
        btn_refresh.clicked.connect(self.refresh)
        hdr.addWidget(btn_refresh)

        btn_close = QPushButton("×", self)
        btn_close.setFixedSize(24, 24)
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; color: #FF5263; border: none; font-size: 15px; font-weight: 700; }"
        )
        btn_close.clicked.connect(self.hide)
        hdr.addWidget(btn_close)
        root.addLayout(hdr)

        self._lbl_summary = QLabel("Collecting metrics...", self)
        self._lbl_summary.setWordWrap(True)
        self._lbl_summary.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; "
            "background: rgba(7, 22, 34, 200); border: 1px solid #13475E; border-radius: 6px; padding: 8px;"
        )
        root.addWidget(self._lbl_summary)

        self._table = QTableWidget(0, 6, self)
        self._table.setHorizontalHeaderLabels(
            ["REQ ID", "PROVIDER", "SUBMIT ms", "FUI ms", "FINAL ms", "STATUS"]
        )
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.setStyleSheet(
            "QTableWidget { background: #061019; color: #E8FCFF; border: 1px solid #13475E; font-size: 10.5px; }"
            "QHeaderView::section { background: #071622; color: #00E5FF; border: 1px solid #13475E; padding: 4px; }"
        )
        root.addWidget(self._table, 1)

        self.perf.trace_updated.connect(lambda _rid, _d: self.refresh())
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()
        self._timer.start(2500)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def refresh(self) -> None:
        snap = self.perf.snapshot()
        sys_snap = self.monitor.sample(include_gpu=False)
        st = snap["startup_ms"]
        startup_str = " | ".join(f"{k}={v}ms" for k, v in st.items()) or "N/A"
        self._lbl_summary.setText(
            f"Startup: {startup_str}\n"
            f"Avg FUI: {snap['avg_fui_ms']} ms · Avg Final: {snap['avg_final_ms']} ms · "
            f"Cache Hits: {snap['total_cache_hits']} · Dupes Avoided: {snap['total_duplicate_searches_avoided']}\n"
            f"Process RSS: {snap['process_rss_mb']} MB · Host CPU: {sys_snap.cpu_percent:.1f}% · "
            f"RAM: {sys_snap.ram_used_gb:.1f}/{sys_snap.ram_total_gb:.1f} GB ({sys_snap.ram_percent:.0f}%)"
        )

        traces = list(reversed(snap["recent_traces"]))
        self._table.setRowCount(len(traces))
        for row, t in enumerate(traces):
            self._table.setItem(row, 0, QTableWidgetItem(str(t["request_id"])))
            self._table.setItem(row, 1, QTableWidgetItem(str(t["provider"] or "—")))
            self._table.setItem(row, 2, QTableWidgetItem(str(t["submission_feedback_ms"] or "—")))
            self._table.setItem(row, 3, QTableWidgetItem(str(t["first_useful_info_ms"] or "—")))
            self._table.setItem(row, 4, QTableWidgetItem(str(t["final_response_ms"] or "—")))
            self._table.setItem(row, 5, QTableWidgetItem(str(t["status"])))
