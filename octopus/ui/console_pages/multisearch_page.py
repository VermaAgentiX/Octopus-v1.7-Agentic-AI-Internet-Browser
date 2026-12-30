"""Page 03 — Multi-Search Workspace & Custom Grid Builder."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from octopus.ui.console_components import (
    ConfirmationDialog,
    EmptyStateWidget,
    SectionHeader,
    SplitPane,
    WorkspaceHeader,
    make_button,
    make_frame,
    make_label,
)


class MultiSearchPage(QWidget):
    """Intuitive Multi-Search Workspace Manager, Engine Matrix, and Saved Workspace Cards."""

    def __init__(
        self,
        *,
        saved_layouts: list[str],
        layout_csv_resolver: Callable[[str], Path],
        on_launch: Callable[[], None],
        on_run_query: Callable[[str], None],
        on_explore_query: Callable[[str], None],
        on_spawn_browser: Callable[[], None],
        on_reset_urls: Callable[[], None],
        on_organise: Callable[[], None],
        on_create_instance: Callable[[], None],
        on_save_workspace: Callable[[], None],
        on_open_workspace: Callable[[str], None],
        on_delete_workspace: Callable[[str], None],
        on_window_mode_changed: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout_csv_resolver = layout_csv_resolver
        self._on_run_query = on_run_query
        self._on_explore_query = on_explore_query
        self._on_open_workspace = on_open_workspace
        self._on_delete_workspace = on_delete_workspace

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Header
        self.header = WorkspaceHeader(
            "Multi-Search",
            "Configure parallel search engines, create custom URL workspaces with {query}, and launch synchronized browser grids.",
            badge="0 Active Sessions",
        )
        b_launch = make_button("Launch Workspace", "primary", icon="play", icon_color="#22D3EE")
        b_launch.clicked.connect(on_launch)
        b_new_br = make_button("+ New Browser", "accent", icon="plus")
        b_new_br.clicked.connect(on_spawn_browser)
        b_org = make_button("Organize Panes", "accent", icon="grid")
        b_org.clicked.connect(on_organise)
        b_rst = make_button("Reset URLs", "ghost", icon="refresh")
        b_rst.clicked.connect(on_reset_urls)
        for b in (b_launch, b_new_br, b_org, b_rst):
            self.header.add_action(b)
        lay.addWidget(self.header)

        # Search Execution Bar
        exec_card = make_frame("card")
        exec_lay = QHBoxLayout(exec_card)
        exec_lay.setContentsMargins(14, 10, 14, 10)
        exec_lay.setSpacing(8)

        self.query_input = QLineEdit()
        self.query_input.setPlaceholderText("Enter a search query to execute across all active destinations...")
        self.query_input.returnPressed.connect(self._execute_search)
        exec_lay.addWidget(self.query_input, 2)

        b_run = make_button("Execute Search", "primary", icon="globe")
        b_run.clicked.connect(self._execute_search)
        b_exp = make_button("Google Explore", "accent", icon="compass")
        b_exp.clicked.connect(self._execute_explore)
        exec_lay.addWidget(b_run)
        exec_lay.addWidget(b_exp)

        exec_lay.addWidget(make_label("Mode:", "muted"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Floating Windows", "floating")
        self.mode_combo.addItem("Docked Canvas", "docked")
        self.mode_combo.currentIndexChanged.connect(lambda _i: on_window_mode_changed())
        exec_lay.addWidget(self.mode_combo)

        exec_lay.addWidget(make_label("Layout:", "muted"))
        self.tile_combo = QComboBox()
        self.tile_combo.addItem("Auto Grid", "grid")
        self.tile_combo.addItem("Focus Left", "focus_left")
        self.tile_combo.addItem("Focus Right", "focus_right")
        self.tile_combo.addItem("Columns", "columns")
        self.tile_combo.addItem("Rows", "rows")
        exec_lay.addWidget(self.tile_combo)

        # Hidden-compatible active layout selector for launch_workspace
        self.layout_combo = QComboBox()
        self.layout_combo.addItem("Built-in Engines")
        for name in saved_layouts:
            self.layout_combo.addItem(name)
        self.layout_combo.setMinimumWidth(140)
        exec_lay.addWidget(self.layout_combo)
        lay.addWidget(exec_card)

        # Main Split: Left Config & Custom Builder | Right Saved Workspaces
        split = SplitPane(Qt.Orientation.Horizontal)

        # Left Pane
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_inner = QWidget()
        ll = QVBoxLayout(left_inner)
        ll.setContentsMargins(0, 0, 4, 0)
        ll.setSpacing(10)

        # Built-in Engines Card
        eng_card = make_frame("card")
        el = QVBoxLayout(eng_card)
        el.setContentsMargins(14, 12, 14, 12)
        el.setSpacing(8)
        el.addWidget(SectionHeader("Built-In Search Destinations", subtitle="Toggle engines used when launching the default multi-search grid"))

        eng_grid = QGridLayout()
        eng_grid.setSpacing(6)
        self.cb_ddg = QCheckBox("DuckDuckGo")
        self.cb_wiki = QCheckBox("Wikipedia")
        self.cb_yt = QCheckBox("YouTube")
        self.cb_bing = QCheckBox("Bing Search")
        self.cb_google = QCheckBox("Google Search")
        self.cb_images = QCheckBox("Google Images")
        self.cb_gpt = QCheckBox("ChatGPT Web")
        for cb in (self.cb_ddg, self.cb_wiki, self.cb_yt, self.cb_bing):
            cb.setChecked(True)
        for cb in (self.cb_google, self.cb_images, self.cb_gpt):
            cb.setChecked(False)
        for idx, cb in enumerate((self.cb_ddg, self.cb_wiki, self.cb_yt, self.cb_bing, self.cb_google, self.cb_images, self.cb_gpt)):
            eng_grid.addWidget(cb, idx // 3, idx % 3)
        el.addLayout(eng_grid)
        ll.addWidget(eng_card)

        # Custom Workspace Builder Card
        bld_card = make_frame("card")
        bl = QVBoxLayout(bld_card)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(8)

        bld_head = SectionHeader(
            "Custom Workspace Builder",
            subtitle="Use {query} in any URL template (example: https://www.google.com/search?q={query})",
        )
        b_capture = make_button("Capture Browser Window", "accent", icon="plus")
        b_capture.setProperty("nexusBtn", "pill")
        b_capture.clicked.connect(on_create_instance)
        bld_head.add_action(b_capture)
        bl.addWidget(bld_head)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.dest_name_input = QLineEdit()
        self.dest_name_input.setPlaceholderText("Destination name (e.g. GitHub)")
        self.dest_url_input = QLineEdit()
        self.dest_url_input.setPlaceholderText("https://github.com/search?q={query}")
        b_add_dest = make_button("Add Destination", "primary", icon="plus")
        b_add_dest.clicked.connect(self._add_destination_row)
        add_row.addWidget(self.dest_name_input, 1)
        add_row.addWidget(self.dest_url_input, 2)
        add_row.addWidget(b_add_dest)
        bl.addLayout(add_row)

        self.layout_table = QTableWidget(0, 3)
        self.layout_table.setHorizontalHeaderLabels(
            ["NAME", "URL TEMPLATE ({query})", "GEOMETRY (x,y,w,h)"]
        )
        self.layout_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.layout_table.setColumnWidth(0, 120)
        self.layout_table.setColumnWidth(2, 136)
        self.layout_table.setAlternatingRowColors(True)
        self.layout_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.layout_table.setMinimumHeight(180)
        bl.addWidget(self.layout_table, 1)

        save_row = QHBoxLayout()
        save_row.setSpacing(6)
        self.ws_name_input = QLineEdit()
        self.ws_name_input.setPlaceholderText("Workspace name (e.g. AI Research Grid)")
        b_save = make_button("Save Workspace", "success", icon="plus", icon_color="#14E8C1")
        b_save.clicked.connect(on_save_workspace)
        b_del_row = make_button("Remove Row", "danger")
        b_del_row.clicked.connect(self._remove_selected_or_last_row)
        b_clear = make_button("Clear", "ghost")
        b_clear.clicked.connect(lambda: self.layout_table.setRowCount(0))
        save_row.addWidget(self.ws_name_input, 1)
        save_row.addWidget(b_save)
        save_row.addWidget(b_del_row)
        save_row.addWidget(b_clear)
        bl.addLayout(save_row)
        ll.addWidget(bld_card, 1)

        left_scroll.setWidget(left_inner)
        split.addWidget(left_scroll)

        # Right Pane: Saved Workspaces
        right_card = make_frame("card")
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(8)
        rl.addWidget(SectionHeader("Saved Workspaces", subtitle="Open, edit, or delete reusable multi-search layouts"))

        self.saved_stack = QStackedWidget()
        self.empty_workspaces = EmptyStateWidget(
            "No custom workspaces yet",
            "Add two or more search destinations on the left with {query} in their URLs, name your workspace, and click Save Workspace.",
            icon="grid",
        )
        b_first = make_button("Create your first workspace", "primary", icon="plus")
        b_first.clicked.connect(self._focus_builder)
        self.empty_workspaces.add_action(b_first)
        self.saved_stack.addWidget(self.empty_workspaces)

        ws_scroll = QScrollArea()
        ws_scroll.setWidgetResizable(True)
        self._ws_cards_host = QWidget()
        self._ws_cards_lay = QVBoxLayout(self._ws_cards_host)
        self._ws_cards_lay.setContentsMargins(0, 0, 4, 0)
        self._ws_cards_lay.setSpacing(8)
        self._ws_cards_lay.addStretch(1)
        ws_scroll.setWidget(self._ws_cards_host)
        self.saved_stack.addWidget(ws_scroll)

        rl.addWidget(self.saved_stack, 1)
        split.addWidget(right_card)
        split.setSizes([640, 380])
        lay.addWidget(split, 1)

        self.refresh_saved_workspaces(saved_layouts)

    def _execute_search(self) -> None:
        q = self.query_input.text().strip()
        if q:
            self._on_run_query(q)
        else:
            self.query_input.setFocus()

    def _execute_explore(self) -> None:
        q = self.query_input.text().strip()
        if q:
            self._on_explore_query(q)
        else:
            self.query_input.setFocus()

    def _focus_builder(self) -> None:
        self.dest_name_input.setFocus()

    def _add_destination_row(self) -> None:
        name = self.dest_name_input.text().strip()
        url = self.dest_url_input.text().strip()
        if not url:
            self.dest_url_input.setFocus()
            return
        if "://" not in url:
            url = "https://" + url
        if not name:
            name = url.split("//", 1)[-1].split("/", 1)[0]
        self.append_row(name, url, "auto")
        self.dest_name_input.clear()
        self.dest_url_input.clear()

    def append_row(self, name: str, url: str, geo: str = "auto") -> None:
        row = self.layout_table.rowCount()
        self.layout_table.setRowCount(row + 1)
        self.layout_table.setItem(row, 0, QTableWidgetItem(name))
        self.layout_table.setItem(row, 1, QTableWidgetItem(url))
        self.layout_table.setItem(row, 2, QTableWidgetItem(geo))

    def _remove_selected_or_last_row(self) -> None:
        r = self.layout_table.currentRow()
        if r < 0:
            r = self.layout_table.rowCount() - 1
        if r >= 0:
            self.layout_table.removeRow(r)

    def update_active_sessions(self, count: int) -> None:
        self.header.set_badge(f"{count} Active Pane{'s' if count != 1 else ''}")

    def refresh_saved_workspaces(self, saved_layouts: list[str]) -> None:
        # Sync combo
        cur_txt = self.layout_combo.currentText()
        self.layout_combo.blockSignals(True)
        self.layout_combo.clear()
        self.layout_combo.addItem("Built-in Engines")
        for name in saved_layouts:
            self.layout_combo.addItem(name)
        idx = self.layout_combo.findText(cur_txt)
        if idx >= 0:
            self.layout_combo.setCurrentIndex(idx)
        self.layout_combo.blockSignals(False)

        # Clear existing cards
        while self._ws_cards_lay.count() > 1:
            item = self._ws_cards_lay.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        if not saved_layouts:
            self.saved_stack.setCurrentIndex(0)
            return

        self.saved_stack.setCurrentIndex(1)
        for name in saved_layouts:
            card = self._build_workspace_card(name)
            self._ws_cards_lay.insertWidget(self._ws_cards_lay.count() - 1, card)

    def _build_workspace_card(self, name: str) -> QWidget:
        card = make_frame("subtleCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        dest_count = 0
        last_used = "Saved"
        csv_path = self._layout_csv_resolver(name)
        if csv_path.exists():
            try:
                with open(csv_path, "r", encoding="utf-8", errors="ignore") as fh:
                    rows = list(csv.DictReader(fh))
                    dest_count = len(rows)
                from datetime import datetime
                mtime = datetime.fromtimestamp(csv_path.stat().st_mtime)
                last_used = mtime.strftime("%Y-%m-%d %H:%M")
            except Exception:
                pass

        top = QHBoxLayout()
        top.addWidget(make_label(name, "sectionTitle"), 1)
        top.addWidget(make_label(f"{dest_count} destinations", "badge"))
        lay.addLayout(top)

        lay.addWidget(make_label(f"Modified: {last_used}", "muted"))

        btns = QHBoxLayout()
        btns.setSpacing(6)
        b_open = make_button("Open", "primary", icon="play")
        b_open.setProperty("nexusBtn", "pill")
        b_open.clicked.connect(lambda _c=False, n=name: self._on_open_workspace(n))

        b_edit = make_button("Edit", "accent")
        b_edit.setProperty("nexusBtn", "pill")
        b_edit.clicked.connect(lambda _c=False, n=name: self._load_workspace_into_builder(n))

        b_del = make_button("Delete", "danger")
        b_del.setProperty("nexusBtn", "pill")
        b_del.clicked.connect(lambda _c=False, n=name: self._confirm_delete(n))

        btns.addWidget(b_open)
        btns.addWidget(b_edit)
        btns.addWidget(b_del)
        btns.addStretch(1)
        lay.addLayout(btns)
        return card

    def _load_workspace_into_builder(self, name: str) -> None:
        csv_path = self._layout_csv_resolver(name)
        if not csv_path.exists():
            return
        self.ws_name_input.setText(name)
        self.layout_table.setRowCount(0)
        try:
            with open(csv_path, "r", encoding="utf-8", errors="ignore") as fh:
                for row in csv.DictReader(fh):
                    self.append_row(
                        str(row.get("name") or ""),
                        str(row.get("url") or ""),
                        str(row.get("geometry") or "auto"),
                    )
        except Exception:
            pass

    def _confirm_delete(self, name: str) -> None:
        if ConfirmationDialog.ask(
            self,
            "Delete Workspace",
            f"Delete saved workspace '{name}'? This removes its layout CSV file.",
            confirm_label="Delete",
        ):
            self._on_delete_workspace(name)
