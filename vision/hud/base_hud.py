"""Base frameless translucent JARVIS HUD window with full Phase 7 interactive controls."""

from __future__ import annotations

import os
from typing import Any, Optional

from PySide6.QtCore import QEasingCurve, QMetaMethod, QPoint, QPropertyAnimation, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QKeySequence, QMouseEvent, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from vision.animations.animation_manager import AnimationManager
from vision.core.layout_engine import LayoutEngine
from vision.core.models import DensityState


class BaseHoloHud(QFrame):
    """Frameless translucent JARVIS HUD shell with real interactive controls and dragging."""

    retry_requested = Signal(str)           # request_id
    stop_requested = Signal(str)            # request_id
    continue_requested = Signal(str)        # request_id
    followup_submitted = Signal(str, str)   # request_id, follow_up_text
    hud_switch_requested = Signal(str, str) # hud_id, target_hud_category
    source_clicked = Signal(str, str)       # url, title
    source_link_clicked = Signal(dict)      # SourceClickEvent payload
    voice_toggled = Signal()
    visuals_toggled = Signal()
    closed_with_id = Signal(str)

    _HUD_CATEGORIES = [
        ("command", "Command HUD"),
        ("intent", "Agent Intent"),
        ("execution", "Live Execution"),
        ("context", "Context Explorer"),
        ("neural_graph", "Neural Graph"),
        ("terminal", "Agent Terminal"),
        ("research", "Research HUD"),
        ("analytics", "Analytics HUD"),
        ("technical", "Technical HUD"),
        ("monitoring", "System Monitor"),
        ("agent_performance", "Agent Performance"),
        ("image", "Visual Recon"),
        ("agent_activity", "Agent Activity"),
        ("navigation", "Navigation HUD"),
    ]

    _RESIZE_MARGIN = 8

    def __init__(
        self,
        *,
        hud_id: str,
        hud_category: str,
        title: str,
        accent_color: str = "#00E5FF",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.hud_id = hud_id
        self.hud_category = hud_category
        self._title = title
        self._accent = accent_color
        self._anim = animation_manager or AnimationManager(parent=self)
        self.request_id = ""
        self.research_session_id = "default"
        self._pinned = True
        self._collapsed = False
        self._is_maximized = False
        self._normal_geo: Optional[QRect] = None
        self._hovered = False
        self._glass_opacity = 0.68
        self._expanded_height: int | None = None
        self._base_geo: Optional[QRect] = None
        self._is_hover_expanded = False
        self._is_hover_animating = False
        self._embedded = False
        self._context_menu_open = False
        self._density_state: DensityState = "compact"
        self._peer_rects_provider: Any = None
        self._drag_offset: Optional[QPoint] = None
        self._resize_edges = Qt.Edge(0)
        self._resize_start_geo: Optional[QRect] = None
        self._resize_start_pos: Optional[QPoint] = None
        self._copy_text_cache = ""

        self._geo_anim = QPropertyAnimation(self, b"geometry", self)
        self._geo_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._geo_anim.setDuration(190)
        self._geo_anim.finished.connect(lambda: setattr(self, "_is_hover_animating", False))

        self._hover_hide_timer = QTimer(self)
        self._hover_hide_timer.setSingleShot(True)
        self._hover_hide_timer.timeout.connect(self._collapse_hover)

        self.setWindowTitle(f"VISION // {title}")
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(320, 180)
        self.resize(560, 440)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(10, 8, 10, 10)
        self._root.setSpacing(6)

        self._build_header()
        self._build_search_filter_bar()

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self._body_host = QWidget(self._scroll)
        self._body_layout = QVBoxLayout(self._body_host)
        self._body_layout.setContentsMargins(2, 2, 4, 2)
        self._body_layout.setSpacing(8)
        self._scroll.setWidget(self._body_host)
        self._root.addWidget(self._scroll, 1)

        self._build_sources_strip()
        self._build_footer()

        QShortcut(QKeySequence("Ctrl+W"), self, activated=self.close)

    def _build_header(self) -> None:
        self._header_bar = QWidget(self)
        self._header_bar.setFixedHeight(32)
        self._header_bar.setCursor(Qt.CursorShape.OpenHandCursor)
        self._header_bar.setStyleSheet(
            "background: rgba(7, 22, 34, 220); border: 1px solid rgba(19, 71, 94, 190); border-radius: 6px;"
        )
        hl = QHBoxLayout(self._header_bar)
        hl.setContentsMargins(8, 2, 6, 2)
        hl.setSpacing(5)

        self._lbl_badge = QLabel(self.hud_category.replace("_", " ").upper(), self._header_bar)
        self._lbl_badge.setStyleSheet(
            f"color: {self._accent}; background: rgba(0, 229, 255, 0.10); "
            f"border: 1px solid {self._accent}; border-radius: 3px; padding: 1px 6px; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700;"
        )
        hl.addWidget(self._lbl_badge)

        self._lbl_title = QLabel(self._title, self._header_bar)
        self._lbl_title.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; font-size: 12px; font-weight: 700; background: transparent; border: none;"
        )
        hl.addWidget(self._lbl_title, 1)

        self._lbl_status = QLabel("READY", self._header_bar)
        self._lbl_status.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; background: transparent; border: none;"
        )
        hl.addWidget(self._lbl_status)

        self._hud_switcher = QComboBox(self._header_bar)
        self._hud_switcher.setToolTip("Switch HUD view")
        for key, label in self._HUD_CATEGORIES:
            self._hud_switcher.addItem(label, key)
        idx = self._hud_switcher.findData(self.hud_category)
        if idx >= 0:
            self._hud_switcher.setCurrentIndex(idx)
        self._hud_switcher.setStyleSheet(
            "QComboBox { background: #061019; color: #83BFCB; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 1px 5px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; }"
        )
        self._hud_switcher.currentIndexChanged.connect(self._on_hud_switch_changed)
        hl.addWidget(self._hud_switcher)

        btn_css = (
            "QToolButton, QPushButton { background: transparent; color: #83BFCB; border: none; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; font-weight: 700; padding: 2px 5px; border-radius: 4px; }"
            "QToolButton:hover, QPushButton:hover { color: #00FFD1; background: rgba(0, 229, 255, 0.16); }"
            "QPushButton:checked { color: #FF9D35; }"
        )

        self._btn_search = QToolButton(self._header_bar)
        self._btn_search.setText("⌕")
        self._btn_search.setToolTip("Search within HUD results")
        self._btn_search.setStyleSheet(btn_css)
        self._btn_search.clicked.connect(self._toggle_filter_bar)
        hl.addWidget(self._btn_search)

        self._btn_collapse = QToolButton(self._header_bar)
        self._btn_collapse.setText("▾")
        self._btn_collapse.setToolTip("Collapse / Expand panel")
        self._btn_collapse.setStyleSheet(btn_css)
        self._btn_collapse.clicked.connect(self.toggle_collapsed)
        hl.addWidget(self._btn_collapse)

        self._btn_pin = QPushButton("◎", self._header_bar)
        self._btn_pin.setCheckable(True)
        self._btn_pin.setChecked(self._pinned)
        self._btn_pin.setToolTip("Pin / Unpin Always-on-Top")
        self._btn_pin.setStyleSheet(btn_css)
        self._btn_pin.clicked.connect(lambda c: self.set_pinned(c))
        hl.addWidget(self._btn_pin)

        self._btn_max = QToolButton(self._header_bar)
        self._btn_max.setText("⤢")
        self._btn_max.setToolTip("Expand / Restore HUD (or double-click header)")
        self._btn_max.setStyleSheet(btn_css)
        self._btn_max.clicked.connect(self.toggle_maximized)
        hl.addWidget(self._btn_max)

        self._btn_close = QToolButton(self._header_bar)
        self._btn_close.setText("×")
        self._btn_close.setToolTip("Close HUD")
        self._btn_close.setStyleSheet(
            "QToolButton { background: transparent; color: #FF5263; border: none; font-size: 14px; font-weight: 700; padding: 0 5px; }"
            "QToolButton:hover { color: #FFFFFF; background: rgba(255, 82, 99, 0.28); border-radius: 4px; }"
        )
        self._btn_close.clicked.connect(self.close)
        hl.addWidget(self._btn_close)

        self._root.addWidget(self._header_bar)

    def _build_search_filter_bar(self) -> None:
        self._filter_bar = QWidget(self)
        fl = QHBoxLayout(self._filter_bar)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(6)
        self._filter_edit = QLineEdit(self._filter_bar)
        self._filter_edit.setPlaceholderText("Filter results inside this HUD...")
        self._filter_edit.setStyleSheet(
            "QLineEdit { background: #041019; color: #00FFD1; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 3px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; }"
        )
        self._filter_edit.textChanged.connect(self.apply_search_filter)
        fl.addWidget(self._filter_edit, 1)
        self._filter_bar.hide()
        self._root.addWidget(self._filter_bar)

    def _build_sources_strip(self) -> None:
        self._sources_strip = QWidget(self)
        self._sources_strip_lay = QHBoxLayout(self._sources_strip)
        self._sources_strip_lay.setContentsMargins(2, 2, 2, 2)
        self._sources_strip_lay.setSpacing(5)
        self._sources_strip.hide()
        self._root.addWidget(self._sources_strip)

    def set_sources(self, sources: list[dict[str, Any]]) -> None:
        """Display compact clickable source reference chips inside this native HUD."""
        from urllib.parse import urlparse

        while self._sources_strip_lay.count():
            it = self._sources_strip_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        valid: list[tuple[str, str, str]] = []
        seen: set[str] = set()
        for s in sources or []:
            if not isinstance(s, dict):
                continue
            url = str(s.get("url") or s.get("source_url") or "").strip()
            if not url.lower().startswith(("http://", "https://")):
                continue
            key = url.rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            host = urlparse(url).netloc.replace("www.", "")
            title = str(s.get("title") or s.get("source") or host or url).strip()
            src_id = str(s.get("source_id") or s.get("id") or "").strip()
            valid.append((title, url, src_id))

        if not valid:
            self._sources_strip.hide()
            return

        lbl = QLabel(f"SOURCES ({len(valid)}):", self._sources_strip)
        lbl.setStyleSheet(
            "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 9px; font-weight: 700; background: transparent;"
        )
        self._sources_strip_lay.addWidget(lbl)

        for title, url, src_id in valid[:4]:
            btn = QPushButton(f"{title[:24]} ↗", self._sources_strip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(f"{title}\n{url}")
            btn.setStyleSheet(
                "QPushButton { background: rgba(0, 229, 255, 0.10); color: #00E5FF; "
                "border: 1px solid rgba(0, 229, 255, 0.35); border-radius: 4px; "
                "padding: 2px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; }"
                "QPushButton:hover { background: rgba(0, 255, 209, 0.22); color: #E8FCFF; border-color: #00FFD1; }"
            )
            btn.clicked.connect(
                lambda _c=False, u=url, t=title, sid=src_id: self.emit_source_click(u, t, source_id=sid)
            )
            self._sources_strip_lay.addWidget(btn)
        self._sources_strip_lay.addStretch(1)
        self._sources_strip.show()

    def set_research_session_id(self, session_id: str) -> None:
        self.research_session_id = (session_id or "default").strip() or "default"

    def emit_source_click(self, url: str, title: str = "", *, source_id: str = "") -> None:
        cleaned = (url or "").strip()
        if not cleaned.lower().startswith(("http://", "https://")):
            return
        event_payload = {
            "source_id": (source_id or "").strip(),
            "originating_hud_id": self.hud_id,
            "originating_hud_title": self._title,
            "research_session_id": self.research_session_id or "default",
            "source_url": cleaned,
            "source_title": title,
        }
        self.source_clicked.emit(cleaned, title)
        self.source_link_clicked.emit(event_payload)
        if not self.isSignalConnected(QMetaMethod.fromSignal(self.source_clicked)) and not self.isSignalConnected(
            QMetaMethod.fromSignal(self.source_link_clicked)
        ):
            from vision.core.workspace_manager import WorkspaceManager

            WorkspaceManager.dispatch_active_source_url(
                cleaned,
                title=title,
                source_viz_id=self.hud_id,
                originating_hud_id=self.hud_id,
                originating_hud_title=self._title,
                research_session_id=self.research_session_id or "default",
                source_id=source_id,
            )

    def _build_footer(self) -> None:
        self._footer_bar = QWidget(self)
        fl = QVBoxLayout(self._footer_bar)
        fl.setContentsMargins(0, 2, 0, 0)
        fl.setSpacing(4)

        actions = QHBoxLayout()
        actions.setSpacing(4)
        act_css = (
            "QPushButton { background: rgba(11, 30, 46, 210); color: #83BFCB; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; }"
            "QPushButton:hover { color: #00FFD1; border-color: #00E5FF; }"
        )

        self._btn_copy = QPushButton("COPY", self._footer_bar)
        self._btn_copy.setStyleSheet(act_css)
        self._btn_copy.clicked.connect(self.copy_response)
        actions.addWidget(self._btn_copy)

        self._btn_retry = QPushButton("RETRY", self._footer_bar)
        self._btn_retry.setStyleSheet(act_css)
        self._btn_retry.clicked.connect(lambda: self.retry_requested.emit(self.request_id))
        actions.addWidget(self._btn_retry)

        self._btn_stop = QPushButton("STOP", self._footer_bar)
        self._btn_stop.setStyleSheet(act_css)
        self._btn_stop.clicked.connect(lambda: self.stop_requested.emit(self.request_id))
        actions.addWidget(self._btn_stop)

        self._btn_continue = QPushButton("CONTINUE", self._footer_bar)
        self._btn_continue.setStyleSheet(act_css)
        self._btn_continue.clicked.connect(lambda: self.continue_requested.emit(self.request_id))
        actions.addWidget(self._btn_continue)

        actions.addStretch(1)

        self._btn_voice = QPushButton("VOICE", self._footer_bar)
        self._btn_voice.setStyleSheet(act_css)
        self._btn_voice.clicked.connect(self.voice_toggled.emit)
        actions.addWidget(self._btn_voice)

        self._btn_visual = QPushButton("VISUALS", self._footer_bar)
        self._btn_visual.setStyleSheet(act_css)
        self._btn_visual.clicked.connect(self.visuals_toggled.emit)
        actions.addWidget(self._btn_visual)
        fl.addLayout(actions)

        follow_row = QHBoxLayout()
        follow_row.setSpacing(5)
        self._followup_edit = QLineEdit(self._footer_bar)
        self._followup_edit.setPlaceholderText("Ask follow-up in this context...")
        self._followup_edit.setStyleSheet(
            "QLineEdit { background: rgba(4, 15, 24, 220); color: #DFFCF8; border: 1px solid #13475E; "
            "border-radius: 5px; padding: 4px 8px; font-family: 'Segoe UI', sans-serif; font-size: 11px; }"
            "QLineEdit:focus { border-color: #00E5FF; }"
        )
        self._followup_edit.returnPressed.connect(self._submit_followup)
        follow_row.addWidget(self._followup_edit, 1)

        btn_send = QPushButton("SEND", self._footer_bar)
        btn_send.setStyleSheet(
            "QPushButton { background: rgba(0, 229, 255, 0.16); color: #00FFD1; border: 1px solid #00E5FF; "
            "border-radius: 5px; padding: 4px 10px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(0, 255, 209, 0.25); }"
        )
        btn_send.clicked.connect(self._submit_followup)
        follow_row.addWidget(btn_send)
        fl.addLayout(follow_row)

        self._root.addWidget(self._footer_bar)

    def _on_hud_switch_changed(self, _idx: int) -> None:
        cat = str(self._hud_switcher.currentData() or "")
        if cat and cat != self.hud_category:
            self.hud_switch_requested.emit(self.hud_id, cat)

    def _toggle_filter_bar(self) -> None:
        vis = not self._filter_bar.isVisible()
        self._filter_bar.setVisible(vis)
        if vis:
            self._filter_edit.setFocus()
        else:
            self._filter_edit.clear()

    def apply_search_filter(self, query: str) -> None:
        """Subclasses override to filter cards/lines matching `query`."""
        return

    def _submit_followup(self) -> None:
        txt = self._followup_edit.text().strip()
        if txt:
            self._followup_edit.clear()
            self.followup_submitted.emit(self.request_id, txt)

    def set_title(self, title: str) -> None:
        self._title = title
        self._lbl_title.setText(title)
        self.setWindowTitle(f"VISION // {title}")

    def set_status(self, status_text: str, color: str = "#00FFD1") -> None:
        self._lbl_status.setText(status_text.upper()[:24])
        self._lbl_status.setStyleSheet(
            f"color: {color}; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; background: transparent; border: none;"
        )

    def set_copy_text(self, text: str) -> None:
        self._copy_text_cache = text or ""

    def copy_response(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._copy_text_cache or self._title)
            self._btn_copy.setText("COPIED ✓")
            QTimer.singleShot(1400, lambda: self._btn_copy.setText("COPY"))

    def toggle_maximized(self) -> None:
        if self._is_hover_expanded and self._base_geo is not None:
            self.setGeometry(self._base_geo)
            self._is_hover_expanded = False
            self._base_geo = None
        if self._is_maximized:
            if self._normal_geo is not None:
                self.setGeometry(self._normal_geo)
            else:
                self.showNormal()
            self._is_maximized = False
            self._btn_max.setText("⤢")
            self.set_density_state("expanded" if self._hovered else "compact")
        else:
            self._normal_geo = QRect(self.geometry())
            screen = QApplication.primaryScreen()
            if screen is not None:
                avail = screen.availableGeometry()
                self.setGeometry(avail.adjusted(14, 14, -14, -84))
            else:
                self.showMaximized()
            self._is_maximized = True
            self._btn_max.setText("⤡")
            self.set_density_state("maximized")

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = bool(pinned)
        self._btn_pin.setChecked(self._pinned)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self._pinned)
        if self.isVisible():
            self.show()

    def toggle_collapsed(self) -> None:
        self._collapsed = not self._collapsed
        if self._collapsed:
            self._expanded_height = self.height()
            self._scroll.hide()
            self._footer_bar.hide()
            self._filter_bar.hide()
            self.setMinimumHeight(52)
            self.resize(self.width(), 52)
            self._btn_collapse.setText("▸")
        else:
            self._scroll.show()
            self._footer_bar.show()
            self.setMinimumHeight(180)
            self.resize(self.width(), max(300, self._expanded_height or 440))
            self._btn_collapse.setText("▾")

    def set_embedded_mode(self, embedded: bool = True) -> None:
        """Configure HUD to render cleanly inside a parent tab widget instead of floating."""
        self._embedded = bool(embedded)
        if self._embedded:
            self._hover_hide_timer.stop()
            self._geo_anim.stop()
            self._is_hover_expanded = False
            self._is_hover_animating = False
            self._pinned = False
            self.setWindowFlags(Qt.WindowType.Widget)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self.setMinimumSize(0, 0)
            self._header_bar.setVisible(False)
            self._footer_bar.setVisible(False)
            self._root.setContentsMargins(4, 4, 4, 4)
            self.update()
        else:
            flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
            self._pinned = True
            self.setWindowFlags(flags)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setMinimumSize(320, 180)
            self._header_bar.setVisible(True)
            self._footer_bar.setVisible(True)
            self._root.setContentsMargins(10, 8, 10, 10)
            self.update()

    def animated_show(self) -> None:
        if self._embedded:
            return
        self._anim.fade_in(self, duration_ms=150)

    def animated_hide(self) -> None:
        if self._embedded:
            return
        self._anim.fade_out(self, duration_ms=130)

    def set_peer_rects_provider(self, provider: Any) -> None:
        self._peer_rects_provider = provider

    def set_density_state(self, state: DensityState) -> None:
        self._density_state = state
        self.apply_density_state(state)

    def apply_density_state(self, state: DensityState) -> None:
        """Subclasses can override to adapt visible sections/cards across compact/expanded/maximized."""
        return

    def _animate_geometry(self, target: QRect) -> None:
        if self._anim._should_skip():
            self._is_hover_animating = False
            self.setGeometry(target)
            return
        self._is_hover_animating = True
        self._geo_anim.stop()
        self._geo_anim.setStartValue(self.geometry())
        self._geo_anim.setEndValue(target)
        self._geo_anim.start()

    def _is_interaction_locked(self) -> bool:
        if self._drag_offset is not None or self._resize_edges or self._context_menu_open:
            return True
        if self._followup_edit.hasFocus() or self._filter_edit.hasFocus():
            return True
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
                return True
            if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
                return True
        return False

    def _expand_hover(self) -> None:
        if self._is_hover_animating:
            return
        self._hover_hide_timer.stop()
        self._hovered = True
        self._glass_opacity = 0.90
        if (
            not self._is_hover_expanded
            and not self._collapsed
            and not self._is_maximized
            and self._drag_offset is None
            and not self._resize_edges
            and self.isWindow()
        ):
            self._base_geo = QRect(self.geometry())
            self._is_hover_expanded = True
            neighbors: list[tuple[QRect, bool]] = []
            if callable(self._peer_rects_provider):
                try:
                    neighbors = list(self._peer_rects_provider(self.hud_id) or [])
                except Exception:
                    neighbors = []
            screen = QApplication.primaryScreen()
            avail = screen.availableGeometry() if screen is not None else None
            target = LayoutEngine.compute_hover_expansion_rect(
                self._base_geo,
                screen_bounds=avail,
                neighbor_rects=neighbors,
            )
            self._animate_geometry(target)
            self.raise_()
        if not self._is_maximized:
            self.set_density_state("expanded")
        self.update()

    def _collapse_hover(self) -> None:
        if self._collapsed or self._is_hover_animating or self._is_interaction_locked():
            return
        self._hovered = False
        self._glass_opacity = 0.68
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if self._is_hover_expanded and self._base_geo is not None:
            restore = QRect(self._base_geo)
            self._is_hover_expanded = False
            self._base_geo = None
            self._animate_geometry(restore)
        if not self._is_maximized:
            self.set_density_state("compact")
        self.update()

    def enterEvent(self, event) -> None:
        if self._embedded:
            super().enterEvent(event)
            return
        self._expand_hover()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._embedded:
            super().leaveEvent(event)
            return
        self._hover_hide_timer.start(280)
        super().leaveEvent(event)

    def wheelEvent(self, event) -> None:
        if self._embedded:
            super().wheelEvent(event)
            return
        if event.position().y() <= 42 and event.angleDelta().y() != 0:
            step = 0.05 if event.angleDelta().y() > 0 else -0.05
            self._glass_opacity = max(0.45, min(0.98, self._glass_opacity + step))
            self.update()
            event.accept()
            return
        super().wheelEvent(event)

    def contextMenuEvent(self, event) -> None:
        if self._embedded:
            super().contextMenuEvent(event)
            return
        if event.pos().y() <= 42:
            self._context_menu_open = True
            menu = QMenu(self)
            menu.setStyleSheet(
                "QMenu { background: #071622; color: #E8FCFF; border: 1px solid #00E5FF; "
                "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
                "QMenu::item { padding: 5px 14px; }"
                "QMenu::item:selected { background: #0B1E2E; color: #00FFD1; }"
            )
            menu.addAction("Copy Response", self.copy_response)
            menu.addAction(
                f"{'✓ ' if self._pinned else ''}Pin Always-on-Top",
                lambda: self.set_pinned(not self._pinned),
            )
            menu.addAction("Collapse / Expand", self.toggle_collapsed)
            menu.addAction("Expand / Restore", self.toggle_maximized)
            menu.addSeparator()
            menu.addAction("Close HUD", self.close)
            try:
                menu.exec(event.globalPos())
            finally:
                self._context_menu_open = False
            return
        super().contextMenuEvent(event)

    def _hit_test_edges(self, pos: QPoint) -> Qt.Edge:
        if self._is_maximized or not self.isWindow():
            return Qt.Edge(0)
        m = self._RESIZE_MARGIN
        edges = Qt.Edge(0)
        if pos.x() <= m:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width() - m:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= m:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= self.height() - m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _update_cursor_for_edges(self, edges: Qt.Edge) -> None:
        if edges in (
            Qt.Edge.LeftEdge | Qt.Edge.TopEdge,
            Qt.Edge.RightEdge | Qt.Edge.BottomEdge,
        ):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in (
            Qt.Edge.RightEdge | Qt.Edge.TopEdge,
            Qt.Edge.LeftEdge | Qt.Edge.BottomEdge,
        ):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._embedded:
            r = self.rect().adjusted(1, 1, -1, -1)
            painter.setPen(QPen(QColor("#102C3D"), 1.0))
            painter.setBrush(QColor(4, 13, 21, 235))
            painter.drawRoundedRect(r, 6, 6)
            return
        r = self.rect().adjusted(2, 2, -2, -2)
        bg_alpha = int(round(self._glass_opacity * 255))
        border_alpha = 185 if self._hovered else 115
        painter.setPen(QPen(QColor(0, 229, 255, border_alpha), 1.2 if self._hovered else 1.1))
        painter.setBrush(QColor(4, 16, 26, bg_alpha))
        painter.drawRoundedRect(r, 8, 8)

        # Subtle corner reticles
        c = 12
        x1, y1, x2, y2 = r.left(), r.top(), r.right(), r.bottom()
        painter.setPen(QPen(QColor(self._accent), 1.8))
        painter.drawLine(x1, y1, x1 + c, y1)
        painter.drawLine(x1, y1, x1, y1 + c)
        painter.drawLine(x2, y2, x2 - c, y2)
        painter.drawLine(x2, y2, x2, y2 - c)
        painter.setPen(QPen(QColor("#FF9D35"), 1.6))
        painter.drawLine(x2, y1, x2 - c, y1)
        painter.drawLine(x2, y1, x2, y1 + c)
        if self._hovered:
            painter.setPen(QPen(QColor(0, 229, 255, 160), 1.2))
            painter.drawLine(x2 - 9, y2 - 3, x2 - 3, y2 - 9)
            painter.drawLine(x2 - 5, y2 - 3, x2 - 3, y2 - 5)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._embedded:
            super().mouseDoubleClickEvent(event)
            return
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 40:
            self.toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._embedded:
            super().mousePressEvent(event)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            edges = self._hit_test_edges(pos)
            if edges:
                self._is_hover_expanded = False
                self._base_geo = None
                handle = self.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    event.accept()
                    return
                self._resize_edges = edges
                self._resize_start_geo = QRect(self.geometry())
                self._resize_start_pos = event.globalPosition().toPoint()
                event.accept()
                return
            if pos.y() <= 40:
                self._is_hover_expanded = False
                self._base_geo = None
                handle = self.windowHandle()
                if handle is not None and handle.startSystemMove():
                    event.accept()
                    return
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._embedded:
            super().mouseMoveEvent(event)
            return
        pos = event.position().toPoint()
        if self._resize_edges and self._resize_start_geo and self._resize_start_pos:
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            g = QRect(self._resize_start_geo)
            min_w, min_h = self.minimumWidth(), self.minimumHeight()
            if self._resize_edges & Qt.Edge.LeftEdge:
                g.setLeft(min(g.right() - min_w, g.left() + delta.x()))
            if self._resize_edges & Qt.Edge.RightEdge:
                g.setWidth(max(min_w, g.width() + delta.x()))
            if self._resize_edges & Qt.Edge.TopEdge:
                g.setTop(min(g.bottom() - min_h, g.top() + delta.y()))
            if self._resize_edges & Qt.Edge.BottomEdge:
                g.setHeight(max(min_h, g.height() + delta.y()))
            self.setGeometry(g)
            event.accept()
            return
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        self._update_cursor_for_edges(self._hit_test_edges(pos))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        self._resize_edges = Qt.Edge(0)
        self._resize_start_geo = None
        self._resize_start_pos = None
        super().mouseReleaseEvent(event)

    def closeEvent(self, event) -> None:
        self._hover_hide_timer.stop()
        self._geo_anim.stop()
        self.closed_with_id.emit(self.hud_id)
        super().closeEvent(event)
