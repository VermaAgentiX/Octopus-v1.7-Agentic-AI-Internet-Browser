"""Search History & Bookmarks window backed by StateStore (SQLite + CSV)."""

from __future__ import annotations

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QListWidgetItem, QMainWindow

from form_history import Ui_history
from octopus.config import IMAGES_DIR
from octopus.core.workspace_manager import WorkspaceManager


class HistoryWindow(QMainWindow):
    """Displays search history and saved bookmarks with click-to-open support."""

    def __init__(self, workspace: WorkspaceManager, parent=None) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.form = Ui_history()
        self.form.setupUi(self)

        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        from octopus.ui.theme import THEMES, build_nexus_stylesheet

        self.setStyleSheet(build_nexus_stylesheet(THEMES["obsidian_neural"]))
        self.form.widget.setStyleSheet("background-color: #050608;")
        self.form.label_6.setText("OCTOPUS // HISTORY & BOOKMARKS")
        self.form.label_6.setStyleSheet("color: #10F5A0; font-size: 16px; font-weight: bold;")
        self.form.pushButton.setStyleSheet(
            "background-color: #0C111A; color: #F43F5E; border: 1px solid #F43F5E; border-radius: 6px;"
        )
        self.form.listwidget_histories.setStyleSheet(
            "background-color: #080B11; color: #F1F5F9; border: 1px solid #1B2433;"
        )
        self.form.listwidget_bookmark.setStyleSheet(
            "background-color: #080B11; color: #10F5A0; border: 1px solid #1B2433;"
        )

        self.form.pushButton.clicked.connect(self._clear_history)
        self.form.listwidget_bookmark.itemDoubleClicked.connect(self._on_history_activated)
        self.form.listwidget_histories.itemDoubleClicked.connect(self._on_bookmark_activated)
        self.refresh()

    def refresh(self) -> None:
        # Note: in form_history.py, tab2 ('BookMarks') holds listwidget_histories
        # and tab1 ('Histories') holds listwidget_bookmark. Populate both accurately.
        self.form.listwidget_bookmark.clear()
        for query in self.workspace.store.get_search_history():
            self.form.listwidget_bookmark.addItem(QListWidgetItem(query))

        self.form.listwidget_histories.clear()
        for bm in self.workspace.store.list_bookmarks():
            item = QListWidgetItem(f"{bm['title']} — {bm['url']}")
            item.setData(256, bm["url"])
            self.form.listwidget_histories.addItem(item)

    def _clear_history(self) -> None:
        self.workspace.store.clear_search_history()
        if self.workspace.commander_window is not None:
            self.workspace.commander_window.refresher()
        self.refresh()

    def _on_history_activated(self, item: QListWidgetItem) -> None:
        query = item.text().strip()
        if query and self.workspace.commander_window is not None:
            self.workspace.commander_window.form7.lineEdit.setText(query)
            self.workspace.commander_window.search()

    def _on_bookmark_activated(self, item: QListWidgetItem) -> None:
        url = item.data(256)
        if url and self.workspace.primary_browsers:
            self.workspace.primary_browsers[0].navigate_to(str(url))

    def closeEvent(self, event) -> None:
        self.workspace.history_window = None
        self.deleteLater()
        super().closeEvent(event)
