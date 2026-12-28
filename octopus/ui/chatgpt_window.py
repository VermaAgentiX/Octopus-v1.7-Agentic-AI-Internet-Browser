"""Redesigned Obsidian-styled ChatGPT web panel with unobstructed webpage canvas."""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from octopus.config import IMAGES_DIR


class ChatGptWebPage(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceId) -> None:
        return


class ChatGptWindow(QMainWindow):
    """Dedicated ChatGPT browser panel with a clean Nexus HUD bar above the page."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setWindowTitle("CHATGPT // AI ASSISTANT")
        self.setMinimumSize(300, 220)
        self.resize(440, 520)
        self.setStyleSheet("QMainWindow { background-color: #061019; border: 1px solid #13475E; }")
        self._fullscreen = False

        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        bar = QWidget(central)
        bar.setFixedHeight(34)
        bar.setStyleSheet("background-color: #071622; border-bottom: 1px solid #13475E;")
        tb = QHBoxLayout(bar)
        tb.setContentsMargins(8, 3, 8, 3)
        tb.setSpacing(6)

        badge = QLabel("CHATGPT // AI", bar)
        badge.setStyleSheet(
            "background-color: rgba(0, 229, 255, 0.12); color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10px; font-weight: bold;"
        )
        tb.addWidget(badge)
        tb.addStretch(1)

        btn_css = (
            "QPushButton { background-color: #0B1E2E; color: #83BFCB; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; }"
            "QPushButton:hover { border-color: #00E5FF; color: #00E5FF; }"
            "QPushButton:checked { border-color: #00FFD1; color: #00FFD1; }"
        )

        self._btn_reload = QPushButton("Reload", bar)
        self._btn_reload.setStyleSheet(btn_css)
        tb.addWidget(self._btn_reload)

        self._btn_pin = QPushButton("Pin", bar)
        self._btn_pin.setCheckable(True)
        self._btn_pin.setStyleSheet(btn_css)
        tb.addWidget(self._btn_pin)

        self._btn_max = QPushButton("Max", bar)
        self._btn_max.setStyleSheet(btn_css)
        self._btn_max.clicked.connect(self._toggle_fullscreen)
        tb.addWidget(self._btn_max)

        root.addWidget(bar)

        self._web_view = QWebEngineView(central)
        self._page = ChatGptWebPage(QWebEngineProfile.defaultProfile(), self._web_view)
        self._page.setBackgroundColor(QColor("#061019"))
        self._web_view.setPage(self._page)
        self._web_view.setZoomFactor(0.85)
        self._web_view.setUrl(QUrl("https://chatgpt.com/"))

        settings = self._page.profile().settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)

        self._btn_reload.clicked.connect(self._web_view.reload)
        root.addWidget(self._web_view, 1)
        self.setCentralWidget(central)

        self.form = SimpleNamespace(
            webEngineView_4=self._web_view,
            checkBox_freeze=self._btn_pin,
            pushButton=self._btn_pin,
        )

    def _toggle_fullscreen(self) -> None:
        if self._fullscreen:
            self.showNormal()
            self._fullscreen = False
        else:
            self.showFullScreen()
            self._fullscreen = True

    def send_prompt(self, text: str) -> None:
        if self._btn_pin.isChecked():
            return
        escaped = text.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")
        script_fill = f"""
        var element = document.getElementById("prompt-textarea");
        if (element) {{
            element.innerHTML = `<p>${{`{escaped}`}}</p>`;
        }}
        """
        self._page.runJavaScript(script_fill)

        script_click = """
        var button = document.querySelector('button[aria-label="Send prompt"]');
        if (button) {
            button.click();
        }
        """
        self._page.runJavaScript(script_click)

    def closeEvent(self, event) -> None:
        self._web_view.setPage(None)
        self._page.deleteLater()
        self.deleteLater()
        super().closeEvent(event)
