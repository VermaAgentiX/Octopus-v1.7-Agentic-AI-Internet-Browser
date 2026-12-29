"""Native syntax-highlighted CodePanelWidget with multi-file tabs and copy action."""

from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class _HoloSyntaxHighlighter(QSyntaxHighlighter):
    """Lightweight JARVIS-themed syntax highlighter supporting Python/JS/JSON/SQL/Bash."""

    def __init__(self, doc) -> None:
        super().__init__(doc)
        kw_fmt = QTextCharFormat()
        kw_fmt.setForeground(QColor("#00E5FF"))
        kw_fmt.setFontWeight(QFont.Weight.Bold)

        str_fmt = QTextCharFormat()
        str_fmt.setForeground(QColor("#00FFD1"))

        num_fmt = QTextCharFormat()
        num_fmt.setForeground(QColor("#FF9D35"))

        cmt_fmt = QTextCharFormat()
        cmt_fmt.setForeground(QColor("#628B99"))
        cmt_fmt.setFontItalic(True)

        keywords = (
            "def", "class", "import", "from", "return", "async", "await", "if", "elif", "else",
            "for", "while", "try", "except", "finally", "with", "as", "pass", "break", "continue",
            "True", "False", "None", "function", "const", "let", "var", "export", "SELECT", "FROM", "WHERE",
        )
        self._rules: list[tuple[re.Pattern[str], QTextCharFormat]] = [
            (re.compile(r"\b(?:" + "|".join(keywords) + r")\b"), kw_fmt),
            (re.compile(r"\b\d+(?:\.\d+)?\b"), num_fmt),
            (re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"|\'[^\'\\]*(?:\\.[^\'\\]*)*\''), str_fmt),
            (re.compile(r"#[^\n]*|//[^\n]*"), cmt_fmt),
        ]

    def highlightBlock(self, text: str) -> None:
        for pat, fmt in self._rules:
            for m in pat.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)


class CodePanelWidget(QFrame):
    """Native multi-file syntax-highlighted code viewer without WebEngine overhead."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._files: list[dict[str, Any]] = []
        self._active_idx = 0

        self.setStyleSheet(
            "CodePanelWidget { background-color: rgba(4, 14, 22, 235); "
            "border: 1px solid #13475E; border-left: 2px solid #00FF91; border-radius: 6px; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        self._tabs_lay = QHBoxLayout()
        self._tabs_lay.setSpacing(4)
        hdr.addLayout(self._tabs_lay, 1)

        self._lbl_lang = QLabel("CODE", self)
        self._lbl_lang.setStyleSheet(
            "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; background: transparent;"
        )
        hdr.addWidget(self._lbl_lang)

        self._btn_copy = QPushButton("COPY", self)
        self._btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_copy.setStyleSheet(
            "QPushButton { background: #0B1E2E; color: #00E5FF; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; }"
            "QPushButton:hover { border-color: #00FFD1; color: #00FFD1; }"
        )
        self._btn_copy.clicked.connect(self.copy_code)
        hdr.addWidget(self._btn_copy)
        lay.addLayout(hdr)

        self._editor = QPlainTextEdit(self)
        self._editor.setReadOnly(True)
        self._editor.setStyleSheet(
            "QPlainTextEdit { background: #030D14; color: #DFFCF8; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 6px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11.5px; }"
        )
        self._highlighter = _HoloSyntaxHighlighter(self._editor.document())
        lay.addWidget(self._editor, 1)

    def set_files(self, files: list[dict[str, Any]]) -> None:
        self._files = list(files or [])
        self._active_idx = 0
        self._rebuild_tabs()
        self._show_file(0)

    def _rebuild_tabs(self) -> None:
        while self._tabs_lay.count():
            item = self._tabs_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for idx, f in enumerate(self._files):
            btn = QPushButton(str(f.get("filename") or f"file_{idx+1}"), self)
            btn.setCheckable(True)
            btn.setChecked(idx == self._active_idx)
            btn.setStyleSheet(
                "QPushButton { background: #071622; color: #83BFCB; border: 1px solid #13475E; "
                "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; }"
                "QPushButton:checked { color: #00FFD1; border-color: #00FFD1; background: rgba(0, 255, 209, 0.12); }"
            )
            btn.clicked.connect(lambda _c=False, i=idx: self._show_file(i))
            self._tabs_lay.addWidget(btn)

    def _show_file(self, idx: int) -> None:
        if not self._files or idx < 0 or idx >= len(self._files):
            self._editor.setPlainText("")
            return
        self._active_idx = idx
        f = self._files[idx]
        self._lbl_lang.setText(str(f.get("language") or "text").upper())
        self._editor.setPlainText(str(f.get("code") or ""))
        for i in range(self._tabs_lay.count()):
            w = self._tabs_lay.itemAt(i).widget()
            if isinstance(w, QPushButton):
                w.setChecked(i == idx)

    def copy_code(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._editor.toPlainText())
            self._btn_copy.setText("COPIED ✓")
