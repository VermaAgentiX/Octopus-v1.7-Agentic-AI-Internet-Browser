"""J.A.R.V.I.S. Holographic HUD BrowserWindow for Multi-Search & Agent Web Projections."""

from __future__ import annotations

import ctypes
import os
import re
import sys
import time
import uuid
import webbrowser
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Optional
from urllib.parse import quote_plus, urlparse

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRect, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QIcon, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from vision.config import IMAGES_DIR
from vision.core.models import BrowserTabRecord, HudSettings
from vision.core.storage import utc_now_iso
from vision.viz.viz_window import _HoloGlassCanvas

if TYPE_CHECKING:
    from vision.core.workspace_manager import WorkspaceManager


_SHARED_BROWSER_PROFILE: QWebEngineProfile | None = None


def _get_shared_browser_profile() -> QWebEngineProfile:
    """Reuse one configured off-the-record QWebEngineProfile across Browser HUD tabs."""
    global _SHARED_BROWSER_PROFILE
    if _SHARED_BROWSER_PROFILE is None:
        _SHARED_BROWSER_PROFILE = QWebEngineProfile(QApplication.instance())
        _SHARED_BROWSER_PROFILE.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        _SHARED_BROWSER_PROFILE.setHttpCacheMaximumSize(48 * 1024 * 1024)
        _SHARED_BROWSER_PROFILE.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        settings = _SHARED_BROWSER_PROFILE.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)
    return _SHARED_BROWSER_PROFILE


class _RedirectPopupPage(QWebEnginePage):
    """Captures target=_blank link requests and redirects them back into BrowserWindow."""

    def __init__(self, profile: QWebEngineProfile, on_url, parent=None) -> None:
        super().__init__(profile, parent)
        self._on_url = on_url

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        url_str = url.toString()
        if url.scheme().lower() in {"http", "https"} and url_str:
            self._on_url(url_str)
        self.deleteLater()
        return False


class _CleanWebPage(QWebEnginePage):
    """WebEnginePage with suppressed noisy JS console spam and in-HUD popup redirection."""

    def __init__(self, profile: QWebEngineProfile, parent=None, on_popup_url=None) -> None:
        super().__init__(profile, parent)
        self._on_popup_url = on_popup_url
        self._redirect_pages: list[_RedirectPopupPage] = []

    def createWindow(self, win_type):
        if self._on_popup_url is not None:
            page = _RedirectPopupPage(self.profile(), self._on_popup_url, self)
            self._redirect_pages = self._redirect_pages[-4:] + [page]
            return page
        return super().createWindow(win_type)

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceId) -> None:
        return


def _norm_tab_url(url: str) -> str:
    text = (url or "").strip()
    if not text:
        return ""
    parsed = urlparse(text)
    if not parsed.scheme or not parsed.netloc:
        return text.rstrip("/").lower()
    path = (parsed.path or "").rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}{query}"


_IPV4_HOST_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?$")
_DOMAIN_HOST_RE = re.compile(r"^[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?::\d+)?$")


def resolve_address_input(text: str) -> str:
    """Resolve address-bar input into a direct URL or a Google search URL."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    if "://" in cleaned and not any(ch.isspace() for ch in cleaned.split("://", 1)[0]):
        return cleaned
    if cleaned.lower().startswith(("about:", "data:")):
        return cleaned
    if not any(ch.isspace() for ch in cleaned):
        host_part = cleaned.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        if host_part.lower() == "localhost" or host_part.lower().startswith("localhost:") or _IPV4_HOST_RE.match(host_part):
            return f"http://{cleaned}"
        if _DOMAIN_HOST_RE.match(host_part):
            tld = host_part.split(":", 1)[0].rsplit(".", 1)[-1]
            if len(tld) >= 2 and not tld.isdigit():
                return f"https://{cleaned}"
    return f"https://www.google.com/search?q={quote_plus(cleaned)}"


@dataclass
class _BrowserTabEntry:
    tab_id: str
    web_view: QWebEngineView
    page: _CleanWebPage
    source_id: str = ""
    source_url: str = ""
    current_url: str = ""
    title: str = "New Tab"
    created_at: str = ""
    last_used_at: str = ""

    def to_record(self, browser_id: str, *, is_active: bool) -> BrowserTabRecord:
        return BrowserTabRecord(
            tab_id=self.tab_id,
            browser_id=browser_id,
            source_id=self.source_id,
            source_url=self.source_url,
            current_url=self.current_url or self.source_url,
            title=self.title,
            is_active=is_active,
            created_at=self.created_at,
            last_used_at=self.last_used_at,
        )


class BrowserWindow(QMainWindow):
    """Frameless translucent J.A.R.V.I.S. multi-tab Web HUD supporting HUD-scoped routing & multi-search."""

    closed_with_id = Signal(str)
    url_navigated = Signal(str, str)   # viz_id, url
    title_synced = Signal(str, str)    # viz_id, page_title
    tabs_changed = Signal(str)         # browser_id
    state_changed = Signal(str, str)   # browser_id, instance_state

    _RESIZE_MARGIN = 8

    def __init__(
        self,
        workspace: WorkspaceManager,
        viz_id: str | None = None,
        parent=None,
        *,
        browser_id: str | None = None,
        originating_hud_id: str = "",
        originating_hud_title: str = "",
        research_session_id: str = "default",
    ) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.browser_id = (browser_id or viz_id or f"browser-{uuid.uuid4().hex[:8]}").strip()
        self.viz_id = viz_id or self.browser_id
        self.originating_hud_id = (originating_hud_id or "").strip()
        self.originating_hud_title = (originating_hud_title or "").strip()
        self.research_session_id = (research_session_id or "default").strip() or "default"
        self.created_at = utc_now_iso()
        self.last_used_at = self.created_at
        self.instance_state = "active"
        self._is_closed = False

        self.fullscreen = False
        self._is_maximized = False
        self.is_collapsed = False
        self._expanded_height: int | None = None
        self._draft_mode = False
        self._allow_close = True
        self._is_pinned = bool(getattr(workspace.hud_settings, "always_on_top_default", False))
        self._is_hover_topmost = False
        self._is_frozen = False
        self.click_through = False
        self._hud_settings: HudSettings = getattr(workspace, "hud_settings", HudSettings())
        self._density_state = "compact"
        self._default_zoom = 0.85

        self._closing_animated = False
        self._hiding_animated = False
        self._fade_action: Optional[str] = None
        self._drag_offset: QPoint | None = None
        self._resize_edges = Qt.Edge(0)
        self._resize_start_geo: QRect | None = None
        self._resize_start_pos: QPoint | None = None
        self._context_menu_open = False
        self._title_text = "WEB HUD"
        self._page_title_text = ""
        self._target_url = ""
        self._source_context = ""
        self._origin_viz_id = self.originating_hud_id
        self._is_loading = False
        self._tab_entries: dict[int, _BrowserTabEntry] = {}

        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setMinimumSize(280, 200)
        self.resize(768, 492)

        flags = Qt.WindowType.FramelessWindowHint
        if self._is_pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)

        self._hover_hide_timer = QTimer(self)
        self._hover_hide_timer.setSingleShot(True)
        self._hover_hide_timer.timeout.connect(self._hide_hover_controls)

        self._build_ui()
        self.apply_hud_settings(self._hud_settings)

        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_collapsed)

    def _build_ui(self) -> None:
        self._glass = _HoloGlassCanvas(is_circular=False, viz_type="webpage", parent=self)
        self._glass.setMouseTracking(True)
        root = QVBoxLayout(self._glass)
        root.setContentsMargins(6, 5, 6, 6)
        root.setSpacing(2)

        pill_btn = (
            "QToolButton, QPushButton { background: transparent; color: #83BFCB; border: none; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; font-weight: 700; padding: 1px 5px; border-radius: 4px; }"
            "QToolButton:hover, QPushButton:hover { color: #00FFD1; background: rgba(0, 229, 255, 0.14); }"
            "QPushButton:checked { color: #FF9D35; }"
        )

        # 1. Holographic HUD Title & Control Bar (matches VisualizationWindow)
        self._top_bar = QWidget(self._glass)
        self._top_bar.setFixedHeight(30)
        self._top_bar.setCursor(Qt.CursorShape.OpenHandCursor)
        hb = QHBoxLayout(self._top_bar)
        hb.setContentsMargins(8, 2, 6, 2)
        hb.setSpacing(6)

        self._pulse_dot = QLabel("●", self._top_bar)
        self._pulse_dot.setStyleSheet("color: #00E5FF; font-size: 9px; background: transparent; border: none;")
        hb.addWidget(self._pulse_dot)

        self._pane_badge = QLabel("WEBPAGE", self._top_bar)
        self._pane_badge.setFixedHeight(20)
        self._pane_badge.setStyleSheet(
            "color: #00E5FF; background: rgba(0, 229, 255, 0.10); "
            "border: 1px solid #00E5FF; border-radius: 3px; padding: 1px 6px; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; letter-spacing: 0.8px;"
        )
        hb.addWidget(self._pane_badge)

        self._drag_grip = QLabel("Holographic Web HUD", self._top_bar)
        self._drag_grip.setCursor(Qt.CursorShape.OpenHandCursor)
        self._drag_grip.setMinimumWidth(40)
        self._drag_grip.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; "
            "font-size: 12px; font-weight: 700; background: transparent; border: none; padding-left: 2px;"
        )
        hb.addWidget(self._drag_grip, 1)

        self._opacity_btn = QToolButton(self._top_bar)
        self._opacity_btn.setText("◐")
        self._opacity_btn.setToolTip("Cycle Glass Opacity (or scroll wheel on header)")
        self._opacity_btn.setStyleSheet(pill_btn)
        self._opacity_btn.clicked.connect(self._cycle_glass_opacity)
        hb.addWidget(self._opacity_btn)

        self._collapse_btn = QToolButton(self._top_bar)
        self._collapse_btn.setText("▾")
        self._collapse_btn.setToolTip("Collapse / Expand HUD")
        self._collapse_btn.setStyleSheet(pill_btn)
        self._collapse_btn.clicked.connect(self.toggle_collapsed)
        hb.addWidget(self._collapse_btn)

        self._btn_pin = QPushButton("◎", self._top_bar)
        self._btn_pin.setCheckable(True)
        self._btn_pin.setChecked(self._is_frozen)
        self._btn_pin.setToolTip("Pin on Top & Freeze against Multi-Search updates")
        self._btn_pin.setStyleSheet(pill_btn)
        self._btn_pin.clicked.connect(self.freezer_effect)
        hb.addWidget(self._btn_pin)

        self._btn_max = QToolButton(self._top_bar)
        self._btn_max.setText("⤢")
        self._btn_max.setToolTip("Maximize / Restore HUD")
        self._btn_max.setStyleSheet(pill_btn)
        self._btn_max.clicked.connect(self._toggle_maximize)
        hb.addWidget(self._btn_max)

        self._close_btn = QToolButton(self._top_bar)
        self._close_btn.setText("×")
        self._close_btn.setToolTip("Dismiss Web HUD")
        self._close_btn.setStyleSheet(
            "QToolButton { background: transparent; color: #FF5263; border: none; font-size: 14px; font-weight: 700; padding: 0 5px; border-radius: 4px; }"
            "QToolButton:hover { color: #FFFFFF; background: rgba(255, 82, 99, 0.28); }"
        )
        self._close_btn.clicked.connect(self._animated_close)
        hb.addWidget(self._close_btn)

        self._apply_top_bar_style(hovered=False)
        root.addWidget(self._top_bar, 0)

        # 2. Compact Translucent Navigation Strip (below HUD header)
        self._toolbar = QWidget(self._glass)
        self._toolbar.setFixedHeight(28)
        self._toolbar.setStyleSheet(
            "background-color: rgba(4, 20, 32, 0.72); border-bottom: 1px solid rgba(0, 229, 255, 0.22); border-radius: 3px;"
        )
        tb = QHBoxLayout(self._toolbar)
        tb.setContentsMargins(6, 2, 6, 2)
        tb.setSpacing(4)

        nav_btn_css = (
            "QPushButton { background-color: rgba(8, 28, 44, 0.80); color: #83BFCB; border: 1px solid rgba(0, 229, 255, 0.28); "
            "border-radius: 4px; padding: 1px 6px; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 10.5px; font-weight: bold; }"
            "QPushButton:hover { border-color: #00E5FF; color: #00FFD1; background-color: rgba(0, 229, 255, 0.14); }"
        )

        self._btn_back = QPushButton("◀", self._toolbar)
        self._btn_back.setToolTip("Back")
        self._btn_back.setFixedWidth(24)
        self._btn_back.setStyleSheet(nav_btn_css)
        tb.addWidget(self._btn_back)

        self._btn_fwd = QPushButton("▶", self._toolbar)
        self._btn_fwd.setToolTip("Forward")
        self._btn_fwd.setFixedWidth(24)
        self._btn_fwd.setStyleSheet(nav_btn_css)
        tb.addWidget(self._btn_fwd)

        self._btn_reload = QPushButton("↻", self._toolbar)
        self._btn_reload.setToolTip("Reload")
        self._btn_reload.setFixedWidth(24)
        self._btn_reload.setStyleSheet(nav_btn_css)
        tb.addWidget(self._btn_reload)

        self._url_edit = QLineEdit(self._toolbar)
        self._url_edit.setPlaceholderText("Search Google or enter URL...")
        self._url_edit.setStyleSheet(
            "QLineEdit { background-color: rgba(3, 14, 24, 0.85); color: #00FFD1; border: 1px solid rgba(0, 229, 255, 0.26); "
            "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10.5px; }"
            "QLineEdit:focus { border-color: #00E5FF; }"
        )
        self._url_edit.returnPressed.connect(self.navigate)
        tb.addWidget(self._url_edit, 1)

        self._btn_ext = QPushButton("Ext", self._toolbar)
        self._btn_ext.setToolTip("Open in default browser")
        self._btn_ext.setStyleSheet(nav_btn_css)
        self._btn_ext.clicked.connect(self.opener)
        tb.addWidget(self._btn_ext)

        self._btn_save = QPushButton("Save", self._toolbar)
        self._btn_save.setToolTip("Save page HTML")
        self._btn_save.setStyleSheet(nav_btn_css)
        self._btn_save.clicked.connect(self.save_html)
        tb.addWidget(self._btn_save)

        root.addWidget(self._toolbar, 0)

        # 3. Optional Layout-Builder Bar (hidden in runtime mode)
        self._draft_bar = QWidget(self._glass)
        self._draft_bar.setFixedHeight(32)
        self._draft_bar.setStyleSheet(
            "background-color: rgba(8, 26, 40, 0.88); border-bottom: 1px solid rgba(0, 229, 255, 0.28); border-radius: 3px;"
        )
        db = QHBoxLayout(self._draft_bar)
        db.setContentsMargins(8, 2, 8, 2)
        db.setSpacing(6)

        self._name_edit = QLineEdit(self._draft_bar)
        self._name_edit.setPlaceholderText("Instance Name...")
        self._name_edit.setFixedWidth(150)
        self._name_edit.setStyleSheet(self._url_edit.styleSheet())
        db.addWidget(self._name_edit)

        self._btn_add = QPushButton("Add to Layout", self._draft_bar)
        self._btn_add.setStyleSheet(
            "QPushButton { background-color: rgba(0, 255, 209, 0.14); color: #00FFD1; border: 1px solid #00FFD1; border-radius: 4px; padding: 2px 10px; font-size: 11px; font-weight: 600; }"
        )
        self._btn_add.clicked.connect(self.add_data)
        db.addWidget(self._btn_add)

        self._btn_new_draft = QPushButton("+ New", self._draft_bar)
        self._btn_new_draft.setStyleSheet(nav_btn_css)
        self._btn_new_draft.clicked.connect(self.creator)
        db.addWidget(self._btn_new_draft)

        self._btn_finish_draft = QPushButton("Finish All", self._draft_bar)
        self._btn_finish_draft.setStyleSheet(nav_btn_css)
        self._btn_finish_draft.clicked.connect(self.final_setup)
        self._btn_finish_draft.setVisible(False)
        db.addWidget(self._btn_finish_draft)
        db.addStretch(1)

        self._draft_bar.setVisible(False)
        root.addWidget(self._draft_bar, 0)

        # 4. Multi-tab QWebEngineView host inside holographic frame
        self._tab_widget = QTabWidget(self._glass)
        self._tab_widget.setDocumentMode(True)
        self._tab_widget.setTabsClosable(True)
        self._tab_widget.setMovable(True)
        self._tab_widget.setElideMode(Qt.TextElideMode.ElideRight)
        self._tab_widget.setStyleSheet(
            "QTabWidget::pane { border: none; background: #061019; }"
            "QTabBar { background: rgba(4, 18, 29, 0.85); border-bottom: 1px solid rgba(0, 229, 255, 0.22); }"
            "QTabBar::tab { background: rgba(7, 24, 38, 0.72); color: #83BFCB; "
            "border: 1px solid rgba(0, 229, 255, 0.18); border-bottom: none; border-top-left-radius: 4px; "
            "border-top-right-radius: 4px; padding: 4px 10px; margin-right: 2px; max-width: 190px; "
            "font-family: 'Segoe UI', sans-serif; font-size: 10.5px; }"
            "QTabBar::tab:selected { background: rgba(0, 229, 255, 0.14); color: #E8FCFF; "
            "border-color: rgba(0, 229, 255, 0.55); font-weight: 600; }"
            "QTabBar::tab:hover { color: #00FFD1; background: rgba(0, 229, 255, 0.10); }"
        )
        self._btn_new_tab = QToolButton(self._tab_widget)
        self._btn_new_tab.setText("+")
        self._btn_new_tab.setToolTip("Open New Tab")
        self._btn_new_tab.setStyleSheet(pill_btn)
        self._btn_new_tab.clicked.connect(lambda: self._create_tab(focus=True))
        self._tab_widget.setCornerWidget(self._btn_new_tab, Qt.Corner.TopRightCorner)
        self._tab_widget.tabCloseRequested.connect(lambda idx: self.close_tab(index=idx))
        self._tab_widget.currentChanged.connect(self._on_active_tab_changed)

        self._btn_back.clicked.connect(self.go_back)
        self._btn_fwd.clicked.connect(self.go_forward)
        self._btn_reload.clicked.connect(self.reload_page)

        self._create_tab(focus=True)

        root.addWidget(self._tab_widget, 1)
        self.setCentralWidget(self._glass)

        self._top_bar.installEventFilter(self)
        self._drag_grip.installEventFilter(self)
        self._toolbar.installEventFilter(self)
        self._tab_widget.installEventFilter(self)
        self._url_edit.installEventFilter(self)

        self.form_designer = SimpleNamespace(
            webEngineView_5=self._web_view,
            lineEdit=self._url_edit,
            lineEdit_1=self._name_edit,
            checkBox_freeze=self._btn_pin,
            widget_toolbar=self._toolbar,
        )
        if self.originating_hud_title or self.originating_hud_id:
            self.set_originating_hud(
                self.originating_hud_id,
                hud_title=self.originating_hud_title,
                research_session_id=self.research_session_id,
            )

    @property
    def _web_view(self) -> QWebEngineView:
        w = self._tab_widget.currentWidget() if hasattr(self, "_tab_widget") else None
        if isinstance(w, QWebEngineView):
            return w
        if hasattr(self, "_tab_widget") and self._tab_widget.count() > 0:
            first = self._tab_widget.widget(0)
            if isinstance(first, QWebEngineView):
                return first
        raise RuntimeError("BrowserWindow has no active web view tab.")

    @property
    def _page(self) -> _CleanWebPage:
        return self._web_view.page()  # type: ignore[return-value]

    def _entry_for_view(self, view: QWebEngineView | None) -> _BrowserTabEntry | None:
        if view is None:
            return None
        return self._tab_entries.get(id(view))

    def _active_tab_entry(self) -> _BrowserTabEntry | None:
        if not hasattr(self, "_tab_widget"):
            return None
        w = self._tab_widget.currentWidget()
        return self._entry_for_view(w) if isinstance(w, QWebEngineView) else None

    def _create_tab(
        self,
        *,
        url: str = "",
        title: str = "New Tab",
        source_id: str = "",
        source_url: str = "",
        focus: bool = True,
    ) -> _BrowserTabEntry:
        web_view = QWebEngineView(self._tab_widget)
        page = _CleanWebPage(
            _get_shared_browser_profile(),
            web_view,
            on_popup_url=lambda u: self.open_source_tab(u, focus=True),
        )
        page.setBackgroundColor(QColor("#061019"))
        web_view.setPage(page)
        web_view.setZoomFactor(self._default_zoom)

        now = utc_now_iso()
        entry = _BrowserTabEntry(
            tab_id=f"tab-{uuid.uuid4().hex[:8]}",
            web_view=web_view,
            page=page,
            source_id=(source_id or "").strip(),
            source_url=(source_url or url or "").strip(),
            current_url=(url or "").strip(),
            title=(title or "New Tab").strip(),
            created_at=now,
            last_used_at=now,
        )
        self._tab_entries[id(web_view)] = entry
        web_view.installEventFilter(self)

        web_view.urlChanged.connect(lambda qurl, w=web_view: self._on_tab_url_changed(w, qurl))
        web_view.titleChanged.connect(lambda t, w=web_view: self._on_tab_title_changed(w, t))
        web_view.loadStarted.connect(lambda w=web_view: self._on_tab_load_started(w))
        web_view.loadFinished.connect(lambda ok, w=web_view: self._on_tab_load_finished(w, ok))

        label = (entry.title or "New Tab")[:28]
        idx = self._tab_widget.addTab(web_view, label)
        self._tab_widget.setTabToolTip(idx, entry.source_url or label)
        if focus:
            self._tab_widget.setCurrentIndex(idx)
        if url:
            web_view.setUrl(QUrl(url))
            if focus:
                self._target_url = url
                self._url_edit.setText(url)
        self.last_used_at = now
        self.tabs_changed.emit(self.browser_id)
        return entry

    def _on_active_tab_changed(self, _index: int) -> None:
        entry = self._active_tab_entry()
        if entry is None:
            return
        entry.last_used_at = utc_now_iso()
        self.last_used_at = entry.last_used_at
        if hasattr(self, "form_designer"):
            self.form_designer.webEngineView_5 = entry.web_view
        cur_url = entry.current_url or entry.source_url or entry.web_view.url().toString()
        self._target_url = cur_url
        if not self._url_edit.hasFocus():
            self._url_edit.setText(cur_url)
        self._sync_header_label(entry.title)
        self.tabs_changed.emit(self.browser_id)

    def _sync_header_label(self, active_tab_title: str = "") -> None:
        if not hasattr(self, "_drag_grip"):
            return
        if self.originating_hud_title:
            base = f"VISION BROWSER // {self.originating_hud_title}"
            if active_tab_title and active_tab_title != "New Tab" and active_tab_title.lower() not in base.lower():
                self._drag_grip.setText(f"{base} · {active_tab_title[:32]}")
            else:
                self._drag_grip.setText(base)
            return
        if active_tab_title and active_tab_title != "New Tab":
            if self._title_text and self._title_text.lower() not in active_tab_title.lower():
                self._drag_grip.setText(f"{self._title_text} — {active_tab_title[:48]}")
            else:
                self._drag_grip.setText(active_tab_title[:60])

    def set_originating_hud(
        self,
        hud_id: str,
        *,
        hud_title: str = "",
        research_session_id: str = "default",
    ) -> None:
        """Bind this browser window identity to its originating HUD and display it in the title."""
        self.originating_hud_id = (hud_id or "").strip()
        self._origin_viz_id = self.originating_hud_id
        self.research_session_id = (research_session_id or "default").strip() or "default"
        clean_topic = (hud_title or "").strip()
        if clean_topic.startswith("VISION BROWSER // "):
            clean_topic = clean_topic[len("VISION BROWSER // "):].strip()
        if clean_topic:
            self.originating_hud_title = clean_topic
        display_topic = self.originating_hud_title or self.originating_hud_id
        if display_topic:
            full_title = f"VISION BROWSER // {display_topic}"
            super().setWindowTitle(full_title)
            self._title_text = full_title
            if hasattr(self, "_pane_badge"):
                self._pane_badge.setText("HUD BROWSER")
            self._sync_header_label()

    def _apply_top_bar_style(self, *, hovered: bool) -> None:
        bg = "rgba(4, 24, 38, 0.90)" if hovered else "rgba(3, 18, 28, 0.68)"
        self._top_bar.setStyleSheet(f"background-color: {bg}; border-radius: 4px;")

    def setWindowTitle(self, title: str) -> None:
        clean = (title or "WEBPAGE").strip()
        if self.originating_hud_title:
            expected = f"VISION BROWSER // {self.originating_hud_title}"
            if clean and not clean.startswith("VISION BROWSER //"):
                clean = expected
        super().setWindowTitle(clean)
        self._title_text = clean
        if self.originating_hud_title:
            badge = "HUD BROWSER"
        elif len(clean) <= 12:
            badge = clean.upper()
        else:
            badge = "WEB HUD"
        self._pane_badge.setText(badge)
        if hasattr(self, "_drag_grip"):
            self._drag_grip.setText(clean)

    def _on_tab_url_changed(self, web_view: QWebEngineView, qurl: QUrl) -> None:
        text = qurl.toString()
        if not text:
            return
        entry = self._entry_for_view(web_view)
        if entry is not None:
            entry.current_url = text
            entry.last_used_at = utc_now_iso()
            idx = self._tab_widget.indexOf(web_view)
            if idx >= 0:
                self._tab_widget.setTabToolTip(idx, text)
        self.last_used_at = utc_now_iso()
        if web_view is self._tab_widget.currentWidget():
            self._target_url = text
            if not self._url_edit.hasFocus():
                self._url_edit.setText(text)
            if self.viz_id:
                self.url_navigated.emit(self.viz_id, text)
        self.tabs_changed.emit(self.browser_id)

    def _on_tab_title_changed(self, web_view: QWebEngineView, page_title: str) -> None:
        cleaned = (page_title or "").strip()
        entry = self._entry_for_view(web_view)
        if entry is not None and cleaned:
            entry.title = cleaned
            idx = self._tab_widget.indexOf(web_view)
            if idx >= 0:
                self._tab_widget.setTabText(idx, cleaned[:28])
        if web_view is self._tab_widget.currentWidget() and cleaned:
            self._page_title_text = cleaned
            self._sync_header_label(cleaned)
            if self.viz_id:
                self.title_synced.emit(self.viz_id, cleaned)
        self.tabs_changed.emit(self.browser_id)

    def _on_tab_load_started(self, web_view: QWebEngineView) -> None:
        if web_view is self._tab_widget.currentWidget():
            self._is_loading = True
            if hasattr(self, "_pulse_dot"):
                self._pulse_dot.setStyleSheet("color: #FF9D35; font-size: 9px; background: transparent; border: none;")

    def _on_tab_load_finished(self, web_view: QWebEngineView, _ok: bool) -> None:
        if web_view is self._tab_widget.currentWidget():
            self._is_loading = False
            if hasattr(self, "_pulse_dot"):
                self._pulse_dot.setStyleSheet("color: #00FFD1; font-size: 9px; background: transparent; border: none;")

    def _on_page_title_changed(self, page_title: str) -> None:
        self._on_tab_title_changed(self._web_view, page_title)

    def configure_draft_mode(self) -> None:
        """Show layout-designer controls for creating custom CSV layouts."""
        self._draft_mode = True
        self._draft_bar.setVisible(True)

    def configure_runtime_mode(self, allow_close: bool = True) -> None:
        """Configure clean browser runtime mode (hides draft controls)."""
        self._draft_mode = False
        self._draft_bar.setVisible(False)
        self._allow_close = bool(allow_close)
        self._close_btn.setVisible(self._allow_close)

    def apply_hud_settings(self, settings: HudSettings) -> None:
        """Apply visual opacity and animation settings live."""
        self._hud_settings = settings
        self._glass.set_glass_opacity(settings.glass_opacity)

    def _on_url_changed(self, qurl: QUrl) -> None:
        text = qurl.toString()
        if text:
            self._target_url = text
            if not self._url_edit.hasFocus():
                self._url_edit.setText(text)
            if self.viz_id:
                self.url_navigated.emit(self.viz_id, text)

    def navigate_to(self, url: str) -> None:
        cleaned = (url or "").strip()
        if not cleaned:
            return
        entry = self._active_tab_entry()
        if entry is None:
            entry = self._create_tab(url=cleaned, focus=True)
        else:
            entry.current_url = cleaned
            entry.last_used_at = utc_now_iso()
            entry.web_view.setUrl(QUrl(cleaned))
        self.last_used_at = utc_now_iso()
        self._target_url = cleaned
        self._url_edit.setText(cleaned)
        if self.viz_id:
            self.url_navigated.emit(self.viz_id, cleaned)
        self.tabs_changed.emit(self.browser_id)

    def open_source_tab(
        self,
        url: str,
        *,
        title: str = "",
        source_id: str = "",
        focus: bool = True,
    ) -> dict[str, Any]:
        """Open a source in a dedicated tab, or focus its existing tab if already opened."""
        cleaned = (url or "").strip()
        if not cleaned:
            raise ValueError("URL cannot be empty.")
        norm_target = _norm_tab_url(cleaned)
        clean_src_id = (source_id or "").strip()
        clean_title = (title or "").strip() or urlparse(cleaned).hostname or "Source"
        now = utc_now_iso()

        # 1. Check if this source (by source_id or normalized URL) is already open in a tab of THIS browser
        for idx in range(self._tab_widget.count()):
            w = self._tab_widget.widget(idx)
            entry = self._entry_for_view(w) if isinstance(w, QWebEngineView) else None
            if entry is None:
                continue
            same_id = bool(clean_src_id and entry.source_id and entry.source_id == clean_src_id)
            same_url = bool(
                norm_target
                and (
                    _norm_tab_url(entry.source_url) == norm_target
                    or _norm_tab_url(entry.current_url) == norm_target
                )
            )
            if same_id or same_url:
                entry.last_used_at = now
                self.last_used_at = now
                if focus:
                    self._tab_widget.setCurrentIndex(idx)
                    self._target_url = entry.current_url or entry.source_url
                    self._url_edit.setText(self._target_url)
                if not entry.current_url:
                    entry.current_url = cleaned
                    entry.web_view.setUrl(QUrl(cleaned))
                self.tabs_changed.emit(self.browser_id)
                return {
                    "tab": entry.to_record(
                        self.browser_id,
                        is_active=(idx == self._tab_widget.currentIndex()),
                    ).model_dump(),
                    "reused_tab": True,
                }

        # 2. Reuse initial blank tab slot if no source/URL has been loaded yet
        if self._tab_widget.count() == 1:
            first_w = self._tab_widget.widget(0)
            first_entry = self._entry_for_view(first_w) if isinstance(first_w, QWebEngineView) else None
            if (
                first_entry is not None
                and not first_entry.source_url
                and not first_entry.current_url
                and not first_entry.source_id
            ):
                first_entry.source_id = clean_src_id
                first_entry.source_url = cleaned
                first_entry.current_url = cleaned
                first_entry.title = clean_title
                first_entry.last_used_at = now
                self._tab_widget.setTabText(0, clean_title[:28])
                self._tab_widget.setTabToolTip(0, cleaned)
                first_entry.web_view.setUrl(QUrl(cleaned))
                if focus:
                    self._tab_widget.setCurrentIndex(0)
                    self._target_url = cleaned
                    self._url_edit.setText(cleaned)
                self.last_used_at = now
                if self.viz_id:
                    self.url_navigated.emit(self.viz_id, cleaned)
                self.tabs_changed.emit(self.browser_id)
                return {
                    "tab": first_entry.to_record(
                        self.browser_id,
                        is_active=(0 == self._tab_widget.currentIndex()),
                    ).model_dump(),
                    "reused_tab": False,
                }

        # 3. Open in a brand-new tab inside this same BrowserWindow instance
        new_entry = self._create_tab(
            url=cleaned,
            title=clean_title,
            source_id=clean_src_id,
            source_url=cleaned,
            focus=focus,
        )
        if self.viz_id:
            self.url_navigated.emit(self.viz_id, cleaned)
        return {
            "tab": new_entry.to_record(
                self.browser_id,
                is_active=(self._tab_widget.currentWidget() is new_entry.web_view),
            ).model_dump(),
            "reused_tab": False,
        }

    def get_tab_count(self) -> int:
        return self._tab_widget.count() if hasattr(self, "_tab_widget") else 0

    def get_tab_records(self) -> list[BrowserTabRecord]:
        if not hasattr(self, "_tab_widget"):
            return []
        cur_idx = self._tab_widget.currentIndex()
        out: list[BrowserTabRecord] = []
        for idx in range(self._tab_widget.count()):
            w = self._tab_widget.widget(idx)
            entry = self._entry_for_view(w) if isinstance(w, QWebEngineView) else None
            if entry is not None:
                out.append(entry.to_record(self.browser_id, is_active=(idx == cur_idx)))
        return out

    def focus_tab(self, *, tab_id: str | None = None, index: int | None = None) -> bool:
        if not hasattr(self, "_tab_widget"):
            return False
        if index is not None and 0 <= index < self._tab_widget.count():
            self._tab_widget.setCurrentIndex(index)
            return True
        if tab_id:
            for idx in range(self._tab_widget.count()):
                w = self._tab_widget.widget(idx)
                entry = self._entry_for_view(w) if isinstance(w, QWebEngineView) else None
                if entry is not None and entry.tab_id == tab_id:
                    self._tab_widget.setCurrentIndex(idx)
                    return True
        return False

    def close_tab(self, *, tab_id: str | None = None, index: int | None = None) -> bool:
        if not hasattr(self, "_tab_widget"):
            return False
        target_idx = -1
        if index is not None and 0 <= index < self._tab_widget.count():
            target_idx = index
        elif tab_id:
            for idx in range(self._tab_widget.count()):
                w = self._tab_widget.widget(idx)
                entry = self._entry_for_view(w) if isinstance(w, QWebEngineView) else None
                if entry is not None and entry.tab_id == tab_id:
                    target_idx = idx
                    break
        if target_idx < 0:
            return False

        if self._tab_widget.count() <= 1:
            # Reset single tab to blank instead of leaving BrowserWindow tabless
            w = self._tab_widget.widget(0)
            entry = self._entry_for_view(w) if isinstance(w, QWebEngineView) else None
            if entry is not None:
                entry.source_id = ""
                entry.source_url = ""
                entry.current_url = ""
                entry.title = "New Tab"
                self._tab_widget.setTabText(0, "New Tab")
                self._tab_widget.setTabToolTip(0, "")
                entry.web_view.setUrl(QUrl("about:blank"))
                self._target_url = ""
                self._url_edit.setText("")
                self.tabs_changed.emit(self.browser_id)
            return True

        w = self._tab_widget.widget(target_idx)
        entry = self._entry_for_view(w) if isinstance(w, QWebEngineView) else None
        self._tab_widget.removeTab(target_idx)
        if entry is not None:
            self._tab_entries.pop(id(entry.web_view), None)
            entry.web_view.removeEventFilter(self)
            try:
                entry.web_view.stop()
            except Exception:
                pass
            entry.web_view.setPage(None)
            entry.web_view.deleteLater()
            entry.page.deleteLater()
            entry.web_view.deleteLater()
        self.tabs_changed.emit(self.browser_id)
        return True

    def set_source_context(self, source_label: str = "", origin_viz_id: str | None = None) -> None:
        """Mark why this Browser HUD was navigated (e.g. clicked from a HUD source)."""
        self._source_context = (source_label or "").strip()
        if origin_viz_id:
            self._origin_viz_id = origin_viz_id.strip()
            if not self.originating_hud_id:
                self.originating_hud_id = self._origin_viz_id
        if self._source_context and not self.originating_hud_title:
            self._pane_badge.setText(self._source_context[:14].upper())

    def current_url(self) -> str:
        entry = self._active_tab_entry()
        if entry is not None:
            return entry.current_url or entry.source_url or entry.web_view.url().toString() or self._url_edit.text().strip()
        return self._target_url or self._web_view.url().toString() or self._url_edit.text().strip()

    def page_title(self) -> str:
        return self._page_title_text or self._web_view.title() or self._title_text

    def can_go_back(self) -> bool:
        try:
            return bool(self._web_view.history().canGoBack())
        except Exception:
            return False

    def can_go_forward(self) -> bool:
        try:
            return bool(self._web_view.history().canGoForward())
        except Exception:
            return False

    def go_back(self) -> bool:
        if self.can_go_back():
            self._web_view.back()
            return True
        return False

    def go_forward(self) -> bool:
        if self.can_go_forward():
            self._web_view.forward()
            return True
        return False

    def reload_page(self) -> None:
        self._web_view.reload()

    def extract_page_snapshot(self, max_chars: int = 3500, timeout_ms: int = 1200) -> dict[str, Any]:
        """Extract visible text and top links from the loaded webpage with short TTL caching."""
        from PySide6.QtCore import QEventLoop

        cur_url = self.current_url()
        result: dict[str, Any] = {
            "url": cur_url,
            "title": self.page_title(),
            "text": "",
            "links": [],
        }
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return result

        cache = getattr(self, "_page_snapshot_cache", None)
        if cache is None:
            cache = {}
            self._page_snapshot_cache = cache
        cache_key = (cur_url, int(max_chars))
        cached = cache.get(cache_key)
        now = time.monotonic()
        if cached is not None and (now - cached[0]) < 1.5:
            return dict(cached[1])
        if getattr(self, "_extracting_snapshot", False):
            return result

        self._extracting_snapshot = True
        loop = QEventLoop(self)
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)

        js = (
            "(function(){"
            "var t=(document.body && document.body.innerText)||'';"
            f"t=t.replace(/\\s+/g,' ').trim().slice(0,{int(max_chars)});"
            "var ls=Array.from(document.querySelectorAll('a[href^=\"http\"]')).slice(0,25).map(function(a){"
            "return {title:(a.innerText||'').trim().slice(0,120), url:a.href};"
            "}).filter(function(x){return x.url;});"
            "return {text:t, links:ls};"
            "})()"
        )

        def _done(val: Any) -> None:
            timer.stop()
            if isinstance(val, dict):
                result["text"] = str(val.get("text") or "")
                result["links"] = list(val.get("links") or [])
                cache[cache_key] = (time.monotonic(), dict(result))
                if len(cache) > 16:
                    cache.pop(next(iter(cache)))
            if loop.isRunning():
                loop.quit()

        try:
            self._page.runJavaScript(js, _done)
            timer.start(max(200, int(timeout_ms)))
            loop.exec()
        finally:
            timer.stop()
            self._extracting_snapshot = False
        return result

    def get_snapshot(self, include_content: bool = False) -> dict[str, Any]:
        """Return full live state snapshot of this Browser HUD."""
        g = self.geometry()
        tab_records = self.get_tab_records()
        active_tab = next((t for t in tab_records if t.is_active), None)
        snap: dict[str, Any] = {
            "browser_id": self.browser_id,
            "viz_id": self.viz_id,
            "originating_hud_id": self.originating_hud_id,
            "originating_hud_title": self.originating_hud_title,
            "research_session_id": self.research_session_id,
            "source_ids": [t.source_id for t in tab_records if t.source_id],
            "tab_ids": [t.tab_id for t in tab_records],
            "active_tab_id": active_tab.tab_id if active_tab else "",
            "tab_count": len(tab_records),
            "tabs": [t.model_dump() for t in tab_records],
            "created_at": self.created_at,
            "last_used_at": self.last_used_at,
            "instance_state": self.instance_state,
            "title": self._title_text,
            "page_title": self.page_title(),
            "url": self.current_url(),
            "zoom": float(self._web_view.zoomFactor()),
            "pinned": self.is_frozen(),
            "collapsed": self.is_collapsed,
            "visible": self.isVisible(),
            "minimized": self.isMinimized(),
            "is_loading": self._is_loading,
            "density_state": self._density_state,
            "can_go_back": self.can_go_back(),
            "can_go_forward": self.can_go_forward(),
            "source_context": self._source_context,
            "origin_viz_id": self._origin_viz_id,
            "is_multi_search": (self in self.workspace.primary_browsers) or (self in self.workspace.extra_browsers),
            "geometry": {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()},
        }
        if include_content:
            snap["page_content"] = self.extract_page_snapshot()
        return snap

    def is_frozen(self) -> bool:
        return bool(self._is_frozen)

    def set_frozen(self, frozen: bool) -> None:
        self._is_frozen = bool(frozen)
        self._btn_pin.setChecked(self._is_frozen)
        self.freezer_effect()

    def set_pinned(self, pinned: bool) -> None:
        self.set_frozen(pinned)

    def set_click_through(self, enabled: bool) -> None:
        self.click_through = bool(enabled)
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, self.click_through)
        if self.isVisible():
            self.show()

    def set_zoom(self, factor: float) -> None:
        self._default_zoom = float(factor)
        self._web_view.setZoomFactor(factor)

    def set_density_state(self, state: str, *, manual: bool = False) -> None:
        self._density_state = state
        if state == "maximized" and not self._is_maximized:
            self._toggle_maximize()
        elif state in {"compact", "expanded"} and self._is_maximized:
            self._toggle_maximize()

    def freezer_effect(self) -> None:
        self._is_frozen = self._btn_pin.isChecked()
        self._is_pinned = self._is_frozen or bool(
            getattr(self._hud_settings, "always_on_top_default", False)
        )
        if self._is_frozen:
            self._pane_badge.setStyleSheet(
                "color: #FF9D35; background: rgba(255, 157, 53, 0.14); "
                "border: 1px solid #FF9D35; border-radius: 3px; padding: 1px 6px; "
                "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; letter-spacing: 0.8px;"
            )
        else:
            self._pane_badge.setStyleSheet(
                "color: #00E5FF; background: rgba(0, 229, 255, 0.10); "
                "border: 1px solid #00E5FF; border-radius: 3px; padding: 1px 6px; "
                "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; letter-spacing: 0.8px;"
            )
        if self.isWindow():
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self._is_pinned)
            if self.isVisible():
                self.show()

    def set_collapsed(self, collapsed: bool) -> None:
        if self.is_collapsed == collapsed:
            return
        self.is_collapsed = collapsed
        if collapsed:
            self._expanded_height = self.height()
            self._toolbar.hide()
            self._draft_bar.hide()
            self._tab_widget.hide()
            self.setMinimumHeight(42)
            self.resize(self.width(), 42)
            self._collapse_btn.setText("▸")
        else:
            self._toolbar.show()
            if self._draft_mode:
                self._draft_bar.show()
            self._tab_widget.show()
            self.setMinimumHeight(200)
            self.resize(self.width(), max(240, self._expanded_height or 440))
            self._collapse_btn.setText("▾")

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self.is_collapsed)

    def _toggle_maximize(self) -> None:
        if self._is_maximized:
            self.showNormal()
            self._is_maximized = False
            self._btn_max.setText("⤢")
        else:
            self.showMaximized()
            self._is_maximized = True
            self._btn_max.setText("⤡")

    def fulldisplay(self) -> None:
        if self.fullscreen:
            self.showNormal()
            self.fullscreen = False
        else:
            self.showFullScreen()
            self.fullscreen = True

    def _cycle_glass_opacity(self) -> None:
        presets = (0.38, 0.58, 0.78, 0.94)
        cur = float(self._hud_settings.glass_opacity)
        nxt = next((p for p in presets if p > cur + 0.04), presets[0])
        self._hud_settings = self._hud_settings.model_copy(update={"glass_opacity": nxt})
        self._glass.set_glass_opacity(nxt)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._hiding_animated = False
        self._fade_action = None
        if not self._is_closed:
            self.instance_state = "active"
            self.state_changed.emit(self.browser_id, "active")
        if (
            self._hud_settings.animations_enabled
            and not self._hud_settings.low_gpu_mode
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and self.isWindow()
        ):
            self.setWindowOpacity(0.0)
            self._fade_anim.stop()
            self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._fade_anim.setDuration(240)
            self._fade_anim.setStartValue(0.0)
            self._fade_anim.setEndValue(0.98)
            self._fade_anim.start()
            self._glass.trigger_scan(850)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if not self._is_closed:
            self.instance_state = "hidden"
            self.state_changed.emit(self.browser_id, "hidden")

    def animated_show(self) -> None:
        self._hiding_animated = False
        self._fade_action = None
        self.show()

    def animated_hide(self) -> None:
        if not self.isVisible():
            return
        if (
            self._hiding_animated
            or not self._hud_settings.animations_enabled
            or self._hud_settings.low_gpu_mode
            or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
            or not self.isWindow()
        ):
            self.hide()
            return
        self._hiding_animated = True
        self._fade_action = "hide"
        self._fade_anim.stop()
        self._fade_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade_anim.setDuration(200)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _animated_close(self) -> None:
        if not self._allow_close:
            return
        if (
            self._closing_animated
            or not self._hud_settings.animations_enabled
            or self._hud_settings.low_gpu_mode
            or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
            or not self.isWindow()
        ):
            self.close()
            return
        self._closing_animated = True
        self._fade_action = "close"
        self._fade_anim.stop()
        self._fade_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade_anim.setDuration(180)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        action = self._fade_action
        self._fade_action = None
        if action == "hide":
            self._hiding_animated = False
            self.hide()
        elif action == "close":
            self.close()

    def _set_win32_topmost(self, topmost: bool) -> None:
        if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen" and self.isWindow() and self.isVisible():
            try:
                hwnd = int(self.winId())
                hwnd_after = -1 if topmost else -2  # HWND_TOPMOST vs HWND_NOTOPMOST
                ctypes.windll.user32.SetWindowPos(hwnd, hwnd_after, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            except Exception:
                pass

    def _show_hover_controls(self) -> None:
        self._hover_hide_timer.stop()
        self._glass.set_hovered(True)
        self._apply_top_bar_style(hovered=True)
        if self.isWindow() and not self.click_through:
            self._is_hover_topmost = True
            self._set_win32_topmost(True)
            self.raise_()
            self.workspace.keep_commander_on_top()

    def _hide_hover_controls(self) -> None:
        if (
            self._drag_offset is not None
            or self._resize_edges
            or self._context_menu_open
            or self._url_edit.hasFocus()
        ):
            return
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
                return
            if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
                return
        self._glass.set_hovered(False)
        self._apply_top_bar_style(hovered=False)
        if self._is_hover_topmost:
            self._is_hover_topmost = False
            if not self._is_pinned:
                self._set_win32_topmost(False)
            self.workspace.keep_commander_on_top()

    def enterEvent(self, event) -> None:
        self._show_hover_controls()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_hide_timer.start(260)
        super().leaveEvent(event)

    def eventFilter(self, watched, event) -> bool:
        is_web_tab = isinstance(watched, QWebEngineView) or (
            watched is not None and isinstance(watched.parent(), QWebEngineView)
        )
        if watched is not None and (
            is_web_tab
            or watched in (self._top_bar, self._drag_grip, self._toolbar, self._tab_widget, self._url_edit)
        ):
            if event.type() == QEvent.Type.ChildAdded and isinstance(watched, QWebEngineView):
                child = event.child()
                if child is not None:
                    child.installEventFilter(self)
            elif event.type() in (QEvent.Type.Enter, QEvent.Type.HoverEnter, QEvent.Type.MouseMove):
                self._show_hover_controls()
            elif event.type() == QEvent.Type.Leave:
                self._hover_hide_timer.start(240)
            if watched in (self._top_bar, self._drag_grip):
                if event.type() == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton and self.isWindow():
                    self._toggle_maximize()
                    return True
                if event.type() == QEvent.Type.Wheel:
                    delta = event.angleDelta().y()
                    if delta != 0:
                        cur = float(self._hud_settings.glass_opacity)
                        nxt = round(max(0.20, min(1.0, cur + (0.06 if delta > 0 else -0.06))), 2)
                        self._hud_settings = self._hud_settings.model_copy(update={"glass_opacity": nxt})
                        self._glass.set_glass_opacity(nxt)
                        return True
                if event.type() == QEvent.Type.ContextMenu:
                    self._show_header_context_menu(event.globalPos())
                    return True
                if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton and self.isWindow():
                    handle = self.windowHandle()
                    if handle is not None and handle.startSystemMove():
                        return True
                    self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    return True
                if event.type() == QEvent.Type.MouseMove and self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                    self.move(event.globalPosition().toPoint() - self._drag_offset)
                    return True
                if event.type() == QEvent.Type.MouseButtonRelease:
                    self._drag_offset = None
        return super().eventFilter(watched, event)

    def _show_header_context_menu(self, global_pos: QPoint) -> None:
        self._context_menu_open = True
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #071622; color: #E8FCFF; border: 1px solid #00E5FF; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
            "QMenu::item { padding: 5px 14px; }"
            "QMenu::item:selected { background: #0B1E2E; color: #00FFD1; }"
        )
        menu.addAction("↻ Reload Page", self._web_view.reload)
        menu.addAction("⧉ Copy Current URL", self._copy_url)
        menu.addAction("◐ Cycle Glass Opacity", self._cycle_glass_opacity)
        menu.addAction(
            f"{'✓ ' if self._is_pinned else ''}Pin / Always on Top",
            lambda: self.set_frozen(not self._is_pinned),
        )
        menu.addAction("▾ Collapse / Expand", self.toggle_collapsed)
        menu.addAction("⤢ Maximize / Restore", self._toggle_maximize)
        menu.addAction("Open in Default Browser", self.opener)
        menu.addAction("Save HTML Snapshot...", self.save_html)
        if self._allow_close:
            menu.addSeparator()
            menu.addAction("× Dismiss Web HUD", self._animated_close)
        try:
            menu.exec(global_pos)
        finally:
            self._context_menu_open = False

    def _copy_url(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.current_url() or self._url_edit.text().strip())

    def _hit_test_edges(self, pos: QPoint) -> Qt.Edge:
        if self._is_maximized or self.fullscreen or not self.isWindow():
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
        if edges in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.Edge.LeftEdge | Qt.Edge.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isWindow():
            pos = event.position().toPoint()
            edges = self._hit_test_edges(pos)
            if edges:
                handle = self.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    event.accept()
                    return
                self._resize_edges = edges
                self._resize_start_geo = self.geometry()
                self._resize_start_pos = event.globalPosition().toPoint()
                event.accept()
                return
            if pos.y() <= 34 or (event.modifiers() & Qt.KeyboardModifier.AltModifier):
                handle = self.windowHandle()
                if handle is not None and handle.startSystemMove():
                    event.accept()
                    return
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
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

    def save_html(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save HTML Page", "", "HTML Files (*.html);;All Files (*)"
        )
        if file_path:
            self._page.toHtml(lambda html: self.handle_html_save(html, file_path))

    @staticmethod
    def handle_html_save(html_content: str, file_path: str) -> None:
        with open(file_path, "w", encoding="utf-8") as file:
            file.write(html_content)

    def opener(self) -> None:
        url = self.current_url()
        if url:
            webbrowser.open_new_tab(url)

    def final_setup(self) -> None:
        for inst in list(self.workspace.designer_drafts):
            inst.close()
        self.workspace.designer_drafts.clear()

    def creator(self) -> None:
        if self.workspace.console_window is not None:
            self.workspace.console_window.create_layout_instance()
        elif self.workspace.intro_window is not None:
            self.workspace.intro_window.instance_maker()

    def navigate(self) -> None:
        target = resolve_address_input(self._url_edit.text())
        if target:
            self.navigate_to(target)

    def add_data(self) -> None:
        geometry = self.geometry()
        geo_str = f"{geometry.x()},{geometry.y()},{geometry.width()},{geometry.height()}"
        name_txt = self._name_edit.text().strip() or self.windowTitle()
        url_txt = self._url_edit.text().strip()

        if self.workspace.console_window is not None:
            self.workspace.console_window.append_layout_row(name_txt, url_txt, geo_str)
            self._btn_add.setVisible(False)
            self._btn_finish_draft.setVisible(True)
            return

        intro = self.workspace.intro_window
        if intro is not None:
            from PySide6.QtWidgets import QTableWidgetItem

            row_count = intro.form_intro.tableWidget.rowCount()
            intro.form_intro.tableWidget.setRowCount(row_count + 1)
            intro.form_intro.tableWidget.setItem(row_count, 0, QTableWidgetItem(name_txt))
            intro.form_intro.tableWidget.setItem(row_count, 1, QTableWidgetItem(url_txt))
            intro.form_intro.tableWidget.setItem(row_count, 2, QTableWidgetItem(geo_str))
            self._btn_add.setVisible(False)
            self._btn_finish_draft.setVisible(True)

    def closeEvent(self, event) -> None:
        self._is_closed = True
        self.instance_state = "closed"
        self.state_changed.emit(self.browser_id, "closed")
        self._hover_hide_timer.stop()
        if hasattr(self, "_glass") and hasattr(self._glass, "_anim_timer"):
            self._glass._anim_timer.stop()
        self._fade_anim.stop()
        if self in self.workspace.primary_browsers:
            self.workspace.primary_browsers.remove(self)
        if self in self.workspace.extra_browsers:
            self.workspace.extra_browsers.remove(self)
        if self.viz_id:
            self.closed_with_id.emit(self.viz_id)
        self._top_bar.removeEventFilter(self)
        self._drag_grip.removeEventFilter(self)
        for entry in list(self._tab_entries.values()):
            entry.web_view.removeEventFilter(self)
            try:
                entry.web_view.stop()
            except Exception:
                pass
            entry.web_view.setPage(None)
            entry.web_view.deleteLater()
            entry.page.deleteLater()
        self._tab_entries.clear()
        super().closeEvent(event)
