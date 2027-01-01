"""Persistent Visualization Registry & Lifecycle Manager (runs on the Qt GUI thread)."""

from __future__ import annotations

import copy
import uuid
from typing import Any
from urllib.parse import quote_plus, urlparse

from PySide6.QtCore import QObject, Signal

from vision.core.browser_instance_manager import BrowserInstanceManager
from vision.core.layout_engine import LayoutEngine
from vision.core.models import (
    ApplicationStatusResult,
    DensityState,
    PatchMode,
    PresentationPanelSpec,
    PresentVisualizationRequest,
    VisualizationRecord,
    VisualizationResult,
    VizType,
    WindowGeometry,
    WindowMode,
    _validate_http_url,
    validate_viz_payload,
)
from vision.core.storage import StateStore, utc_now_iso
from vision.core.workspace_manager import WorkspaceManager


_SEARCH_ENGINE_TEMPLATES: dict[str, tuple[str, str]] = {
    "duckduckgo": ("DuckDuckGo", "https://duckduckgo.com/?q={query}"),
    "wikipedia": (
        "Wikipedia",
        "https://en.wikipedia.org/w/index.php?fulltext=1&search={query}&title=Special%3ASearch&ns0=1",
    ),
    "bing": ("Bing", "https://www.bing.com/search?q={query}"),
    "youtube": ("YouTube", "https://www.youtube.com/results?search_query={query}"),
    "google": ("Google", "https://www.google.com/search?q={query}"),
    "github": ("GitHub", "https://github.com/search?q={query}"),
    "arxiv": ("arXiv", "https://arxiv.org/search/?query={query}&searchtype=all"),
}


def url_to_title(url: str, idx: int = 0) -> str:
    host = (urlparse(url).hostname or "").replace("www.", "")
    return host or f"Web HUD {idx + 1}"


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
        self._active_source_browser: Any = None
        self._clear_before_next_hud: bool = False
        self.browser_instance_manager = BrowserInstanceManager(
            workspace=workspace,
            layout_engine=layout_engine,
            store=store,
            viz_manager=self,
        )
        self.workspace.browser_instance_manager = self.browser_instance_manager
        self.workspace.set_source_opener(self.open_source_in_browser)

    def _resolve_active_session_id(
        self,
        payload: dict[str, Any] | None = None,
        explicit: str | None = None,
    ) -> str:
        if explicit and str(explicit).strip():
            return str(explicit).strip()
        if isinstance(payload, dict):
            for k in ("research_session_id", "session_id"):
                val = payload.get(k)
                if val and str(val).strip():
                    return str(val).strip()
        ctx = getattr(self.workspace, "context_manager", None)
        if ctx is not None and getattr(ctx, "active_session_id", ""):
            return str(ctx.active_session_id).strip() or "default"
        return "default"

    def _register_managed_browser(
        self,
        *,
        browser: Any,
        viz_id: str,
        title: str,
        geometry: WindowGeometry,
        window_mode: WindowMode,
        research_session_id: str,
        originating_hud_id: str,
    ) -> None:
        """Attach a HUD-scoped BrowserWindow created by BrowserInstanceManager into VisualizationManager."""
        now = utc_now_iso()
        actual_mode = self.workspace.attach_window(browser, mode=window_mode)
        payload = {
            "url": browser.current_url() or "about:blank",
            "browser_id": getattr(browser, "browser_id", viz_id),
            "originating_hud_id": originating_hud_id,
            "originating_hud_title": getattr(browser, "originating_hud_title", ""),
            "research_session_id": research_session_id,
            "pinned": bool(browser.is_frozen()),
        }
        record = VisualizationRecord(
            viz_id=viz_id,
            viz_type="webpage",
            title=title,
            window_mode=actual_mode,
            geometry=geometry,
            research_session_id=research_session_id,
            auto_placed=True,
            pinned=bool(browser.is_frozen()),
            click_through=bool(getattr(browser, "click_through", False)),
            version=1,
            created_at=now,
            updated_at=now,
            payload=payload,
        )
        self._records[viz_id] = record
        self._windows[viz_id] = browser
        browser.url_navigated.connect(self._on_browser_url_navigated)
        browser.title_synced.connect(self._on_browser_title_synced)
        browser.closed_with_id.connect(self._on_window_closed)
        self.store.save_visualization(record, is_open=True)
        self.visualizations_changed.emit()

    def arm_clear_before_next_hud(self) -> None:
        """Mark that previous HUDs should close right before the next new HUD(s) are shown."""
        self._clear_before_next_hud = True

    def _consume_clear_before_next_hud(self) -> bool:
        """Close previous HUDs just before new HUDs are shown when armed for a new search/task."""
        if not self._clear_before_next_hud:
            return False
        self._clear_before_next_hud = False
        if self._windows:
            self.close_visualization(close_all=True)
        hc = getattr(self.workspace, "hud_coordinator", None)
        if hc is not None and hasattr(hc, "close_floating_huds"):
            hc.close_floating_huds()
        return True

    def create_or_replace(
        self,
        viz_type: VizType,
        title: str,
        payload: dict[str, Any],
        viz_id: str | None = None,
        geometry: WindowGeometry | None = None,
        window_mode: WindowMode | None = None,
        research_session_id: str | None = None,
        _skip_auto_visuals: bool = False,
        _zone: SpatialZone = "auto",
        _emphasis: str | None = None,
    ) -> VisualizationResult:
        """Create a new persistent visualization window, or update if viz_id already exists."""
        target_id = (viz_id or "").strip() or f"viz-{uuid.uuid4().hex[:8]}"
        effective_payload = dict(payload)
        resolved_session = self._resolve_active_session_id(effective_payload, research_session_id)
        origin_hud_id = str(effective_payload.get("originating_hud_id") or "").strip()

        if not (viz_type == "webpage" and origin_hud_id):
            self._consume_clear_before_next_hud()

        if target_id in self._windows:
            return self.update_visualization(
                viz_id=target_id,
                mode="replace",
                title=title,
                payload=effective_payload,
                geometry=geometry,
                focus=True,
                expected_viz_type=viz_type,
            )

        # Enforce 1:1 HUD-to-Browser routing if a webpage request is explicitly scoped to an originating HUD
        if viz_type == "webpage" and origin_hud_id:
            existing_br = self.browser_instance_manager.get_browser_for_hud(
                origin_hud_id,
                research_session_id=resolved_session,
                create=False,
            )
            if existing_br is not None:
                res = self.browser_instance_manager.open_source_for_hud(
                    {
                        "source_id": str(effective_payload.get("source_id") or ""),
                        "originating_hud_id": origin_hud_id,
                        "originating_hud_title": str(effective_payload.get("originating_hud_title") or ""),
                        "research_session_id": resolved_session,
                        "source_url": str(effective_payload.get("url") or ""),
                        "source_title": title,
                    }
                )
                b_vid = str(res.get("viz_id") or existing_br.viz_id)
                rec = self._records.get(b_vid)
                return VisualizationResult(
                    ok=True,
                    viz_id=b_vid,
                    viz_type="webpage",
                    title=rec.title if rec else existing_br.windowTitle(),
                    version=rec.version if rec else 1,
                    window_mode=rec.window_mode if rec else "floating",
                    geometry=rec.geometry if rec else WindowGeometry(),
                    message=f"Reused dedicated browser '{b_vid}' for HUD '{origin_hud_id}'.",
                )
            br = self.browser_instance_manager.create_browser_for_hud(
                origin_hud_id,
                research_session_id=resolved_session,
                hud_title=str(effective_payload.get("originating_hud_title") or ""),
                window_mode=window_mode,
                geometry=geometry,
                zoom=float(effective_payload.get("zoom", 0.85)),
                pinned=bool(effective_payload.get("pinned", False)),
            )
            br.open_source_tab(
                str(effective_payload.get("url") or ""),
                title=title,
                source_id=str(effective_payload.get("source_id") or ""),
                focus=True,
            )
            self.browser_instance_manager._sync_browser_record(br.browser_id)
            rec = self._records[br.viz_id]
            return VisualizationResult(
                ok=True,
                viz_id=br.viz_id,
                viz_type="webpage",
                title=rec.title,
                version=rec.version,
                window_mode=rec.window_mode,
                geometry=rec.geometry,
                message=f"Created dedicated browser '{br.viz_id}' for HUD '{origin_hud_id}'.",
            )

        auto_placed = geometry is None
        resolved_mode: WindowMode = window_mode or self.workspace.window_mode
        if geometry is None and resolved_mode == "floating":
            existing_geos = [
                self._live_geometry(self._windows[vid], rec.geometry)
                if vid in self._windows
                else rec.geometry
                for vid, rec in self._records.items()
                if vid != target_id and rec.window_mode == "floating"
            ]
            resolved_geo = self.layout_engine.resolve_spatial_geometry(
                viz_type=viz_type,
                zone=_zone,
                emphasis=_emphasis or ("primary" if len(self._windows) == 0 else "secondary"),
                existing_geos=existing_geos,
            )
        else:
            resolved_geo = self.layout_engine.resolve_geometry(
                requested=geometry,
                active_count=len(self._windows),
                prefer_large=(viz_type in {"dashboard", "comparison", "knowledge_graph"} and len(self._windows) == 0),
            )
            if viz_type == "webpage" and geometry is None:
                resolved_geo = self.layout_engine.ensure_min_browser_geometry(resolved_geo)
        now = utc_now_iso()
        if (
            self.workspace.hud_settings.always_on_top_default
            and "pinned" not in effective_payload
            and viz_type != "webpage"
        ):
            effective_payload["pinned"] = True

        if viz_type == "webpage":
            win = self._create_webpage_window(target_id, title, effective_payload, resolved_geo)
        else:
            effective_payload.setdefault("research_session_id", resolved_session)
            win = self._create_viz_window(target_id, viz_type, title, effective_payload, resolved_geo)
            if hasattr(win, "set_research_session_id"):
                win.set_research_session_id(resolved_session)

        actual_mode = self.workspace.attach_window(win, mode=resolved_mode)
        if actual_mode == "floating" and hasattr(win, "raise_"):
            win.raise_()

        record = VisualizationRecord(
            viz_id=target_id,
            viz_type=viz_type,
            title=title,
            window_mode=actual_mode,
            geometry=resolved_geo,
            research_session_id=resolved_session,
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

        if viz_type != "webpage":
            self.browser_instance_manager.register_hud(
                target_id,
                title=title,
                research_session_id=resolved_session,
                sources=effective_payload.get("sources") if isinstance(effective_payload.get("sources"), list) else None,
            )

        self.store.save_visualization(self._records[target_id], is_open=True)
        self.visualizations_changed.emit()

        if (
            not _skip_auto_visuals
            and self.workspace.visual_engine is not None
            and viz_type in {"information", "research", "comparison"}
            and not effective_payload.get("disable_auto_visuals")
        ):
            payload_entities: list[str] = []
            for fact in effective_payload.get("facts") or []:
                if isinstance(fact, dict) and fact.get("value"):
                    val = str(fact["value"]).strip()
                    if 2 <= len(val) <= 60:
                        payload_entities.append(val)
            for tag in effective_payload.get("tags") or []:
                if isinstance(tag, str) and tag.strip():
                    payload_entities.append(tag.strip())
            payload_urls = [
                str(src.get("url") or "").strip()
                for src in (effective_payload.get("sources") or [])
                if isinstance(src, dict) and str(src.get("url") or "").startswith(("http://", "https://"))
            ]
            self.workspace.visual_engine.process_request(
                target_id=target_id,
                user_request=str(effective_payload.get("query") or title),
                entities=payload_entities[:8],
                search_results=list(effective_payload.get("results") or []),
                page_urls=payload_urls[:4],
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
        from vision.ui.browser_window import BrowserWindow

        origin_hud_id = str(payload.get("originating_hud_id") or "").strip()
        origin_hud_title = str(payload.get("originating_hud_title") or "").strip()
        session_id = str(payload.get("research_session_id") or "default").strip() or "default"
        win = BrowserWindow(
            self.workspace,
            viz_id=viz_id,
            browser_id=viz_id,
            originating_hud_id=origin_hud_id,
            originating_hud_title=origin_hud_title,
            research_session_id=session_id,
        )
        win.configure_runtime_mode()
        if hasattr(win, "apply_hud_settings"):
            win.apply_hud_settings(self.workspace.hud_settings)
        if origin_hud_id:
            win.set_originating_hud(
                origin_hud_id,
                hud_title=origin_hud_title,
                research_session_id=session_id,
            )
        else:
            win.setWindowTitle(title)
        win.setGeometry(geometry.x or 40, geometry.y or 40, geometry.width, geometry.height)
        win.navigate_to(payload["url"])
        win.set_zoom(float(payload.get("zoom", 0.85)))
        if "pinned" in payload:
            win.set_frozen(bool(payload.get("pinned")))
        if payload.get("click_through") and hasattr(win, "set_click_through"):
            win.set_click_through(True)
        win.url_navigated.connect(self._on_browser_url_navigated)
        win.title_synced.connect(self._on_browser_title_synced)
        win.closed_with_id.connect(self._on_window_closed)
        return win

    def _on_browser_url_navigated(self, viz_id: str, url: str) -> None:
        rec = self._records.get(viz_id)
        if rec is not None and rec.viz_type == "webpage":
            rec.payload["url"] = url
            rec.updated_at = utc_now_iso()

    def _on_browser_title_synced(self, viz_id: str, page_title: str) -> None:
        rec = self._records.get(viz_id)
        if rec is not None and rec.viz_type == "webpage" and page_title:
            rec.payload["page_title"] = page_title

    def _create_viz_window(
        self,
        viz_id: str,
        viz_type: VizType,
        title: str,
        payload: dict[str, Any],
        geometry: WindowGeometry,
    ) -> Any:
        from vision.viz.viz_window import VisualizationWindow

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
        if hasattr(win, "set_peer_rects_provider"):
            win.set_peer_rects_provider(self._get_peer_rects_for)
        if hasattr(win, "set_open_url_handler"):
            win.set_open_url_handler(self.open_source_in_browser)
        win.setGeometry(geometry.x or 40, geometry.y or 40, geometry.width, geometry.height)
        win.closed_with_id.connect(self._on_window_closed)
        if hasattr(win, "ui_event_received"):
            win.ui_event_received.connect(self._on_viz_ui_event)
        return win

    def _on_viz_ui_event(self, viz_id: str, data: dict[str, Any]) -> None:
        """Handle interactive knowledge dimension & graph node exploration clicks from HUDs."""
        ke = getattr(self.workspace, "contextual_knowledge", None)
        if ke is None or not isinstance(data, dict):
            return
        evt = str(data.get("event") or "")
        payload = data.get("data") if isinstance(data.get("data"), dict) else {}
        plan_id = str(payload.get("plan_id") or "") or None
        try:
            if evt == "explore_dimension":
                dim_id = str(payload.get("dimension_id") or "")
                level = int(payload.get("level") or 2)
                if dim_id:
                    res = ke.expand_dimension(plan_id, dim_id, level=level)
                    hud = res.get("hud") or {}
                    if hud.get("viz_type") and hud.get("content") is not None:
                        self.create_or_replace(
                            viz_type=hud["viz_type"],
                            title=str(hud.get("title") or dim_id),
                            payload=validate_viz_payload(hud["viz_type"], hud["content"]),
                            viz_id=hud.get("viz_id"),
                        )
            elif evt in {"explore_concept", "open_node_hud"}:
                concept = str(payload.get("concept") or payload.get("label") or "").strip()
                dim_id = str(payload.get("dimension_id") or "").strip()
                if evt == "open_node_hud" and dim_id and not concept:
                    res = ke.expand_dimension(plan_id, dim_id, level=2)
                    hud = res.get("hud") or {}
                elif concept:
                    res = ke.explore_related_concept(plan_id, concept, node_id=payload.get("node_id"))
                    hud = res.get("concept_hud") or {}
                else:
                    return
                if hud.get("viz_type") and hud.get("content") is not None:
                    self.create_or_replace(
                        viz_type=hud["viz_type"],
                        title=str(hud.get("title") or concept or "Concept"),
                        payload=validate_viz_payload(hud["viz_type"], hud["content"]),
                        viz_id=hud.get("viz_id"),
                    )
            elif evt == "expand_graph_node":
                concept = str(payload.get("concept") or payload.get("label") or "").strip()
                if concept:
                    res = ke.explore_related_concept(plan_id, concept, node_id=payload.get("node_id"))
                    g_id = res.get("graph_viz_id") or viz_id
                    if g_id in self._windows and res.get("updated_graph"):
                        self.update_visualization(
                            viz_id=g_id,
                            mode="replace",
                            payload=res["updated_graph"],
                            focus=False,
                        )
        except Exception:
            return

    def _get_peer_rects_for(self, self_viz_id: str) -> list[tuple[Any, bool]]:
        peers: list[tuple[Any, bool]] = []
        for vid, w in self._windows.items():
            if vid == self_viz_id:
                continue
            try:
                if not w.isVisible():
                    continue
                rec = self._records.get(vid)
                is_prio = bool(rec.pinned) if rec else False
                peers.append((w.geometry(), is_prio))
            except RuntimeError:
                continue
        return peers

    def set_density_state(self, viz_id: str, state: DensityState) -> dict[str, Any]:
        win = self._windows.get(viz_id)
        if win is None:
            raise KeyError(f"Visualization '{viz_id}' not found.")
        if hasattr(win, "set_density_state"):
            win.set_density_state(state, manual=True)
        return self.get_visualization_status(viz_id)

    def filter_visualization(
        self,
        viz_id: str,
        *,
        query: str = "",
        filters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        win = self._windows.get(viz_id)
        if win is None:
            raise KeyError(f"Visualization '{viz_id}' not found.")
        if hasattr(win, "apply_filter"):
            win.apply_filter(query=query, filters=filters)
        return {"ok": True, "viz_id": viz_id, "query": query, "filters": filters or {}}

    def run_graph_action(self, viz_id: str, action_payload: dict[str, Any]) -> bool:
        win = self._windows.get(viz_id)
        if win is not None and hasattr(win, "run_graph_action"):
            win.run_graph_action(action_payload)
            return True
        return False

    def update_section(
        self,
        viz_id: str,
        *,
        section_key: str,
        content: Any,
        mode: PatchMode = "merge",
    ) -> VisualizationResult:
        return self.update_visualization(
            viz_id=viz_id,
            mode=mode,
            payload={section_key: content},
            focus=False,
        )

    def switch_viz_type(
        self,
        viz_id: str,
        *,
        new_viz_type: VizType,
        payload: dict[str, Any] | None = None,
        title: str | None = None,
    ) -> VisualizationResult:
        rec = self._records.get(viz_id)
        if rec is None:
            raise KeyError(f"Visualization '{viz_id}' not found.")
        clean_payload = validate_viz_payload(new_viz_type, payload if payload is not None else rec.payload)
        return self.update_visualization(
            viz_id=viz_id,
            mode="replace",
            title=title or rec.title,
            payload=clean_payload,
            expected_viz_type=new_viz_type,
        )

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

        diff = None
        new_payload = copy.deepcopy(record.payload)
        if payload:
            if mode == "replace":
                new_payload = copy.deepcopy(payload)
            elif mode == "append":
                new_payload = _append_payload(new_payload, payload)
            else:
                new_payload = _deep_merge(new_payload, payload)

        from vision.core.payload_diff import compute_payload_diff

        diff = compute_payload_diff(record.payload, new_payload)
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

        if diff["identical"] and new_title == record.title:
            if focus:
                win.showNormal()
                win.raise_()
                win.activateWindow()
            return VisualizationResult(
                ok=True,
                viz_id=viz_id,
                viz_type=record.viz_type,
                title=record.title,
                version=record.version,
                window_mode=record.window_mode,
                geometry=new_geo,
                message=f"No changes for '{viz_id}' (v{record.version}).",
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
            if payload and "pinned" in payload:
                record.pinned = bool(payload["pinned"])
                win.set_frozen(record.pinned)
            if payload and "click_through" in payload and hasattr(win, "set_click_through"):
                record.click_through = bool(payload["click_through"])
                win.set_click_through(record.click_through)
        else:
            win.apply_update(
                title=new_title,
                version=record.version,
                mode=mode,
                payload=payload if mode != "replace" else new_payload,
                changed_keys=diff["changed_keys"],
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
                rec = self._records.pop(vid, None)
                if rec is not None and rec.viz_type != "webpage":
                    self.browser_instance_manager.on_hud_destroyed(
                        vid, research_session_id=rec.research_session_id
                    )
                if win is not None:
                    win.close()
                self.store.mark_visualization_closed(vid)
            self.visualizations_changed.emit()
            return {"ok": True, "closed_ids": ids, "remaining_count": 0}

        if not viz_id or viz_id not in self._windows:
            raise KeyError(f"Visualization '{viz_id}' not found.")

        win = self._windows.pop(viz_id)
        rec = self._records.pop(viz_id, None)
        if rec is not None and rec.viz_type != "webpage":
            self.browser_instance_manager.on_hud_destroyed(
                viz_id, research_session_id=rec.research_session_id
            )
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
        """Apply updated HudSettings across workspace, HUDs, and Multi-Search browser HUDs."""
        self.workspace.hud_settings = settings
        self.store.save_hud_settings(settings)
        for win in self._windows.values():
            if hasattr(win, "apply_hud_settings"):
                win.apply_hud_settings(settings)
        for br in self.workspace.primary_browsers + self.workspace.extra_browsers:
            if hasattr(br, "apply_hud_settings"):
                br.apply_hud_settings(settings)

    def show_webpages(
        self,
        pages: list[dict[str, Any]],
        *,
        layout: str = "grid",
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Open or update one or more J.A.R.V.I.S. Browser HUDs and tile them cleanly."""
        from vision.core.models import WebpagePayload

        if not pages:
            return {"ok": False, "error": "Provide at least one page in 'pages'."}

        validated_items: list[tuple[dict[str, Any], dict[str, Any], WindowGeometry | None]] = []
        for idx, item in enumerate(pages):
            url = str(item.get("url") or "").strip()
            validated = WebpagePayload(
                url=url,
                zoom=float(item.get("zoom", 0.85)),
                pinned=bool(item.get("pinned", False)),
            ).model_dump()
            if item.get("click_through"):
                validated["click_through"] = True
            geo_raw = item.get("geometry")
            geo = WindowGeometry.model_validate(geo_raw) if isinstance(geo_raw, dict) else None
            validated_items.append((item, validated, geo))

        created: list[dict[str, Any]] = []
        auto_ids: list[str] = []
        self._consume_clear_before_next_hud()
        for idx, (item, validated, geo) in enumerate(validated_items):
            title = str(item.get("title") or url_to_title(validated["url"], idx)).strip()
            vid = str(item.get("viz_id") or "").strip() or None
            res = self.create_or_replace(
                viz_type="webpage",
                title=title,
                payload=validated,
                viz_id=vid,
                geometry=geo,
                window_mode=window_mode,
            )
            created.append(res.model_dump())
            if geo is None and res.window_mode == "floating":
                auto_ids.append(res.viz_id)

        if auto_ids and layout != "spatial":
            widgets = [self._windows[vid] for vid in auto_ids if vid in self._windows]
            if len(widgets) > 1:
                geos = self.layout_engine.tile_widgets(widgets, layout=layout)  # type: ignore[arg-type]
                for vid, geo in zip(auto_ids, geos):
                    if vid in self._records:
                        self._records[vid].geometry = geo
                        self.store.save_visualization(self._records[vid], is_open=True)
                for entry in created:
                    vid = entry.get("viz_id")
                    if vid in self._records:
                        entry["geometry"] = self._records[vid].geometry.model_dump()
                self.visualizations_changed.emit()

        return {
            "ok": True,
            "count": len(created),
            "layout": layout,
            "webpages": created,
        }

    # --- Source-Aware Browser HUD & Autonomous Multi-Search Controls ---

    def _iter_all_browsers(self) -> list[Any]:
        """Return deduplicated live BrowserWindow instances across Multi-Search and managed HUDs."""
        seen: set[int] = set()
        out: list[Any] = []
        candidates = (
            list(self.workspace.extra_browsers)
            + list(self.workspace.primary_browsers)
            + [
                win
                for vid, win in self._windows.items()
                if self._records.get(vid) is not None and self._records[vid].viz_type == "webpage"
            ]
        )
        for br in candidates:
            try:
                _ = br.isVisible()
            except RuntimeError:
                continue
            ident = id(br)
            if ident not in seen:
                seen.add(ident)
                out.append(br)
        return out

    def _is_live_unfrozen_browser(self, br: Any) -> bool:
        if br is None:
            return False
        try:
            _ = br.isVisible()
            return not br.is_frozen()
        except RuntimeError:
            return False

    def _resolve_target_browser(
        self,
        *,
        viz_id: str | None = None,
        originating_hud_id: str | None = None,
        research_session_id: str | None = None,
        browser_id: str | None = None,
        new_window: bool = False,
    ) -> Any | None:
        if originating_hud_id and str(originating_hud_id).strip():
            return self.browser_instance_manager.get_browser_for_hud(
                str(originating_hud_id).strip(),
                research_session_id=research_session_id,
                create=False,
            )

        lookup_id = (viz_id or browser_id or "").strip()
        if lookup_id:
            if lookup_id in self._windows:
                win = self._windows[lookup_id]
                rec = self._records.get(lookup_id)
                if rec is not None and rec.viz_type == "webpage":
                    return win
            managed = self.browser_instance_manager.get_browser_by_id(lookup_id)
            if managed is not None:
                return managed
            for idx, br in enumerate(self.workspace.primary_browsers + self.workspace.extra_browsers):
                try:
                    if (
                        getattr(br, "viz_id", None) == lookup_id
                        or getattr(br, "browser_id", None) == lookup_id
                        or lookup_id == f"browser-{idx}"
                    ):
                        return br
                except RuntimeError:
                    continue
            return None

        if new_window:
            return None

        # Without an explicit originating_hud_id or viz_id, never hijack another HUD's dedicated browser.
        if self._is_live_unfrozen_browser(self._active_source_browser) and not getattr(
            self._active_source_browser, "originating_hud_id", ""
        ):
            if self._active_source_browser in self._iter_all_browsers():
                return self._active_source_browser

        for br in self._iter_all_browsers():
            if self._is_live_unfrozen_browser(br) and not getattr(br, "originating_hud_id", ""):
                return br
        return None

    def open_source_in_browser(
        self,
        url: str,
        *,
        title: str = "",
        source_viz_id: str | None = None,
        originating_hud_id: str | None = None,
        originating_hud_title: str = "",
        research_session_id: str | None = None,
        source_id: str = "",
        new_window: bool = False,
    ) -> dict[str, Any]:
        """Open a clicked source reference URL inside the originating HUD's dedicated Browser HUD."""
        clean_url = _validate_http_url(url)
        hud_id = (originating_hud_id or source_viz_id or "").strip() or "__standalone__"
        display_title = (title or "").strip() or url_to_title(clean_url)
        session_id = self.browser_instance_manager.resolve_session_for_hud(
            hud_id, research_session_id
        )
        hud_title = (originating_hud_title or "").strip()
        if not hud_title and hud_id != "__standalone__":
            hud_title = self.browser_instance_manager.resolve_hud_title(
                hud_id, research_session_id=session_id
            )
        elif hud_id == "__standalone__" and not hud_title:
            hud_title = "Standalone Sources"

        result = self.browser_instance_manager.open_source_for_hud(
            {
                "source_id": source_id,
                "originating_hud_id": hud_id,
                "originating_hud_title": hud_title,
                "research_session_id": session_id,
                "source_url": clean_url,
                "source_title": display_title,
            }
        )
        b_vid = result.get("viz_id")
        if b_vid and b_vid in self._windows:
            self._active_source_browser = self._windows[b_vid]
        return result

    def control_browser_hud(
        self,
        *,
        action: str = "navigate",
        viz_id: str | None = None,
        originating_hud_id: str | None = None,
        research_session_id: str | None = None,
        source_id: str = "",
        tab_id: str | None = None,
        tab_index: int | None = None,
        new_tab: bool = False,
        url: str | None = None,
        query: str | None = None,
        engine: str = "duckduckgo",
        title: str | None = None,
        zoom: float | None = None,
        pinned: bool | None = None,
        collapsed: bool | None = None,
        geometry: WindowGeometry | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Autonomously create, navigate, search, or control a floating Browser HUD."""
        act = (action or "navigate").strip().lower()
        target_url = (url or "").strip()
        if act == "search" or (query and not target_url):
            q = (query or "").strip()
            if not q:
                return {"ok": False, "error": "Provide 'query' or 'url' for browser action."}
            eng_key = (engine or "duckduckgo").strip().lower()
            eng_label, tpl = _SEARCH_ENGINE_TEMPLATES.get(
                eng_key, _SEARCH_ENGINE_TEMPLATES["duckduckgo"]
            )
            target_url = tpl.replace("{query}", quote_plus(q))
            if not title:
                title = f"{eng_label}: {q[:36]}"

        if target_url:
            target_url = _validate_http_url(target_url)

        hud_scope = (originating_hud_id or "").strip()
        if hud_scope:
            sid = self.browser_instance_manager.resolve_session_for_hud(
                hud_scope, research_session_id
            )
            if act in {"open", "new_tab"} or (new_tab and act in {"navigate", "search"}):
                if not target_url:
                    return {"ok": False, "error": "Provide 'url' or 'query' to open a tab in HUD browser."}
                res = self.open_source_in_browser(
                    target_url,
                    title=title or url_to_title(target_url),
                    originating_hud_id=hud_scope,
                    research_session_id=sid,
                    source_id=source_id,
                )
                target = self._windows.get(res.get("viz_id") or "")
                if target is not None:
                    if zoom is not None:
                        target.set_zoom(max(0.25, min(3.0, float(zoom))))
                    if pinned is not None:
                        target.set_frozen(bool(pinned))
                    if collapsed is not None:
                        target.set_collapsed(bool(collapsed))
                return {**res, "action": act}

        target = self._resolve_target_browser(
            viz_id=viz_id,
            originating_hud_id=hud_scope or None,
            research_session_id=research_session_id,
        )
        if target is None and act in {"navigate", "search", "open", "new_tab"}:
            if not target_url:
                return {"ok": False, "error": "Provide 'url' or 'query' to open a Browser HUD."}
            if hud_scope:
                sid = self.browser_instance_manager.resolve_session_for_hud(
                    hud_scope, research_session_id
                )
                target = self.browser_instance_manager.create_browser_for_hud(
                    hud_scope,
                    research_session_id=sid,
                    window_mode=window_mode,
                    geometry=geometry,
                    zoom=float(zoom if zoom is not None else 0.85),
                    pinned=bool(pinned) if pinned is not None else False,
                )
                target.open_source_tab(
                    target_url,
                    title=title or url_to_title(target_url),
                    source_id=source_id,
                    focus=True,
                )
                self.browser_instance_manager._sync_browser_record(target.browser_id)
                return {
                    "ok": True,
                    "action": act,
                    "viz_id": target.viz_id,
                    "browser_id": target.browser_id,
                    "originating_hud_id": hud_scope,
                    "research_session_id": sid,
                    "browser": target.get_snapshot(),
                }
            res = self.create_or_replace(
                viz_type="webpage",
                title=title or url_to_title(target_url),
                payload={
                    "url": target_url,
                    "zoom": float(zoom if zoom is not None else 0.85),
                    "pinned": bool(pinned) if pinned is not None else False,
                },
                viz_id=viz_id or ("multisearch-browser" if "multisearch-browser" not in self._windows else None),
                geometry=geometry,
                window_mode=window_mode,
            )
            target = self._windows.get(res.viz_id)
            if target is not None:
                self._active_source_browser = target
            return {
                "ok": True,
                "action": act,
                "viz_id": res.viz_id,
                "browser": target.get_snapshot() if target is not None and hasattr(target, "get_snapshot") else {},
            }

        if target is None:
            raise KeyError(f"Browser HUD '{hud_scope or viz_id or 'active'}' not found.")

        vid = getattr(target, "viz_id", None)
        if act in {"open", "new_tab"} and target_url and hasattr(target, "open_source_tab"):
            if hasattr(target, "is_collapsed") and target.is_collapsed:
                target.set_collapsed(False)
            target.open_source_tab(target_url, title=title or "", source_id=source_id, focus=True)
            target.showNormal()
            target.raise_()
            target.activateWindow()
        elif act == "switch_tab" and hasattr(target, "focus_tab"):
            if not target.focus_tab(tab_id=tab_id, index=tab_index):
                return {"ok": False, "action": act, "error": "Requested tab not found."}
        elif act == "close_tab" and hasattr(target, "close_tab"):
            if not target.close_tab(tab_id=tab_id, index=tab_index):
                return {"ok": False, "action": act, "error": "Requested tab not found."}
        elif act in {"navigate", "search", "open"} and target_url:
            if hasattr(target, "is_collapsed") and target.is_collapsed:
                target.set_collapsed(False)
            if title and not getattr(target, "originating_hud_title", ""):
                target.setWindowTitle(title)
            target.navigate_to(target_url)
            target.showNormal()
            target.raise_()
            target.activateWindow()
        elif act == "back":
            moved = target.go_back() if hasattr(target, "go_back") else False
            if not moved:
                return {"ok": False, "action": act, "error": "No back history entry available."}
        elif act == "forward":
            moved = target.go_forward() if hasattr(target, "go_forward") else False
            if not moved:
                return {"ok": False, "action": act, "error": "No forward history entry available."}
        elif act == "reload":
            if hasattr(target, "reload_page"):
                target.reload_page()
            else:
                target._web_view.reload()
        elif act == "zoom" and zoom is not None:
            target.set_zoom(max(0.25, min(3.0, float(zoom))))
        elif act in {"pin", "unpin"}:
            target.set_frozen(act == "pin")
        elif act == "collapse":
            target.set_collapsed(True)
        elif act == "expand":
            target.set_collapsed(False)
            target.set_density_state("expanded", manual=True)
        elif act == "maximize":
            target.set_density_state("maximized", manual=True)
        elif act == "restore":
            target.set_density_state("compact", manual=True)
        elif act == "focus":
            target.showNormal()
            target.raise_()
            target.activateWindow()
        elif act == "close":
            if vid and vid in self._windows:
                return self.close_visualization(viz_id=vid)
            target.close()
            return {"ok": True, "action": "close", "closed_ids": [vid or "browser"]}

        if zoom is not None and act != "zoom":
            target.set_zoom(max(0.25, min(3.0, float(zoom))))
        if pinned is not None and act not in {"pin", "unpin"}:
            target.set_frozen(bool(pinned))
        if collapsed is not None and act not in {"collapse", "expand"}:
            target.set_collapsed(bool(collapsed))
        if geometry is not None:
            geo = self.layout_engine.resolve_geometry(geometry, active_count=len(self._windows))
            target.setGeometry(geo.x or target.x(), geo.y or target.y(), geo.width, geo.height)

        if vid and vid in self._records:
            rec = self._records[vid]
            if title:
                rec.title = title
            if target_url:
                rec.payload["url"] = target_url
            if zoom is not None:
                rec.payload["zoom"] = float(zoom)
            rec.pinned = target.is_frozen()
            rec.version += 1
            rec.updated_at = utc_now_iso()
            self.store.save_visualization(rec, is_open=True)
            self.visualizations_changed.emit()

        if hasattr(target, "originating_hud_id") and getattr(target, "originating_hud_id", ""):
            self.browser_instance_manager._sync_browser_record(target.browser_id)
        if not getattr(target, "originating_hud_id", ""):
            self._active_source_browser = target
        return {
            "ok": True,
            "action": act,
            "viz_id": vid,
            "browser_id": getattr(target, "browser_id", vid),
            "originating_hud_id": getattr(target, "originating_hud_id", ""),
            "browser": target.get_snapshot() if hasattr(target, "get_snapshot") else {},
        }

    def launch_multi_search(
        self,
        *,
        query: str,
        engines: list[str] | None = None,
        layout: str = "grid",
        window_mode: WindowMode | None = None,
        use_existing_browsers: bool = True,
    ) -> dict[str, Any]:
        """Execute a synchronized multi-engine search across Browser HUDs."""
        cleaned = (query or "").strip()
        if not cleaned:
            return {"ok": False, "error": "Query cannot be empty."}
        encoded = quote_plus(cleaned)
        self.store.add_search_query(cleaned, mode="agent_multi_search")

        if use_existing_browsers and not engines and self.workspace.primary_browsers:
            updated: list[dict[str, Any]] = []
            for idx, (br, tpl) in enumerate(zip(self.workspace.primary_browsers, self.workspace.url_templates)):
                try:
                    if not br.is_frozen():
                        url = tpl.replace("{query}", encoded)
                        br.navigate_to(url)
                        br.show()
                        br.raise_()
                        updated.append(br.get_snapshot() if hasattr(br, "get_snapshot") else {"index": idx, "url": url})
                except RuntimeError:
                    continue
            if updated:
                return {"ok": True, "query": cleaned, "mode": "existing_primary_browsers", "count": len(updated), "webpages": updated}

        selected_engines = [e.strip().lower() for e in (engines or ["duckduckgo", "wikipedia", "bing", "youtube"]) if e.strip()]
        pages: list[dict[str, Any]] = []
        for eng in selected_engines:
            label, tpl = _SEARCH_ENGINE_TEMPLATES.get(eng, (eng.title(), "https://duckduckgo.com/?q={query}"))
            pages.append(
                {
                    "viz_id": f"multisearch-{eng}",
                    "title": f"{label}: {cleaned[:28]}",
                    "url": tpl.replace("{query}", encoded),
                }
            )
        res = self.show_webpages(pages, layout=layout, window_mode=window_mode)
        res["query"] = cleaned
        res["engines"] = selected_engines
        return res

    def get_browser_state(
        self,
        *,
        viz_id: str | None = None,
        originating_hud_id: str | None = None,
        research_session_id: str | None = None,
        browser_id: str | None = None,
        include_content: bool = False,
    ) -> dict[str, Any]:
        """Inspect live Browser HUD state (URL, title, tabs, history, HUD registry, optional page text/links)."""
        if viz_id or originating_hud_id or browser_id:
            target = self._resolve_target_browser(
                viz_id=viz_id,
                originating_hud_id=originating_hud_id,
                research_session_id=research_session_id,
                browser_id=browser_id,
            )
            if target is None:
                raise KeyError(
                    f"Browser HUD '{originating_hud_id or viz_id or browser_id}' not found."
                )
            return {
                "ok": True,
                "browser": target.get_snapshot(include_content=include_content) if hasattr(target, "get_snapshot") else {},
            }

        browsers = [
            br.get_snapshot(include_content=include_content)
            for br in self._iter_all_browsers()
            if hasattr(br, "get_snapshot")
        ]
        return {
            "ok": True,
            "count": len(browsers),
            "browsers": browsers,
            "registry": self.browser_instance_manager.list_registry(
                research_session_id=research_session_id
            ),
        }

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
            "density_state": getattr(win, "_density_state", "compact"),
            "geometry": geo.model_dump(),
            "created_at": rec.created_at,
            "updated_at": rec.updated_at,
        }
        if rec.viz_type == "webpage" and hasattr(win, "current_url"):
            entry["current_url"] = win.current_url()
            entry["page_title"] = win.page_title() if hasattr(win, "page_title") else rec.title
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
                if hasattr(win, "animated_hide"):
                    win.animated_hide()
                else:
                    win.hide()
            else:
                if hasattr(win, "animated_show"):
                    win.animated_show()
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
            self._clear_before_next_hud = False
            for vid in list(self._windows.keys()):
                self.close_visualization(viz_id=vid)
            hc = getattr(self.workspace, "hud_coordinator", None)
            if hc is not None and hasattr(hc, "close_floating_huds"):
                hc.close_floating_huds()
        else:
            self._consume_clear_before_next_hud()

        # Put primary-emphasis panel first when using auto/spatial hierarchy
        if request.layout in ("auto", "spatial") and len(validated_specs) > 1:
            priority = {"primary": 0, "secondary": 1, "compact": 2}
            validated_specs.sort(key=lambda pair: priority.get(pair[0].emphasis, 1))

        results: list[dict[str, Any]] = []
        auto_panels: list[tuple[str, PresentationPanelSpec]] = []

        request_session = (
            request.research_session_id
            or (str(request.interactions.get("research_session_id")) if request.interactions.get("research_session_id") else None)
        )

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
                    research_session_id=request_session,
                    _skip_auto_visuals=True,
                    _zone=panel.zone or "auto",
                    _emphasis=panel.emphasis,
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

        # Compute organic spatial constellation (or explicit layout if requested)
        chosen_layout = "spatial" if request.layout in ("auto", "spatial") else request.layout

        if len(auto_panels) >= 2 and chosen_layout != "spatial":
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
            visual_targets = [
                (item, spec)
                for item, (spec, _) in zip(results, validated_specs)
                if item["viz_type"] in {"information", "research", "comparison"}
            ]
            for item, spec in visual_targets[:3]:
                vid = item["viz_id"]
                panel_query = str(
                    spec.content.get("query")
                    or request.interactions.get("user_request")
                    or spec.title
                    or request.title
                )
                panel_summary = str(spec.content.get("summary") or spec.content.get("verdict") or request.plan_summary or "")
                panel_results = list(spec.content.get("results") or [])
                panel_urls = [
                    str(src.get("url") or "").strip()
                    for src in (spec.content.get("sources") or request.sources or [])
                    if isinstance(src, dict) and str(src.get("url") or "").startswith(("http://", "https://"))
                ]
                self.workspace.visual_engine.process_request(
                    target_id=vid,
                    user_request=panel_query,
                    task_context={"title": spec.title, "plan_summary": request.plan_summary},
                    search_results=panel_results,
                    page_urls=panel_urls[:4],
                    final_response=panel_summary,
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
            rec = self._records.pop(viz_id, None)
            if rec is not None and rec.viz_type != "webpage":
                self.browser_instance_manager.on_hud_destroyed(
                    viz_id, research_session_id=rec.research_session_id
                )
            self.store.mark_visualization_closed(viz_id)
            self.visualizations_changed.emit()
