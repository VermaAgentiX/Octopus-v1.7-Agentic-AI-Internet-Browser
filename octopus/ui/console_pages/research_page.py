"""Page 04 — Research & History Library."""

from __future__ import annotations

import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from octopus.config import SCREENSHOTS_DIR
from octopus.core.models import VisualizationRecord
from octopus.core.storage import StateStore
from octopus.ui.console_components import (
    ConfirmationDialog,
    EmptyStateWidget,
    SearchField,
    WorkspaceHeader,
    make_button,
    make_frame,
    make_label,
)


class ResearchHistoryPage(QWidget):
    """Centralized Research Library: Recent Searches, Sessions, Bookmarks, Saved Results, and Exports."""

    def __init__(
        self,
        *,
        store: StateStore,
        on_run_query: Callable[[str], None],
        on_ask_ai: Callable[[str], None],
        on_open_webpage_hud: Callable[[str, str], None],
        on_reopen_viz: Callable[[VisualizationRecord], None],
        on_take_screenshot: Callable[[], None],
        on_open_screenshots_dir: Callable[[], None],
        on_export_pdf: Callable[[], None],
        on_open_notes: Callable[[], None],
        on_metrics_changed: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._on_run_query = on_run_query
        self._on_ask_ai = on_ask_ai
        self._on_open_webpage_hud = on_open_webpage_hud
        self._on_reopen_viz = on_reopen_viz
        self._on_metrics_changed = on_metrics_changed

        self._history_records: list[dict[str, Any]] = []
        self._bookmark_records: list[dict[str, Any]] = []
        self._saved_viz_records: list[VisualizationRecord] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Header
        self.header = WorkspaceHeader(
            "Research & History",
            "Browse recent queries, grouped research sessions, bookmarks, saved HUD snapshots, and exported reports.",
            badge="0 Searches",
        )
        self.search_field = SearchField("Search history, sessions, or bookmarks...")
        self.search_field.setMaximumWidth(260)
        self.search_field.text_changed.connect(lambda _t: self.refresh_all())
        self.header.add_action(self.search_field)

        self.date_filter = QComboBox()
        self.date_filter.addItem("All Time", "all")
        self.date_filter.addItem("Today", "today")
        self.date_filter.addItem("Last 7 Days", "week")
        self.date_filter.currentIndexChanged.connect(lambda _i: self.refresh_all())
        self.header.add_action(self.date_filter)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Newest First", "newest")
        self.sort_combo.addItem("Oldest First", "oldest")
        self.sort_combo.addItem("A to Z", "alpha")
        self.sort_combo.currentIndexChanged.connect(lambda _i: self.refresh_all())
        self.header.add_action(self.sort_combo)

        b_notes = make_button("Notes Maker", "accent", icon="pdf")
        b_notes.clicked.connect(on_open_notes)
        self.header.add_action(b_notes)
        lay.addWidget(self.header)

        # Tabs
        self.tabs = QTabWidget()

        # Tab 1: Recent Searches
        self.tabs.addTab(self._build_recent_tab(), "Recent Searches")
        # Tab 2: Research Sessions
        self.tabs.addTab(self._build_sessions_tab(), "Research Sessions")
        # Tab 3: Bookmarks
        self.tabs.addTab(self._build_bookmarks_tab(), "Bookmarks")
        # Tab 4: Saved Results
        self.tabs.addTab(self._build_saved_results_tab(), "Saved Results")
        # Tab 5: Exported Reports
        self.tabs.addTab(
            self._build_exports_tab(on_take_screenshot, on_open_screenshots_dir, on_export_pdf, on_open_notes),
            "Exported Reports",
        )

        lay.addWidget(self.tabs, 1)
        self.refresh_all()

    def _build_recent_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        self.mode_filter = QComboBox()
        self.mode_filter.addItem("All Modes", "all")
        self.mode_filter.addItem("Agent Queries", "agent")
        self.mode_filter.addItem("Multi-Search", "multi_search")
        self.mode_filter.addItem("Google Explore", "google_explore")
        self.mode_filter.currentIndexChanged.connect(lambda _i: self._render_recent())
        bar.addWidget(make_label("Category:", "muted"))
        bar.addWidget(self.mode_filter)
        bar.addStretch(1)

        b_run = make_button("Open Multi-Search", "primary", icon="globe")
        b_run.setProperty("nexusBtn", "pill")
        b_run.clicked.connect(self._run_selected_history)
        b_ask = make_button("Ask J.A.R.V.I.S.", "accent", icon="spark")
        b_ask.setProperty("nexusBtn", "pill")
        b_ask.clicked.connect(self._ask_selected_history)
        b_del = make_button("Delete", "danger")
        b_del.setProperty("nexusBtn", "pill")
        b_del.clicked.connect(self._delete_selected_history)
        b_clr = make_button("Clear History", "danger")
        b_clr.setProperty("nexusBtn", "pill")
        b_clr.clicked.connect(self._confirm_clear_history)
        for b in (b_run, b_ask, b_del, b_clr):
            bar.addWidget(b)
        lay.addLayout(bar)

        self._recent_stack = QStackedWidget()
        self._recent_empty = EmptyStateWidget(
            "No search history recorded",
            "Queries you run via Ask J.A.R.V.I.S., Multi-Search, or Google Explore will appear here automatically.",
            icon="history",
        )
        self._recent_stack.addWidget(self._recent_empty)

        self.history_list = QListWidget()
        self.history_list.itemDoubleClicked.connect(lambda item: self._on_run_query(self._extract_query(item)))
        self._recent_stack.addWidget(self.history_list)
        lay.addWidget(self._recent_stack, 1)
        return w

    def _build_sessions_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        self._sessions_stack = QStackedWidget()
        self._sessions_empty = EmptyStateWidget(
            "No research sessions yet",
            "Related searches are grouped here by session date and mode for fast review.",
            icon="history",
        )
        self._sessions_stack.addWidget(self._sessions_empty)

        self._sessions_table = QTableWidget(0, 4)
        self._sessions_table.setHorizontalHeaderLabels(["SESSION", "MODE", "QUERIES", "SAMPLE TOPICS"])
        self._sessions_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self._sessions_table.setAlternatingRowColors(True)
        self._sessions_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._sessions_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._sessions_table.cellDoubleClicked.connect(self._rerun_session_sample)
        self._sessions_stack.addWidget(self._sessions_table)
        lay.addWidget(self._sessions_stack, 1)
        return w

    def _build_bookmarks_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.bm_title = QLineEdit()
        self.bm_title.setPlaceholderText("Bookmark title...")
        self.bm_url = QLineEdit()
        self.bm_url.setPlaceholderText("https://...")
        b_add = make_button("Add Bookmark", "primary", icon="plus")
        b_add.clicked.connect(self._add_bookmark)
        b_open = make_button("Open in HUD", "accent", icon="viz")
        b_open.clicked.connect(self._open_selected_bookmark)
        b_copy = make_button("Copy URL", "ghost", icon="copy")
        b_copy.clicked.connect(self._copy_selected_bookmark)
        b_del = make_button("Delete", "danger")
        b_del.clicked.connect(self._delete_selected_bookmark)
        add_row.addWidget(self.bm_title, 1)
        add_row.addWidget(self.bm_url, 2)
        add_row.addWidget(b_add)
        add_row.addWidget(b_open)
        add_row.addWidget(b_copy)
        add_row.addWidget(b_del)
        lay.addLayout(add_row)

        self._bm_stack = QStackedWidget()
        self._bm_empty = EmptyStateWidget(
            "No saved bookmarks",
            "Save frequently used documentation, dashboards, or research links above to launch them into floating Webpage HUDs.",
            icon="globe",
        )
        self._bm_stack.addWidget(self._bm_empty)

        self.bm_list = QListWidget()
        self.bm_list.itemDoubleClicked.connect(self._open_bookmark_item)
        self._bm_stack.addWidget(self.bm_list)
        lay.addWidget(self._bm_stack, 1)
        return w

    def _build_saved_results_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.addWidget(make_label("Persisted Visualization Snapshots", "sectionTitle"), 1)
        b_reopen = make_button("Reopen Selected HUD", "primary", icon="play")
        b_reopen.setProperty("nexusBtn", "pill")
        b_reopen.clicked.connect(self._reopen_selected_saved_viz)
        top.addWidget(b_reopen)
        lay.addLayout(top)

        self._saved_stack = QStackedWidget()
        self._saved_empty = EmptyStateWidget(
            "No saved visualization snapshots",
            "Visualizations created during your sessions are saved in SQLite so you can reopen them anytime.",
            icon="viz",
        )
        self._saved_stack.addWidget(self._saved_empty)

        self._saved_table = QTableWidget(0, 4)
        self._saved_table.setHorizontalHeaderLabels(["TITLE", "TYPE", "VERSION", "UPDATED"])
        self._saved_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._saved_table.setAlternatingRowColors(True)
        self._saved_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._saved_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._saved_table.cellDoubleClicked.connect(lambda _r, _c: self._reopen_selected_saved_viz())
        self._saved_stack.addWidget(self._saved_table)
        lay.addWidget(self._saved_stack, 1)
        return w

    def _build_exports_tab(
        self,
        on_take_screenshot: Callable[[], None],
        on_open_screenshots_dir: Callable[[], None],
        on_export_pdf: Callable[[], None],
        on_open_notes: Callable[[], None],
    ) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        b_shot = make_button("Capture Screenshot", "primary", icon="plus")
        b_shot.clicked.connect(lambda: (on_take_screenshot(), self._refresh_exports()))
        b_pdf = make_button("Export Screenshots to PDF", "accent", icon="pdf")
        b_pdf.clicked.connect(lambda: (on_export_pdf(), self._refresh_exports()))
        b_dir = make_button("Open Folder", "accent")
        b_dir.clicked.connect(on_open_screenshots_dir)
        b_notes = make_button("Open Notes Maker", "accent")
        b_notes.clicked.connect(on_open_notes)
        b_ref = make_button("Refresh", "ghost", icon="refresh")
        b_ref.clicked.connect(self._refresh_exports)
        for b in (b_shot, b_pdf, b_dir, b_notes, b_ref):
            bar.addWidget(b)
        bar.addStretch(1)
        lay.addLayout(bar)

        self._exports_stack = QStackedWidget()
        self._exports_empty = EmptyStateWidget(
            "No exported reports or screenshots yet",
            "Capture a desktop screenshot or export compiled research screenshots to PDF.",
            icon="pdf",
        )
        self._exports_stack.addWidget(self._exports_empty)

        self._exports_table = QTableWidget(0, 3)
        self._exports_table.setHorizontalHeaderLabels(["FILE NAME", "SIZE", "MODIFIED"])
        self._exports_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._exports_table.setAlternatingRowColors(True)
        self._exports_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._exports_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._exports_table.cellDoubleClicked.connect(self._open_export_row)
        self._exports_stack.addWidget(self._exports_table)
        lay.addWidget(self._exports_stack, 1)
        return w

    def refresh_all(self) -> None:
        self._history_records = self._store.get_search_history_records(limit=250)
        self._bookmark_records = self._store.list_bookmarks()
        self._saved_viz_records = self._store.list_saved_visualizations(open_only=False)
        self.header.set_badge(f"{len(self._history_records)} Searches")
        self._render_recent()
        self._render_sessions()
        self._render_bookmarks()
        self._render_saved_results()
        self._refresh_exports()

    def _passes_common_filters(self, text: str, created_at: str) -> bool:
        needle = self.search_field.text().strip().lower()
        if needle and needle not in text.lower():
            return False
        df = self.date_filter.currentData() or "all"
        if df != "all" and created_at:
            try:
                dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                now = datetime.now(timezone.utc)
                if df == "today" and dt.date() != now.date():
                    return False
                if df == "week" and dt < now - timedelta(days=7):
                    return False
            except Exception:
                pass
        return True

    def _render_recent(self) -> None:
        mode_flt = self.mode_filter.currentData() or "all"
        sort_key = self.sort_combo.currentData() or "newest"
        rows = [
            r
            for r in self._history_records
            if (mode_flt == "all" or r.get("mode") == mode_flt)
            and self._passes_common_filters(
                f"{r.get('query', '')} {r.get('mode', '')}", str(r.get("created_at") or "")
            )
        ]
        if sort_key == "oldest":
            rows = list(reversed(rows))
        elif sort_key == "alpha":
            rows = sorted(rows, key=lambda x: str(x.get("query") or "").lower())

        self.history_list.clear()
        seen: set[str] = set()
        for r in rows:
            q = str(r.get("query") or "").strip()
            if not q or q in seen:
                continue
            seen.add(q)
            mode = str(r.get("mode") or "multi_search")
            ts = str(r.get("created_at") or "")[:16].replace("T", " ")
            label = f"{q}   [{mode}{(' · ' + ts) if ts else ''}]"
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, q)
            self.history_list.addItem(it)
        self._recent_stack.setCurrentIndex(1 if self.history_list.count() > 0 else 0)

    def _render_sessions(self) -> None:
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for r in self._history_records:
            q = str(r.get("query") or "").strip()
            if not q:
                continue
            created = str(r.get("created_at") or "")
            if not self._passes_common_filters(q, created):
                continue
            day = created[:10] if len(created) >= 10 else "Imported"
            mode = str(r.get("mode") or "multi_search")
            if q not in groups[(day, mode)]:
                groups[(day, mode)].append(q)

        items = list(groups.items())
        self._sessions_table.setRowCount(len(items))
        for idx, ((day, mode), queries) in enumerate(items):
            self._sessions_table.setItem(idx, 0, QTableWidgetItem(day))
            self._sessions_table.setItem(idx, 1, QTableWidgetItem(mode))
            self._sessions_table.setItem(idx, 2, QTableWidgetItem(str(len(queries))))
            it = QTableWidgetItem(" · ".join(queries[:4]))
            it.setData(Qt.ItemDataRole.UserRole, queries[0])
            self._sessions_table.setItem(idx, 3, it)
        self._sessions_stack.setCurrentIndex(1 if items else 0)

    def _render_bookmarks(self) -> None:
        self.bm_list.clear()
        for bm in self._bookmark_records:
            text = f"{bm['title']} — {bm['url']}"
            if not self._passes_common_filters(text, str(bm.get("created_at") or "")):
                continue
            it = QListWidgetItem(text)
            it.setData(256, bm["url"])
            it.setData(257, bm["id"])
            self.bm_list.addItem(it)
        self._bm_stack.setCurrentIndex(1 if self.bm_list.count() > 0 else 0)

    def _render_saved_results(self) -> None:
        needle = self.search_field.text().strip().lower()
        filtered = [
            r
            for r in self._saved_viz_records
            if not needle or needle in r.title.lower() or needle in r.viz_type.lower()
        ]
        self._saved_table.setRowCount(len(filtered))
        for idx, rec in enumerate(filtered):
            it = QTableWidgetItem(rec.title)
            it.setData(Qt.ItemDataRole.UserRole, rec)
            self._saved_table.setItem(idx, 0, it)
            self._saved_table.setItem(idx, 1, QTableWidgetItem(rec.viz_type))
            self._saved_table.setItem(idx, 2, QTableWidgetItem(f"v{rec.version}"))
            self._saved_table.setItem(idx, 3, QTableWidgetItem(rec.updated_at[:19].replace("T", " ")))
        self._saved_stack.setCurrentIndex(1 if filtered else 0)

    def _refresh_exports(self) -> None:
        files: list[Path] = []
        if SCREENSHOTS_DIR.exists():
            files = sorted(
                (p for p in SCREENSHOTS_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".pdf"}),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        self._exports_table.setRowCount(len(files))
        for idx, p in enumerate(files):
            st = p.stat()
            it = QTableWidgetItem(p.name)
            it.setData(Qt.ItemDataRole.UserRole, str(p))
            self._exports_table.setItem(idx, 0, it)
            self._exports_table.setItem(idx, 1, QTableWidgetItem(f"{max(1, st.st_size // 1024)} KB"))
            self._exports_table.setItem(
                idx, 2, QTableWidgetItem(datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"))
            )
        self._exports_stack.setCurrentIndex(1 if files else 0)

    @staticmethod
    def _extract_query(item: QListWidgetItem | None) -> str:
        if item is None:
            return ""
        q = item.data(Qt.ItemDataRole.UserRole)
        return str(q) if q else item.text()

    def _run_selected_history(self) -> None:
        q = self._extract_query(self.history_list.currentItem())
        if q:
            self._on_run_query(q)

    def _ask_selected_history(self) -> None:
        q = self._extract_query(self.history_list.currentItem())
        if q:
            self._on_ask_ai(q)

    def _delete_selected_history(self) -> None:
        q = self._extract_query(self.history_list.currentItem())
        if q:
            self._store.delete_search_history_item(q)
            self.refresh_all()
            self._on_metrics_changed()

    def _confirm_clear_history(self) -> None:
        if ConfirmationDialog.ask(
            self,
            "Clear Search History",
            "Remove all saved search history entries from SQLite and searches_list.csv?",
            confirm_label="Clear History",
        ):
            self._store.clear_search_history()
            self.refresh_all()
            self._on_metrics_changed()

    def _rerun_session_sample(self, row: int, _col: int) -> None:
        it = self._sessions_table.item(row, 3)
        if it:
            q = it.data(Qt.ItemDataRole.UserRole)
            if q:
                self._on_run_query(str(q))

    def _add_bookmark(self) -> None:
        url = self.bm_url.text().strip()
        if not url:
            self.bm_url.setFocus()
            return
        if "://" not in url:
            url = "https://" + url
        title = self.bm_title.text().strip() or url
        self._store.add_bookmark(title, url)
        self.bm_title.clear()
        self.bm_url.clear()
        self.refresh_all()

    def _open_bookmark_item(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        url = item.data(256)
        if url:
            self._on_open_webpage_hud(item.text(), str(url))

    def _open_selected_bookmark(self) -> None:
        self._open_bookmark_item(self.bm_list.currentItem())

    def _copy_selected_bookmark(self) -> None:
        it = self.bm_list.currentItem()
        if it:
            url = it.data(256)
            cb = QApplication.clipboard()
            if cb is not None and url:
                cb.setText(str(url))

    def _delete_selected_bookmark(self) -> None:
        it = self.bm_list.currentItem()
        if it:
            bm_id = it.data(257)
            if bm_id is not None:
                self._store.delete_bookmark(int(bm_id))
                self.refresh_all()

    def _reopen_selected_saved_viz(self) -> None:
        row = self._saved_table.currentRow()
        if row < 0:
            return
        it = self._saved_table.item(row, 0)
        if it is not None:
            rec = it.data(Qt.ItemDataRole.UserRole)
            if isinstance(rec, VisualizationRecord):
                self._on_reopen_viz(rec)

    def _open_export_row(self, row: int, _col: int) -> None:
        it = self._exports_table.item(row, 0)
        if it is not None:
            path = it.data(Qt.ItemDataRole.UserRole)
            if path and os.path.exists(str(path)):
                os.startfile(str(path))
