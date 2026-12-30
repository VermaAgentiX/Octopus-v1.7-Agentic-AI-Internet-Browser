"""Ctrl+K Command Palette dialog for Octopus Neural Command Center."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from octopus.ui.console_components import make_button, make_label
from octopus.ui.icons import make_hud_icon


@dataclass(frozen=True)
class PaletteCommand:
    id: str
    title: str
    description: str
    shortcut: str
    icon: str
    handler: Callable[[], None]


class CommandPaletteDialog(QDialog):
    """Keyboard-driven Ctrl+K command palette with instant search and Ask J.A.R.V.I.S. fallback."""

    def __init__(
        self,
        commands: list[PaletteCommand],
        *,
        on_ask_jarvis: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._commands = list(commands)
        self._on_ask_jarvis = on_ask_jarvis
        self.setWindowTitle("Command Palette")
        self.setModal(True)
        self.setMinimumSize(560, 400)
        self.resize(600, 430)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(make_label("Command Palette", "sectionTitle"), 1)
        head.addWidget(make_label("Esc to close · Enter to run", "muted"))
        lay.addLayout(head)

        self._input = QLineEdit(self)
        self._input.setPlaceholderText("Type a command or ask J.A.R.V.I.S. anything...")
        self._input.textChanged.connect(self._rebuild_list)
        self._input.installEventFilter(self)
        lay.addWidget(self._input)

        self._list = QListWidget(self)
        self._list.setIconSize(QSize(16, 16))
        self._list.itemActivated.connect(self._execute_item)
        lay.addWidget(self._list, 1)

        footer = QHBoxLayout()
        footer.addWidget(make_label("Tip: Type any question and select 'Ask J.A.R.V.I.S.'", "muted"), 1)
        b_close = make_button("Close", "ghost")
        b_close.clicked.connect(self.reject)
        footer.addWidget(b_close)
        lay.addLayout(footer)

        self._rebuild_list("")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._input.clear()
        self._input.setFocus()

    def _rebuild_list(self, text: str) -> None:
        needle = text.strip().lower()
        self._list.clear()

        for cmd in self._commands:
            hay = f"{cmd.title} {cmd.description}".lower()
            if not needle or needle in hay:
                right = f"   [{cmd.shortcut}]" if cmd.shortcut else ""
                item = QListWidgetItem(
                    make_hud_icon(cmd.icon, "#22D3EE", 16),
                    f"{cmd.title} — {cmd.description}{right}",
                )
                item.setData(Qt.ItemDataRole.UserRole, cmd)
                self._list.addItem(item)

        if text.strip():
            ask_item = QListWidgetItem(
                make_hud_icon("spark", "#14E8C1", 16),
                f"Ask J.A.R.V.I.S.: \"{text.strip()}\"",
            )
            ask_item.setData(Qt.ItemDataRole.UserRole, ("__ask__", text.strip()))
            self._list.addItem(ask_item)

        if self._list.count() > 0:
            self._list.setCurrentRow(0)

    def _execute_item(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        if isinstance(data, tuple) and data[0] == "__ask__":
            self._on_ask_jarvis(data[1])
        elif isinstance(data, PaletteCommand):
            data.handler()

    def eventFilter(self, watched, event) -> bool:
        if watched is self._input and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                row = self._list.currentRow()
                if row < self._list.count() - 1:
                    self._list.setCurrentRow(row + 1)
                return True
            if key == Qt.Key.Key_Up:
                row = self._list.currentRow()
                if row > 0:
                    self._list.setCurrentRow(row - 1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._execute_item(self._list.currentItem())
                return True
        return super().eventFilter(watched, event)
