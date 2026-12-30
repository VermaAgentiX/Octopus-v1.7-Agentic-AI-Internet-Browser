"""Page 02 — Visualization Manager & Embedded Canvas."""

from __future__ import annotations

import json
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMdiArea,
    QMenu,
    QPlainTextEdit,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from octopus.core.models import ALL_VIZ_TYPES, VisualizationRecord
from octopus.ui.console_components import (
    ConfirmationDialog,
    EmptyStateWidget,
    SearchField,
    SectionHeader,
    SplitPane,
    WorkspaceHeader,
    make_button,
    make_frame,
    make_label,
)


class VisualizationsPage(QWidget):
    """Spatial Visualization Manager with filtering, multi-select bulk actions, live preview, and docked MDI canvas."""

    def __init__(
        self,
        *,
        on_spawn_sample: Callable[[str], None],
        on_demo: Callable[[], None],
        on_arrange: Callable[[str], None],
        on_minimize_all: Callable[[], None],
        on_close_all: Callable[[], None],
        on_focus: Callable[[str], None],
        on_expand: Callable[[str, str], None],
        on_toggle_collapse: Callable[[str], None],
        on_toggle_pin: Callable[[str, bool | None], None],
        on_toggle_click_through: Callable[[str], None],
        on_refresh_viz: Callable[[str], None],
        on_close_ids: Callable[[list[str]], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_spawn_sample = on_spawn_sample
        self._on_arrange = on_arrange
        self._on_close_all = on_close_all
        self._on_focus = on_focus
        self._on_expand = on_expand
        self._on_toggle_collapse = on_toggle_collapse
        self._on_toggle_pin = on_toggle_pin
        self._on_toggle_click_through = on_toggle_click_through
        self._on_refresh_viz = on_refresh_viz
        self._on_close_ids = on_close_ids

        self._records: list[VisualizationRecord] = []
        self._collapsed_map: dict[str, bool] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Header
        self.header = WorkspaceHeader(
            "Visualizations",
            "Manage floating holographic HUDs, spatial layouts, density states, and docked canvas views.",
            badge="0 Active",
        )

        self.search_field = SearchField("Filter by title or ID...")
        self.search_field.setMaximumWidth(220)
        self.search_field.text_changed.connect(lambda _t: self._apply_filters())
        self.header.add_action(self.search_field)

        self.type_filter = QComboBox()
        self.type_filter.setMinimumWidth(150)
        self.type_filter.addItem("All Types", "all")
        for vt in ALL_VIZ_TYPES:
            self.type_filter.addItem(vt.replace("_", " ").title(), vt)
        self.type_filter.currentIndexChanged.connect(lambda _i: self._apply_filters())
        self.header.add_action(self.type_filter)

        self.btn_create = make_button("Create HUD", "primary", icon="plus")
        create_menu = QMenu(self.btn_create)
        for vt, label in (
            ("information", "Information HUD"),
            ("knowledge_graph", "Knowledge Graph"),
            ("chart", "Telemetry Chart"),
            ("diagram", "Mermaid Diagram"),
            ("comparison", "Comparison Matrix"),
            ("research", "Research Synthesis"),
            ("circular_scanner", "Circular Scanner"),
            ("timeline", "Chronology Timeline"),
            ("custom_hud", "Custom Sandboxed HUD"),
        ):
            create_menu.addAction(label, lambda _chk=False, k=vt: on_spawn_sample(k))
        self.btn_create.setMenu(create_menu)
        self.header.add_action(self.btn_create)

        b_spatial = make_button("Arrange Spatial", "accent", icon="grid")
        b_spatial.clicked.connect(lambda: on_arrange("spatial"))
        self.header.add_action(b_spatial)

        b_tile = make_button("Tile Floating", "accent")
        b_tile.clicked.connect(lambda: on_arrange("grid"))
        self.header.add_action(b_tile)

        b_min_all = make_button("Minimize All", "ghost")
        b_min_all.clicked.connect(on_minimize_all)
        self.header.add_action(b_min_all)

        self.btn_close_all = make_button("Close All", "danger", icon="clear", icon_color="#EF4444")
        self.btn_close_all.clicked.connect(self._confirm_close_all)
        self.header.add_action(self.btn_close_all)
        lay.addWidget(self.header)

        # Stack: Empty State vs Active Workspace
        self.content_stack = QStackedWidget()

        # Empty State (0)
        self.empty_state = EmptyStateWidget(
            "Your spatial workspace is clear",
            "Create a holographic HUD directly, ask J.A.R.V.I.S. from the Command Center, or connect an external AI agent over FastMCP.",
            icon="viz",
        )
        b_e_info = make_button("Create Information HUD", "primary", icon="overview")
        b_e_info.clicked.connect(lambda: on_spawn_sample("information"))
        b_e_kg = make_button("Launch Knowledge Graph", "accent", icon="agent")
        b_e_kg.clicked.connect(lambda: on_spawn_sample("knowledge_graph"))
        b_e_chart = make_button("Launch Chart HUD", "accent", icon="monitor")
        b_e_chart.clicked.connect(lambda: on_spawn_sample("chart"))
        b_e_demo = make_button("Open Demo Visualization", "success", icon="play", icon_color="#14E8C1")
        b_e_demo.clicked.connect(on_demo)
        for b in (b_e_info, b_e_kg, b_e_chart, b_e_demo):
            self.empty_state.add_action(b)
        self.content_stack.addWidget(self.empty_state)

        # Active Workspace Split (1)
        active_split = SplitPane(Qt.Orientation.Horizontal)

        # Left Pane: Bulk Controls + Table + Contextual Single-HUD Actions
        left_card = make_frame("card")
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(12, 12, 12, 12)
        ll.setSpacing(8)

        bulk_row = QHBoxLayout()
        bulk_row.setSpacing(6)
        b_sel_all = make_button("Select All", "chipFilter")
        b_sel_all.clicked.connect(lambda: self._set_all_checked(True))
        b_sel_none = make_button("Clear", "chipFilter")
        b_sel_none.clicked.connect(lambda: self._set_all_checked(False))
        self.btn_bulk_pin = make_button("Pin Selected", "chipFilter")
        self.btn_bulk_pin.clicked.connect(lambda: self._bulk_pin(True))
        self.btn_bulk_unpin = make_button("Unpin Selected", "chipFilter")
        self.btn_bulk_unpin.clicked.connect(lambda: self._bulk_pin(False))
        self.btn_bulk_close = make_button("Close Selected", "danger")
        self.btn_bulk_close.setProperty("nexusBtn", "pill")
        self.btn_bulk_close.clicked.connect(self._bulk_close)
        for b in (b_sel_all, b_sel_none, self.btn_bulk_pin, self.btn_bulk_unpin):
            bulk_row.addWidget(b)
        bulk_row.addStretch(1)
        bulk_row.addWidget(self.btn_bulk_close)
        ll.addLayout(bulk_row)

        self.viz_table = QTableWidget(0, 7)
        self.viz_table.setHorizontalHeaderLabels(
            ["VIZ ID", "TYPE", "TITLE", "MODE", "STATE", "VER", "GEOMETRY"]
        )
        hdr = self.viz_table.horizontalHeader()
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setMinimumSectionSize(44)
        self.viz_table.setColumnWidth(0, 112)
        self.viz_table.setColumnWidth(1, 108)
        self.viz_table.setColumnWidth(3, 74)
        self.viz_table.setColumnWidth(4, 84)
        self.viz_table.setColumnWidth(5, 44)
        self.viz_table.setColumnWidth(6, 120)
        self.viz_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.viz_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.viz_table.setAlternatingRowColors(True)
        self.viz_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.viz_table.itemSelectionChanged.connect(self._on_selection_changed)
        self.viz_table.itemChanged.connect(lambda _it: self._update_action_states())
        self.viz_table.cellDoubleClicked.connect(lambda r, _c: self._focus_row(r))
        ll.addWidget(self.viz_table, 1)

        # Contextual Actions Bar
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self.btn_focus = make_button("Focus", "primary")
        self.btn_expand = make_button("Expand", "accent")
        self.btn_collapse = make_button("Collapse", "accent")
        self.btn_pin = make_button("Pin / Unpin", "accent")
        self.btn_pass = make_button("Click-Through", "accent")
        self.btn_update = make_button("Refresh", "accent", icon="refresh")
        self.btn_close_one = make_button("Close", "danger")
        for b in (
            self.btn_focus,
            self.btn_expand,
            self.btn_collapse,
            self.btn_pin,
            self.btn_pass,
            self.btn_update,
            self.btn_close_one,
        ):
            b.setProperty("nexusBtn", "pill")
            act_row.addWidget(b)
        act_row.addStretch(1)
        ll.addLayout(act_row)

        self.btn_focus.clicked.connect(lambda: self._with_selected(self._on_focus))
        self.btn_expand.clicked.connect(lambda: self._with_selected(lambda vid: self._on_expand(vid, "expanded")))
        self.btn_collapse.clicked.connect(lambda: self._with_selected(self._on_toggle_collapse))
        self.btn_pin.clicked.connect(lambda: self._with_selected(lambda vid: self._on_toggle_pin(vid, None)))
        self.btn_pass.clicked.connect(lambda: self._with_selected(self._on_toggle_click_through))
        self.btn_update.clicked.connect(lambda: self._with_selected(self._on_refresh_viz))
        self.btn_close_one.clicked.connect(lambda: self._with_selected(lambda vid: self._on_close_ids([vid])))

        active_split.addWidget(left_card)

        # Right Pane: Inspector / Preview + Docked MDI Canvas
        right_tabs = QTabWidget()
        self.right_tabs = right_tabs

        preview_tab = QWidget()
        pv_lay = QVBoxLayout(preview_tab)
        pv_lay.setContentsMargins(10, 10, 10, 10)
        pv_lay.setSpacing(8)
        self.preview_title = make_label("Select a visualization to inspect", "sectionTitle", wrap=True)
        self.preview_meta = make_label("Click any item in the list to view metadata and structured payload preview.", "muted", wrap=True)
        pv_lay.addWidget(self.preview_title)
        pv_lay.addWidget(self.preview_meta)

        self.preview_body = QPlainTextEdit()
        self.preview_body.setProperty("nexusMono", "true")
        self.preview_body.setReadOnly(True)
        pv_lay.addWidget(self.preview_body, 1)
        right_tabs.addTab(preview_tab, "Inspector && Preview")

        mdi_tab = QWidget()
        mdi_lay = QVBoxLayout(mdi_tab)
        mdi_lay.setContentsMargins(6, 6, 6, 6)
        mdi_lay.setSpacing(6)
        mdi_bar = QHBoxLayout()
        mdi_bar.addWidget(make_label("Docked Subwindows", "sectionTitle"), 1)
        b_mdi_tile = make_button("Tile MDI", "accent")
        b_mdi_tile.setProperty("nexusBtn", "pill")
        b_mdi_casc = make_button("Cascade", "accent")
        b_mdi_casc.setProperty("nexusBtn", "pill")
        mdi_bar.addWidget(b_mdi_tile)
        mdi_bar.addWidget(b_mdi_casc)
        mdi_lay.addLayout(mdi_bar)

        self.mdi_area = QMdiArea()
        self.mdi_area.setStyleSheet("background-color: #050D15; border: 1px solid #163E54; border-radius: 6px;")
        b_mdi_tile.clicked.connect(self.mdi_area.tileSubWindows)
        b_mdi_casc.clicked.connect(self.mdi_area.cascadeSubWindows)
        mdi_lay.addWidget(self.mdi_area, 1)
        right_tabs.addTab(mdi_tab, "Docked Canvas")

        active_split.addWidget(right_tabs)
        active_split.setSizes([640, 420])
        self.content_stack.addWidget(active_split)

        lay.addWidget(self.content_stack, 1)
        self._update_action_states()

    def show_docked_tab(self) -> None:
        self.content_stack.setCurrentIndex(1)
        self.right_tabs.setCurrentIndex(1)

    def refresh_records(self, records: list[VisualizationRecord], collapsed_map: dict[str, bool]) -> None:
        self._records = list(records)
        self._collapsed_map = dict(collapsed_map)
        self.header.set_badge(f"{len(records)} Active")
        self.btn_close_all.setEnabled(len(records) > 0)

        has_docked_subwindows = len(self.mdi_area.subWindowList()) > 0
        if not records and not has_docked_subwindows:
            self.content_stack.setCurrentIndex(0)
        else:
            self.content_stack.setCurrentIndex(1)
        self._apply_filters()

    def _apply_filters(self) -> None:
        needle = self.search_field.text().strip().lower()
        vt_filter = self.type_filter.currentData() or "all"
        prev_selected = self.selected_viz_id()
        prev_checked = set(self.checked_viz_ids())

        filtered = []
        for rec in self._records:
            if vt_filter != "all" and rec.viz_type != vt_filter:
                continue
            if needle and needle not in rec.title.lower() and needle not in rec.viz_id.lower() and needle not in rec.viz_type.lower():
                continue
            filtered.append(rec)

        self.viz_table.blockSignals(True)
        self.viz_table.setRowCount(len(filtered))
        restore_row = -1
        for row_idx, rec in enumerate(filtered):
            geo = f"{rec.geometry.x},{rec.geometry.y},{rec.geometry.width},{rec.geometry.height}"
            flags = []
            if rec.pinned:
                flags.append("Pinned")
            if rec.click_through:
                flags.append("Click-Through")
            if self._collapsed_map.get(rec.viz_id, False):
                flags.append("Collapsed")
            state_str = " · ".join(flags) if flags else "Active"

            id_item = QTableWidgetItem(rec.viz_id)
            id_item.setFlags(id_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            id_item.setCheckState(
                Qt.CheckState.Checked if rec.viz_id in prev_checked else Qt.CheckState.Unchecked
            )
            self.viz_table.setItem(row_idx, 0, id_item)
            self.viz_table.setItem(row_idx, 1, QTableWidgetItem(rec.viz_type))
            self.viz_table.setItem(row_idx, 2, QTableWidgetItem(rec.title))
            self.viz_table.setItem(row_idx, 3, QTableWidgetItem(rec.window_mode))
            self.viz_table.setItem(row_idx, 4, QTableWidgetItem(state_str))
            self.viz_table.setItem(row_idx, 5, QTableWidgetItem(f"v{rec.version}"))
            self.viz_table.setItem(row_idx, 6, QTableWidgetItem(geo))
            if prev_selected and rec.viz_id == prev_selected:
                restore_row = row_idx
        self.viz_table.blockSignals(False)

        if restore_row >= 0:
            self.viz_table.selectRow(restore_row)
        elif filtered and self.viz_table.currentRow() < 0:
            self.viz_table.selectRow(0)
        self._on_selection_changed()

    def selected_viz_id(self) -> str | None:
        row = self.viz_table.currentRow()
        if row < 0:
            return None
        item = self.viz_table.item(row, 0)
        return item.text() if item else None

    def checked_viz_ids(self) -> list[str]:
        ids: list[str] = []
        for row in range(self.viz_table.rowCount()):
            it = self.viz_table.item(row, 0)
            if it is not None and it.checkState() == Qt.CheckState.Checked:
                ids.append(it.text())
        return ids

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.viz_table.blockSignals(True)
        for row in range(self.viz_table.rowCount()):
            it = self.viz_table.item(row, 0)
            if it is not None:
                it.setCheckState(state)
        self.viz_table.blockSignals(False)
        self._update_action_states()

    def _bulk_pin(self, pinned: bool) -> None:
        for vid in self.checked_viz_ids():
            self._on_toggle_pin(vid, pinned)

    def _bulk_close(self) -> None:
        ids = self.checked_viz_ids()
        if not ids:
            return
        if ConfirmationDialog.ask(
            self,
            "Close Selected Visualizations",
            f"Close {len(ids)} selected visualization(s)?",
            confirm_label="Close Selected",
        ):
            self._on_close_ids(ids)

    def _confirm_close_all(self) -> None:
        if not self._records:
            return
        if ConfirmationDialog.ask(
            self,
            "Close All Visualizations",
            f"Close all {len(self._records)} active visualization HUDs?",
            confirm_label="Close All",
        ):
            self._on_close_all()

    def _focus_row(self, row: int) -> None:
        it = self.viz_table.item(row, 0)
        if it:
            self._on_focus(it.text())

    def _with_selected(self, fn: Callable[[str], None]) -> None:
        vid = self.selected_viz_id()
        if vid:
            fn(vid)

    def _on_selection_changed(self) -> None:
        self._update_action_states()
        vid = self.selected_viz_id()
        rec = next((r for r in self._records if r.viz_id == vid), None)
        if rec is None:
            self.preview_title.setText("No visualization selected")
            self.preview_meta.setText("Select a row to inspect its configuration and payload.")
            self.preview_body.setPlainText("")
            return

        collapsed = self._collapsed_map.get(rec.viz_id, False)
        self.preview_title.setText(f"{rec.title}  ({rec.viz_type})")
        self.preview_meta.setText(
            f"ID: {rec.viz_id} · Mode: {rec.window_mode} · Version: v{rec.version} · "
            f"Pinned: {'Yes' if rec.pinned else 'No'} · Click-Through: {'Yes' if rec.click_through else 'No'} · "
            f"Collapsed: {'Yes' if collapsed else 'No'}\n"
            f"Updated: {rec.updated_at}"
        )
        try:
            self.preview_body.setPlainText(json.dumps(rec.payload, indent=2, ensure_ascii=False))
        except Exception:
            self.preview_body.setPlainText(str(rec.payload))

    def _update_action_states(self) -> None:
        vid = self.selected_viz_id()
        rec = next((r for r in self._records if r.viz_id == vid), None)
        has_sel = rec is not None
        is_floating = bool(rec and rec.window_mode == "floating")
        for b in (self.btn_focus, self.btn_expand, self.btn_collapse, self.btn_update, self.btn_close_one):
            b.setEnabled(has_sel)
        self.btn_pin.setEnabled(has_sel and is_floating)
        self.btn_pass.setEnabled(has_sel and is_floating)
        if rec is not None:
            self.btn_pin.setText("Unpin" if rec.pinned else "Pin")
            collapsed = self._collapsed_map.get(rec.viz_id, False)
            self.btn_collapse.setText("Restore" if collapsed else "Collapse")

        checked = len(self.checked_viz_ids())
        self.btn_bulk_pin.setEnabled(checked > 0)
        self.btn_bulk_unpin.setEnabled(checked > 0)
        self.btn_bulk_close.setEnabled(checked > 0)
