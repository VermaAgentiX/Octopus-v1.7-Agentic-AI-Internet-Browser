"""Search History & Bookmarks window styled to J.A.R.V.I.S. Holographic HUD."""

from __future__ import annotations

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QListWidgetItem, QMainWindow

from form_history import Ui_history
from octopus.config import IMAGES_DIR
from octopus.core.workspace_manager import WorkspaceManager
from octopus.ui.icons import make_hud_icon
from octopus.ui.theme import THEMES, build_nexus_stylesheet


class HistoryWindow(QMainWindow):
    """Displays search history and saved bookmarks with click-to-open support."""

    def __init__(self, workspace: WorkspaceManager, parent=None) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.form = Ui_history()
        self.form.setupUi(self)
        self.setWindowTitle("OCTOPUS // HISTORY & BOOKMARKS")
        self.setWindowOpacity(0.95)

        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setStyleSheet(build_nexus_stylesheet(THEMES["jarvis_hud"]))
        self.form.widget.setStyleSheet("background-color: #061019;")
        self.form.label_6.setText("◈ OCTOPUS // HISTORY & BOOKMARKS")
        self.form.label_6.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 15px; font-weight: bold;"
        )
        self.form.pushButton.setIcon(make_hud_icon("clear", "#FF5263", 15))
        self.form.pushButton.setStyleSheet(
            "QPushButton { background-color: rgba(255, 82, 99, 0.14); color: #FF5263; "
            "border: 1px solid #FF5263; border-radius: 6px; padding: 4px 10px; font-weight: 700; }"
            "QPushButton:hover { background-color: rgba(255, 82, 99, 0.25); color: #FFFFFF; }"
        )
        self.form.listwidget_histories.setStyleSheet(
            "QListWidget { background-color: #071622; color: #E8FCFF; border: 1px solid #13475E; border-radius: 6px; padding: 4px; }"
            "QListWidget::item { padding: 5px 8px; border-radius: 4px; }"
            "QListWidget::item:selected { background-color: rgba(0, 229, 255, 0.18); color: #00FFD1; }"
        )
        self.form.listwidget_bookmark.setStyleSheet(
            "QListWidget { background-color: #071622; color: #00FFD1; border: 1px solid #13475E; border-radius: 6px; padding: 4px; }"
            "QListWidget::item { padding: 5px 8px; border-radius: 4px; }"
            "QListWidget::item:selected { background-color: rgba(0, 229, 255, 0.18); color: #E8FCFF; }"
        )

        self.form.pushButton.clicked.connect(self._clear_history)
        self.form.listwidget_bookmark.itemDoubleClicked.connect(self._on_history_activated)
        self.form.listwidget_histories.itemDoubleClicked.connect(self._on_bookmark_activated)
        self.refresh()

    def refresh(self) -> None:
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
            self.workspace.commander_window.ask_agent()

    def _on_bookmark_activated(self, item: QListWidgetItem) -> None:
        url = item.data(256)
        if url and self.workspace.primary_browsers:
            self.workspace.primary_browsers[0].navigate_to(str(url))

    def closeEvent(self, event) -> None:
        self.workspace.history_window = None
        self.deleteLater()
        super().closeEvent(event)
