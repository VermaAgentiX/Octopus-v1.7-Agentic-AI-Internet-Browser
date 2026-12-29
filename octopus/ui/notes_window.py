"""Holographic J.A.R.V.I.S.-styled drag-and-drop Notes Maker window with HTML & PDF export."""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPainter
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from octopus.config import IMAGES_DIR
from octopus.ui.icons import make_hud_icon
from octopus.ui.theme import THEMES, build_nexus_stylesheet


class NotesWindow(QMainWindow):
    """Floating rich-text holographic scratchpad supporting drag-and-drop, HTML, and PDF export."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("OCTOPUS // NOTES MAKER")
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.resize(720, 520)
        self.setMinimumSize(420, 300)
        self.setWindowOpacity(0.95)
        self.setStyleSheet(build_nexus_stylesheet(THEMES["jarvis_hud"]))

        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Header HUD strip
        bar = QWidget(central)
        bar.setFixedHeight(42)
        bar.setStyleSheet(
            "background-color: #071622; border: 1px solid #13475E; border-radius: 8px;"
        )
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(10, 4, 10, 4)
        hb.setSpacing(8)

        badge = QLabel("◈ NOTES // RESEARCH PAD", bar)
        badge.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 11px; font-weight: 700; border: none; background: transparent;"
        )
        hb.addWidget(badge)
        hb.addStretch(1)

        btn_css = (
            "QPushButton { background-color: #0B1E2E; color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 6px; padding: 5px 10px; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: 700; }"
            "QPushButton:hover { background-color: rgba(0, 229, 255, 0.16); border-color: #00FFD1; color: #E8FCFF; }"
        )

        self._btn_pdf = QPushButton(" PDF", bar)
        self._btn_pdf.setIcon(make_hud_icon("pdf", "#00E5FF", 15))
        self._btn_pdf.setToolTip("Export Notes to PDF")
        self._btn_pdf.setStyleSheet(btn_css)
        self._btn_pdf.clicked.connect(self.save_to_pdf)
        hb.addWidget(self._btn_pdf)

        self._btn_html = QPushButton(" HTML", bar)
        self._btn_html.setIcon(make_hud_icon("html", "#00FFD1", 15))
        self._btn_html.setToolTip("Export Notes to HTML")
        self._btn_html.setStyleSheet(btn_css)
        self._btn_html.clicked.connect(self.save_html)
        hb.addWidget(self._btn_html)

        self._btn_theme = QPushButton(" PAPER", bar)
        self._btn_theme.setIcon(make_hud_icon("theme", "#FF9D35", 15))
        self._btn_theme.setToolTip("Toggle Holographic / Light Paper Editor")
        self._btn_theme.setStyleSheet(btn_css)
        self._btn_theme.clicked.connect(self.theme)
        hb.addWidget(self._btn_theme)

        root.addWidget(bar)

        self._text_edit = QTextEdit(central)
        self._text_edit.setPlaceholderText("Drop web text/images here or write research notes...")
        root.addWidget(self._text_edit, 1)

        self._status_lbl = QLabel("READY // DRAG & DROP ENABLED", central)
        self._status_lbl.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; padding: 0 4px;"
        )
        root.addWidget(self._status_lbl)

        self.setCentralWidget(central)

        # Compatibility shim for legacy callers
        self.form_notes = SimpleNamespace(
            widget=bar,
            textEdit=self._text_edit,
            pushButton_save_as_pdf=self._btn_pdf,
            pushButton_save_as_html=self._btn_html,
            pushButton_change_teme=self._btn_theme,
            label=self._status_lbl,
        )

        self.dark = False
        self.theme()

    def theme(self) -> None:
        if not self.dark:
            self._text_edit.setStyleSheet(
                "QTextEdit { background-color: rgba(4, 15, 24, 235); color: #E8FCFF; "
                "border: 1px solid #13475E; border-radius: 8px; padding: 10px; "
                "font-family: 'Segoe UI', sans-serif; font-size: 13px; }"
                "QTextEdit:focus { border-color: #00E5FF; }"
            )
            self._btn_theme.setText(" PAPER")
            self.dark = True
        else:
            self._text_edit.setStyleSheet(
                "QTextEdit { background-color: #F4F8FB; color: #0B1926; "
                "border: 1px solid #00E5FF; border-radius: 8px; padding: 10px; "
                "font-family: 'Segoe UI', sans-serif; font-size: 13px; }"
            )
            self._btn_theme.setText(" HOLO")
            self.dark = False

    def save_html(self) -> None:
        html_content = self._text_edit.toHtml()
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save HTML File", "", "HTML Files (*.html)"
        )
        if file_path:
            try:
                with open(file_path, "w", encoding="utf-8") as file:
                    file.write(html_content)
                self._status_lbl.setText("STATUS // HTML DOCUMENT SAVED")
            except Exception as exc:
                QMessageBox.critical(self, "Error", f"Failed to save HTML content: {exc}")
                self._status_lbl.setText("STATUS // HTML SAVE FAILED")

    def save_to_pdf(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(self, "Save PDF", "", "PDF files (*.pdf)")
        try:
            if file_path:
                printer = QPrinter(QPrinter.PrinterMode.HighResolution)
                printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
                printer.setOutputFileName(file_path)
                printer.setResolution(90)
                page_size = QSize(self.geometry().width(), self.geometry().height())
                printer.setPageSize(page_size)
                painter = QPainter()
                painter.begin(printer)
                self._text_edit.document().drawContents(painter)
                painter.end()
                self._status_lbl.setText("STATUS // PDF EXPORTED")
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Failed to save PDF content: {exc}")
            self._status_lbl.setText("STATUS // PDF EXPORT FAILED")

    def closeEvent(self, event) -> None:
        self.deleteLater()
        super().closeEvent(event)
