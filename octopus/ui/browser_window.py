"""Redesigned Obsidian-styled Qt WebEngine BrowserWindow with clean layouts and zero overlapping controls."""

from __future__ import annotations

import webbrowser
from types import SimpleNamespace
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from octopus.config import IMAGES_DIR

if TYPE_CHECKING:
    from octopus.core.workspace_manager import WorkspaceManager


class _CleanWebPage(QWebEnginePage):
    """WebEnginePage with suppressed noisy JS console spam and clean dark background."""

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceId) -> None:
        return


class BrowserWindow(QMainWindow):
    """Sleek Nexus-styled Qt WebEngine browser pane supporting multi-search, show_webpage, and layout drafting."""

    closed_with_id = Signal(str)

    def __init__(
        self,
        workspace: WorkspaceManager,
        viz_id: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.viz_id = viz_id
        self.fullscreen = False
        self._draft_mode = False

        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setMinimumSize(280, 200)
        self.resize(720, 440)
        self.setStyleSheet("QMainWindow { background-color: #061019; border: 1px solid #13475E; }")

        self._build_ui()

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setStyleSheet("background-color: #061019;")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Clean 34px J.A.R.V.I.S. HUD Toolbar
        self._toolbar = QWidget(central)
        self._toolbar.setFixedHeight(34)
        self._toolbar.setStyleSheet(
            "background-color: #071622; border-bottom: 1px solid #13475E;"
        )
        tb = QHBoxLayout(self._toolbar)
        tb.setContentsMargins(8, 3, 8, 3)
        tb.setSpacing(5)

        self._pane_badge = QLabel("WEB", self._toolbar)
        self._pane_badge.setStyleSheet(
            "background-color: rgba(0, 229, 255, 0.12); color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 7px; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10px; font-weight: bold;"
        )
        tb.addWidget(self._pane_badge)

        nav_btn_css = (
            "QPushButton { background-color: #0B1E2E; color: #83BFCB; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 7px; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 11px; font-weight: bold; }"
            "QPushButton:hover { border-color: #00E5FF; color: #00E5FF; }"
            "QPushButton:checked { border-color: #00FFD1; color: #00FFD1; background-color: rgba(0, 255, 209, 0.12); }"
        )

        self._btn_back = QPushButton("<", self._toolbar)
        self._btn_back.setToolTip("Back")
        self._btn_back.setFixedWidth(26)
        self._btn_back.setStyleSheet(nav_btn_css)
        tb.addWidget(self._btn_back)

        self._btn_fwd = QPushButton(">", self._toolbar)
        self._btn_fwd.setToolTip("Forward")
        self._btn_fwd.setFixedWidth(26)
        self._btn_fwd.setStyleSheet(nav_btn_css)
        tb.addWidget(self._btn_fwd)

        self._btn_reload = QPushButton("R", self._toolbar)
        self._btn_reload.setToolTip("Reload")
        self._btn_reload.setFixedWidth(26)
        self._btn_reload.setStyleSheet(nav_btn_css)
        tb.addWidget(self._btn_reload)

        self._url_edit = QLineEdit(self._toolbar)
        self._url_edit.setPlaceholderText("Enter URL or {query} template...")
        self._url_edit.setStyleSheet(
            "QLineEdit { background-color: #061019; color: #00FFD1; border: 1px solid #13475E; "
            "border-radius: 5px; padding: 3px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
            "QLineEdit:focus { border-color: #00E5FF; }"
        )
        self._url_edit.returnPressed.connect(self.navigate)
        tb.addWidget(self._url_edit, 1)

        self._btn_pin = QPushButton("Pin", self._toolbar)
        self._btn_pin.setCheckable(True)
        self._btn_pin.setToolTip("Freeze / Pin page against multi-search updates")
        self._btn_pin.setStyleSheet(nav_btn_css)
        self._btn_pin.clicked.connect(self.freezer_effect)
        tb.addWidget(self._btn_pin)

        self._btn_ext = QPushButton("Ext", self._toolbar)
        self._btn_ext.setToolTip("Open in default browser")
        self._btn_ext.setStyleSheet(nav_btn_css)
        self._btn_ext.clicked.connect(self.opener)
        tb.addWidget(self._btn_ext)

        self._btn_save = QPushButton("Save", self._toolbar)
        self._btn_save.setToolTip("Save page HTML")
        self._btn_save.setStyleSheet(nav_btn_css)
        self._btn_save.clicked.connect(self.save_html)
        tb.addWidget(self._btn_save)

        self._btn_max = QPushButton("Max", self._toolbar)
        self._btn_max.setToolTip("Toggle Fullscreen")
        self._btn_max.setStyleSheet(nav_btn_css)
        self._btn_max.clicked.connect(self.fulldisplay)
        tb.addWidget(self._btn_max)

        root.addWidget(self._toolbar)

        # 2. Optional Layout-Builder Bar (hidden in runtime mode)
        self._draft_bar = QWidget(central)
        self._draft_bar.setFixedHeight(34)
        self._draft_bar.setStyleSheet(
            "background-color: #0B1E2E; border-bottom: 1px solid #13475E;"
        )
        db = QHBoxLayout(self._draft_bar)
        db.setContentsMargins(8, 3, 8, 3)
        db.setSpacing(6)

        self._name_edit = QLineEdit(self._draft_bar)
        self._name_edit.setPlaceholderText("Instance Name...")
        self._name_edit.setFixedWidth(150)
        self._name_edit.setStyleSheet(self._url_edit.styleSheet())
        db.addWidget(self._name_edit)

        self._btn_add = QPushButton("Add to Layout", self._draft_bar)
        self._btn_add.setStyleSheet(
            "QPushButton { background-color: rgba(0, 255, 209, 0.12); color: #00FFD1; border: 1px solid #00FFD1; border-radius: 4px; padding: 3px 10px; font-size: 11px; }"
        )
        self._btn_add.clicked.connect(self.add_data)
        db.addWidget(self._btn_add)

        self._btn_new_draft = QPushButton("+ New", self._draft_bar)
        self._btn_new_draft.setStyleSheet(nav_btn_css)
        self._btn_new_draft.clicked.connect(self.creator)
        db.addWidget(self._btn_new_draft)

        self._btn_finish_draft = QPushButton("Finish All", self._draft_bar)
        self._btn_finish_draft.setStyleSheet(nav_btn_css)
        self._btn_finish_draft.clicked.connect(self.final_setup)
        self._btn_finish_draft.setVisible(False)
        db.addWidget(self._btn_finish_draft)
        db.addStretch(1)

        self._draft_bar.setVisible(False)
        root.addWidget(self._draft_bar)

        # 3. Clean QWebEngineView filling 100% of remaining viewport
        self._web_view = QWebEngineView(central)
        self._page = _CleanWebPage(QWebEngineProfile.defaultProfile(), self._web_view)
        self._page.setBackgroundColor(QColor("#061019"))
        self._web_view.setPage(self._page)
        self._web_view.setZoomFactor(0.85)
        self._web_view.urlChanged.connect(self._on_url_changed)

        profile = self._page.profile()
        profile.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        settings = profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)

        self._btn_back.clicked.connect(self._web_view.back)
        self._btn_fwd.clicked.connect(self._web_view.forward)
        self._btn_reload.clicked.connect(self._web_view.reload)

        root.addWidget(self._web_view, 1)
        self.setCentralWidget(central)

        # Lightweight compatibility namespace for any callers expecting .form_designer
        self.form_designer = SimpleNamespace(
            webEngineView_5=self._web_view,
            lineEdit=self._url_edit,
            lineEdit_1=self._name_edit,
            checkBox_freeze=self._btn_pin,
            widget_toolbar=self._toolbar,
        )

    def setWindowTitle(self, title: str) -> None:
        super().setWindowTitle(title)
        short = (title or "WEB").strip().upper()[:14]
        self._pane_badge.setText(short)

    def configure_draft_mode(self) -> None:
        """Show layout-designer controls for creating custom CSV layouts."""
        self._draft_mode = True
        self._draft_bar.setVisible(True)

    def configure_runtime_mode(self, allow_close: bool = True) -> None:
        """Configure clean browser runtime mode (hides draft controls)."""
        self._draft_mode = False
        self._draft_bar.setVisible(False)
        if not allow_close:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowCloseButtonHint)

    def _on_url_changed(self, qurl: QUrl) -> None:
        text = qurl.toString()
        if text and not self._url_edit.hasFocus():
            self._url_edit.setText(text)

    def navigate_to(self, url: str) -> None:
        self._web_view.setUrl(QUrl(url))
        self._url_edit.setText(url)

    def current_url(self) -> str:
        return self._web_view.url().toString()

    def is_frozen(self) -> bool:
        return self._btn_pin.isChecked()

    def set_frozen(self, frozen: bool) -> None:
        self._btn_pin.setChecked(frozen)
        self.freezer_effect()

    def set_zoom(self, factor: float) -> None:
        self._web_view.setZoomFactor(factor)

    def freezer_effect(self) -> None:
        if self._btn_pin.isChecked():
            self._toolbar.setStyleSheet(
                "background-color: #081826; border-bottom: 1px solid #58A6FF;"
            )
            self._btn_pin.setText("Pinned")
        else:
            self._toolbar.setStyleSheet(
                "background-color: #080B11; border-bottom: 1px solid #1B2433;"
            )
            self._btn_pin.setText("Pin")

    def fulldisplay(self) -> None:
        if self.fullscreen:
            self.showNormal()
            self.fullscreen = False
        else:
            self.showFullScreen()
            self.fullscreen = True

    def save_html(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save HTML Page", "", "HTML Files (*.html);;All Files (*)"
        )
        if file_path:
            self._page.toHtml(lambda html: self.handle_html_save(html, file_path))

    @staticmethod
    def handle_html_save(html_content: str, file_path: str) -> None:
        with open(file_path, "w", encoding="utf-8") as file:
            file.write(html_content)

    def opener(self) -> None:
        url = self.current_url()
        if url:
            webbrowser.open_new_tab(url)

    def final_setup(self) -> None:
        for inst in list(self.workspace.designer_drafts):
            inst.close()
        self.workspace.designer_drafts.clear()

    def creator(self) -> None:
        if self.workspace.console_window is not None:
            self.workspace.console_window.create_layout_instance()
        elif self.workspace.intro_window is not None:
            self.workspace.intro_window.instance_maker()

    def navigate(self) -> None:
        text = self._url_edit.text().strip()
        if text:
            if "://" not in text:
                text = "https://" + text
            self._web_view.setUrl(QUrl(text))

    def add_data(self) -> None:
        geometry = self.geometry()
        geo_str = f"{geometry.x()},{geometry.y()},{geometry.width()},{geometry.height()}"
        name_txt = self._name_edit.text().strip() or self.windowTitle()
        url_txt = self._url_edit.text().strip()

        if self.workspace.console_window is not None:
            self.workspace.console_window.append_layout_row(name_txt, url_txt, geo_str)
            self._btn_add.setVisible(False)
            self._btn_finish_draft.setVisible(True)
            return

        intro = self.workspace.intro_window
        if intro is not None:
            from PySide6.QtWidgets import QTableWidgetItem

            row_count = intro.form_intro.tableWidget.rowCount()
            intro.form_intro.tableWidget.setRowCount(row_count + 1)
            intro.form_intro.tableWidget.setItem(row_count, 0, QTableWidgetItem(name_txt))
            intro.form_intro.tableWidget.setItem(row_count, 1, QTableWidgetItem(url_txt))
            intro.form_intro.tableWidget.setItem(row_count, 2, QTableWidgetItem(geo_str))
            self._btn_add.setVisible(False)
            self._btn_finish_draft.setVisible(True)

    def closeEvent(self, event) -> None:
        if self in self.workspace.primary_browsers:
            self.workspace.primary_browsers.remove(self)
        if self in self.workspace.extra_browsers:
            self.workspace.extra_browsers.remove(self)
        if self.viz_id:
            self.closed_with_id.emit(self.viz_id)
        self._web_view.setPage(None)
        self._page.deleteLater()
        self.deleteLater()
        super().closeEvent(event)
