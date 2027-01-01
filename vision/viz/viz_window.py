"""Chromeless translucent J.A.R.V.I.S. holographic projection window for Qt WebEngine."""

from __future__ import annotations

import json
import math
import os
import webbrowser
from typing import Any, Callable
from urllib.parse import quote

from PySide6.QtCore import QEasingCurve, QElapsedTimer, QEvent, QMetaMethod, QPoint, QPropertyAnimation, QRect, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QIcon, QKeySequence, QLinearGradient, QMouseEvent, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from vision.config import IMAGES_DIR
from vision.core.layout_engine import LayoutEngine
from vision.core.models import DensityState, HudSettings, PatchMode, VizType
from vision.viz.channel_adapter import VizChannelAdapter
from vision.visual.widgets.image_gallery import ImageGalleryWidget

_SHARED_VIZ_PROFILE: QWebEngineProfile | None = None


def _get_shared_viz_profile() -> QWebEngineProfile:
    """Reuse one hardened off-the-record QWebEngineProfile with in-memory static asset caching."""
    global _SHARED_VIZ_PROFILE
    if _SHARED_VIZ_PROFILE is None:
        _SHARED_VIZ_PROFILE = QWebEngineProfile(QApplication.instance())
        _SHARED_VIZ_PROFILE.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        _SHARED_VIZ_PROFILE.setHttpCacheMaximumSize(32 * 1024 * 1024)
        settings = _SHARED_VIZ_PROFILE.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, False)
    return _SHARED_VIZ_PROFILE


class _ExternalPopupBridgePage(QWebEnginePage):
    """Intercepts target=_blank link opens and routes them to the Browser HUD signal."""

    def __init__(self, profile: QWebEngineProfile, on_url: Callable[[str], None], parent=None) -> None:
        super().__init__(profile, parent)
        self._on_url = on_url

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        url_str = url.toString()
        if url.scheme().lower() in {"http", "https"} and url_str:
            self._on_url(url_str)
        self.deleteLater()
        return False


class _VizWebPage(QWebEnginePage):
    """Redirects external link clicks to VISION's Browser HUD so HUD projection stays intact."""

    external_url_requested = Signal(str)

    def __init__(self, profile: QWebEngineProfile, web_base_url: str, parent=None) -> None:
        super().__init__(profile, parent)
        self._web_base_url = web_base_url.rstrip("/")
        self._popup_pages: list[_ExternalPopupBridgePage] = []

    def createWindow(self, win_type):
        page = _ExternalPopupBridgePage(
            self.profile(),
            lambda u: self.external_url_requested.emit(u),
            self,
        )
        self._popup_pages = self._popup_pages[-4:] + [page]
        return page

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        url_str = url.toString()
        if url_str.startswith(self._web_base_url) or url_str == "about:blank":
            return True
        if url.scheme().lower() in {"http", "https"}:
            self.external_url_requested.emit(url_str)
            return False
        return False

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceId) -> None:
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            print(f"[VisionViz JS Error] {sourceId}:{lineNumber}: {message}")


class _HoloGlassCanvas(QWidget):
    """Draws subtle translucent cyan glass + corner ticks (or completely clear frame for circular HUDs)."""

    def __init__(
        self,
        is_circular: bool = False,
        viz_type: str = "information",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._is_circular = is_circular
        self._viz_type = viz_type
        self._glass_alpha = 133  # ~0.58 opacity so HUD stays crisp over bright backgrounds
        self._hovered = False
        self._hover_blend = 0.0
        self._scan_pos: Optional[float] = None
        self._scan_duration_ms = 320
        self._scan_elapsed = QElapsedTimer()
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._advance_fx)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def trigger_scan(self, duration_ms: int = 900) -> None:
        """Sweep a wide, softly faded holographic laser scanline top-to-bottom."""
        if self._is_circular or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        self._scan_duration_ms = max(250, int(duration_ms))
        self._scan_pos = 0.0
        self._scan_elapsed.restart()
        if not self._anim_timer.isActive():
            self._anim_timer.start(16)
        self.update()

    def _advance_fx(self) -> None:
        active = False
        if self._scan_pos is not None:
            raw = min(1.0, self._scan_elapsed.elapsed() / float(self._scan_duration_ms))
            # Smooth sine ease-in-out
            self._scan_pos = 0.5 - 0.5 * math.cos(math.pi * raw)
            if raw >= 1.0:
                self._scan_pos = None
            else:
                active = True

        target_hover = 1.0 if self._hovered else 0.0
        if abs(target_hover - self._hover_blend) > 0.02:
            self._hover_blend += (target_hover - self._hover_blend) * 0.24
            active = True
        else:
            self._hover_blend = target_hover

        if not active:
            self._anim_timer.stop()
        self.update()

    def set_glass_opacity(self, opacity: float) -> None:
        clamped = max(0.15, min(1.0, float(opacity)))
        self._glass_alpha = int(clamped * 230)
        self.update()

    def set_hovered(self, hovered: bool) -> None:
        if self._hovered != hovered:
            self._hovered = hovered
            if hovered:
                self.trigger_scan(650)
            elif not self._anim_timer.isActive() and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
                self._anim_timer.start(16)
            self.update()

    def paintEvent(self, event) -> None:
        if self._is_circular:
            # Circular scanners render pure SVG rings with zero rectangular window chrome
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = self.rect().adjusted(2, 2, -2, -2)

        # Smoothly interpolated glass backing (0.85 opacity on hover, resting alpha otherwise)
        hover_alpha = int(round(0.85 * 255))
        blend = 1.0 if (self._hovered and os.environ.get("QT_QPA_PLATFORM") == "offscreen") else self._hover_blend
        active_alpha = int(round(self._glass_alpha + (hover_alpha - self._glass_alpha) * blend))
        border_alpha = int(round(105 + (185 - 105) * blend))

        vt = self._viz_type
        x1, y1, x2, y2 = outer.left(), outer.top(), outer.right(), outer.bottom()

        # Distinct architectural silhouette & color signature per HUD type
        if vt in ("information", "research"):
            # Chamfered Stark / Intelligence Dossier (45-deg cut corners at top-left & bottom-right)
            ch = 16
            path = QPainterPath()
            path.moveTo(x1 + ch, y1)
            path.lineTo(x2, y1)
            path.lineTo(x2, y2 - ch)
            path.lineTo(x2 - ch, y2)
            path.lineTo(x1, y2)
            path.lineTo(x1, y1 + ch)
            path.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(3, 20, 32, active_alpha))
            painter.drawPath(path)
            accent = QColor(0, 229, 255, border_alpha) if vt == "information" else QColor(0, 255, 209, border_alpha)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(accent, 1.25))
            painter.drawPath(path)
            # Highlighted chamfer bevels + subtle classification notches for research
            painter.setPen(QPen(QColor("#FF9D35") if vt == "research" else QColor("#00FFD1"), 2.2))
            painter.drawLine(x1, y1 + ch, x1 + ch, y1)
            painter.drawLine(x2 - ch, y2, x2, y2 - ch)
            if vt == "research":
                painter.setPen(QPen(QColor(255, 157, 53, 155), 1.4))
                for ny in range(y1 + 48, min(y2 - 28, y1 + 140), 16):
                    painter.drawLine(x2 - 5, ny, x2, ny)
        elif vt == "diagram":
            # Schematic Blueprint Frame with faint 32px coordinate grid & dashed mint perimeter
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(2, 17, 26, active_alpha))
            painter.drawRoundedRect(outer, 4, 4)
            painter.setPen(QPen(QColor(0, 229, 255, 18), 1.0))
            for gx in range(x1 + 32, x2, 32):
                painter.drawLine(gx, y1 + 4, gx, y2 - 4)
            for gy in range(y1 + 32, y2, 32):
                painter.drawLine(x1 + 4, gy, x2 - 4, gy)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 255, 209, border_alpha), 1.15, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(outer, 4, 4)
        elif vt == "knowledge_graph":
            # Neural Constellation Frame with dotted coordinate lattice & cyan/violet corner pips
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(3, 16, 28, active_alpha))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setPen(QPen(QColor(124, 140, 255, 42), 1.5))
            for gx in range(x1 + 28, x2 - 14, 28):
                for gy in range(y1 + 44, y2 - 14, 28):
                    painter.drawPoint(gx, gy)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 229, 255, border_alpha), 1.15))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setPen(QPen(QColor(124, 140, 255, 185), 1.6))
            painter.drawRect(x1 + 5, y2 - 9, 4, 4)
            painter.drawRect(x2 - 9, y1 + 5, 4, 4)
        elif vt == "chart":
            # Tactical Telemetry Scope with top & left graduated scale ticks
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(4, 18, 28, active_alpha))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 157, 53, border_alpha), 1.2))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setPen(QPen(QColor(0, 229, 255, 105), 1.0))
            for tx in range(x1 + 18, x2 - 12, 18):
                painter.drawLine(tx, y1, tx, y1 + (6 if (tx - x1) % 36 == 0 else 3))
            for ty in range(y1 + 40, y2 - 12, 18):
                painter.drawLine(x1, ty, x1 + (6 if (ty - y1) % 36 == 0 else 3), ty)
        elif vt == "dashboard":
            # Command Matrix Frame with double-bracketed tactical corners & top status pips
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(3, 19, 31, active_alpha))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 229, 255, border_alpha), 1.2))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setPen(QPen(QColor(255, 157, 53, 150), 1.1))
            painter.drawRoundedRect(outer.adjusted(3, 3, -3, -3), 4, 4)
        elif vt == "comparison":
            # Split Duel Matrix (opposing cyan left & amber right edge glow + center VS axis reticle)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(4, 19, 30, active_alpha))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setPen(QPen(QColor(0, 229, 255, 200), 2.4))
            painter.drawLine(x1, y1 + 8, x1, y2 - 8)
            painter.setPen(QPen(QColor(255, 157, 53, 200), 2.4))
            painter.drawLine(x2, y1 + 8, x2, y2 - 8)
            painter.setPen(QPen(QColor(0, 229, 255, border_alpha), 1.0))
            painter.drawLine(x1 + 4, y1, x2 - 4, y1)
            painter.drawLine(x1 + 4, y2, x2 - 4, y2)
            mx = (x1 + x2) // 2
            painter.setPen(QPen(QColor(0, 255, 209, 170), 1.6))
            painter.drawLine(mx, y1, mx, y1 + 7)
            painter.drawLine(mx, y2 - 7, mx, y2)
        elif vt == "timeline":
            # Chrono-Rail Frame (top & bottom horizontal track rails with chrono ticks)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(3, 18, 28, active_alpha))
            painter.drawRoundedRect(outer, 8, 8)
            painter.setPen(QPen(QColor(0, 255, 209, 185), 2.0))
            painter.drawLine(x1 + 14, y1 + 1, x2 - 14, y1 + 1)
            painter.drawLine(x1 + 14, y2 - 1, x2 - 14, y2 - 1)
            painter.setPen(QPen(QColor(255, 157, 53, 130), 1.2))
            for tx in range(x1 + 36, x2 - 24, 48):
                painter.drawLine(tx, y2 - 5, tx, y2 - 1)
        elif vt == "image_gallery":
            # Optical Recon Viewfinder Frame with mid-edge focal crosshairs
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(3, 18, 28, active_alpha))
            painter.drawRoundedRect(outer, 5, 5)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 255, 209, border_alpha), 1.1))
            painter.drawRoundedRect(outer, 5, 5)
            mx, my = (x1 + x2) // 2, (y1 + y2) // 2
            painter.setPen(QPen(QColor(0, 229, 255, 155), 1.4))
            painter.drawLine(mx - 8, y2, mx + 8, y2)
            painter.drawLine(x1, my - 8, x1, my + 8)
            painter.drawLine(x2, my - 8, x2, my + 8)
        elif vt == "webpage":
            # Holographic Web Visor Frame (chamfered top-right & bottom-left + optical corner reticles)
            ch = 14
            path = QPainterPath()
            path.moveTo(x1, y1)
            path.lineTo(x2 - ch, y1)
            path.lineTo(x2, y1 + ch)
            path.lineTo(x2, y2)
            path.lineTo(x1 + ch, y2)
            path.lineTo(x1, y2 - ch)
            path.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(3, 18, 30, active_alpha))
            painter.drawPath(path)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 229, 255, border_alpha), 1.25))
            painter.drawPath(path)
            painter.setPen(QPen(QColor("#00FFD1"), 2.2))
            painter.drawLine(x2 - ch, y1, x2, y1 + ch)
            painter.drawLine(x1, y2 - ch, x1 + ch, y2)
        else:
            # Default / Code / Custom HUD holographic frame
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(3, 20, 30, active_alpha))
            painter.drawRoundedRect(outer, 6, 6)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 255, 145, border_alpha) if vt == "code" else QColor(0, 229, 255, border_alpha), 1.1))
            painter.drawRoundedRect(outer, 6, 6)
            if vt == "code":
                painter.setPen(QPen(QColor("#00FF91"), 2.6))
                painter.drawLine(x1 + 1, y1 + 10, x1 + 1, y2 - 10)

        # Subtle header-content separation hairline beneath top bar
        if self.height() > 64:
            painter.setPen(QPen(QColor(0, 229, 255, 52 if not self._hovered else 95), 1.0))
            painter.drawLine(x1 + 10, y1 + 35, x2 - 10, y1 + 35)

        # Corner reticles (accented on hover)
        c = 12
        painter.setPen(QPen(QColor(0, 255, 209, 210 if self._hovered else 150), 1.6))
        if vt not in ("information", "research", "webpage"):
            painter.drawLine(x1, y1, x1 + c, y1)
            painter.drawLine(x1, y1, x1, y1 + c)
            painter.drawLine(x2, y2, x2 - c, y2)
            painter.drawLine(x2, y2, x2, y2 - c)
        if vt != "webpage":
            painter.drawLine(x1, y2, x1 + c, y2)
            painter.drawLine(x1, y2, x1, y2 - c)
            painter.setPen(QPen(QColor(255, 157, 53, 200 if self._hovered else 140), 1.6))
            painter.drawLine(x2, y1, x2 - c, y1)
            painter.drawLine(x2, y1, x2, y1 + c)
        else:
            painter.drawLine(x1, y1, x1 + c, y1)
            painter.drawLine(x1, y1, x1, y1 + c)
            painter.drawLine(x2, y2, x2 - c, y2)
            painter.drawLine(x2, y2, x2, y2 - c)

        # Subtle bottom-right resize grip hint on hover
        if self._hovered:
            painter.setPen(QPen(QColor(0, 229, 255, 150), 1.2))
            painter.drawLine(x2 - 9, y2 - 3, x2 - 3, y2 - 9)
            painter.drawLine(x2 - 5, y2 - 3, x2 - 3, y2 - 5)

        # Soft, wide, lightly faded holographic laser scan-beam sweep
        if self._scan_pos is not None:
            sy = outer.top() + int(outer.height() * self._scan_pos)
            band_top = max(outer.top(), sy - 58)
            band_bot = min(outer.bottom(), sy + 58)
            beam = QLinearGradient(0, band_top, 0, band_bot)
            beam.setColorAt(0.0, QColor(0, 229, 255, 0))
            beam.setColorAt(0.35, QColor(0, 229, 255, 22))
            beam.setColorAt(0.5, QColor(0, 255, 209, 46))
            beam.setColorAt(0.65, QColor(0, 229, 255, 22))
            beam.setColorAt(1.0, QColor(0, 229, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(beam)
            painter.drawRect(outer.left(), band_top, outer.width(), max(2, band_bot - band_top))


class VisualizationWindow(QMainWindow):
    """Chromeless translucent floating J.A.R.V.I.S. holographic projection."""

    closed_with_id = Signal(str)
    ui_event_received = Signal(str, dict)

    _RESIZE_MARGIN = 8

    def __init__(
        self,
        viz_id: str,
        viz_type: VizType,
        title: str,
        web_base_url: str,
        initial_payload: dict[str, Any],
        visual_engine: Any = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.viz_id = viz_id
        self.viz_type = viz_type
        self._title = title
        self._web_base_url = web_base_url.rstrip("/")
        self._visual_engine = visual_engine
        self._visual_gallery: ImageGalleryWidget | None = None
        self._version = 1
        self._is_ready = False
        self._is_fullscreen = False
        self._is_maximized = False
        self.is_collapsed = False
        self._expanded_height: int | None = None
        self._is_pinned = bool(initial_payload.get("pinned", True))
        self.click_through = bool(initial_payload.get("click_through", False))
        self.research_session_id = str(
            initial_payload.get("research_session_id") or initial_payload.get("session_id") or "default"
        ).strip() or "default"
        self._hud_settings = HudSettings()
        self._closing_animated = False
        self._hiding_animated = False
        self._fade_action: Optional[str] = None

        self._drag_offset: QPoint | None = None
        self._resize_edges = Qt.Edge(0)
        self._resize_start_geo: QRect | None = None
        self._resize_start_pos: QPoint | None = None
        self._base_geo: QRect | None = None
        self._is_hover_expanded: bool = False
        self._is_hover_animating: bool = False
        self._context_menu_open: bool = False
        self._density_state: DensityState = "compact"
        self._peer_rects_provider: Any = None
        self._open_url_handler: Any = None
        self._geo_anim: QPropertyAnimation | None = None

        self._pending_dispatches: list[dict[str, Any]] = [
            {
                "viz_id": self.viz_id,
                "viz_type": self.viz_type,
                "version": 1,
                "mode": "replace",
                "title": self._title,
                "payload": initial_payload,
            }
        ]

        self.setWindowTitle(f"{title} [{viz_id}]")
        icon_path = IMAGES_DIR / "Designer 128.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumSize(240, 160)

        flags = Qt.WindowType.FramelessWindowHint
        if self._is_pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)

        self._geo_anim = QPropertyAnimation(self, b"geometry", self)
        self._geo_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._geo_anim.setDuration(200)
        self._geo_anim.finished.connect(lambda: setattr(self, "_is_hover_animating", False))

        self._hover_hide_timer = QTimer(self)
        self._hover_hide_timer.setSingleShot(True)
        self._hover_hide_timer.timeout.connect(self._hide_hover_controls)

        self._auto_close_timer = QTimer(self)
        self._auto_close_timer.setSingleShot(True)
        self._auto_close_timer.timeout.connect(self._animated_close)

        self._latest_payload: dict[str, Any] = dict(initial_payload)

        self._build_ui()
        self._load_shell()
        self._schedule_auto_close(initial_payload)

        QShortcut(QKeySequence("Ctrl+W"), self, activated=self._animated_close)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_collapsed)

    def _schedule_auto_close(self, payload: dict[str, Any]) -> None:
        raw_ms = payload.get("auto_close_ms")
        if raw_ms is None:
            return
        try:
            ms = int(raw_ms)
        except (TypeError, ValueError):
            return
        if ms > 0:
            self._auto_close_timer.start(ms)

    @staticmethod
    def _accent_for_type(viz_type: str) -> str:
        accents = {
            "information": "#00E5FF",
            "research": "#00FFD1",
            "chart": "#FF9D35",
            "dashboard": "#FF9D35",
            "diagram": "#00FFD1",
            "knowledge_graph": "#7C8CFF",
            "comparison": "#00E5FF",
            "timeline": "#00FFD1",
            "code": "#00FF91",
            "image_gallery": "#00FFD1",
            "custom_hud": "#00E5FF",
            "webpage": "#00E5FF",
            "circular_scanner": "#00FFD1",
        }
        return accents.get(str(viz_type), "#00E5FF")

    def _build_ui(self) -> None:
        is_circular = self.viz_type == "circular_scanner"
        self._glass = _HoloGlassCanvas(
            is_circular=is_circular,
            viz_type=self.viz_type,
            parent=self,
        )
        self._glass.setMouseTracking(True)
        root_layout = QVBoxLayout(self._glass)
        root_layout.setContentsMargins(6, 5, 6, 6)
        root_layout.setSpacing(2)

        # Dedicated top bar placed ABOVE QWebEngineView in layout so it is ALWAYS
        # visible at the top and can NEVER hide behind WebEngine content on Windows.
        self._top_bar = QWidget(self._glass)
        self._hover_bar = self._top_bar  # compatibility alias
        self._top_bar.setFixedHeight(30)
        self._top_bar.setCursor(Qt.CursorShape.OpenHandCursor)

        accent = self._accent_for_type(self.viz_type)
        hb = QHBoxLayout(self._top_bar)
        hb.setContentsMargins(8, 2, 6, 2)
        hb.setSpacing(6)

        pill_btn = (
            "QToolButton, QPushButton { background: transparent; color: #83BFCB; border: none; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; font-weight: 700; padding: 1px 5px; border-radius: 4px; }"
            "QToolButton:hover, QPushButton:hover { color: #00FFD1; background: rgba(0, 229, 255, 0.14); }"
            "QPushButton:checked { color: #FF9D35; }"
        )

        if is_circular:
            hb.addStretch(1)
            self._pill_wrap = QWidget(self._top_bar)
            self._pill_wrap.setStyleSheet(
                "background-color: rgba(3, 20, 30, 0.78); "
                "border: 1px solid rgba(0, 229, 255, 0.45); "
                "border-radius: 13px;"
            )
            phb = QHBoxLayout(self._pill_wrap)
            phb.setContentsMargins(8, 1, 6, 1)
            phb.setSpacing(4)
            self._drag_grip = QLabel(f"⋮⋮ {self._title[:18]}", self._pill_wrap)
            self._drag_grip.setCursor(Qt.CursorShape.OpenHandCursor)
            self._drag_grip.setStyleSheet(
                f"color: {accent}; font-family: 'Cascadia Mono', Consolas, monospace; "
                "font-size: 9.5px; font-weight: 700; background: transparent; border: none;"
            )
            phb.addWidget(self._drag_grip)
            controls_parent = self._pill_wrap
            controls_layout = phb
            hb.addWidget(self._pill_wrap)
            self._type_badge = None
            self._version_badge = None
        else:
            self._pill_wrap = None
            self._pulse_dot = QLabel("●", self._top_bar)
            self._pulse_dot.setStyleSheet(
                f"color: {accent}; font-size: 9px; background: transparent; border: none;"
            )
            hb.addWidget(self._pulse_dot)

            type_text = str(self.viz_type).replace("_", " ").upper()
            self._type_badge = QLabel(type_text, self._top_bar)
            self._type_badge.setStyleSheet(
                f"color: {accent}; background: rgba(0, 229, 255, 0.10); "
                f"border: 1px solid {accent}; border-radius: 3px; padding: 1px 6px; "
                "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; letter-spacing: 0.8px;"
            )
            hb.addWidget(self._type_badge)

            self._drag_grip = QLabel(self._title, self._top_bar)
            self._drag_grip.setCursor(Qt.CursorShape.OpenHandCursor)
            self._drag_grip.setMinimumWidth(40)
            self._drag_grip.setStyleSheet(
                "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; "
                "font-size: 12px; font-weight: 700; background: transparent; border: none; padding-left: 2px;"
            )
            hb.addWidget(self._drag_grip, 1)

            self._version_badge = QLabel(f"v{self._version}", self._top_bar)
            self._version_badge.setStyleSheet(
                "color: #FF9D35; font-family: 'Cascadia Mono', Consolas, monospace; "
                "font-size: 9.5px; font-weight: 700; background: transparent; border: none; padding-right: 2px;"
            )
            hb.addWidget(self._version_badge)
            controls_parent = self._top_bar
            controls_layout = hb

        self._copy_btn: QToolButton | None = None
        self._opacity_btn: QToolButton | None = None
        if not is_circular:
            self._copy_btn = QToolButton(controls_parent)
            self._copy_btn.setText("⧉")
            self._copy_btn.setToolTip("Copy HUD Content to Clipboard")
            self._copy_btn.setStyleSheet(pill_btn)
            self._copy_btn.clicked.connect(self.copy_content)
            controls_layout.addWidget(self._copy_btn)

            self._opacity_btn = QToolButton(controls_parent)
            self._opacity_btn.setText("◐")
            self._opacity_btn.setToolTip("Cycle Glass Opacity (or scroll wheel on header)")
            self._opacity_btn.setStyleSheet(pill_btn)
            self._opacity_btn.clicked.connect(self._cycle_glass_opacity)
            controls_layout.addWidget(self._opacity_btn)

        self._collapse_btn = QToolButton(controls_parent)
        self._collapse_btn.setText("▾")
        self._collapse_btn.setToolTip("Collapse / Expand")
        self._collapse_btn.setStyleSheet(pill_btn)
        self._collapse_btn.clicked.connect(self.toggle_collapsed)
        controls_layout.addWidget(self._collapse_btn)

        self._pin_btn = QPushButton("◎", controls_parent)
        self._pin_btn.setCheckable(True)
        self._pin_btn.setChecked(self._is_pinned)
        self._pin_btn.setToolTip("Toggle Always-on-Top")
        self._pin_btn.setStyleSheet(pill_btn)
        self._pin_btn.clicked.connect(self._toggle_pin)
        controls_layout.addWidget(self._pin_btn)

        self._full_btn = QToolButton(controls_parent)
        self._full_btn.setText("⤢")
        self._full_btn.setToolTip("Expand / Restore")
        self._full_btn.setStyleSheet(pill_btn)
        self._full_btn.clicked.connect(self._toggle_maximize)
        controls_layout.addWidget(self._full_btn)

        self._close_btn = QToolButton(controls_parent)
        self._close_btn.setText("×")
        self._close_btn.setToolTip("Dismiss Projection")
        self._close_btn.setStyleSheet(
            "QToolButton { background: transparent; color: #FF5263; border: none; font-size: 14px; font-weight: 700; padding: 0 5px; border-radius: 4px; }"
            "QToolButton:hover { color: #FFFFFF; background: rgba(255, 82, 99, 0.28); }"
        )
        self._close_btn.clicked.connect(self._animated_close)
        controls_layout.addWidget(self._close_btn)

        self._apply_top_bar_style(hovered=False)
        root_layout.addWidget(self._top_bar, 0)

        # Transparent QWebEngineView occupying the body strictly below the top bar
        self._web_view = QWebEngineView(self._glass)
        self._web_view.setStyleSheet("background: transparent;")
        self._web_view.setMouseTracking(True)

        self._profile = _get_shared_viz_profile()
        self._page = _VizWebPage(self._profile, self._web_base_url, self._web_view)
        self._page.setBackgroundColor(QColor(0, 0, 0, 0))
        self._page.external_url_requested.connect(self._handle_external_url)
        self._web_view.setPage(self._page)

        self._channel = QWebChannel(self._page)
        self._adapter = VizChannelAdapter(self)
        self._adapter.ready.connect(self._on_js_ready)
        self._adapter.ui_event.connect(self._on_js_ui_event)
        self._channel.registerObject("visionBridge", self._adapter)
        self._page.setWebChannel(self._channel)

        root_layout.addWidget(self._web_view, 1)

        if not is_circular:
            self._visual_gallery = ImageGalleryWidget(
                title="CONTEXTUAL VISUAL REFERENCES",
                parent=self._glass,
            )
            self._visual_gallery.hide()
            root_layout.addWidget(self._visual_gallery, 0)
            if self._visual_engine is not None:
                self._visual_engine.register_gallery(self.viz_id, self._visual_gallery)

        self.setCentralWidget(self._glass)

        self._web_view.installEventFilter(self)
        self._top_bar.installEventFilter(self)
        self._drag_grip.installEventFilter(self)

    def _apply_top_bar_style(self, *, hovered: bool) -> None:
        if self.viz_type == "circular_scanner":
            self._top_bar.setStyleSheet("background: transparent; border: none;")
            if getattr(self, "_pill_wrap", None) is not None:
                border = "rgba(0, 255, 209, 0.80)" if hovered else "rgba(0, 229, 255, 0.48)"
                bg = "rgba(3, 20, 32, 0.92)" if hovered else "rgba(3, 20, 30, 0.72)"
                self._pill_wrap.setStyleSheet(
                    f"background-color: {bg}; border: 1px solid {border}; border-radius: 13px;"
                )
            return

        bg = "rgba(4, 24, 38, 0.88)" if hovered else "rgba(3, 18, 28, 0.62)"
        self._top_bar.setStyleSheet(
            f"background-color: {bg}; border-radius: 4px;"
        )

    def _position_hover_bar(self) -> None:
        if hasattr(self, "_top_bar"):
            self._top_bar.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_hover_bar()

    def _load_shell(self) -> None:
        url = (
            f"{self._web_base_url}/viz_shell.html"
            f"?type={quote(self.viz_type)}&id={quote(self.viz_id)}&embedded=1"
        )
        self._web_view.setUrl(QUrl(url))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._hiding_animated = False
        self._fade_action = None
        self._position_hover_bar()
        if (
            self._hud_settings.animations_enabled
            and not self._hud_settings.low_gpu_mode
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and self.isWindow()
        ):
            self.setWindowOpacity(0.0)
            self._fade_anim.stop()
            self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._fade_anim.setDuration(280)
            self._fade_anim.setStartValue(0.0)
            self._fade_anim.setEndValue(0.98)
            self._fade_anim.start()
            self._glass.trigger_scan(950)

    def animated_show(self) -> None:
        """Show the HUD with smooth holographic fade and scanline sweep."""
        self._hiding_animated = False
        self._fade_action = None
        self.show()

    def animated_hide(self) -> None:
        """Dematerialize and hide the HUD smoothly without jarring WebEngine resize."""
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
        self._is_hover_expanded = False
        if self._base_geo is not None:
            self.setGeometry(self._base_geo)
            self._base_geo = None
        self._glass.trigger_scan(200)

        self._fade_action = "hide"
        self._fade_anim.stop()
        self._fade_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade_anim.setDuration(220)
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

    def apply_hud_settings(self, settings: HudSettings) -> None:
        """Apply visual opacity, animation, and performance settings live."""
        self._hud_settings = settings
        self._glass.set_glass_opacity(settings.glass_opacity)
        if self._is_ready:
            cfg = json.dumps(settings.model_dump())
            self._page.runJavaScript(
                f"window.VisionViz && window.VisionViz.applySettings && window.VisionViz.applySettings({cfg});"
            )

    def _on_js_ready(self, _viz_id: str) -> None:
        self._is_ready = True
        cfg = json.dumps(self._hud_settings.model_dump())
        self._page.runJavaScript(
            f"window.VisionViz && window.VisionViz.applySettings && window.VisionViz.applySettings({cfg});"
        )
        while self._pending_dispatches:
            msg = self._pending_dispatches.pop(0)
            self._push_to_js(msg)

    def apply_update(
        self,
        title: str,
        version: int,
        mode: PatchMode,
        payload: dict[str, Any],
        *,
        changed_keys: list[str] | None = None,
    ) -> None:
        """Push an incremental or full update to the live holographic projection."""
        self._title = title
        self._version = version
        if isinstance(payload, dict) and (payload.get("research_session_id") or payload.get("session_id")):
            self.research_session_id = str(
                payload.get("research_session_id") or payload.get("session_id")
            ).strip() or self.research_session_id
        if mode == "replace":
            self._latest_payload = dict(payload)
        else:
            self._latest_payload = {**self._latest_payload, **payload}
        self.setWindowTitle(f"{title} [{self.viz_id}]")
        if self.viz_type == "circular_scanner":
            self._drag_grip.setText(f"⋮⋮ {title[:18]}")
        else:
            self._drag_grip.setText(title)
        if getattr(self, "_version_badge", None) is not None:
            self._version_badge.setText(f"v{version}")
        self._position_hover_bar()
        self._schedule_auto_close(payload)

        envelope = {
            "viz_id": self.viz_id,
            "viz_type": self.viz_type,
            "version": version,
            "mode": mode,
            "title": title,
            "payload": payload,
            "changed_keys": list(changed_keys or []),
        }
        if self._is_ready:
            self._push_to_js(envelope)
        else:
            self._pending_dispatches.append(envelope)

    def _push_to_js(self, envelope: dict[str, Any]) -> None:
        encoded = json.dumps(envelope, ensure_ascii=False)
        self._page.runJavaScript(
            f"window.VisionViz && window.VisionViz.dispatch({encoded});"
        )

    def set_pinned(self, pinned: bool) -> None:
        self._is_pinned = bool(pinned)
        self._pin_btn.setChecked(self._is_pinned)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self._is_pinned)
        if self.isVisible():
            self.show()

    def set_click_through(self, enabled: bool) -> None:
        self.click_through = bool(enabled)
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, self.click_through)
        if self.isVisible():
            self.show()

    def _toggle_pin(self) -> None:
        self.set_pinned(self._pin_btn.isChecked())

    def set_collapsed(self, collapsed: bool) -> None:
        if self.is_collapsed == collapsed:
            return
        self.is_collapsed = collapsed
        if collapsed:
            self._expanded_height = self.height()
            self._web_view.hide()
            if self._visual_gallery is not None:
                self._visual_gallery.hide()
            self.setMinimumHeight(42)
            self.resize(self.width(), 42)
            self._collapse_btn.setText("▸")
            self._top_bar.show()
            self._position_hover_bar()
        else:
            self._web_view.show()
            if self._visual_gallery is not None and self._visual_gallery.card_count() > 0:
                self._visual_gallery.show()
            self.setMinimumHeight(160)
            self.resize(self.width(), max(220, self._expanded_height or 400))
            self._collapse_btn.setText("▾")

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self.is_collapsed)

    def _toggle_maximize(self) -> None:
        if self._is_hover_expanded and self._base_geo is not None:
            self.setGeometry(self._base_geo)
            self._is_hover_expanded = False
            self._base_geo = None
        if self._is_maximized:
            self.showNormal()
            self._is_maximized = False
            self._full_btn.setText("⤢")
        else:
            self.showMaximized()
            self._is_maximized = True
            self._full_btn.setText("⤡")

    def copy_content(self) -> None:
        """Copy readable HUD summary/content (or payload JSON) to the system clipboard."""
        p = self._latest_payload or {}
        text = (
            p.get("summary")
            or p.get("verdict")
            or p.get("caption")
            or p.get("mermaid_code")
            or json.dumps(p, indent=2, ensure_ascii=False)
        )
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(f"{self._title}\n\n{text}")
        if self._copy_btn is not None:
            self._copy_btn.setText("✓")
            QTimer.singleShot(1200, lambda: self._copy_btn and self._copy_btn.setText("⧉"))

    def _cycle_glass_opacity(self) -> None:
        presets = (0.38, 0.58, 0.78, 0.94)
        cur = float(self._hud_settings.glass_opacity)
        nxt = next((p for p in presets if p > cur + 0.04), presets[0])
        self._hud_settings = self._hud_settings.model_copy(update={"glass_opacity": nxt})
        self._glass.set_glass_opacity(nxt)
        if getattr(self, "_version_badge", None) is not None:
            self._version_badge.setText(f"{int(round(nxt * 100))}%")
            QTimer.singleShot(
                1000,
                lambda: self._version_badge and self._version_badge.setText(f"v{self._version}"),
            )

    def set_peer_rects_provider(self, provider: Any) -> None:
        self._peer_rects_provider = provider

    def set_open_url_handler(self, handler: Any) -> None:
        """Register handler(url, title=..., originating_hud_id=..., ...) for clicked source URLs."""
        self._open_url_handler = handler

    def set_research_session_id(self, session_id: str) -> None:
        self.research_session_id = (session_id or "default").strip() or "default"

    def set_density_state(self, state: DensityState, *, manual: bool = False) -> None:
        if state not in ("compact", "expanded", "maximized"):
            return
        self._density_state = state
        if self._is_ready:
            self._page.runJavaScript(
                f"window.VisionViz && window.VisionViz.setDensity && window.VisionViz.setDensity({json.dumps(state)});"
            )
        if manual and state == "maximized" and not self._is_maximized:
            self._toggle_maximize()
        elif manual and state in ("compact", "expanded") and self._is_maximized:
            self._toggle_maximize()

    def apply_filter(self, *, query: str = "", filters: dict[str, Any] | None = None) -> None:
        if self._is_ready:
            q_js = json.dumps(query or "")
            f_js = json.dumps(filters or {})
            self._page.runJavaScript(
                f"window.VisionViz && window.VisionViz.applyFilter && window.VisionViz.applyFilter({q_js}, {f_js});"
            )

    def run_graph_action(self, action_payload: dict[str, Any]) -> None:
        if self._is_ready:
            enc = json.dumps(action_payload or {}, ensure_ascii=False)
            self._page.runJavaScript(
                f"window.VisionViz && window.VisionViz.handleGraphAction && window.VisionViz.handleGraphAction({enc});"
            )

    def _handle_external_url(
        self,
        raw_url: str,
        title: str = "",
        *,
        source_id: str = "",
        originating_hud_id: str | None = None,
        research_session_id: str | None = None,
    ) -> None:
        qurl = QUrl(raw_url)
        if qurl.scheme().lower() not in {"http", "https"}:
            return
        hud_id = (originating_hud_id or self.viz_id or "").strip()
        session_id = (research_session_id or self.research_session_id or "default").strip() or "default"
        if callable(self._open_url_handler):
            self._open_url_handler(
                raw_url,
                title=title,
                source_viz_id=hud_id,
                originating_hud_id=hud_id,
                originating_hud_title=self._title,
                research_session_id=session_id,
                source_id=source_id,
            )
        elif not self.isSignalConnected(QMetaMethod.fromSignal(self.ui_event_received)):
            webbrowser.open_new_tab(raw_url)
        self.ui_event_received.emit(
            self.viz_id,
            {
                "event": "open_url",
                "data": {
                    "url": raw_url,
                    "title": title,
                    "source_id": source_id,
                    "originating_hud_id": hud_id,
                    "research_session_id": session_id,
                },
            },
        )

    def _on_js_ui_event(self, data: dict[str, Any]) -> None:
        evt = str(data.get("event") or "")
        payload = data.get("data") if isinstance(data.get("data"), dict) else {}
        if evt == "copy_text":
            txt = str(payload.get("text") or "")
            cb = QApplication.clipboard()
            if cb is not None and txt:
                cb.setText(txt)
        elif evt == "open_url":
            raw_url = str(payload.get("source_url") or payload.get("url") or "")
            title = str(payload.get("source_title") or payload.get("title") or "")
            source_id = str(payload.get("source_id") or "")
            hud_id = str(payload.get("originating_hud_id") or self.viz_id or "")
            session_id = str(payload.get("research_session_id") or self.research_session_id or "default")
            self._handle_external_url(
                raw_url,
                title=title,
                source_id=source_id,
                originating_hud_id=hud_id,
                research_session_id=session_id,
            )
            return
        self.ui_event_received.emit(self.viz_id, data)

    def _toggle_fullscreen(self) -> None:
        if self._is_fullscreen:
            self.showNormal()
            self._is_fullscreen = False
        else:
            self.showFullScreen()
            self._is_fullscreen = True

    def _save_html(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Visualization HTML", f"{self.viz_id}.html", "HTML Files (*.html)"
        )
        if file_path:
            self._page.toHtml(
                lambda html: self._write_html_file(file_path, html)
            )

    @staticmethod
    def _write_html_file(file_path: str, html_content: str) -> None:
        with open(file_path, "w", encoding="utf-8") as fh:
            fh.write(html_content)

    def _animated_close(self) -> None:
        if (
            self._closing_animated
            or not self._hud_settings.animations_enabled
            or self._hud_settings.low_gpu_mode
            or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        ):
            self.close()
            return
        self._closing_animated = True
        self._fade_action = "close"
        self._fade_anim.stop()
        self._fade_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade_anim.setDuration(200)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    # --- Hover Controls & Frameless Drag / Edge Resize ---

    def _animate_geometry(self, target: QRect) -> None:
        if (
            self._geo_anim is None
            or not self._hud_settings.animations_enabled
            or self._hud_settings.low_gpu_mode
            or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        ):
            self._is_hover_animating = False
            self.setGeometry(target)
            return
        self._is_hover_animating = True
        self._geo_anim.stop()
        self._geo_anim.setStartValue(self.geometry())
        self._geo_anim.setEndValue(target)
        self._geo_anim.start()

    def _compute_hover_geometry(self, base: QRect) -> QRect:
        """Return a collision-aware clamped QRect with ~15% larger area."""
        neighbors: list[tuple[QRect, bool]] = []
        if callable(self._peer_rects_provider):
            try:
                neighbors = list(self._peer_rects_provider(self.viz_id) or [])
            except Exception:
                neighbors = []
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        return LayoutEngine.compute_hover_expansion_rect(
            base,
            screen_bounds=avail,
            neighbor_rects=neighbors,
        )

    def _is_interaction_locked(self) -> bool:
        if self._drag_offset is not None or self._resize_edges or self._context_menu_open:
            return True
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
                return True
            if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
                return True
        return False

    def _show_hover_controls(self) -> None:
        if self._is_hover_animating:
            return
        self._hover_hide_timer.stop()
        self._glass.set_hovered(True)
        if self._is_ready:
            self._page.runJavaScript("document.body && document.body.classList.add('hud-hovered');")

        if (
            not self._is_hover_expanded
            and not self.is_collapsed
            and not self._is_maximized
            and not self._is_fullscreen
            and not self.click_through
            and self._drag_offset is None
            and not self._resize_edges
            and self.isWindow()
        ):
            self._base_geo = QRect(self.geometry())
            self._is_hover_expanded = True
            self._animate_geometry(self._compute_hover_geometry(self._base_geo))
            self.raise_()
            try:
                from vision.ui.commander_window import CommanderWindow

                CommanderWindow.raise_active()
            except Exception:
                pass
        if not self._is_maximized:
            self.set_density_state("expanded")

        self._apply_top_bar_style(hovered=True)
        self._position_hover_bar()
        self._top_bar.show()
        self._top_bar.raise_()

    def _hide_hover_controls(self) -> None:
        if self.is_collapsed or self._is_hover_animating or self._is_interaction_locked():
            return
        self._glass.set_hovered(False)
        if self._is_ready:
            self._page.runJavaScript("document.body && document.body.classList.remove('hud-hovered');")
        if self._is_hover_expanded and self._base_geo is not None:
            restore_geo = QRect(self._base_geo)
            self._is_hover_expanded = False
            self._base_geo = None
            self._animate_geometry(restore_geo)
        if not self._is_maximized:
            self.set_density_state("compact")
        self._apply_top_bar_style(hovered=False)

    def enterEvent(self, event) -> None:
        self._show_hover_controls()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_hide_timer.start(220)
        super().leaveEvent(event)

    def eventFilter(self, watched, event) -> bool:
        web_view = getattr(self, "_web_view", None)
        top_bar = getattr(self, "_top_bar", None)
        drag_grip = getattr(self, "_drag_grip", None)
        if watched is not None and watched in (web_view, top_bar, drag_grip):
            if event.type() in (QEvent.Type.Enter, QEvent.Type.HoverEnter, QEvent.Type.MouseMove):
                self._show_hover_controls()
            elif event.type() == QEvent.Type.Leave:
                self._hover_hide_timer.start(240)
            if watched in (top_bar, drag_grip) and event.type() == QEvent.Type.MouseButtonDblClick:
                if event.button() == Qt.MouseButton.LeftButton and self.isWindow():
                    self._toggle_maximize()
                    return True
            if watched in (top_bar, drag_grip) and event.type() == QEvent.Type.Wheel:
                delta = event.angleDelta().y()
                if delta != 0:
                    cur = float(self._hud_settings.glass_opacity)
                    nxt = round(max(0.20, min(1.0, cur + (0.06 if delta > 0 else -0.06))), 2)
                    self._hud_settings = self._hud_settings.model_copy(update={"glass_opacity": nxt})
                    self._glass.set_glass_opacity(nxt)
                    if getattr(self, "_version_badge", None) is not None:
                        self._version_badge.setText(f"{int(round(nxt * 100))}%")
                    return True
            if watched in (top_bar, drag_grip) and event.type() == QEvent.Type.ContextMenu:
                self._show_header_context_menu(event.globalPos())
                return True
            if watched in (top_bar, drag_grip) and event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton and self.isWindow():
                    self._is_hover_expanded = False
                    self._base_geo = None
                    handle = self.windowHandle()
                    if handle is not None and handle.startSystemMove():
                        return True
                    self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    return True
            if watched in (top_bar, drag_grip) and event.type() == QEvent.Type.MouseMove and self._drag_offset is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    self.move(event.globalPosition().toPoint() - self._drag_offset)
                    return True
            if watched in (top_bar, drag_grip) and event.type() == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
        return super().eventFilter(watched, event)

    def _show_header_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #071622; color: #E8FCFF; border: 1px solid #00E5FF; "
            "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; }"
            "QMenu::item { padding: 5px 14px; }"
            "QMenu::item:selected { background: #0B1E2E; color: #00FFD1; }"
        )
        menu.addAction("⧉ Copy HUD Content", self.copy_content)
        menu.addAction("◐ Cycle Glass Opacity", self._cycle_glass_opacity)
        menu.addAction(
            f"{'✓ ' if self._is_pinned else ''}Always on Top",
            lambda: self.set_pinned(not self._is_pinned),
        )
        menu.addAction("▾ Collapse / Expand", self.toggle_collapsed)
        menu.addAction("⤢ Maximize / Restore", self._toggle_maximize)
        menu.addAction("Save HTML Snapshot...", self._save_html)
        menu.addSeparator()
        menu.addAction("× Dismiss Projection", self._animated_close)
        menu.exec(global_pos)

    def _hit_test_edges(self, pos: QPoint) -> Qt.Edge:
        if self._is_maximized or self._is_fullscreen or not self.isWindow():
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

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isWindow():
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
                self._resize_start_geo = self.geometry()
                self._resize_start_pos = event.globalPosition().toPoint()
                event.accept()
                return

            if pos.y() <= 34 or (event.modifiers() & Qt.KeyboardModifier.AltModifier):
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
        self._auto_close_timer.stop()
        self._fade_anim.stop()
        if self._geo_anim is not None:
            self._geo_anim.stop()
        if hasattr(self, "_glass") and hasattr(self._glass, "_anim_timer"):
            self._glass._anim_timer.stop()
        self._pending_dispatches.clear()
        if self._visual_engine is not None and self._visual_gallery is not None:
            self._visual_engine.unregister_gallery(self.viz_id, self._visual_gallery)
        self.closed_with_id.emit(self.viz_id)
        self._web_view.removeEventFilter(self)
        self._top_bar.removeEventFilter(self)
        self._drag_grip.removeEventFilter(self)
        try:
            self._web_view.stop()
        except Exception:
            pass
        if hasattr(self._page, "_popup_pages"):
            for p in self._page._popup_pages:
                try:
                    p.deleteLater()
                except Exception:
                    pass
            self._page._popup_pages.clear()
        self._web_view.setPage(None)
        self._page.setWebChannel(None)
        self._web_view.deleteLater()
        self._page.deleteLater()
        self.deleteLater()
        super().closeEvent(event)


HoloProjectionWindow = VisualizationWindow
