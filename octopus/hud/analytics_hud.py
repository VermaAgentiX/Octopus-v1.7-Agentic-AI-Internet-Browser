"""C. Analytics HUD — KPI cards, native bar/line/pie charts, and comparison tables."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from octopus.animations.animation_manager import AnimationManager
from octopus.components.chart_widget import NativeChartWidget
from octopus.components.metric_card import MetricCardWidget
from octopus.hud.base_hud import BaseHoloHud


class AnalyticsHud(BaseHoloHud):
    """Displays validated numerical KPIs, native QPainter charts, and comparison tables."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-analytics",
        title: str = "ANALYTICS & METRICS",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="analytics",
            title=title,
            accent_color="#FF9D35",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(620, 500)

        self._kpi_row = QHBoxLayout()
        self._kpi_row.setSpacing(8)
        self._body_layout.addLayout(self._kpi_row)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        mode_row.addWidget(QLabel("CHART VIEW:", self._body_host))
        self._current_series: list[dict[str, Any]] = []
        self._current_chart_title = ""
        for ct in ("bar", "line", "pie"):
            b = QPushButton(ct.upper(), self._body_host)
            b.setStyleSheet(
                "QPushButton { background: #0B1E2E; color: #00E5FF; border: 1px solid #13475E; "
                "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; }"
                "QPushButton:hover { border-color: #00FFD1; color: #00FFD1; }"
            )
            b.clicked.connect(lambda _c=False, mode=ct: self._switch_chart(mode))
            mode_row.addWidget(b)
        mode_row.addStretch(1)
        self._body_layout.addLayout(mode_row)

        self._chart = NativeChartWidget(self._body_host)
        self._body_layout.addWidget(self._chart)

        self._table = QTableWidget(0, 0, self._body_host)
        self._table.setStyleSheet(
            "QTableWidget { background: #05131F; color: #DFFCF8; border: 1px solid #13475E; font-size: 11px; }"
            "QHeaderView::section { background: #071622; color: #00E5FF; border: 1px solid #13475E; padding: 4px; }"
        )
        self._table.hide()
        self._body_layout.addWidget(self._table)

    def set_kpis(self, kpis: list[dict[str, Any]]) -> None:
        while self._kpi_row.count():
            it = self._kpi_row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        for idx, k in enumerate(kpis[:4]):
            accent = ("#00E5FF", "#00FFD1", "#FF9D35", "#00FF91")[idx % 4]
            card = MetricCardWidget(
                str(k.get("label") or "Metric"),
                k.get("value", "—"),
                delta=k.get("delta"),
                trend=k.get("trend"),
                accent=accent,
                parent=self._body_host,
            )
            self._kpi_row.addWidget(card)

    def set_chart(self, *, chart_type: str, series: list[dict[str, Any]], title: str = "") -> None:
        self._current_series = list(series or [])
        self._current_chart_title = title
        self._chart.set_data(chart_type=chart_type, series=self._current_series, title=title)
        self.set_copy_text(f"{title}\n{series}")
        self.set_status("RENDERED", "#00FF91")

    def _switch_chart(self, chart_type: str) -> None:
        if self._current_series:
            self._chart.set_data(
                chart_type=chart_type,
                series=self._current_series,
                title=self._current_chart_title,
            )

    def set_comparison_table(
        self,
        entities: list[dict[str, Any]],
        criteria: list[dict[str, Any]],
        values: dict[str, dict[str, Any]],
    ) -> None:
        if not entities or not criteria:
            return
        self._table.setRowCount(len(criteria))
        self._table.setColumnCount(len(entities) + 1)
        headers = ["Criterion"] + [str(e.get("name") or e.get("id")) for e in entities]
        self._table.setHorizontalHeaderLabels(headers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for r, c in enumerate(criteria):
            self._table.setItem(r, 0, QTableWidgetItem(str(c.get("label") or c.get("key"))))
            for col, e in enumerate(entities, start=1):
                val = values.get(str(e.get("id")), {}).get(str(c.get("key")), "—")
                self._table.setItem(r, col, QTableWidgetItem(str(val)))
        self._table.show()
