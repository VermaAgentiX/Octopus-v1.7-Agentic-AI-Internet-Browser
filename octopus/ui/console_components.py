"""Reusable Neural Command Center UI component library for Octopus Console."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from octopus.ui.icons import make_hud_icon


def make_frame(role: str, *, interactive: bool = False) -> QFrame:
    f = QFrame()
    f.setProperty("nexusRole", role)
    if interactive:
        f.setProperty("interactive", "true")
    return f


def make_label(text: str, tone: str | None = None, *, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if tone:
        lbl.setProperty("nexusTone", tone)
    if wrap:
        lbl.setWordWrap(True)
    return lbl


def make_button(
    text: str,
    kind: str | None = None,
    *,
    icon: str | None = None,
    icon_color: str = "#22D3EE",
    tooltip: str | None = None,
) -> QPushButton:
    btn = QPushButton(text)
    if kind:
        btn.setProperty("nexusBtn", kind)
    if icon:
        btn.setIcon(make_hud_icon(icon, icon_color, 15))
        btn.setIconSize(QSize(15, 15))
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


def make_divider() -> QFrame:
    d = QFrame()
    d.setProperty("nexusRole", "divider")
    return d


class StatusIndicator(QWidget):
    """Compact semantic status dot + label + optional metadata."""

    _COLORS = {
        "online": "#14E8C1",
        "connected": "#14E8C1",
        "active": "#22D3EE",
        "running": "#22D3EE",
        "warning": "#F59E0B",
        "idle": "#7DA3B3",
        "offline": "#EF4444",
        "error": "#EF4444",
    }

    def __init__(
        self,
        label: str = "Standby",
        status: str = "idle",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._dot = QLabel("●", self)
        self._dot.setFixedWidth(10)
        self._lbl = QLabel(label, self)
        self._lbl.setProperty("nexusTone", "secondary")
        lay.addWidget(self._dot)
        lay.addWidget(self._lbl)
        self.set_status(status, label)

    def set_status(self, status: str, label: str | None = None) -> None:
        color = self._COLORS.get(status.lower(), "#7DA3B3")
        self._dot.setStyleSheet(f"color: {color}; font-size: 10px; background: transparent;")
        if label is not None:
            self._lbl.setText(label)


class WorkspaceHeader(QFrame):
    """Standardized workspace header with title, subtitle, optional badge, and right-aligned actions."""

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        *,
        badge: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "panel")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self._lbl_title = make_label(title, "pageTitle")
        title_row.addWidget(self._lbl_title)
        self._lbl_badge = make_label(badge or "", "badge")
        self._lbl_badge.setVisible(bool(badge))
        title_row.addWidget(self._lbl_badge)
        title_row.addStretch(1)
        left.addLayout(title_row)

        self._lbl_subtitle = make_label(subtitle, "muted", wrap=True)
        self._lbl_subtitle.setVisible(bool(subtitle))
        left.addWidget(self._lbl_subtitle)
        outer.addLayout(left, 1)

        self._actions_lay = QHBoxLayout()
        self._actions_lay.setSpacing(8)
        outer.addLayout(self._actions_lay)

    def add_action(self, widget: QWidget) -> None:
        self._actions_lay.addWidget(widget)

    def set_badge(self, text: str) -> None:
        self._lbl_badge.setText(text)
        self._lbl_badge.setVisible(bool(text))


class SectionHeader(QWidget):
    """Clean section title with optional count pill and inline action slot."""

    def __init__(
        self,
        title: str,
        *,
        subtitle: str = "",
        count_text: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 2)
        lay.setSpacing(8)

        left = QVBoxLayout()
        left.setSpacing(1)
        trow = QHBoxLayout()
        trow.setSpacing(8)
        self._lbl_title = make_label(title, "sectionTitle")
        trow.addWidget(self._lbl_title)
        self._lbl_count = make_label(count_text, "badge")
        self._lbl_count.setVisible(bool(count_text))
        trow.addWidget(self._lbl_count)
        trow.addStretch(1)
        left.addLayout(trow)

        self._lbl_sub = make_label(subtitle, "muted", wrap=True)
        self._lbl_sub.setVisible(bool(subtitle))
        left.addWidget(self._lbl_sub)
        lay.addLayout(left, 1)

        self._actions_lay = QHBoxLayout()
        self._actions_lay.setSpacing(6)
        lay.addLayout(self._actions_lay)

    def add_action(self, widget: QWidget) -> None:
        self._actions_lay.addWidget(widget)

    def set_count(self, text: str) -> None:
        self._lbl_count.setText(text)
        self._lbl_count.setVisible(bool(text))


class MetricCard(QFrame):
    """Compact status / KPI card with optional click drilldown and progress meter."""

    clicked = Signal()

    def __init__(
        self,
        title: str,
        value: str = "0",
        subtitle: str = "",
        *,
        tone: str = "default",
        show_progress: bool = False,
        on_click: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "kpiCard" if on_click else "card")
        self._on_click = on_click
        if on_click is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.installEventFilter(self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(6)
        self._lbl_title = make_label(title, "tag")
        top.addWidget(self._lbl_title, 1)
        self._dot = QLabel("●")
        dot_col = {
            "online": "#14E8C1",
            "accent": "#22D3EE",
            "amber": "#F59E0B",
            "danger": "#EF4444",
        }.get(tone, "#7DA3B3")
        self._dot.setStyleSheet(f"color: {dot_col}; font-size: 9px; background: transparent;")
        self._dot.setVisible(tone != "default")
        top.addWidget(self._dot)
        lay.addLayout(top)

        self._lbl_val = make_label(value, "kpi")
        lay.addWidget(self._lbl_val)

        self._lbl_sub = make_label(subtitle, "muted")
        self._lbl_sub.setVisible(bool(subtitle))
        lay.addWidget(self._lbl_sub)

        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setRange(0, 100)
        self._bar.setVisible(show_progress)
        lay.addWidget(self._bar)

    @property
    def value_label(self) -> QLabel:
        return self._lbl_val

    @property
    def subtitle_label(self) -> QLabel:
        return self._lbl_sub

    def set_data(
        self,
        value: str,
        subtitle: str | None = None,
        *,
        progress: int | None = None,
        tone: str | None = None,
    ) -> None:
        self._lbl_val.setText(value)
        if subtitle is not None:
            self._lbl_sub.setText(subtitle)
            self._lbl_sub.setVisible(bool(subtitle))
        if progress is not None:
            self._bar.setVisible(True)
            self._bar.setValue(max(0, min(100, int(progress))))
        if tone is not None:
            dot_col = {
                "online": "#14E8C1",
                "accent": "#22D3EE",
                "amber": "#F59E0B",
                "danger": "#EF4444",
                "idle": "#7DA3B3",
            }.get(tone, "#7DA3B3")
            self._dot.setStyleSheet(f"color: {dot_col}; font-size: 9px; background: transparent;")
            self._dot.setVisible(True)

    def eventFilter(self, watched, event) -> bool:
        if watched is self and self._on_click is not None:
            if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                self.clicked.emit()
                self._on_click()
                return True
        return super().eventFilter(watched, event)


class SearchField(QWidget):
    """Reusable search input with clear button and live change signal."""

    text_changed = Signal(str)
    submitted = Signal(str)

    def __init__(self, placeholder: str = "Search...", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._edit = QLineEdit(self)
        self._edit.setPlaceholderText(placeholder)
        self._edit.setClearButtonEnabled(True)
        self._edit.textChanged.connect(self.text_changed.emit)
        self._edit.returnPressed.connect(lambda: self.submitted.emit(self._edit.text().strip()))
        lay.addWidget(self._edit, 1)

    @property
    def line_edit(self) -> QLineEdit:
        return self._edit

    def text(self) -> str:
        return self._edit.text()

    def setText(self, text: str) -> None:
        self._edit.setText(text)


class FilterBar(QWidget):
    """Horizontal exclusive chip filter bar."""

    filter_changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for idx, (key, label) in enumerate(options):
            btn = make_button(label, "chipFilter")
            btn.setCheckable(True)
            if idx == 0:
                btn.setChecked(True)
            btn.clicked.connect(lambda _c=False, k=key: self.filter_changed.emit(k))
            self._group.addButton(btn)
            self._buttons[key] = btn
            lay.addWidget(btn)
        lay.addStretch(1)

    def set_active(self, key: str) -> None:
        btn = self._buttons.get(key)
        if btn is not None:
            btn.setChecked(True)


class EmptyStateWidget(QFrame):
    """Centered onboarding/empty state panel with icon, clear guidance, and primary actions."""

    def __init__(
        self,
        title: str,
        description: str,
        *,
        icon: str = "overview",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 32, 28, 32)
        outer.setSpacing(10)
        outer.addStretch(1)

        icon_lbl = QLabel(self)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(make_hud_icon(icon, "#22D3EE", 28).pixmap(36, 36))
        outer.addWidget(icon_lbl)

        self._lbl_title = make_label(title, "sectionTitle", wrap=True)
        self._lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_title.setStyleSheet("font-size: 16px; font-weight: 700; background: transparent;")
        outer.addWidget(self._lbl_title)

        self._lbl_desc = make_label(description, "muted", wrap=True)
        self._lbl_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_desc.setMaximumWidth(520)
        outer.addWidget(self._lbl_desc, 0, Qt.AlignmentFlag.AlignHCenter)

        self._actions_lay = QHBoxLayout()
        self._actions_lay.setSpacing(8)
        self._actions_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addLayout(self._actions_lay)
        outer.addStretch(1)

    def add_action(self, button: QPushButton) -> None:
        self._actions_lay.addWidget(button)

    def set_content(self, title: str, description: str) -> None:
        self._lbl_title.setText(title)
        self._lbl_desc.setText(description)


class SettingsSection(QFrame):
    """Grouped settings card with clear header, description, and body layout."""

    def __init__(self, title: str, description: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "card")
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 14, 16, 14)
        self._root.setSpacing(10)

        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(make_label(title, "sectionTitle"))
        if description:
            head.addWidget(make_label(description, "muted", wrap=True))
        self._root.addLayout(head)
        self._root.addWidget(make_divider())

        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        self._root.addLayout(self.body)


class ConnectionCard(QFrame):
    """Compact connection/service card for MCP and Agent telemetry."""

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.addWidget(make_label(title, "sectionTitle"), 1)
        self.status = StatusIndicator("Standby", "idle")
        top.addWidget(self.status)
        lay.addLayout(top)
        self.detail = make_label(subtitle, "mono", wrap=True)
        lay.addWidget(self.detail)


class ProgressIndicator(QFrame):
    """Inline task progress bar with stage and status label."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "subtleCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(5)
        top = QHBoxLayout()
        self._lbl_stage = make_label("Idle", "secondary")
        self._lbl_pct = make_label("0%", "mono")
        top.addWidget(self._lbl_stage, 1)
        top.addWidget(self._lbl_pct)
        lay.addLayout(top)
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setRange(0, 100)
        lay.addWidget(self._bar)

    def set_progress(self, stage: str, percent: int) -> None:
        pct = max(0, min(100, int(percent)))
        self._lbl_stage.setText(stage)
        self._lbl_pct.setText(f"{pct}%")
        self._bar.setValue(pct)


class LoadingState(QFrame):
    """Subtle inline loading banner."""

    def __init__(self, message: str = "Loading...", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "subtleCard")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        self._lbl = make_label(message, "accent")
        lay.addWidget(self._lbl, 1)

    def set_message(self, message: str) -> None:
        self._lbl.setText(message)


class ErrorState(QFrame):
    """Inline error callout with optional retry button."""

    retry_clicked = Signal()

    def __init__(self, message: str = "", *, show_retry: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("nexusRole", "subtleCard")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        self._lbl = make_label(message, "danger", wrap=True)
        lay.addWidget(self._lbl, 1)
        if show_retry:
            btn = make_button("Retry", "accent", icon="refresh")
            btn.setProperty("nexusBtn", "pill")
            btn.clicked.connect(self.retry_clicked.emit)
            lay.addWidget(btn)

    def set_error(self, message: str) -> None:
        self._lbl.setText(message)
        self.setVisible(bool(message))


class SplitPane(QSplitter):
    """Styled QSplitter wrapper with consistent handle width."""

    def __init__(self, orientation: Qt.Orientation = Qt.Orientation.Horizontal, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self.setHandleWidth(5)
        self.setChildrenCollapsible(False)


class ConfirmationDialog(QDialog):
    """Clean themed confirmation modal for destructive operations."""

    def __init__(
        self,
        title: str,
        message: str,
        *,
        confirm_label: str = "Confirm",
        danger: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        lay.addWidget(make_label(title, "sectionTitle"))
        lay.addWidget(make_label(message, "secondary", wrap=True))

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_cancel = make_button("Cancel", "ghost")
        b_cancel.clicked.connect(self.reject)
        b_ok = make_button(confirm_label, "danger" if danger else "primary")
        b_ok.clicked.connect(self.accept)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        lay.addLayout(btns)

    @classmethod
    def ask(
        cls,
        parent: QWidget | None,
        title: str,
        message: str,
        *,
        confirm_label: str = "Confirm",
        danger: bool = True,
    ) -> bool:
        dlg = cls(title, message, confirm_label=confirm_label, danger=danger, parent=parent)
        return dlg.exec() == QDialog.DialogCode.Accepted


class ActivityFeed(QWidget):
    """Structured filterable event stream preserving QPlainTextEdit log access."""

    def __init__(self, *, max_entries: int = 400, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._max_entries = max_entries
        self._entries: list[tuple[str, str, str, str]] = []
        self._filter = "ALL"
        self._search = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self._log = QPlainTextEdit(self)
        self._log.setProperty("nexusMono", "true")
        self._log.setReadOnly(True)
        self._log.setMaximumBlockCount(max_entries)
        lay.addWidget(self._log, 1)

    @property
    def log_widget(self) -> QPlainTextEdit:
        return self._log

    @staticmethod
    def infer_severity(tag: str) -> str:
        up = tag.upper()
        if up in {"ERR", "ERROR", "FAIL", "FAILED"}:
            return "ERROR"
        if up in {"WARN", "WARNING"}:
            return "WARN"
        return "INFO"

    @staticmethod
    def matches_filter(tag: str, flt: str) -> bool:
        if flt == "ALL":
            return True
        up = tag.upper()
        if flt == "MCP":
            return up in {"FASTMCP", "MCP", "PLAN"}
        if flt == "HUD":
            return up in {"HUD", "VISUAL", "SHOT"}
        if flt == "VOICE":
            return up == "VOICE"
        if flt == "AGENT":
            return up in {"AGENT", "SEARCH", "EXPLORE"}
        if flt == "SYS":
            return up in {"SYS", "WARN", "ERROR", "ERR", "INFO"}
        return up == flt

    def append_event(self, tag: str, message: str) -> tuple[str, str, str, str]:
        ts = datetime.now().strftime("%H:%M:%S")
        sev = self.infer_severity(tag)
        entry = (ts, tag, sev, message)
        self._entries.append(entry)
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries :]
        if self._should_display(entry):
            self._log.appendPlainText(self._format_line(entry))
        return entry

    def _should_display(self, entry: tuple[str, str, str, str]) -> bool:
        _ts, tag, _sev, msg = entry
        if not self.matches_filter(tag, self._filter):
            return False
        if self._search and self._search not in msg.lower() and self._search not in tag.lower():
            return False
        return True

    @staticmethod
    def _format_line(entry: tuple[str, str, str, str]) -> str:
        ts, tag, sev, msg = entry
        sev_mark = "!" if sev == "ERROR" else ("~" if sev == "WARN" else "·")
        return f"[{ts}] {sev_mark} [{tag}] {msg}"

    def set_filter(self, flt: str) -> None:
        self._filter = flt
        self._rerender()

    def set_search(self, text: str) -> None:
        self._search = text.strip().lower()
        self._rerender()

    def _rerender(self) -> None:
        self._log.clear()
        for entry in self._entries:
            if self._should_display(entry):
                self._log.appendPlainText(self._format_line(entry))

    def clear(self) -> None:
        self._entries.clear()
        self._log.clear()

    def recent_entries(self, limit: int = 12) -> list[tuple[str, str, str, str]]:
        return list(reversed(self._entries[-limit:]))
