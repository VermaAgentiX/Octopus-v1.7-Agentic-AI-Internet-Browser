"""Startup configuration and custom workspace designer window."""

from __future__ import annotations

import csv
import os
import subprocess
import sys
import time
from typing import TYPE_CHECKING

import pandas as pd
from PySide6.QtCore import QUrl
from PySide6.QtGui import QIcon, QMovie, QPixmap
from PySide6.QtWidgets import QMainWindow, QPushButton, QTableWidgetItem, QWidget

from octopus.config import IMAGES_DIR
from octopus.ui.browser_window import BrowserWindow
from octopus.ui.chatgpt_window import ChatGptWindow
from octopus.ui.commander_window import CommanderWindow

if TYPE_CHECKING:
    from octopus.bridge.qt_bridge import GuiCommandBridge
    from octopus.core.viz_manager import VisualizationManager
    from octopus.core.workspace_manager import WorkspaceManager


def _build_intro_base(ui_mode: str):
    """Select QMainWindow (classic) or QWidget (responsive) base class dynamically."""
    return QWidget if ui_mode == "responsive" else QMainWindow


class IntroWindow(QMainWindow):
    """Configuration launcher supporting both classic and responsive UI layouts."""

    def __new__(cls, workspace, viz_manager, bridge, ui_mode="classic", parent=None):
        base = _build_intro_base(ui_mode)
        dyn_cls = type(
            f"IntroWindow_{ui_mode}",
            (_IntroMixin, base),
            {},
        )
        return dyn_cls(workspace, viz_manager, bridge, ui_mode, parent)


class _IntroMixin:
    def __init__(
        self,
        workspace: WorkspaceManager,
        viz_manager: VisualizationManager,
        bridge: GuiCommandBridge,
        ui_mode: str = "classic",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.viz_manager = viz_manager
        self.bridge = bridge
        self.ui_mode = ui_mode

        if ui_mode == "responsive":
            from intro_responsive import Ui_intro

            self.form_intro = Ui_intro()
            self.form_intro.setupUi(self)
            bubble_path = IMAGES_DIR / "bubble1.gif"
        else:
            from intro import Ui_intro

            self.form_intro = Ui_intro()
            self.form_intro.setupUi(self)
            if hasattr(self.form_intro, "label_4"):
                self.form_intro.label_4.setPixmap(
                    QPixmap(str(IMAGES_DIR / "Designer 512.png"))
                )
            bubble_path = IMAGES_DIR / "bubble0.gif"

        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.form_intro.label_16.setPixmap(QPixmap(str(IMAGES_DIR / "intro.jpg")))

        self.form_intro.pushButton_2.clicked.connect(self.starter)
        self.form_intro.pushButton_4.clicked.connect(self.instance_maker)
        self.form_intro.tableWidget.setColumnWidth(0, 130)
        self.form_intro.tableWidget.setColumnWidth(1, 370)
        self.form_intro.tableWidget.setColumnWidth(2, 143)
        self.form_intro.pushButton_clear_all.clicked.connect(self.delete_last_row)
        self.form_intro.pushButton_Save_layouts.clicked.connect(self.save_to_csv)
        self.form_intro.pushButton_new_workspace.clicked.connect(self.resetter)
        self.form_intro.comboBox.currentIndexChanged.connect(self.load_csv)
        self.form_intro.pushButton_delete_workspace.clicked.connect(self.confirmation_show)
        self.form_intro.checkBox.clicked.connect(self.customizer)
        self.form_intro.checkBox_2.clicked.connect(self.customizer)
        self.form_intro.checkBox_3.clicked.connect(self.customizer)
        self.form_intro.pushButton_delete_workspace.setVisible(False)
        self.form_intro.checkBox_5.clicked.connect(self.customizer)
        self.form_intro.checkBox_6.clicked.connect(self.customizer)
        self.form_intro.pushButton_yes.clicked.connect(self.remove_current_item)
        self.form_intro.pushButton_no.clicked.connect(self.confirmation_hide)
        self.form_intro.toolButton_dpi_set.clicked.connect(self.setdpi)

        # Add non-intrusive "Agent HUD" button next to Connect for direct MCP workspace launch
        self._agent_hud_btn = QPushButton("Agent HUD", self.form_intro.widget_5)
        self._agent_hud_btn.setStyleSheet(
            "background-color: rgb(43, 43, 75); color: rgb(83, 255, 206); "
            "border: 1px solid rgb(137, 143, 255); border-radius: 6px; padding: 6px 10px;"
        )
        self._agent_hud_btn.clicked.connect(self.launch_agent_hud_only)
        if hasattr(self.form_intro, "horizontalLayout_11"):
            self.form_intro.horizontalLayout_11.insertWidget(0, self._agent_hud_btn)
        else:
            self._agent_hud_btn.setGeometry(155, 452, 111, 31)

        self.form_intro.pushButton_yes.setVisible(False)
        self.form_intro.pushButton_no.setVisible(False)
        self.form_intro.label_confirm.setVisible(False)
        self.workspace_hider()
        self.form_intro.comboBox.setCurrentIndex(1)
        self.defaulter2()
        self.customizer()

        self.anime1 = QMovie(str(bubble_path))
        self.form_intro.label_9.setMovie(self.anime1)
        self.form_intro.label_9.setScaledContents(True)
        self.anime1.start()

        sw = self.workspace.screen_width
        sh = self.workspace.screen_height
        if sw == 1920 and sh == 1080:
            self.form_intro.comboBox_2.setItemText(1, "FHD 1920x1080,    Scaling:100% Default")
            self.form_intro.comboBox_2.setCurrentIndex(1)
        elif sw == 1536 and sh == 864:
            self.form_intro.comboBox_2.setItemText(2, "FHD 1920x1080,    Scaling:125% Default")
            self.form_intro.comboBox_2.setCurrentIndex(2)

        self._saved_layouts = self.workspace.store.load_layouts_list()
        for works in self._saved_layouts:
            self.form_intro.comboBox.addItem(works)

        self.defaults: dict[str, list[str]] = {"name": [], "url": [], "geometry": []}

    def setdpi(self) -> None:
        dp1 = self.form_intro.comboBox_2.currentIndex()
        scale_map = {0: 2.5, 1: 1.25, 2: 1.0, 3: 1.042, 4: 0.89}
        dp = scale_map.get(dp1, 1.0)
        env = os.environ.copy()
        env["QT_SCALE_FACTOR"] = str(dp)
        subprocess.Popen([sys.executable, sys.argv[0]], env=env)
        sys.exit(0)

    def confirmation_show(self) -> None:
        self.form_intro.pushButton_yes.setVisible(True)
        self.form_intro.pushButton_no.setVisible(True)
        self.form_intro.label_confirm.setVisible(True)

    def confirmation_hide(self) -> None:
        self.form_intro.pushButton_yes.setVisible(False)
        self.form_intro.pushButton_no.setVisible(False)
        self.form_intro.label_confirm.setVisible(False)

    def defaulter2(self) -> None:
        self.form_intro.checkBox.setChecked(True)
        self.form_intro.checkBox_2.setChecked(True)
        self.form_intro.checkBox_3.setChecked(True)
        self.form_intro.checkBox_4.setChecked(True)
        self.form_intro.checkBox_5.setChecked(True)
        self.form_intro.checkBox_6.setChecked(True)

    def customizer(self) -> None:
        self.form_intro.comboBox.setCurrentIndex(-1)
        all_checked = all(
            [
                self.form_intro.checkBox.isChecked(),
                self.form_intro.checkBox_2.isChecked(),
                self.form_intro.checkBox_3.isChecked(),
                self.form_intro.checkBox_5.isChecked(),
                self.form_intro.checkBox_6.isChecked(),
            ]
        )
        if all_checked:
            self.form_intro.comboBox.setPlaceholderText("Default")

    def load_csv(self) -> None:
        if self.form_intro.comboBox.currentIndex() < 1:
            self.form_intro.tabWidget_2.setCurrentIndex(1)
            self.form_intro.pushButton_delete_workspace.setVisible(False)
            self.form_intro.comboBox.setGeometry(188, 371, 197, 29)
            self.defaulter2()
            return

        self.workspace_shower()
        self.form_intro.comboBox.setGeometry(188, 371, 164, 29)
        self.form_intro.tabWidget_2.setCurrentIndex(0)
        self.form_intro.pushButton_delete_workspace.setVisible(True)
        self.form_intro.pushButton_Save_layouts.setVisible(True)
        self.form_intro.lineEdit.setVisible(True)
        self.form_intro.pushButton_clear_all.setVisible(True)

        for cb in (
            self.form_intro.checkBox,
            self.form_intro.checkBox_2,
            self.form_intro.checkBox_3,
            self.form_intro.checkBox_4,
            self.form_intro.checkBox_5,
            self.form_intro.checkBox_6,
        ):
            cb.setChecked(False)

        self.form_intro.label_12.setText("Workspace Configurations Settings")
        self.form_intro.label_12.setStyleSheet("color: rgb(83, 255, 206);")

        csv_path = self.workspace.store.layout_csv_path(self.form_intro.comboBox.currentText())
        try:
            df = pd.read_csv(csv_path)
        except (FileNotFoundError, pd.errors.EmptyDataError):
            return

        self.form_intro.tableWidget.setRowCount(df.shape[0])
        self.form_intro.tableWidget.setColumnCount(df.shape[1])
        for i in range(df.shape[0]):
            for j in range(df.shape[1]):
                self.form_intro.tableWidget.setItem(
                    i, j, QTableWidgetItem(str(df.iat[i, j]))
                )
        self.form_intro.tabWidget.setCurrentIndex(1)

    def save_to_csv(self) -> None:
        ws_title = self.form_intro.lineEdit.text().strip()
        if not ws_title:
            self.form_intro.label_26.setText("#Workspace name required!")
            return
        if ws_title in self._saved_layouts:
            self.form_intro.label_26.setText("Workspace already exists, try different name")
            return

        self._saved_layouts.append(ws_title)
        self.workspace.store.save_layouts_list(self._saved_layouts)
        self.form_intro.comboBox.addItem(ws_title)
        self.form_intro.label_26.setText(
            "#Tip: To customize the instances position and size, set geometry manually."
        )

        csv_path = self.workspace.store.layout_csv_path(ws_title)
        with open(csv_path, "w", newline="", encoding="utf-8") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(["name", "url", "geometry"])
            for row in range(self.form_intro.tableWidget.rowCount()):
                row_data = []
                for col in range(self.form_intro.tableWidget.columnCount()):
                    item = self.form_intro.tableWidget.item(row, col)
                    row_data.append(item.text() if item else "")
                writer.writerow(row_data)
        self.form_intro.pushButton_Save_layouts.setText("#Saved")

    def delete_last_row(self) -> None:
        num_rows = self.form_intro.tableWidget.rowCount()
        if num_rows > 1:
            self.form_intro.tableWidget.removeRow(num_rows - 1)
        elif num_rows == 1:
            self.form_intro.tabWidget_2.setCurrentIndex(1)
            self.form_intro.tableWidget.removeRow(0)
            self.form_intro.pushButton_Save_layouts.setVisible(False)
            self.form_intro.lineEdit.setVisible(False)
            self.form_intro.pushButton_clear_all.setVisible(False)
        self.form_intro.pushButton_Save_layouts.setText("Save Layouts")

    def remove_current_item(self) -> None:
        self.load_csv()
        current_index = self.form_intro.comboBox.currentIndex()
        if current_index > 0:
            name = self.form_intro.comboBox.currentText()
            csv_path = self.workspace.store.layout_csv_path(name)
            if csv_path.exists():
                csv_path.unlink()
            if name in self._saved_layouts:
                self._saved_layouts.remove(name)
                self.workspace.store.save_layouts_list(self._saved_layouts)
            self.form_intro.comboBox.removeItem(current_index)
            self.form_intro.label_12.setText("WorkSpace Deleted!")
            self.form_intro.label_12.setStyleSheet("color: rgb(255, 66, 69);")
            self.resetter()
        else:
            self.form_intro.label_12.setText("Select another workspace to delete")
            self.form_intro.label_12.setStyleSheet("color: rgb(255, 66, 69);")
        self.confirmation_hide()

    def resetter(self) -> None:
        self.workspace_shower()
        self.form_intro.label_12.setText("Workspace Configurations Settings")
        self.form_intro.label_12.setStyleSheet("color: rgb(83, 255, 206);")
        self.form_intro.lineEdit.clear()
        while self.form_intro.tableWidget.rowCount() > 0:
            self.form_intro.tableWidget.removeRow(
                self.form_intro.tableWidget.rowCount() - 1
            )
        self.form_intro.pushButton_Save_layouts.setText("Save Layouts")

    def workspace_shower(self) -> None:
        self.form_intro.pushButton_4.setVisible(True)
        self.form_intro.pushButton_Save_layouts.setVisible(False)
        self.form_intro.lineEdit.setVisible(False)
        self.form_intro.pushButton_clear_all.setVisible(False)

    def workspace_hider(self) -> None:
        self.form_intro.pushButton_4.setVisible(False)
        self.form_intro.pushButton_Save_layouts.setVisible(False)
        self.form_intro.lineEdit.setVisible(False)
        self.form_intro.pushButton_clear_all.setVisible(False)

    def instance_maker(self) -> None:
        if self.workspace.editor_active:
            browser = BrowserWindow(self.workspace)
            browser.configure_draft_mode()
            self.workspace.designer_drafts.append(browser)
            browser.show()
        elif self.workspace.commander_window is not None:
            self.workspace.commander_window.maker()

    def launch_agent_hud_only(self) -> None:
        """Start Octopus in pure Agentic HUD mode (Commander + MCP server ready)."""
        self.workspace.editor_active = False
        self.workspace.window_mode = (
            "docked" if self.form_intro.comboBox_3.currentIndex() == 1 else "floating"
        )
        if self.workspace.window_mode == "docked":
            self.workspace.ensure_mdi_host()
        commander = CommanderWindow(
            self.workspace,
            self.viz_manager,
            self.bridge,
            restore_last_urls=False,
        )
        self.workspace.commander_window = commander
        commander.show()

    def starter(self) -> None:
        self.workspace.editor_active = False
        self.workspace.primary_browsers.clear()
        self.defaults = {"name": [], "url": [], "geometry": []}

        use_custom_csv = self.form_intro.comboBox.currentIndex() > 0
        if use_custom_csv:
            csv_path = self.workspace.store.layout_csv_path(
                self.form_intro.comboBox.currentText()
            )
            data1 = pd.read_csv(csv_path)
        else:
            if self.form_intro.checkBox_3.isChecked():
                self.defaults["name"].append("g-search")
                self.defaults["url"].append("https://www.google.com/search?q={query}")
                self.defaults["geometry"].append("410,440,700,380")
            if self.form_intro.checkBox_5.isChecked():
                self.defaults["name"].append("images-ref")
                self.defaults["url"].append(
                    "https://www.google.com/search?tbm=isch&q={query}"
                )
                self.defaults["geometry"].append("1110,10,426,430")
            if self.form_intro.checkBox_6.isChecked():
                self.defaults["name"].append("wiki")
                self.defaults["url"].append(
                    "https://en.wikipedia.org/w/index.php?fulltext=1&search={query}&title=Special%3ASearch&ns0=1"
                )
                self.defaults["geometry"].append("0,10,410,430")
            if self.form_intro.checkBox_2.isChecked():
                self.defaults["name"].append("yt")
                self.defaults["url"].append(
                    "https://www.youtube.com/results?search_query={query}"
                )
                self.defaults["geometry"].append("410,10,700,452")
            if self.form_intro.checkBox.isChecked():
                self.defaults["name"].append("g-books")
                self.defaults["url"].append(
                    "https://www.google.com/search?tbm=bks&q={query}"
                )
                self.defaults["geometry"].append("1110,300,426,520")
            data1 = pd.DataFrame(self.defaults)

        self.workspace.url_templates = [str(u).strip() for u in data1["url"]]
        self.workspace.geometries = [str(g).strip() for g in data1["geometry"]]
        self.workspace.window_mode = (
            "docked" if self.form_intro.comboBox_3.currentIndex() == 1 else "floating"
        )

        if self.form_intro.checkBox_4.isChecked():
            self.workspace.gpt_enabled = True
            self.workspace.chatgpt_window = ChatGptWindow()
            if self.workspace.window_mode == "docked":
                self.workspace.ensure_mdi_host().add_subwindow(self.workspace.chatgpt_window)
            self.workspace.chatgpt_window.show()

        for url0, nam, geo0 in zip(
            self.workspace.url_templates, data1["name"], self.workspace.geometries
        ):
            browser = BrowserWindow(self.workspace)
            browser.configure_runtime_mode(allow_close=False)
            pos_x, pos_y, size_x, size_y = [int(r) for r in geo0.split(",")]
            browser.setGeometry(pos_x, pos_y, size_x, size_y)
            browser.setMinimumSize(size_x, size_y)
            browser.setWindowTitle(str(nam))
            browser.form_designer.webEngineView_5.setUrl(QUrl(url0))
            self.workspace.primary_browsers.append(browser)

        if self.workspace.window_mode == "docked":
            host = self.workspace.ensure_mdi_host()
            for browser in self.workspace.primary_browsers:
                host.add_subwindow(browser)
                browser.show()
            host.form.mdiArea.tileSubWindows()
        else:
            if not use_custom_csv:
                self.viz_manager.layout_engine.tile_widgets(
                    list(self.workspace.primary_browsers), layout="grid"
                )
            for browser in self.workspace.primary_browsers:
                browser.show()
                time.sleep(0.01)

        commander = CommanderWindow(
            self.workspace,
            self.viz_manager,
            self.bridge,
            restore_last_urls=not use_custom_csv,
        )
        self.workspace.commander_window = commander
        commander.show()

    def closeEvent(self, event) -> None:
        self.deleteLater()
        super().closeEvent(event)
