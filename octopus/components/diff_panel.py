"""Color-coded Diff viewer and optional sensitive-operation approval gate."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget


class _DiffHighlighter(QSyntaxHighlighter):
    def __init__(self, doc) -> None:
        super().__init__(doc)
        self._add = QTextCharFormat()
        self._add.setForeground(QColor("#00FF91"))
        self._add.setBackground(QColor(0, 255, 145, 22))
        self._del = QTextCharFormat()
        self._del.setForeground(QColor("#FF5263"))
        self._del.setBackground(QColor(255, 82, 99, 22))
        self._hunk = QTextCharFormat()
        self._hunk.setForeground(QColor("#00E5FF"))

    def highlightBlock(self, text: str) -> None:
        if text.startswith("+") and not text.startswith("+++"):
            self.setFormat(0, len(text), self._add)
        elif text.startswith("-") and not text.startswith("---"):
            self.setFormat(0, len(text), self._del)
        elif text.startswith("@@") or text.startswith("diff "):
            self.setFormat(0, len(text), self._hunk)


class DiffPanelWidget(QFrame):
    """Displays unified file changes with optional Approve / Reject controls."""

    approved = Signal(str)
    rejected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._action_id = ""
        self.setStyleSheet(
            "DiffPanelWidget { background-color: rgba(4, 14, 22, 230); "
            "border: 1px solid #13475E; border-radius: 6px; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        self._lbl_title = QLabel("◈ FILE CHANGES / DIFF", self)
        self._lbl_title.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; background: transparent;"
        )
        hdr.addWidget(self._lbl_title, 1)

        self._btn_approve = QPushButton("APPROVE", self)
        self._btn_approve.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_approve.setStyleSheet(
            "QPushButton { background: rgba(0,255,145,0.12); color: #00FF91; border: 1px solid #00FF91; "
            "border-radius: 4px; padding: 2px 8px; font-size: 9.5px; font-weight: 700; }"
        )
        self._btn_approve.clicked.connect(self._on_approve)
        self._btn_approve.hide()
        hdr.addWidget(self._btn_approve)

        self._btn_reject = QPushButton("REJECT", self)
        self._btn_reject.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_reject.setStyleSheet(
            "QPushButton { background: rgba(255,82,99,0.12); color: #FF5263; border: 1px solid #FF5263; "
            "border-radius: 4px; padding: 2px 8px; font-size: 9.5px; font-weight: 700; }"
        )
        self._btn_reject.clicked.connect(self._on_reject)
        self._btn_reject.hide()
        hdr.addWidget(self._btn_reject)
        lay.addLayout(hdr)

        self._view = QPlainTextEdit(self)
        self._view.setReadOnly(True)
        self._view.setStyleSheet(
            "QPlainTextEdit { background: #030D14; color: #DFFCF8; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 6px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
        )
        self._hl = _DiffHighlighter(self._view.document())
        lay.addWidget(self._view, 1)

    def set_diff(
        self,
        diff_text: str,
        *,
        title: str = "FILE CHANGES / DIFF",
        require_approval: bool = False,
        action_id: str = "",
    ) -> None:
        self._action_id = action_id
        self._lbl_title.setText(f"◈ {title.upper()}")
        self._view.setPlainText(diff_text or "")
        self._btn_approve.setVisible(require_approval)
        self._btn_reject.setVisible(require_approval)
        self._btn_approve.setEnabled(True)
        self._btn_reject.setEnabled(True)

    def _on_approve(self) -> None:
        self._btn_approve.setEnabled(False)
        self._btn_reject.setEnabled(False)
        self._lbl_title.setText("◈ CHANGE APPROVED")
        self.approved.emit(self._action_id)

    def _on_reject(self) -> None:
        self._btn_approve.setEnabled(False)
        self._btn_reject.setEnabled(False)
        self._lbl_title.setText("◈ CHANGE REJECTED")
        self.rejected.emit(self._action_id)
