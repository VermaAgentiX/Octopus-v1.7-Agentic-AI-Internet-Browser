"""Drag-and-drop Notes Maker window with HTML & PDF export."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPainter
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox

from notes import Ui_notes
from octopus.config import IMAGES_DIR


class NotesWindow(QMainWindow):
    """Floating rich-text scratchpad supporting web drag-and-drop, HTML, and PDF export."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.form_notes = Ui_notes()
        self.form_notes.setupUi(self)
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.resizeEvent = self.on_resize12
        self.form_notes.pushButton_save_as_pdf.clicked.connect(self.save_to_pdf)
        self.form_notes.pushButton_save_as_html.clicked.connect(self.save_html)
        self.form_notes.pushButton_change_teme.clicked.connect(self.theme)

        self.dark = False
        self.theme()

    def theme(self) -> None:
        if not self.dark:
            self.form_notes.widget.setStyleSheet("background-color: #080B11; border-bottom: 1px solid #1B2433;")
            self.form_notes.textEdit.setStyleSheet(
                "background-color: #050608; color: #F1F5F9; border: 1px solid #1B2433;"
            )
            self.form_notes.pushButton_change_teme.setText("Light theme")
            self.dark = True
        else:
            self.form_notes.textEdit.setStyleSheet(
                "background-color: rgb(240, 240, 240);color: rgb(0, 0, 0);"
            )
            self.form_notes.pushButton_change_teme.setText("Dark theme")
            self.dark = False

    def save_html(self) -> None:
        html_content = self.form_notes.textEdit.toHtml()
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save HTML File", "", "HTML Files (*.html)"
        )
        if file_path:
            try:
                with open(file_path, "w", encoding="utf-8") as file:
                    file.write(html_content)
                self.form_notes.label.setText("Html Docs Saved.")
            except Exception as exc:
                QMessageBox.critical(self, "Error", f"Failed to save HTML content: {exc}")
                self.form_notes.label.setText("Html Docs Failed to save.")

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
                self.form_notes.textEdit.document().drawContents(painter)
                painter.end()
                self.form_notes.label.setText("PDF Saved.")
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Failed to save PDF content: {exc}")
            self.form_notes.label.setText("PDF failed to Save!")

    def on_resize12(self, event) -> None:
        self.form_notes.textEdit.setGeometry(
            5, 34, self.geometry().width() - 10, self.geometry().height() - 39
        )
        self.form_notes.widget.setGeometry(
            0, 0, self.geometry().width(), self.geometry().height()
        )

    def closeEvent(self, event) -> None:
        self.deleteLater()
        super().closeEvent(event)
