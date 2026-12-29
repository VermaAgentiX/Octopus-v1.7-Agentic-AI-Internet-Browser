"""Persistent Visualization Registry & Lifecycle Manager (runs on the Qt GUI thread)."""

from __future__ import annotations

import copy
import uuid
from typing import Any

from PySide6.QtCore import QObject, Signal

from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import (
    ApplicationStatusResult,
    PatchMode,
    PresentationPanelSpec,
    PresentVisualizationRequest,
    VisualizationRecord,
    VisualizationResult,
    VizType,
    WindowGeometry,
    WindowMode,
    validate_viz_payload,
)
from octopus.core.storage import StateStore, utc_now_iso
from octopus.core.workspace_manager import WorkspaceManager


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge dict fields and smartly combine known list fields by key/id."""
    result = copy.deepcopy(base)
    for key, val in patch.items():
        if isinstance(val, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], val)
        elif isinstance(val, list) and isinstance(result.get(key), list):
            # Upsert list-of-dicts by 'id', 'key', 'filename', or 'name' when present
            existing_list = result[key]
            id_field = next(
                (
                    k
                    for k in ("id", "key", "filename", "name", "url")
                    if existing_list
                    and isinstance(existing_list[0], dict)
                    and k in existing_list[0]
                ),
                None,
            )
            if id_field and all(isinstance(x, dict) and id_field in x for x in val):
                index = {item[id_field]: idx for idx, item in enumerate(existing_list)}
                for item in val:
                    key_val = item[id_field]
                    if key_val in index:
                        existing_list[index[key_val]] = _deep_merge(
                            existing_list[index[key_val]], item
                        )
                    else:
                        index[key_val] = len(existing_list)
                        existing_list.append(copy.deepcopy(item))
            else:
                result[key] = copy.deepcopy(val)
        else:
            result[key] = copy.deepcopy(val)
    return result


def _append_payload(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Append list items in patch onto matching lists in base."""
    result = copy.deepcopy(base)
    for key, val in patch.items():
        if isinstance(val, list) and isinstance(result.get(key), list):
            result[key].extend(copy.deepcopy(val))
        elif isinstance(val, dict) and isinstance(result.get(key), dict):
            result[key] = _append_payload(result[key], val)
        else:
            result[key] = copy.deepcopy(val)
    return result


class VisualizationManager(QObject):
    """Manages creation, incremental updating, listing, and closing of visualization windows."""

    visualizations_changed = Signal()

    def __init__(
        self,
        workspace: WorkspaceManager,
        layout_engine: LayoutEngine,
        store: StateStore,
        web_base_url: str,
    ) -> None:
        super().__init__()
        self.workspace = workspace
        self.layout_engine = layout_engine
        self.store = store
        self.web_base_url = web_base_url.rstrip("/")

        self._records: dict[str, VisualizationRecord] = {}
        self._windows: dict[str, Any] = {}

    def create_or_replace(
        self,
        viz_type: VizType,
        title: str,
        payload: dict[str, Any],
        viz_id: str | None = None,
        geometry: WindowGeometry | None = None,
        window_mode: WindowMode | None = None,
        _skip_auto_visuals: bool = False,
    ) -> VisualizationResult:
        """Create a new persistent visualization window, or update if viz_id already exists."""
        target_id = (viz_id or "").strip() or f"viz-{uuid.uuid4().hex[:8]}"

        if target_id in self._windows:
            return self.update_visualization(
                viz_id=target_id,
                mode="replace",
                title=title,
                payload=payload,
                geometry=geometry,
                focus=True,
                expected_viz_type=viz_type,
            )

        auto_placed = geometry is None
        resolved_mode: WindowMode = window_mode or self.workspace.window_mode
        if geometry is None and resolved_mode == "floating" and viz_type != "webpage":
            existing_geos = [
                rec.geometry
                for rec in self._records.values()
                if rec.window_mode == "floating"
            ]
            resolved_geo = self.layout_engine.resolve_spatial_geometry(
                viz_type=viz_type,
                zone="auto",
                emphasis="primary" if len(self._windows) == 0 else "secondary",
                existing_geos=existing_geos,
            )
        else:
            resolved_geo = self.layout_engine.resolve_geometry(
                requested=geometry,
                active_count=len(self._windows),
                prefer_large=(viz_type in {"dashboard", "comparison", "knowledge_graph"} and len(self._windows) == 0),
            )
        now = utc_now_iso()
        effective_payload = dict(payload)
        if self.workspace.hud_settings.always_on_top_default and "pinned" not in effective_payload:
            effective_payload["pinned"] = True

        if viz_type == "webpage":
            win = self._create_webpage_window(target_id, title, effective_payload, resolved_geo)
        else:
            win = self._create_viz_window(target_id, viz_type, title, effective_payload, resolved_geo)

        actual_mode = self.workspace.attach_window(win, mode=resolved_mode)

        record = VisualizationRecord(
            viz_id=target_id,
            viz_type=viz_type,
            title=title,
            window_mode=actual_mode,
            geometry=resolved_geo,
            auto_placed=auto_placed,
            pinned=bool(effective_payload.get("pinned", False)),
            click_through=bool(effective_payload.get("click_through", False)),
            version=1,
            created_at=now,
            updated_at=now,
            payload=effective_payload,
        )
        self._records[target_id] = record
        self._windows[target_id] = win

        self.store.save_visualization(self._records[target_id], is_open=True)
        self.visualizations_changed.emit()

        if (
            not _skip_auto_visuals
            and self.workspace.visual_engine is not None
            and viz_type in {"information", "research", "comparison"}
            and not effective_payload.get("disable_auto_visuals")
        ):
            self.workspace.visual_engine.process_request(
                target_id=target_id,
                user_request=str(effective_payload.get("query") or title),
                search_results=list(effective_payload.get("results") or []),
                final_response=str(effective_payload.get("summary") or effective_payload.get("verdict") or ""),
            )

        return VisualizationResult(
            ok=True,
            viz_id=target_id,
            viz_type=viz_type,
            title=title,
            version=1,
            window_mode=actual_mode,
            geometry=resolved_geo,
            message=f"Created {viz_type} visualization '{title}'.",
        )

    def _retile_auto_placed_floating(self) -> None:
        """Tile all floating, non-pinned, auto-placed visualizations cleanly without overlap."""
        auto_ids = [
            vid
            for vid, rec in self._records.items()
            if rec.window_mode == "floating" and rec.auto_placed and not rec.pinned and vid in self._windows
        ]
        if len(auto_ids) <= 1:
            return
        widgets = [self._windows[vid] for vid in auto_ids]
        geos = self.layout_engine.tile_widgets(widgets, layout="grid")
        for vid, geo in zip(auto_ids, geos):
            self._records[vid].geometry = geo
            self.store.save_visualization(self._records[vid], is_open=True)

    def _create_webpage_window(
        self,
        viz_id: str,
        title: str,
        payload: dict[str, Any],
        geometry: WindowGeometry,
    ) -> Any:
        from octopus.ui.browser_window import BrowserWindow

        win = BrowserWindow(self.workspace, viz_id=viz_id)
        win.configure_runtime_mode()
        win.setWindowTitle(title)
        win.setGeometry(geometry.x or 40, geometry.y or 40, geometry.width, geometry.height)
        win.navigate_to(payload["url"])
        win.set_zoom(float(payload.get("zoom", 0.85)))
        if payload.get("pinned"):
            win.set_frozen(True)
        win.closed_with_id.connect(self._on_window_closed)
        return win

    def _create_viz_window(
        self,
        viz_id: str,
        viz_type: VizType,
        title: str,
        payload: dict[str, Any],
        geometry: WindowGeometry,
    ) -> Any:
        from octopus.viz.viz_window import VisualizationWindow

        win = VisualizationWindow(
            viz_id=viz_id,
            viz_type=viz_type,
            title=title,
            web_base_url=self.web_base_url,
            initial_payload=payload,
            visual_engine=self.workspace.visual_engine,
        )
        if hasattr(win, "apply_hud_settings"):
            win.apply_hud_settings(self.workspace.hud_settings)
        win.setGeometry(geometry.x or 40, geometry.y or 40, geometry.width, geometry.height)
        win.closed_with_id.connect(self._on_window_closed)
        return win

    def update_visualization(
        self,
        viz_id: str,
        mode: PatchMode = "merge",
        title: str | None = None,
        payload: dict[str, Any] | None = None,
        geometry: WindowGeometry | None = None,
        focus: bool = True,
        expected_viz_type: VizType | None = None,
    ) -> VisualizationResult:
        """Update an existing persistent visualization window in place."""
        record = self._records.get(viz_id)
        win = self._windows.get(viz_id)
        if record is None or win is None:
            raise KeyError(f"Visualization '{viz_id}' not found or already closed.")

        if expected_viz_type is not None and record.viz_type != expected_viz_type:
            # Close and recreate if the agent explicitly switches viz_type on the same ID
            self.close_visualization(viz_id=viz_id)
            return self.create_or_replace(
                viz_type=expected_viz_type,
                title=title or record.title,
                payload=payload or {},
                viz_id=viz_id,
                geometry=geometry or record.geometry,
                window_mode=record.window_mode,
            )

        new_payload = copy.deepcopy(record.payload)
        if payload:
            if mode == "replace":
                new_payload = copy.deepcopy(payload)
            elif mode == "append":
                new_payload = _append_payload(new_payload, payload)
            else:
                new_payload = _deep_merge(new_payload, payload)

        new_title = title or record.title
        new_geo = record.geometry
        if geometry is not None:
            new_geo = self.layout_engine.resolve_geometry(
                requested=geometry,
                active_count=len(self._windows),
            )
            win.setGeometry(
                new_geo.x if new_geo.x is not None else win.x(),
                new_geo.y if new_geo.y is not None else win.y(),
                new_geo.width,
                new_geo.height,
            )

        record.title = new_title
        record.payload = new_payload
        record.geometry = new_geo
        record.version += 1
        record.updated_at = utc_now_iso()

        if record.viz_type == "webpage":
            win.setWindowTitle(new_title)
            if payload and "url" in payload:
                win.navigate_to(payload["url"])
            if payload and "zoom" in payload:
                win.set_zoom(float(payload["zoom"]))
        else:
            win.apply_update(
                title=new_title,
                version=record.version,
                mode=mode,
                payload=payload if mode != "replace" else new_payload,
            )

        if focus:
            win.showNormal()
            win.raise_()
            win.activateWindow()

        self.store.save_visualization(record, is_open=True)
        self.visualizations_changed.emit()

        return VisualizationResult(
            ok=True,
            viz_id=viz_id,
            viz_type=record.viz_type,
            title=record.title,
            version=record.version,
            window_mode=record.window_mode,
            geometry=record.geometry,
            message=f"Updated '{viz_id}' (mode={mode}, v{record.version}).",
        )

    def close_visualization(
        self,
        viz_id: str | None = None,
        close_all: bool = False,
    ) -> dict[str, Any]:
        """Close one visualization by ID or all open visualizations."""
        if close_all:
            ids = list(self._windows.keys())
            for vid in ids:
                win = self._windows.pop(vid, None)
                self._records.pop(vid, None)
                if win is not None:
                    win.close()
                self.store.mark_visualization_closed(vid)
            self.visualizations_changed.emit()
            return {"ok": True, "closed_ids": ids, "remaining_count": 0}

        if not viz_id or viz_id not in self._windows:
            raise KeyError(f"Visualization '{viz_id}' not found.")

        win = self._windows.pop(viz_id)
        self._records.pop(viz_id, None)
        win.close()
        self.store.mark_visualization_closed(viz_id)
        self.visualizations_changed.emit()
        return {"ok": True, "closed_ids": [viz_id], "remaining_count": len(self._windows)}

    def focus_visualization(self, viz_id: str) -> None:
        win = self._windows.get(viz_id)
        if win is not None:
            win.showNormal()
            win.raise_()
            win.activateWindow()

    def set_window_state(
        self,
        viz_id: str,
        *,
        visible: bool | None = None,
        minimized: bool | None = None,
        collapsed: bool | None = None,
        pinned: bool | None = None,
        click_through: bool | None = None,
    ) -> dict[str, Any]:
        """Update window visibility, collapse, minimize, always-on-top, or click-through state."""
        win = self._windows.get(viz_id)
        rec = self._records.get(viz_id)
        if win is None or rec is None:
            raise KeyError(f"Visualization '{viz_id}' not found.")
        if visible is not None:
            win.setVisible(visible)
        if minimized is not None:
            if minimized:
                win.showMinimized()
            else:
                win.showNormal()
                win.raise_()
        if collapsed is not None and hasattr(win, "set_collapsed"):
            win.set_collapsed(collapsed)
        if pinned is not None:
            rec.pinned = pinned
            if hasattr(win, "set_pinned"):
                win.set_pinned(pinned)
            elif hasattr(win, "set_frozen"):
                win.set_frozen(pinned)
            self.store.save_visualization(rec, is_open=True)
        if click_through is not None:
            rec.click_through = click_through
            if hasattr(win, "set_click_through"):
                win.set_click_through(click_through)
            self.store.save_visualization(rec, is_open=True)
        self.visualizations_changed.emit()
        return self.get_visualization_status(viz_id)

    def apply_hud_settings(self, settings: Any) -> None:
        """Apply updated HudSettings across workspace and all live HUD windows."""
        self.workspace.hud_settings = settings
        self.store.save_hud_settings(settings)
        for win in self._windows.values():
            if hasattr(win, "apply_hud_settings"):
                win.apply_hud_settings(settings)

    @staticmethod
    def _live_geometry(win: Any, fallback: WindowGeometry) -> WindowGeometry:
        if bool(getattr(win, "is_collapsed", False)):
            return fallback
        g = win.geometry()
        return WindowGeometry(
            x=g.x(),
            y=g.y(),
            width=max(240, min(3840, g.width())),
            height=max(180, min(2160, g.height())),
        )

    def get_visualization_status(self, viz_id: str, include_payload: bool = False) -> dict[str, Any]:
        rec = self._records.get(viz_id)
        win = self._windows.get(viz_id)
        if rec is None or win is None:
            raise KeyError(f"Visualization '{viz_id}' not found.")
        geo = self._live_geometry(win, rec.geometry)
        entry: dict[str, Any] = {
            "ok": True,
            "viz_id": rec.viz_id,
            "viz_type": rec.viz_type,
            "title": rec.title,
            "version": rec.version,
            "window_mode": rec.window_mode,
            "pinned": rec.pinned,
            "click_through": rec.click_through,
            "visible": win.isVisible(),
            "minimized": win.isMinimized(),
            "collapsed": bool(getattr(win, "is_collapsed", False)),
            "geometry": geo.model_dump(),
            "created_at": rec.created_at,
            "updated_at": rec.updated_at,
        }
        if include_payload:
            entry["payload"] = rec.payload
        return entry

    def list_visualizations(self, include_payloads: bool = False) -> list[dict[str, Any]]:
        return [
            self.get_visualization_status(vid, include_payload=include_payloads)
            for vid in list(self._records.keys())
            if vid in self._windows
        ]

    def minimize_all(self, hide: bool) -> None:
        for win in self._windows.values():
            if hide:
                win.hide()
            else:
                win.show()

    def list_records(self) -> list[VisualizationRecord]:
        return list(self._records.values())

    def get_status(self, include_payloads: bool = False) -> ApplicationStatusResult:
        viz_list: list[dict[str, Any]] = []
        for vid, rec in self._records.items():
            win = self._windows.get(vid)
            geo = self._live_geometry(win, rec.geometry) if win is not None else rec.geometry
            entry: dict[str, Any] = {
                "viz_id": rec.viz_id,
                "viz_type": rec.viz_type,
                "title": rec.title,
                "version": rec.version,
                "window_mode": rec.window_mode,
                "pinned": rec.pinned,
                "geometry": geo.model_dump(),
                "created_at": rec.created_at,
                "updated_at": rec.updated_at,
            }
            if include_payloads:
                entry["payload"] = rec.payload
            viz_list.append(entry)

        bounds = self.layout_engine.get_workspace_bounds()
        return ApplicationStatusResult(
            ok=True,
            window_mode=self.workspace.window_mode,
            screen_width=self.workspace.screen_width,
            screen_height=self.workspace.screen_height,
            available_bounds={
                "x": bounds.x(),
                "y": bounds.y(),
                "width": bounds.width(),
                "height": bounds.height(),
            },
            mcp_url=self.workspace.mcp_url,
            web_assets_url=self.workspace.web_assets_url,
            classic_browsers=self.workspace.get_classic_browser_snapshots(),
            visualizations=viz_list,
        )

    def arrange_workspace(
        self,
        layout: str = "grid",
        placements: list[dict[str, Any]] | None = None,
        include_browsers: bool = True,
    ) -> dict[str, Any]:
        """Arrange active visualization and/or browser windows cleanly on screen."""
        arranged: list[dict[str, Any]] = []

        if placements:
            for item in placements:
                target_id = str(item.get("viz_id", ""))
                win = self._windows.get(target_id)
                rec = self._records.get(target_id)
                if win is None or rec is None:
                    continue
                geo_in = WindowGeometry.model_validate(
                    {k: v for k, v in item.items() if k != "viz_id"}
                )
                resolved = self.layout_engine.resolve_geometry(geo_in, active_count=0)
                win.setGeometry(
                    resolved.x or 0, resolved.y or 0, resolved.width, resolved.height
                )
                win.showNormal()
                win.raise_()
                rec.geometry = resolved
                self.store.save_visualization(rec, is_open=True)
                arranged.append({"viz_id": target_id, "geometry": resolved.model_dump()})
            self.visualizations_changed.emit()
            return {"ok": True, "layout": "custom", "arranged": arranged}

        targets: list[tuple[str | None, Any]] = [
            (vid, win) for vid, win in self._windows.items()
        ]
        if include_browsers:
            for idx, br in enumerate(
                self.workspace.primary_browsers + self.workspace.extra_browsers
            ):
                targets.append((f"browser-{idx}", br))
            if self.workspace.gpt_enabled and self.workspace.chatgpt_window is not None:
                targets.append(("chatgpt", self.workspace.chatgpt_window))

        widgets = [w for _, w in targets]
        geos = self.layout_engine.tile_widgets(widgets, layout=layout)  # type: ignore[arg-type]
        for (ident, win), geo in zip(targets, geos):
            win.showNormal()
            win.raise_()
            if ident in self._records:
                self._records[ident].geometry = geo
                self.store.save_visualization(self._records[ident], is_open=True)
            arranged.append({"id": ident, "geometry": geo.model_dump()})

        self.visualizations_changed.emit()
        return {"ok": True, "layout": layout, "arranged": arranged}

    def present_visualization(
        self,
        request: PresentVisualizationRequest,
    ) -> dict[str, Any]:
        """Execute an autonomous single- or multi-panel agent presentation plan."""
        panels: list[PresentationPanelSpec] = list(request.panels)
        if not panels and request.viz_type is not None:
            panels = [
                PresentationPanelSpec(
                    viz_id=request.viz_id,
                    viz_type=request.viz_type,
                    title=request.title,
                    content=request.content or {},
                    components=request.components,
                    sources=request.sources,
                    interactions=request.interactions,
                    geometry=request.geometry,
                    window_mode=request.window_mode,
                    emphasis="compact" if request.viz_type == "information" else "primary",
                )
            ]

        # Validate every panel payload up front before mutating any window state
        validated_specs: list[tuple[PresentationPanelSpec, dict[str, Any]]] = []
        for idx, panel in enumerate(panels):
            merged_sources = panel.sources or (request.sources if idx == 0 else [])
            merged_components = panel.components or (request.components if idx == 0 else [])
            merged_interactions = {**request.interactions, **panel.interactions}
            clean_payload = validate_viz_payload(
                panel.viz_type,
                panel.content,
                extra_sources=merged_sources,
                extra_components=merged_components,
                interactions=merged_interactions,
            )
            validated_specs.append((panel, clean_payload))

        if request.replace_existing:
            for vid in list(self._windows.keys()):
                self.close_visualization(viz_id=vid)

        # Put primary-emphasis panel first when using auto/spatial hierarchy
        if request.layout in ("auto", "spatial") and len(validated_specs) > 1:
            priority = {"primary": 0, "secondary": 1, "compact": 2}
            validated_specs.sort(key=lambda pair: priority.get(pair[0].emphasis, 1))

        results: list[dict[str, Any]] = []
        auto_panels: list[tuple[str, PresentationPanelSpec]] = []

        for panel, clean_payload in validated_specs:
            target_id = (panel.viz_id or "").strip() or None
            resolved_mode = panel.window_mode or request.window_mode
            if target_id and target_id in self._windows and request.update_existing:
                update_mode: PatchMode = (
                    "merge" if panel.interactions.get("update_mode") == "merge" else "replace"
                )
                res = self.update_visualization(
                    viz_id=target_id,
                    mode=update_mode,
                    title=panel.title,
                    payload=clean_payload,
                    geometry=panel.geometry,
                    focus=bool(panel.interactions.get("focus", True)),
                    expected_viz_type=panel.viz_type,
                )
            else:
                res = self.create_or_replace(
                    viz_type=panel.viz_type,
                    title=panel.title,
                    payload=clean_payload,
                    viz_id=target_id,
                    geometry=panel.geometry,
                    window_mode=resolved_mode,
                    _skip_auto_visuals=True,
                )

            if panel.geometry is None and res.window_mode == "floating":
                auto_panels.append((res.viz_id, panel))

            if any(k in panel.interactions for k in ("collapsed", "pinned", "click_through")):
                self.set_window_state(
                    res.viz_id,
                    collapsed=panel.interactions.get("collapsed"),
                    pinned=panel.interactions.get("pinned"),
                    click_through=panel.interactions.get("click_through"),
                )
            results.append(res.model_dump())

        # Compute organic spatial constellation (or explicit layout if specified)
        chosen_layout = "spatial" if request.layout in ("auto", "spatial") else request.layout

        if len(auto_panels) >= 2:
            if chosen_layout == "spatial":
                specs_for_spatial = [
                    (p.viz_type, p.zone or "auto", p.emphasis) for _, p in auto_panels
                ]
                geos = self.layout_engine.compute_spatial_rects(specs_for_spatial)
                for (vid, _p), geo in zip(auto_panels, geos):
                    win = self._windows.get(vid)
                    if win is not None:
                        win.setGeometry(geo.x or 0, geo.y or 0, geo.width, geo.height)
                    if vid in self._records:
                        self._records[vid].geometry = geo
                        self.store.save_visualization(self._records[vid], is_open=True)
            else:
                widgets = [self._windows[vid] for vid, _ in auto_panels if vid in self._windows]
                geos = self.layout_engine.tile_widgets(widgets, layout=chosen_layout)  # type: ignore[arg-type]
                for (vid, _), geo in zip(auto_panels, geos):
                    if vid in self._records:
                        self._records[vid].geometry = geo
                        self.store.save_visualization(self._records[vid], is_open=True)
            for item in results:
                if item["viz_id"] in self._records:
                    item["geometry"] = self._records[item["viz_id"]].geometry.model_dump()
            self.visualizations_changed.emit()

        if (
            self.workspace.visual_engine is not None
            and not request.interactions.get("disable_auto_visuals")
        ):
            primary_target = next(
                (
                    item["viz_id"]
                    for item in results
                    if item["viz_type"] in {"information", "research", "comparison"}
                ),
                None,
            )
            if primary_target is not None:
                user_req = str(
                    request.interactions.get("user_request")
                    or request.title
                )
                combined_results: list[dict[str, Any]] = []
                combined_summary: list[str] = []
                if request.plan_summary:
                    combined_summary.append(request.plan_summary)
                for p, clean_p in validated_specs:
                    if isinstance(clean_p.get("results"), list):
                        combined_results.extend(clean_p["results"])
                    if clean_p.get("summary"):
                        combined_summary.append(str(clean_p["summary"]))
                self.workspace.visual_engine.process_request(
                    target_id=primary_target,
                    user_request=user_req,
                    task_context={"title": request.title, "plan_summary": request.plan_summary},
                    search_results=combined_results,
                    final_response=" ".join(combined_summary),
                )

        return {
            "ok": True,
            "title": request.title,
            "plan_summary": request.plan_summary,
            "layout": chosen_layout,
            "panel_count": len(results),
            "panels": results,
        }

    def _on_window_closed(self, viz_id: str) -> None:
        if viz_id in self._windows:
            self._windows.pop(viz_id, None)
            self._records.pop(viz_id, None)
            self.store.mark_visualization_closed(viz_id)
            self.visualizations_changed.emit()
