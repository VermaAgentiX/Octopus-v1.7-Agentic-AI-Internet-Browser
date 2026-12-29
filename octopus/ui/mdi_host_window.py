"""MDI workspace host window for Docked/Combined mode styled to J.A.R.V.I.S. HUD."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPixmap
from PySide6.QtWidgets import QMainWindow

from head import Ui_head
from octopus.config import IMAGES_DIR
from octopus.core.workspace_manager import WorkspaceManager
from octopus.ui.theme import THEMES, build_nexus_stylesheet


class MdiHostWindow(QMainWindow):
    """Hosts docked classic browsers and docked visualizations inside a QMdiArea."""

    def __init__(self, workspace: WorkspaceManager, parent=None) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.form = Ui_head()
        self.form.setupUi(self)
        self.setStyleSheet(build_nexus_stylesheet(THEMES["jarvis_hud"]))
        self.form.mdiArea.setBackground(QBrush(QColor("#040E17")))

        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        wallpaper = IMAGES_DIR / "wall2.jpg"
        if wallpaper.exists():
            self.form.label.setPixmap(QPixmap(str(wallpaper)))

        w = workspace.screen_width
        h = workspace.screen_height
        self.setMaximumSize(w, h)
        self.form.label.setMaximumSize(w, h)
        self.form.mdiArea.setMaximumSize(w, h)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("OCTOPUS // J.A.R.V.I.S. MDI WORKSPACE")

    def add_subwindow(self, widget) -> None:
        self.form.mdiArea.addSubWindow(widget)

    def closeEvent(self, event) -> None:
        self.workspace.mdi_host = None
        self.deleteLater()
        super().closeEvent(event)
