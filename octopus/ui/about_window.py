"""About dialog window."""

from __future__ import annotations

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMainWindow

from about import Ui_about
from octopus.config import IMAGES_DIR


class AboutWindow(QMainWindow):
    """Displays Octopus project information and credits."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.form9 = Ui_about()
        self.form9.setupUi(self)
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

    def closeEvent(self, event) -> None:
        self.deleteLater()
        super().closeEvent(event)
