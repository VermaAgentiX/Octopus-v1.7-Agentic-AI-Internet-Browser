"""J.A.R.V.I.S. Holographic HUD BrowserWindow for Multi-Search & Agent Web Projections."""

from __future__ import annotations

import os
import webbrowser
from types import SimpleNamespace
from typing import TYPE_CHECKING, Optional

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
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from octopus.config import IMAGES_DIR
from octopus.core.models import HudSettings
from octopus.viz.viz_window import _HoloGlassCanvas

if TYPE_CHECKING:
    from octopus.core.workspace_manager import WorkspaceManager


class _CleanWebPage(QWebEnginePage):
    """WebEnginePage with suppressed noisy JS console spam and clean dark background."""

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceId) -> None:
        return


class BrowserWindow(QMainWindow):
    """Frameless translucent J.A.R.V.I.S. Web HUD supporting multi-search, show_webpage, and layout drafting."""

    closed_with_id = Signal(str)

    _RESIZE_MARGIN = 8

    def __init__(
        self,
        workspace: WorkspaceManager,
        viz_id: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.workspace = workspace
        self.viz_id = viz_id
        self.fullscreen = False
        self._is_maximized = False
        self.is_collapsed = False
        self._expanded_height: int | None = None
        self._draft_mode = False
        self._allow_close = True
        self._is_pinned = bool(getattr(workspace.hud_settings, "always_on_top_default", False))
        self.click_through = False
        self._hud_settings: HudSettings = getattr(workspace, "hud_settings", HudSettings())
        self._density_state = "compact"

        self._closing_animated = False
        self._hiding_animated = False
        self._fade_action: Optional[str] = None
        self._drag_offset: QPoint | None = None
        self._resize_edges = Qt.Edge(0)
        self._resize_start_geo: QRect | None = None
        self._resize_start_pos: QPoint | None = None
        self._context_menu_open = False
        self._title_text = "WEB HUD"

        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setMinimumSize(280, 200)
        self.resize(720, 440)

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
        self._btn_pin.setChecked(self._is_pinned)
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
        self._url_edit.setPlaceholderText("Enter URL or {query} template...")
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

        # 4. WebEngineView inside holographic frame
        self._web_view = QWebEngineView(self._glass)
        self._page = _CleanWebPage(QWebEngineProfile.defaultProfile(), self._web_view)
        self._page.setBackgroundColor(QColor("#061019"))
        self._web_view.setPage(self._page)
        self._web_view.setZoomFactor(0.85)
        self._web_view.urlChanged.connect(self._on_url_changed)
        self._web_view.titleChanged.connect(self._on_page_title_changed)

        profile = self._page.profile()
        profile.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        settings = profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)

        self._btn_back.clicked.connect(self._web_view.back)
        self._btn_fwd.clicked.connect(self._web_view.forward)
        self._btn_reload.clicked.connect(self._web_view.reload)

        root.addWidget(self._web_view, 1)
        self.setCentralWidget(self._glass)

        self._web_view.installEventFilter(self)
        self._top_bar.installEventFilter(self)
        self._drag_grip.installEventFilter(self)

        self.form_designer = SimpleNamespace(
            webEngineView_5=self._web_view,
            lineEdit=self._url_edit,
            lineEdit_1=self._name_edit,
            checkBox_freeze=self._btn_pin,
            widget_toolbar=self._toolbar,
        )

    def _apply_top_bar_style(self, *, hovered: bool) -> None:
        bg = "rgba(4, 24, 38, 0.90)" if hovered else "rgba(3, 18, 28, 0.68)"
        self._top_bar.setStyleSheet(f"background-color: {bg}; border-radius: 4px;")

    def setWindowTitle(self, title: str) -> None:
        super().setWindowTitle(title)
        clean = (title or "WEBPAGE").strip()
        self._title_text = clean
        if len(clean) <= 12:
            badge = clean.upper()
        else:
            badge = "WEB HUD"
        self._pane_badge.setText(badge)
        if hasattr(self, "_drag_grip"):
            self._drag_grip.setText(clean)

    def _on_page_title_changed(self, page_title: str) -> None:
        cleaned = (page_title or "").strip()
        if cleaned and hasattr(self, "_drag_grip"):
            if self._title_text and self._title_text.lower() not in cleaned.lower():
                self._drag_grip.setText(f"{self._title_text} — {cleaned[:48]}")
            else:
                self._drag_grip.setText(cleaned[:60])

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
        if text and not self._url_edit.hasFocus():
            self._url_edit.setText(text)

    def navigate_to(self, url: str) -> None:
        self._web_view.setUrl(QUrl(url))
        self._url_edit.setText(url)

    def current_url(self) -> str:
        return self._web_view.url().toString()

    def is_frozen(self) -> bool:
        return self._btn_pin.isChecked()

    def set_frozen(self, frozen: bool) -> None:
        self._btn_pin.setChecked(bool(frozen))
        self.freezer_effect()

    def set_pinned(self, pinned: bool) -> None:
        self.set_frozen(pinned)

    def set_click_through(self, enabled: bool) -> None:
        self.click_through = bool(enabled)
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, self.click_through)
        if self.isVisible():
            self.show()

    def set_zoom(self, factor: float) -> None:
        self._web_view.setZoomFactor(factor)

    def set_density_state(self, state: str, *, manual: bool = False) -> None:
        self._density_state = state
        if state == "maximized" and not self._is_maximized:
            self._toggle_maximize()
        elif state in {"compact", "expanded"} and self._is_maximized:
            self._toggle_maximize()

    def freezer_effect(self) -> None:
        self._is_pinned = self._btn_pin.isChecked()
        if self._is_pinned:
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
            self._web_view.hide()
            self.setMinimumHeight(42)
            self.resize(self.width(), 42)
            self._collapse_btn.setText("▸")
        else:
            self._toolbar.show()
            if self._draft_mode:
                self._draft_bar.show()
            self._web_view.show()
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

    def _show_hover_controls(self) -> None:
        self._hover_hide_timer.stop()
        self._glass.set_hovered(True)
        self._apply_top_bar_style(hovered=True)

    def _hide_hover_controls(self) -> None:
        if self._drag_offset is not None or self._resize_edges or self._context_menu_open:
            return
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
                return
        self._glass.set_hovered(False)
        self._apply_top_bar_style(hovered=False)

    def enterEvent(self, event) -> None:
        self._show_hover_controls()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_hide_timer.start(260)
        super().leaveEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched is not None and watched in (self._web_view, self._top_bar, self._drag_grip):
            if event.type() in (QEvent.Type.Enter, QEvent.Type.HoverEnter):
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
        text = self._url_edit.text().strip()
        if text:
            if "://" not in text:
                text = "https://" + text
            self._web_view.setUrl(QUrl(text))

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
        self._web_view.removeEventFilter(self)
        self._top_bar.removeEventFilter(self)
        self._drag_grip.removeEventFilter(self)
        super().closeEvent(event)
