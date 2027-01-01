"""Screen-aware window tiling and agent-driven placement for floating & docked windows."""

from __future__ import annotations

import math
import time
from typing import Any, Literal

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QWidget

from vision.config import VisionConfig
from vision.core.models import SpatialZone, VizType, WindowGeometry

WorkspaceLayoutPreset = Literal[
    "spatial", "grid", "focus_left", "focus_right", "columns", "rows", "cascade"
]


class LayoutEngine:
    """Computes pixel-perfect, non-overlapping geometries fitting the user's actual screen."""

    MIN_BROWSER_SCREEN_AREA_RATIO = 0.18

    def __init__(self, config: VisionConfig) -> None:
        self.config = config
        self._bounds_cache: dict[tuple[Any, ...], tuple[float, QRect]] = {}
        self._bounds_cache_ttl_sec: float = 0.5

    def invalidate_cache(self) -> None:
        self._bounds_cache.clear()

    def _resolve_screen(self, *, screen: Any = None, prefer_cursor_screen: bool = False) -> Any:
        if screen is not None:
            return screen
        app = QApplication.instance()
        if app is None:
            return None
        if prefer_cursor_screen:
            try:
                cur_scr = app.screenAt(QCursor.pos())
                if cur_scr is not None:
                    return cur_scr
            except Exception:
                pass
        return app.primaryScreen()

    def get_all_monitor_bounds(self) -> list[QRect]:
        """Return usable workspace QRects for every active monitor."""
        app = QApplication.instance()
        if app is None:
            return [self.get_workspace_bounds()]
        screens = list(app.screens() or [])
        if not screens:
            return [self.get_workspace_bounds()]
        return [self.get_workspace_bounds(screen=s) for s in screens]

    def get_screen_size(self, *, screen: Any = None, prefer_cursor_screen: bool = False) -> tuple[int, int]:
        """Return full target screen (width, height) in logical pixels."""
        scr = self._resolve_screen(screen=screen, prefer_cursor_screen=prefer_cursor_screen)
        if scr is not None:
            geom = scr.geometry()
            if geom.width() > 0 and geom.height() > 0:
                return (geom.width(), geom.height())
        bounds = self.get_workspace_bounds(screen=scr)
        return (bounds.width(), bounds.height() + self.config.commander_reserved_height)

    def ensure_min_browser_geometry(
        self,
        geometry: WindowGeometry,
        *,
        min_area_ratio: float = MIN_BROWSER_SCREEN_AREA_RATIO,
        bounds: QRect | None = None,
        screen_size: tuple[int, int] | None = None,
    ) -> WindowGeometry:
        """Expand a browser HUD geometry so its area is at least `min_area_ratio` (18%) of the screen."""
        area_bounds = bounds or self.get_workspace_bounds()
        sw, sh = screen_size or self.get_screen_size()
        target_min_area = max(1, int(math.ceil(sw * sh * min_area_ratio)))

        margin = 8
        max_w = max(240, area_bounds.width() - margin * 2)
        max_h = max(160, area_bounds.height() - margin * 2)

        w = min(max_w, max(240, geometry.width))
        h = min(max_h, max(160, geometry.height))

        if w * h < target_min_area:
            w = min(max_w, max(w, int(math.ceil(math.sqrt(target_min_area * 1.55)))))
            h = min(max_h, max(h, int(math.ceil(target_min_area / max(1, w)))))
            if w * h < target_min_area:
                w = min(max_w, max(w, int(math.ceil(target_min_area / max(1, h)))))

        x = area_bounds.x() + margin if geometry.x is None else geometry.x
        y = area_bounds.y() + margin if geometry.y is None else geometry.y
        x = max(area_bounds.x() + margin, min(x, area_bounds.x() + area_bounds.width() - w - margin))
        y = max(area_bounds.y() + margin, min(y, area_bounds.y() + area_bounds.height() - h - margin))
        return WindowGeometry(x=int(x), y=int(y), width=int(w), height=int(h), zone=geometry.zone)

    def get_workspace_bounds(
        self,
        *,
        screen: Any = None,
        prefer_cursor_screen: bool = False,
    ) -> QRect:
        """Return usable screen area excluding OS taskbar and bottom Commander bar (with short TTL cache)."""
        scr = self._resolve_screen(screen=screen, prefer_cursor_screen=prefer_cursor_screen)
        if scr is not None:
            avail = scr.availableGeometry()
            reserved = self.config.commander_reserved_height
            key = (id(scr), avail.x(), avail.y(), avail.width(), avail.height(), reserved)
            now = time.monotonic()
            cached = self._bounds_cache.get(key)
            if cached is not None and (now - cached[0]) < self._bounds_cache_ttl_sec:
                return QRect(cached[1])
            usable_h = max(360, avail.height() - reserved)
            rect = QRect(avail.x(), avail.y(), avail.width(), usable_h)
            self._bounds_cache[key] = (now, rect)
            if len(self._bounds_cache) > 8:
                self._bounds_cache.pop(next(iter(self._bounds_cache)))
            return QRect(rect)
        return QRect(0, 0, 1536, 760)

    def resolve_geometry(
        self,
        requested: WindowGeometry | None,
        active_count: int,
        prefer_large: bool = False,
    ) -> WindowGeometry:
        """Resolve explicit, percentage-based, or auto-tiled WindowGeometry within screen bounds."""
        bounds = self.get_workspace_bounds()
        margin = 10

        # Percentage-based placement decided by an AI agent (0.0 .. 1.0)
        if requested is not None and any(
            v is not None
            for v in (requested.x_pct, requested.y_pct, requested.w_pct, requested.h_pct)
        ):
            xp = 0.0 if requested.x_pct is None else requested.x_pct
            yp = 0.0 if requested.y_pct is None else requested.y_pct
            wp = 0.5 if requested.w_pct is None else requested.w_pct
            hp = 0.5 if requested.h_pct is None else requested.h_pct

            usable_w = max(320, bounds.width() - margin * 2)
            usable_h = max(240, bounds.height() - margin * 2)
            x = bounds.x() + margin + int(xp * usable_w)
            y = bounds.y() + margin + int(yp * usable_h)
            w = max(260, int(wp * usable_w) - margin // 2)
            h = max(160, int(hp * usable_h) - margin // 2)
            w = min(w, bounds.x() + bounds.width() - x)
            h = min(h, bounds.y() + bounds.height() - y)
            return WindowGeometry(x=x, y=y, width=w, height=h, zone=requested.zone)

        # Zone-based spatial placement requested explicitly
        if requested is not None and requested.zone and requested.zone != "auto":
            return self.resolve_spatial_geometry(
                viz_type="information",
                zone=requested.zone,
                requested=requested,
            )

        # Explicit pixel coordinates clamped inside usable screen
        if requested is not None and requested.x is not None and requested.y is not None:
            w = min(requested.width, max(300, bounds.width() - margin * 2))
            h = min(requested.height, max(220, bounds.height() - margin * 2))
            x = max(bounds.x() + margin, min(requested.x, bounds.x() + bounds.width() - w - margin))
            y = max(bounds.y() + margin, min(requested.y, bounds.y() + bounds.height() - h - margin))
            return WindowGeometry(x=x, y=y, width=w, height=h)

        # Smart grid tiling based on active window slot
        if active_count >= 4:
            grid_rects = self.compute_rects(active_count + 1, layout="grid", bounds=bounds)
            if grid_rects:
                return grid_rects[-1]

        cols = 2
        rows = 2
        cell_w = max(340, (bounds.width() - margin * (cols + 1)) // cols)
        cell_h = max(240, (bounds.height() - margin * (rows + 1)) // rows)

        if prefer_large and requested is None:
            w = min(int(bounds.width() * 0.60), bounds.width() - margin * 2)
            h = min(int(bounds.height() * 0.78), bounds.height() - margin * 2)
        else:
            w = requested.width if requested is not None else cell_w
            h = requested.height if requested is not None else cell_h
            w = min(w, bounds.width() - margin * 2)
            h = min(h, bounds.height() - margin * 2)

        slot = active_count % (cols * rows)
        col = slot % cols
        row = slot // cols
        cascade_offset = (active_count // (cols * rows)) * 24

        x = bounds.x() + margin + col * (cell_w + margin) + cascade_offset
        y = bounds.y() + margin + row * (cell_h + margin) + cascade_offset

        if x + w > bounds.x() + bounds.width():
            x = max(bounds.x() + margin, bounds.x() + bounds.width() - w - margin)
        if y + h > bounds.y() + bounds.height():
            y = max(bounds.y() + margin, bounds.y() + bounds.height() - h - margin)

        return WindowGeometry(x=int(x), y=int(y), width=int(w), height=int(h))

    @classmethod
    def max_overlap_ratio(cls, candidate: WindowGeometry, existing: list[WindowGeometry]) -> float:
        """Return maximum intersection-over-area ratio (0.0..1.0) against existing windows."""
        cand_area = max(1, candidate.width * candidate.height)
        best = 0.0
        for ex in existing:
            ex_area = max(1, ex.width * ex.height)
            inter = cls._overlap_area(candidate, ex)
            if inter > 0:
                best = max(best, inter / min(cand_area, ex_area))
        return best
    @staticmethod
    def _overlap_area(a: WindowGeometry, b: WindowGeometry) -> int:
        ax1, ay1 = a.x or 0, a.y or 0
        ax2, ay2 = ax1 + a.width, ay1 + a.height
        bx1, by1 = b.x or 0, b.y or 0
        bx2, by2 = bx1 + b.width, by1 + b.height
        ix = max(0, min(ax2, bx2) - max(ax1, bx1))
        iy = max(0, min(ay2, by2) - max(ay1, by1))
        return ix * iy

    def _zone_geometry(
        self,
        zone: SpatialZone,
        viz_type: VizType,
        emphasis: str,
        bounds: QRect,
    ) -> WindowGeometry:
        pad = 16
        gap = 12
        ax, ay = bounds.x() + pad, bounds.y() + pad
        aw = max(720, bounds.width() - pad * 2)
        ah = max(520, bounds.height() - pad * 2)

        top_h = max(160, min(225, int(ah * 0.23)))
        bot_h = max(160, min(240, int(ah * 0.25)))
        mid_h = max(180, ah - top_h - bot_h - gap * 2)
        mid_y = ay + top_h + gap
        bot_y = mid_y + mid_h + gap

        side_w = max(240, min(450, int(aw * 0.245)))
        center_max_w = max(260, aw - side_w * 2 - gap * 4)

        is_circle = viz_type == "circular_scanner"
        is_primary = emphasis == "primary"

        if is_circle:
            if zone in ("top_left", "top_right", "bottom_left", "bottom_right"):
                band_h = top_h if "top" in zone else bot_h
                size = max(160, min(side_w, band_h))
                w, h = max(240, size), max(160, min(band_h, size))
            else:
                size = max(260, min(430 if is_primary else 350, mid_h, center_max_w))
                w, h = size, size
        elif zone == "top_center":
            w = max(260, min(840, center_max_w))
            h = max(160, top_h)
        elif zone == "bottom":
            w = max(260, min(880, center_max_w))
            h = max(160, bot_h)
        elif zone in ("top_left", "top_right"):
            w = side_w
            h = top_h
        elif zone in ("bottom_left", "bottom_right"):
            w = side_w
            h = bot_h
        elif zone == "center":
            w = max(260, min(720 if is_primary else 580, center_max_w))
            h = max(180, min(mid_h, 470 if is_primary else 410))
        else:  # left / right middle projections
            w = side_w
            h = mid_h

        w = max(240, min(int(w), aw))
        h = max(160, min(int(h), ah))

        if zone == "center":
            x = ax + (aw - w) // 2
            y = mid_y + max(0, (mid_h - h) // 2)
        elif zone == "top_center":
            x = ax + (aw - w) // 2
            y = ay
        elif zone == "left":
            x = ax
            y = mid_y
        elif zone == "right":
            x = ax + aw - w
            y = mid_y
        elif zone == "top_left":
            x = ax
            y = ay
        elif zone == "top_right":
            x = ax + aw - w
            y = ay
        elif zone == "bottom":
            x = ax + (aw - w) // 2
            y = bot_y
        elif zone == "bottom_left":
            x = ax
            y = bot_y
        elif zone == "bottom_right":
            x = ax + aw - w
            y = bot_y
        else:
            x = ax + (aw - w) // 2
            y = mid_y

        return WindowGeometry(x=int(x), y=int(y), width=w, height=h, zone=zone)

    def find_empty_area_rect(
        self,
        pref_w: int,
        pref_h: int,
        existing_geos: list[WindowGeometry],
        bounds: QRect,
        *,
        viz_type: VizType = "information",
        preferred_center: tuple[int, int] | None = None,
        gap: int = 12,
    ) -> WindowGeometry | None:
        """Find a zero-overlap empty rectangular area inside `bounds` without moving existing HUDs."""
        ax = bounds.x() + gap
        ay = bounds.y() + gap
        aw = max(240, bounds.width() - gap * 2)
        ah = max(160, bounds.height() - gap * 2)
        max_x = ax + aw
        max_y = ay + ah

        min_w = 300
        min_h = 200
        if viz_type == "webpage":
            min_geo = self.ensure_min_browser_geometry(
                WindowGeometry(x=ax, y=ay, width=pref_w, height=pref_h),
                bounds=bounds,
            )
            min_w = max(min_w, min_geo.width)
            min_h = max(min_h, min_geo.height)

        xs = {ax}
        ys = {ay}
        for ex in existing_geos:
            ex1 = ex.x if ex.x is not None else ax
            ey1 = ex.y if ex.y is not None else ay
            ex2 = ex1 + ex.width
            ey2 = ey1 + ex.height
            if ax <= ex2 + gap <= max_x - min_w:
                xs.add(ex2 + gap)
            if ay <= ey2 + gap <= max_y - min_h:
                ys.add(ey2 + gap)
        for frac in (0.0, 0.25, 0.5, 0.75):
            xs.add(ax + int(aw * frac))
            ys.add(ay + int(ah * frac))

        cand_xs = sorted(xs)
        cand_ys = sorted(ys)
        pcx, pcy = preferred_center or (ax + aw // 2, ay + ah // 2)

        scales = (1.0, 0.85, 0.72, 0.60)
        for scale in scales:
            cw = max(min_w, min(aw, int(round(pref_w * scale))))
            ch = max(min_h, min(ah, int(round(pref_h * scale))))
            if scale < 1.0 and (cw < min_w or ch < min_h):
                continue

            best: WindowGeometry | None = None
            best_dist = float("inf")
            for cx in cand_xs:
                rx = min(cx, max_x - cw)
                if rx < ax:
                    continue
                for cy in cand_ys:
                    ry = min(cy, max_y - ch)
                    if ry < ay:
                        continue
                    cand = WindowGeometry(x=int(rx), y=int(ry), width=int(cw), height=int(ch))
                    if any(self._overlap_area(cand, ex) > 0 for ex in existing_geos):
                        continue
                    dist = math.hypot((rx + cw / 2) - pcx, (ry + ch / 2) - pcy)
                    if dist < best_dist:
                        best_dist = dist
                        best = cand
            if best is not None:
                return (
                    self.ensure_min_browser_geometry(best, bounds=bounds)
                    if viz_type == "webpage"
                    else best
                )
        return None

    def compute_overlay_geometry(
        self,
        pref_w: int,
        pref_h: int,
        existing_geos: list[WindowGeometry],
        bounds: QRect,
        *,
        viz_type: VizType = "information",
        gap: int = 16,
    ) -> WindowGeometry:
        """Compute a staggered overlay placement when the screen is filled with existing HUDs."""
        ax = bounds.x() + gap
        ay = bounds.y() + gap
        aw = max(280, bounds.width() - gap * 2)
        ah = max(200, bounds.height() - gap * 2)
        w = max(300, min(pref_w, aw))
        h = max(200, min(pref_h, ah))

        base_x = ax + max(0, (aw - w) // 2)
        base_y = ay + max(0, (ah - h) // 2)
        step_x, step_y = 38, 34

        for idx in range(12):
            ring = idx % 6
            ox = ax + ((base_x - ax + ring * step_x) % max(1, aw - w + 1))
            oy = ay + ((base_y - ay + ring * step_y) % max(1, ah - h + 1))
            if idx >= 6:
                ox = min(ax + aw - w, ax + (ring * step_x))
                oy = min(ay + ah - h, ay + (ring * step_y))
            cand = WindowGeometry(x=int(ox), y=int(oy), width=int(w), height=int(h))
            too_close = any(
                abs((ex.x or 0) - ox) < 22 and abs((ex.y or 0) - oy) < 22
                for ex in existing_geos
            )
            if not too_close:
                return (
                    self.ensure_min_browser_geometry(cand, bounds=bounds)
                    if viz_type == "webpage"
                    else cand
                )

        fallback = WindowGeometry(x=int(base_x), y=int(base_y), width=int(w), height=int(h))
        return (
            self.ensure_min_browser_geometry(fallback, bounds=bounds)
            if viz_type == "webpage"
            else fallback
        )

    def resolve_spatial_geometry(
        self,
        viz_type: VizType = "information",
        zone: SpatialZone = "auto",
        emphasis: str = "secondary",
        existing_geos: list[WindowGeometry] | None = None,
        requested: WindowGeometry | None = None,
    ) -> WindowGeometry:
        """Place a new HUD into an empty spatial zone/area, or overlay cleanly if screen is filled."""
        bounds = self.get_workspace_bounds()
        existing = existing_geos or []

        if zone != "auto":
            geo = self._zone_geometry(zone, viz_type, emphasis, bounds)
            return self.ensure_min_browser_geometry(geo, bounds=bounds) if viz_type == "webpage" else geo

        preferred_by_type: dict[str, list[SpatialZone]] = {
            "circular_scanner": ["center", "top_right", "top_left", "right", "left", "bottom_right", "bottom_left"],
            "timeline": ["bottom", "top_center", "bottom_left", "bottom_right", "right", "left"],
            "diagram": ["bottom_left", "center", "right", "top_right", "left", "bottom_right"],
            "knowledge_graph": ["right", "center", "top_right", "left", "bottom_right", "top_left"],
            "information": ["left", "top_left", "center", "right", "bottom_left", "top_right"],
            "research": ["top_left", "left", "right", "top_right", "bottom_left", "center"],
            "comparison": ["left", "center", "right", "top_left", "bottom_left", "bottom_right"],
            "chart": ["bottom_right", "top_right", "right", "bottom_left", "top_center", "center"],
            "dashboard": ["center", "left", "right", "top_center", "bottom"],
            "custom_hud": ["center", "top_center", "left", "right", "bottom_left", "bottom_right"],
            "webpage": ["right", "left", "center", "top_right", "top_left", "bottom_right", "bottom_left"],
            "agent_intent": ["top_left", "left", "top_center", "center"],
            "execution_plan": ["left", "top_left", "bottom_left", "center"],
            "agent_activity": ["top_right", "top_left", "right", "bottom_right"],
            "context_explorer": ["bottom_left", "left", "right", "bottom_right"],
            "agent_neural_graph": ["center", "right", "top_center", "left"],
            "terminal": ["bottom_right", "bottom", "bottom_left", "right"],
            "agent_performance": ["top_center", "top_right", "right", "bottom_right"],
            "api_explorer": ["right", "center", "left", "bottom_right"],
            "database_explorer": ["left", "center", "right", "bottom_left"],
            "file_explorer": ["left", "top_left", "bottom_left", "center"],
            "code_diff": ["center", "right", "left", "bottom"],
            "debugger": ["center", "bottom_left", "right", "top_center"],
            "architecture_map": ["center", "right", "top_center", "left"],
            "network_monitor": ["top_right", "right", "bottom_right", "top_center"],
            "data_table": ["center", "bottom", "right", "left"],
            "geospatial_map": ["center", "left", "right", "top_center"],
            "workflow_simulator": ["center", "right", "bottom", "left"],
            "document_viewer": ["left", "center", "right", "top_left"],
            "media_inspector": ["bottom_right", "right", "center", "top_right"],
            "decision_matrix": ["right", "center", "left", "bottom"],
        }
        all_zones: list[SpatialZone] = [
            "center",
            "left",
            "right",
            "top_left",
            "top_center",
            "top_right",
            "bottom_left",
            "bottom",
            "bottom_right",
        ]
        ordered = list(dict.fromkeys(preferred_by_type.get(viz_type, []) + all_zones))

        for cand_zone in ordered:
            cand = self._zone_geometry(cand_zone, viz_type, emphasis, bounds)
            if viz_type == "webpage":
                cand = self.ensure_min_browser_geometry(cand, bounds=bounds)
            if not any(self._overlap_area(cand, ex) > 0 for ex in existing):
                return cand

        # All 9 preset zones touch existing HUDs -> search for any empty non-overlapping area
        pref_geo = self._zone_geometry(ordered[0], viz_type, emphasis, bounds)
        pref_cx = (pref_geo.x or 0) + pref_geo.width // 2
        pref_cy = (pref_geo.y or 0) + pref_geo.height // 2
        empty_geo = self.find_empty_area_rect(
            pref_geo.width,
            pref_geo.height,
            existing,
            bounds,
            viz_type=viz_type,
            preferred_center=(pref_cx, pref_cy),
        )
        if empty_geo is not None:
            return empty_geo

        # Screen is filled -> layer new HUD cleanly in overlay manner without moving existing HUDs
        return self.compute_overlay_geometry(
            pref_geo.width,
            pref_geo.height,
            existing,
            bounds,
            viz_type=viz_type,
        )

    def compute_spatial_rects(
        self,
        specs: list[tuple[VizType, SpatialZone, str]],
        bounds: QRect | None = None,
    ) -> list[WindowGeometry]:
        """Compute organic spatial positions up to 9 zones; auto-tile all on screen beyond that."""
        area = bounds or self.get_workspace_bounds()
        if len(specs) > 9:
            return self.compute_rects(len(specs), layout="grid", bounds=area)
        placed: list[WindowGeometry] = []
        for viz_type, zone, emphasis in specs:
            geo = self.resolve_spatial_geometry(
                viz_type=viz_type,
                zone=zone,
                emphasis=emphasis,
                existing_geos=placed,
            )
            if self.max_overlap_ratio(geo, placed) > 0.20:
                return self.compute_rects(len(specs), layout="grid", bounds=area)
            placed.append(geo)
        return placed

    @staticmethod
    def _choose_grid_dimensions(count: int, aw: int, ah: int) -> tuple[int, int]:
        """Pick balanced (cols, rows) for `count` HUDs maximizing readable cell size inside (aw, ah)."""
        if count <= 1:
            return (1, 1)
        if count == 2:
            return (2, 1)
        if count <= 4:
            return (2, 2)
        if count <= 6:
            return (3, 2)

        target_aspect = 1.55
        best_dims = (math.ceil(math.sqrt(count)), math.ceil(count / math.ceil(math.sqrt(count))))
        best_score = float("-inf")
        for c in range(1, count + 1):
            r = math.ceil(count / c)
            if c * (r - 1) >= count:
                continue
            cw = aw / c
            ch = ah / r
            aspect = cw / max(1.0, ch)
            aspect_penalty = abs(math.log(max(0.1, aspect / target_aspect)))
            empty_slots = c * r - count
            # Prefer larger minimum dimension, balanced HUD aspect ratio, and minimal wasted slots
            score = min(cw / 280.0, ch / 190.0) - 0.18 * aspect_penalty - 0.03 * empty_slots
            if score > best_score:
                best_score = score
                best_dims = (c, r)
        return best_dims

    @classmethod
    def _compute_grid_rects(
        cls,
        count: int,
        ax: int,
        ay: int,
        aw: int,
        ah: int,
        *,
        gap: int = 8,
        max_overlap: float = 0.20,
        min_readable_w: int = 280,
        min_readable_h: int = 190,
    ) -> list[WindowGeometry]:
        """Tile all `count` HUDs inside screen bounds with <= max_overlap (0% whenever readable fits)."""
        cols, rows = cls._choose_grid_dimensions(count, aw, ah)
        keep_frac = max(0.5, 1.0 - max_overlap)

        # Vertical sizing (shared across rows)
        no_ov_h = (ah - gap * (rows - 1)) // rows if rows > 1 else ah
        if rows == 1 or no_ov_h >= min_readable_h:
            cell_h = max(120, no_ov_h)
            step_y = float(cell_h + gap)
        else:
            max_h_ov = int(math.floor(ah / (keep_frac * rows + (1.0 - keep_frac))))
            cell_h = min(ah, max(max(120, no_ov_h), min(min_readable_h, max_h_ov)))
            step_y = (ah - cell_h) / max(1, rows - 1)

        # Horizontal sizing (stretch final partial row only when zero-overlap fits cleanly)
        no_ov_w_full = (aw - gap * (cols - 1)) // cols if cols > 1 else aw
        use_partial_stretch = count <= 6 and rows > 1 and no_ov_w_full >= min_readable_w

        rects: list[WindowGeometry] = []
        for i in range(count):
            r = i // cols
            c = i % cols
            row_cols = min(cols, count - r * cols) if use_partial_stretch else cols

            no_ov_w = (aw - gap * (row_cols - 1)) // row_cols if row_cols > 1 else aw
            if row_cols == 1 or no_ov_w >= min_readable_w:
                cell_w = max(160, no_ov_w)
                step_x = float(cell_w + gap)
            else:
                max_w_ov = int(math.floor(aw / (keep_frac * row_cols + (1.0 - keep_frac))))
                cell_w = min(aw, max(max(160, no_ov_w), min(min_readable_w, max_w_ov)))
                step_x = (aw - cell_w) / max(1, row_cols - 1)

            rx = ax + int(round(c * step_x))
            ry = ay + int(round(r * step_y))
            rx = max(ax, min(rx, ax + aw - cell_w))
            ry = max(ay, min(ry, ay + ah - cell_h))
            rects.append(WindowGeometry(x=rx, y=ry, width=int(cell_w), height=int(cell_h)))
        return rects

    def compute_rects(
        self,
        count: int,
        layout: WorkspaceLayoutPreset = "grid",
        bounds: QRect | None = None,
        gap: int = 8,
    ) -> list[WindowGeometry]:
        """Compute screen-fitting WindowGeometry rectangles for N windows (<=20% overlap on high counts)."""
        if count <= 0:
            return []

        area = bounds or self.get_workspace_bounds()
        ax = area.x() + gap
        ay = area.y() + gap
        aw = max(320, area.width() - gap * 2)
        ah = max(240, area.height() - gap * 2)

        if count == 1:
            return [WindowGeometry(x=ax, y=ay, width=aw, height=ah)]

        rects: list[WindowGeometry] = []

        if layout == "columns":
            col_w = max(140, (aw - gap * (count - 1)) // count)
            step_x = (aw - col_w) / max(1, count - 1) if col_w * count + gap * (count - 1) > aw else col_w + gap
            for i in range(count):
                rx = min(ax + int(round(i * step_x)), ax + aw - col_w)
                rects.append(WindowGeometry(x=rx, y=ay, width=col_w, height=ah))
            return rects

        if layout == "rows":
            row_h = max(110, (ah - gap * (count - 1)) // count)
            step_y = (ah - row_h) / max(1, count - 1) if row_h * count + gap * (count - 1) > ah else row_h + gap
            for i in range(count):
                ry = min(ay + int(round(i * step_y)), ay + ah - row_h)
                rects.append(WindowGeometry(x=ax, y=ry, width=aw, height=row_h))
            return rects

        if layout in ("focus_left", "focus_right"):
            primary_w = int(aw * 0.56)
            side_w = aw - primary_w - gap
            side_count = count - 1
            side_h = max(110, (ah - gap * (side_count - 1)) // side_count)
            step_y = (
                (ah - side_h) / max(1, side_count - 1)
                if side_h * side_count + gap * (side_count - 1) > ah
                else side_h + gap
            )

            if layout == "focus_left":
                rects.append(WindowGeometry(x=ax, y=ay, width=primary_w, height=ah))
                sx = ax + primary_w + gap
            else:
                rects.append(WindowGeometry(x=ax + side_w + gap, y=ay, width=primary_w, height=ah))
                sx = ax

            for i in range(side_count):
                ry = min(ay + int(round(i * step_y)), ay + ah - side_h)
                rects.append(WindowGeometry(x=sx, y=ry, width=side_w, height=side_h))
            return rects

        if layout == "cascade":
            w = int(aw * 0.68)
            h = int(ah * 0.78)
            step = 28
            for i in range(count):
                cx = min(ax + i * step, ax + aw - w)
                cy = min(ay + i * step, ay + ah - h)
                rects.append(WindowGeometry(x=cx, y=cy, width=w, height=h))
            return rects

        return self._compute_grid_rects(count, ax, ay, aw, ah, gap=gap)

    def tile_widgets(
        self,
        widgets: list[QWidget],
        layout: WorkspaceLayoutPreset = "grid",
        bounds: QRect | None = None,
    ) -> list[WindowGeometry]:
        """Apply computed geometries to live Qt widgets without exceeding screen bounds."""
        rects = self.compute_rects(len(widgets), layout=layout, bounds=bounds)
        adjusted: list[WindowGeometry] = []
        for widget, geo in zip(widgets, rects):
            is_framed = not bool(widget.windowFlags() & Qt.WindowType.FramelessWindowHint)
            top_frame = 32 if is_framed else 0
            side_frame = 4 if is_framed else 0
            wx = (geo.x or 0) + side_frame
            wy = (geo.y or 0) + top_frame
            ww = max(140, geo.width - side_frame * 2)
            wh = max(110, geo.height - top_frame - side_frame)
            widget.setMinimumSize(min(240, ww), min(160, wh))
            widget.setGeometry(wx, wy, ww, wh)
            adjusted.append(WindowGeometry(x=wx, y=wy, width=ww, height=wh))
        return adjusted

    @staticmethod
    def compute_hover_expansion_rect(
        base: QRect,
        *,
        screen_bounds: QRect | None = None,
        neighbor_rects: list[tuple[QRect, bool]] | None = None,
        expand_w: float = math.sqrt(1.15),
        expand_h: float = math.sqrt(1.15),
        min_delta_w: int = 2,
        min_delta_h: int = 2,
    ) -> QRect:
        """Compute an expanded QRect anchored to free screen space while avoiding pinned HUDs."""
        if screen_bounds is None:
            app = QApplication.instance()
            if app is not None and app.primaryScreen() is not None:
                screen_bounds = app.primaryScreen().availableGeometry()
            else:
                screen_bounds = QRect(0, 0, 1920, 1040)

        new_w = max(base.width() + min_delta_w, int(round(base.width() * expand_w)))
        new_h = max(base.height() + min_delta_h, int(round(base.height() * expand_h)))
        new_w = min(new_w, max(base.width(), screen_bounds.width() - 16))
        new_h = min(new_h, max(base.height(), screen_bounds.height() - 16))

        dw = new_w - base.width()
        dh = new_h - base.height()

        def _clamp(r: QRect) -> QRect:
            x = max(screen_bounds.x() + 4, min(r.x(), screen_bounds.x() + screen_bounds.width() - r.width() - 4))
            y = max(screen_bounds.y() + 4, min(r.y(), screen_bounds.y() + screen_bounds.height() - r.height() - 4))
            return QRect(x, y, r.width(), r.height())

        # Candidate anchor expansions: centered, expand inward/toward open space, and corner-anchored
        scx, scy = screen_bounds.center().x(), screen_bounds.center().y()
        bcx, bcy = base.center().x(), base.center().y()
        inward_dx = 0 if bcx < scx else -dw
        inward_dy = 0 if bcy < scy else -dh

        candidates = [
            _clamp(QRect(base.x() + inward_dx, base.y() + inward_dy, new_w, new_h)),  # inward toward center
            _clamp(QRect(base.x() - dw // 2, base.y() - dh // 2, new_w, new_h)),      # symmetric centered
            _clamp(QRect(base.x(), base.y(), new_w, new_h)),                          # top-left anchored
            _clamp(QRect(base.x() - dw, base.y(), new_w, new_h)),                     # top-right anchored
            _clamp(QRect(base.x(), base.y() - dh, new_w, new_h)),                     # bottom-left anchored
            _clamp(QRect(base.x() - dw, base.y() - dh, new_w, new_h)),                # bottom-right anchored
        ]

        neighbors = neighbor_rects or []
        best_rect = candidates[0]
        best_score = float("inf")
        for idx, cand in enumerate(candidates):
            penalty = 0.0
            for n_rect, is_priority in neighbors:
                inter = cand.intersected(n_rect)
                if not inter.isEmpty():
                    area = float(inter.width() * inter.height())
                    penalty += area * (100.0 if is_priority else 10.0)
            # Tiny preference for inward/centered expansion on ties
            score = penalty + idx * 0.5
            if score < best_score:
                best_score = score
                best_rect = cand
        return best_rect
