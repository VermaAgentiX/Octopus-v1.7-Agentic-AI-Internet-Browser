"""Tests for screen-fitting HUD layouts with at most 20% overlap on high HUD counts."""

from __future__ import annotations

from PySide6.QtCore import QRect

from vision.config import VisionConfig
from vision.core.layout_engine import LayoutEngine
from vision.core.models import WindowGeometry


def _assert_all_fit_with_bounded_overlap(
    rects,
    bounds: QRect,
    *,
    max_overlap: float = 0.20,
) -> None:
    bx1, by1 = bounds.x(), bounds.y()
    bx2, by2 = bx1 + bounds.width(), by1 + bounds.height()
    for r in rects:
        rx1, ry1 = r.x or 0, r.y or 0
        rx2, ry2 = rx1 + r.width, ry1 + r.height
        assert rx1 >= bx1, f"Left overflow: {r} < {bx1}"
        assert ry1 >= by1, f"Top overflow: {r} < {by1}"
        assert rx2 <= bx2, f"Right overflow: {rx2} > {bx2}"
        assert ry2 <= by2, f"Bottom overflow: {rx2}/{ry2} > {by2}"

    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            ratio = LayoutEngine.max_overlap_ratio(rects[i], [rects[j]])
            assert ratio <= max_overlap + 1e-6, (
                f"Overlap {ratio:.3f} exceeds {max_overlap:.2f} between {rects[i]} and {rects[j]}"
            )


def test_grid_fits_20_huds_within_1080p_screen_zero_overlap():
    engine = LayoutEngine(VisionConfig())
    bounds = QRect(0, 0, 1920, 942)
    rects = engine.compute_rects(20, layout="grid", bounds=bounds)
    assert len(rects) == 20
    _assert_all_fit_with_bounded_overlap(rects, bounds, max_overlap=0.0)


def test_grid_fits_high_counts_with_max_20_percent_overlap_on_small_screen():
    engine = LayoutEngine(VisionConfig())
    small_bounds = QRect(0, 0, 1366, 630)
    for count in (12, 20, 30, 36):
        rects = engine.compute_rects(count, layout="grid", bounds=small_bounds)
        assert len(rects) == count
        _assert_all_fit_with_bounded_overlap(rects, small_bounds, max_overlap=0.20)


def test_spatial_rects_beyond_9_auto_tile_within_screen_and_20_percent_overlap():
    engine = LayoutEngine(VisionConfig())
    bounds = QRect(0, 0, 1536, 760)
    specs = [("information", "auto", "secondary") for _ in range(20)]
    rects = engine.compute_spatial_rects(specs, bounds=bounds)
    assert len(rects) == 20
    _assert_all_fit_with_bounded_overlap(rects, bounds, max_overlap=0.20)


def test_browser_hud_geometry_at_least_18_percent_of_screen():
    engine = LayoutEngine(VisionConfig())
    bounds = QRect(0, 0, 1920, 942)
    screen_w, screen_h = 1920, 1080
    min_area = 0.18 * screen_w * screen_h

    small_geo = WindowGeometry(x=1454, y=16, width=450, height=209)
    expanded = engine.ensure_min_browser_geometry(
        small_geo,
        bounds=bounds,
        screen_size=(screen_w, screen_h),
    )
    assert expanded.width * expanded.height >= min_area
    assert (expanded.x or 0) >= bounds.x()
    assert (expanded.y or 0) >= bounds.y()
    assert (expanded.x or 0) + expanded.width <= bounds.x() + bounds.width()
    assert (expanded.y or 0) + expanded.height <= bounds.y() + bounds.height()

    spatial_browser = engine.resolve_spatial_geometry(viz_type="webpage", zone="auto")
    sw, sh = engine.get_screen_size()
    assert spatial_browser.width * spatial_browser.height >= 0.18 * sw * sh


def test_browser_address_bar_routes_queries_to_google():
    from vision.ui.browser_window import resolve_address_input

    assert resolve_address_input("how jet engine works") == "https://www.google.com/search?q=how+jet+engine+works"
    assert resolve_address_input("python") == "https://www.google.com/search?q=python"
    assert resolve_address_input("what is python 3.11") == "https://www.google.com/search?q=what+is+python+3.11"
    assert resolve_address_input("github.com") == "https://github.com"
    assert resolve_address_input("en.wikipedia.org/wiki/Jet_engine") == "https://en.wikipedia.org/wiki/Jet_engine"
    assert resolve_address_input("https://example.com") == "https://example.com"
    assert resolve_address_input("localhost:8765") == "http://localhost:8765"
    assert resolve_address_input("127.0.0.1:8766/viz_shell.html") == "http://127.0.0.1:8766/viz_shell.html"


def test_new_hud_uses_empty_space_and_overlays_when_screen_filled(tmp_path):
    from vision.core.layout_engine import LayoutEngine
    from vision.core.storage import StateStore
    from vision.core.viz_manager import VisualizationManager
    from vision.core.workspace_manager import WorkspaceManager

    store = StateStore(db_path=tmp_path / "overlay_layout.db")
    cfg = VisionConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")

    # Fill the 9 spatial slots without rearranging earlier HUDs into a grid
    initial_geos: dict[str, WindowGeometry] = {}
    for idx in range(9):
        res = vm.create_or_replace(
            viz_type="information",
            title=f"HUD {idx}",
            payload={"summary": f"Item {idx}"},
            viz_id=f"hud-{idx}",
        )
        initial_geos[res.viz_id] = res.geometry

    # Verify earlier HUDs were NOT moved into a grid by later creations
    for vid, orig_geo in initial_geos.items():
        assert vm._records[vid].geometry == orig_geo

    # Add more HUDs past screen capacity: must overlay without moving any existing HUD
    bounds = le.get_workspace_bounds()
    for extra in range(9, 12):
        res = vm.create_or_replace(
            viz_type="information",
            title=f"Overlay HUD {extra}",
            payload={"summary": f"Overlay {extra}"},
            viz_id=f"hud-{extra}",
        )
        assert (res.geometry.x or 0) >= bounds.x()
        assert (res.geometry.y or 0) >= bounds.y()
        assert (res.geometry.x or 0) + res.geometry.width <= bounds.x() + bounds.width()
        assert (res.geometry.y or 0) + res.geometry.height <= bounds.y() + bounds.height()

    for vid, orig_geo in initial_geos.items():
        assert vm._records[vid].geometry == orig_geo

    vm.close_visualization(close_all=True)


