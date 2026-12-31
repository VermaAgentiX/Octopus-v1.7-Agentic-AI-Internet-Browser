"""Centralized HUD-to-Browser Instance Registry & Lifecycle Manager.

Enforces a strict one-to-one relationship between each originating HUD
(scoped by ``(research_session_id, originating_hud_id)``) and its dedicated
multi-tab ``BrowserWindow`` instance.
"""

from __future__ import annotations

import hashlib
import re
import threading
import uuid
from typing import TYPE_CHECKING, Any, Optional
from urllib.parse import urlparse

from PySide6.QtCore import QObject, Signal

from vision.core.models import (
    BrowserInstanceRecord,
    BrowserTabRecord,
    SourceClickEvent,
    WindowGeometry,
    WindowMode,
    _validate_http_url,
)
from vision.core.storage import StateStore, utc_now_iso

if TYPE_CHECKING:
    from vision.core.layout_engine import LayoutEngine
    from vision.core.viz_manager import VisualizationManager
    from vision.core.workspace_manager import WorkspaceManager
    from vision.ui.browser_window import BrowserWindow


def _slugify(value: str, fallback: str = "hud") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", (value or "").strip()).strip("-").lower()
    return cleaned[:28] or fallback


def _normalize_url(url: str) -> str:
    text = (url or "").strip()
    if not text:
        return ""
    parsed = urlparse(text)
    if not parsed.scheme or not parsed.netloc:
        return text.rstrip("/").lower()
    path = (parsed.path or "").rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}{query}"


def _derive_source_id(url: str, source_id: str = "") -> str:
    sid = (source_id or "").strip()
    if sid:
        return sid
    norm = _normalize_url(url)
    digest = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:10]
    return f"src-{digest}"


def _is_qt_object_valid(obj: Any) -> bool:
    if obj is None:
        return False
    try:
        import shiboken6

        if not shiboken6.isValid(obj):
            return False
    except Exception:
        pass
    try:
        _ = obj.isVisible()
        if getattr(obj, "_is_closed", False):
            return False
        if getattr(obj, "instance_state", "active") in {"closed", "unavailable"}:
            return False
        return True
    except RuntimeError:
        return False


class BrowserInstanceManager(QObject):
    """Maintains strict 1:1 HUD-to-Browser instance mappings and tab/source associations."""

    registry_changed = Signal()

    def __init__(
        self,
        workspace: WorkspaceManager,
        layout_engine: LayoutEngine,
        store: StateStore,
        viz_manager: Optional[VisualizationManager] = None,
    ) -> None:
        super().__init__()
        self.workspace = workspace
        self.layout_engine = layout_engine
        self.store = store
        self.viz_manager = viz_manager

        self._lock = threading.RLock()
        self._records: dict[tuple[str, str], BrowserInstanceRecord] = {}
        self._browsers: dict[tuple[str, str], BrowserWindow] = {}
        self._browser_id_index: dict[str, tuple[str, str]] = {}
        self._hud_sources: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._hud_titles: dict[tuple[str, str], str] = {}

    @staticmethod
    def normalize_session_id(research_session_id: str | None) -> str:
        return (research_session_id or "default").strip() or "default"

    @classmethod
    def make_key(
        cls,
        originating_hud_id: str,
        research_session_id: str | None = None,
    ) -> tuple[str, str]:
        hid = (originating_hud_id or "").strip()
        if not hid:
            raise ValueError("originating_hud_id must be non-empty.")
        return (cls.normalize_session_id(research_session_id), hid)

    def resolve_session_for_hud(
        self,
        originating_hud_id: str,
        research_session_id: str | None = None,
    ) -> str:
        """Resolve explicit session ID or infer it from the originating HUD / active registry."""
        explicit = (research_session_id or "").strip()
        if explicit:
            return explicit
        hid = (originating_hud_id or "").strip()
        if not hid:
            return "default"

        # 1. Check VisualizationManager record for the originating HUD
        if self.viz_manager is not None:
            rec = self.viz_manager._records.get(hid)
            if rec is not None and getattr(rec, "research_session_id", ""):
                return self.normalize_session_id(rec.research_session_id)

        # 2. Check HudCoordinator native HUDs
        coord = getattr(self.workspace, "hud_coordinator", None)
        if coord is not None and hasattr(coord, "_huds"):
            for h in coord._huds.values():
                if getattr(h, "hud_id", None) == hid:
                    return self.normalize_session_id(getattr(h, "research_session_id", "default"))

        # 3. Check unique active association in registry
        with self._lock:
            matching_sessions = [sid for (sid, h) in self._records if h == hid]
            if len(matching_sessions) == 1:
                return matching_sessions[0]

        ctx_mgr = getattr(self.workspace, "context_manager", None)
        if ctx_mgr is not None and getattr(ctx_mgr, "active_session_id", ""):
            return self.normalize_session_id(ctx_mgr.active_session_id)
        return "default"

    def resolve_hud_title(
        self,
        originating_hud_id: str,
        *,
        research_session_id: str | None = None,
        explicit_title: str = "",
    ) -> str:
        if (explicit_title or "").strip():
            return explicit_title.strip()
        sid = self.resolve_session_for_hud(originating_hud_id, research_session_id)
        key = (sid, originating_hud_id.strip())
        with self._lock:
            if key in self._hud_titles and self._hud_titles[key]:
                return self._hud_titles[key]
        if self.viz_manager is not None:
            rec = self.viz_manager._records.get(originating_hud_id)
            if rec is not None and rec.title:
                return rec.title
        coord = getattr(self.workspace, "hud_coordinator", None)
        if coord is not None and hasattr(coord, "_huds"):
            for h in coord._huds.values():
                if getattr(h, "hud_id", None) == originating_hud_id:
                    t = getattr(h, "_title", "") or h.windowTitle()
                    if t:
                        return str(t).replace("VISION // ", "").strip()
        return originating_hud_id

    def register_hud(
        self,
        originating_hud_id: str,
        *,
        title: str = "",
        research_session_id: str | None = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> None:
        """Register HUD identity, topic title, and optional initial sources."""
        hid = (originating_hud_id or "").strip()
        if not hid:
            return
        sid = self.normalize_session_id(research_session_id)
        key = (sid, hid)
        with self._lock:
            if title.strip():
                self._hud_titles[key] = title.strip()
            if sources:
                existing = self._hud_sources.setdefault(key, [])
                seen = {_normalize_url(str(x.get("url") or x.get("source_url") or "")) for x in existing}
                for src in sources:
                    if not isinstance(src, dict):
                        continue
                    url = str(src.get("url") or src.get("source_url") or "").strip()
                    norm = _normalize_url(url)
                    if not norm or norm in seen:
                        continue
                    seen.add(norm)
                    existing.append(dict(src))

    def associate_source_with_hud(
        self,
        originating_hud_id: str,
        source_url: str,
        *,
        source_id: str = "",
        source_title: str = "",
        research_session_id: str | None = None,
    ) -> str:
        """Associate a source URL/ID with an originating HUD and return resolved source_id."""
        clean_url = _validate_http_url(source_url)
        sid = self.resolve_session_for_hud(originating_hud_id, research_session_id)
        key = self.make_key(originating_hud_id, sid)
        resolved_source_id = _derive_source_id(clean_url, source_id)
        norm_url = _normalize_url(clean_url)

        with self._lock:
            sources = self._hud_sources.setdefault(key, [])
            matched = next(
                (
                    s
                    for s in sources
                    if (s.get("source_id") and s.get("source_id") == resolved_source_id)
                    or _normalize_url(str(s.get("url") or s.get("source_url") or "")) == norm_url
                ),
                None,
            )
            if matched is None:
                sources.append(
                    {
                        "source_id": resolved_source_id,
                        "url": clean_url,
                        "title": (source_title or "").strip(),
                    }
                )
            else:
                if source_id.strip():
                    matched["source_id"] = source_id.strip()
                    resolved_source_id = source_id.strip()
                elif matched.get("source_id"):
                    resolved_source_id = str(matched["source_id"])

            rec = self._records.get(key)
            if rec is not None and resolved_source_id not in rec.source_ids:
                rec.source_ids.append(resolved_source_id)
                rec.last_used_at = utc_now_iso()
                self.store.save_hud_browser_association(rec)

        return resolved_source_id

    def get_hud_sources(
        self,
        originating_hud_id: str,
        *,
        research_session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sid = self.resolve_session_for_hud(originating_hud_id, research_session_id)
        key = self.make_key(originating_hud_id, sid)
        with self._lock:
            return [dict(s) for s in self._hud_sources.get(key, [])]

    def get_record_for_hud(
        self,
        originating_hud_id: str,
        *,
        research_session_id: str | None = None,
    ) -> BrowserInstanceRecord | None:
        sid = self.resolve_session_for_hud(originating_hud_id, research_session_id)
        key = self.make_key(originating_hud_id, sid)
        with self._lock:
            rec = self._records.get(key)
            if rec is not None:
                return rec.model_copy(deep=True)
        persisted = self.store.get_hud_browser_association(sid, originating_hud_id.strip())
        return persisted

    def get_browser_for_hud(
        self,
        originating_hud_id: str,
        *,
        research_session_id: str | None = None,
        create: bool = False,
        hud_title: str = "",
        restore_if_closed: bool = False,
    ) -> BrowserWindow | None:
        """Return the dedicated live BrowserWindow for a HUD, validating liveness."""
        sid = self.resolve_session_for_hud(originating_hud_id, research_session_id)
        key = self.make_key(originating_hud_id, sid)

        with self._lock:
            br = self._browsers.get(key)
            rec = self._records.get(key)

            if br is not None and _is_qt_object_valid(br):
                return br

            # Live handle is missing or closed/invalid -> mark closed if record exists
            if br is not None or (rec is not None and rec.instance_state == "active"):
                self._browsers.pop(key, None)
                if rec is not None and rec.instance_state not in {"closed", "unavailable"}:
                    rec.instance_state = "unavailable" if br is not None else "closed"
                    rec.last_used_at = utc_now_iso()
                    self.store.save_hud_browser_association(rec)

        if create or restore_if_closed:
            return self.create_browser_for_hud(
                originating_hud_id,
                research_session_id=sid,
                hud_title=hud_title,
            )
        return None

    def get_browser_by_id(self, browser_id: str) -> BrowserWindow | None:
        bid = (browser_id or "").strip()
        if not bid:
            return None
        with self._lock:
            key = self._browser_id_index.get(bid)
            if key is not None:
                br = self._browsers.get(key)
                if _is_qt_object_valid(br):
                    return br
                self._browsers.pop(key, None)
                rec = self._records.get(key)
                if rec is not None and rec.instance_state == "active":
                    rec.instance_state = "unavailable"
                    self.store.save_hud_browser_association(rec)
        return None

    def create_browser_for_hud(
        self,
        originating_hud_id: str,
        *,
        research_session_id: str | None = None,
        hud_title: str = "",
        window_mode: WindowMode | None = None,
        geometry: WindowGeometry | None = None,
        zoom: float = 0.85,
        pinned: bool = False,
    ) -> BrowserWindow:
        """Create (or reuse if already live) the dedicated BrowserWindow for an originating HUD."""
        from vision.ui.browser_window import BrowserWindow

        sid = self.resolve_session_for_hud(originating_hud_id, research_session_id)
        key = self.make_key(originating_hud_id, sid)

        with self._lock:
            existing = self._browsers.get(key)
            if existing is not None and _is_qt_object_valid(existing):
                return existing

            resolved_title = self.resolve_hud_title(
                originating_hud_id,
                research_session_id=sid,
                explicit_title=hud_title,
            )
            self._hud_titles[key] = resolved_title

            prev_rec = self._records.get(key)
            if prev_rec is not None:
                self._browser_id_index.pop(prev_rec.browser_id, None)

            browser_id = f"browser-{_slugify(originating_hud_id)}-{uuid.uuid4().hex[:6]}"
            while browser_id in self._browser_id_index or (
                self.viz_manager is not None and browser_id in self.viz_manager._windows
            ):
                browser_id = f"browser-{_slugify(originating_hud_id)}-{uuid.uuid4().hex[:6]}"

            resolved_mode: WindowMode = window_mode or self.workspace.window_mode
            if geometry is None and resolved_mode == "floating":
                existing_geos: list[WindowGeometry] = []
                if self.viz_manager is not None:
                    existing_geos = [
                        r.geometry
                        for r in self.viz_manager._records.values()
                        if r.window_mode == "floating"
                    ]
                resolved_geo = self.layout_engine.resolve_spatial_geometry(
                    viz_type="webpage",
                    zone="auto",
                    emphasis="secondary",
                    existing_geos=existing_geos,
                )
            else:
                active_count = len(self.viz_manager._windows) if self.viz_manager is not None else len(self._browsers)
                resolved_geo = self.layout_engine.resolve_geometry(
                    requested=geometry,
                    active_count=active_count,
                )
                if geometry is None:
                    resolved_geo = self.layout_engine.ensure_min_browser_geometry(resolved_geo)

            browser = BrowserWindow(
                self.workspace,
                viz_id=browser_id,
                browser_id=browser_id,
                originating_hud_id=originating_hud_id.strip(),
                originating_hud_title=resolved_title,
                research_session_id=sid,
            )
            browser.configure_runtime_mode(allow_close=True)
            browser.apply_hud_settings(self.workspace.hud_settings)
            browser.set_originating_hud(
                originating_hud_id.strip(),
                hud_title=resolved_title,
                research_session_id=sid,
            )
            browser.setGeometry(
                resolved_geo.x or 40,
                resolved_geo.y or 40,
                resolved_geo.width,
                resolved_geo.height,
            )
            browser.set_zoom(float(zoom))
            if pinned:
                browser.set_frozen(True)

            now = utc_now_iso()
            preserved_source_ids = list(prev_rec.source_ids) if prev_rec else []
            for src in self._hud_sources.get(key, []):
                src_id = str(src.get("source_id") or "").strip()
                if src_id and src_id not in preserved_source_ids:
                    preserved_source_ids.append(src_id)

            record = BrowserInstanceRecord(
                browser_id=browser_id,
                originating_hud_id=originating_hud_id.strip(),
                originating_hud_title=resolved_title,
                research_session_id=sid,
                source_ids=preserved_source_ids,
                tab_ids=[],
                active_tab_id="",
                tabs=[],
                created_at=now,
                last_used_at=now,
                instance_state="active",
            )
            self._browsers[key] = browser
            self._records[key] = record
            self._browser_id_index[browser_id] = key

            browser.closed_with_id.connect(lambda _vid, bid=browser_id: self.on_browser_closed(bid))
            browser.tabs_changed.connect(lambda bid=browser_id: self._sync_browser_record(bid))
            browser.state_changed.connect(lambda bid=browser_id, st="active": self._on_browser_state_changed(bid, st))

            if self.viz_manager is not None:
                self.viz_manager._register_managed_browser(
                    browser=browser,
                    viz_id=browser_id,
                    title=browser.windowTitle(),
                    geometry=resolved_geo,
                    window_mode=resolved_mode,
                    research_session_id=sid,
                    originating_hud_id=originating_hud_id.strip(),
                )
            else:
                self.workspace.attach_window(browser, mode=resolved_mode)

            self.store.save_hud_browser_association(record)
            self.registry_changed.emit()
            return browser

    def restore_browser_for_hud(
        self,
        originating_hud_id: str,
        *,
        research_session_id: str | None = None,
        hud_title: str = "",
    ) -> BrowserWindow:
        """Restore an existing hidden/minimized/collapsed browser, or recreate if closed."""
        sid = self.resolve_session_for_hud(originating_hud_id, research_session_id)
        br = self.get_browser_for_hud(
            originating_hud_id,
            research_session_id=sid,
            create=False,
        )
        if br is not None:
            if hasattr(br, "is_collapsed") and br.is_collapsed:
                br.set_collapsed(False)
            br.showNormal()
            br.raise_()
            br.activateWindow()
            self._on_browser_state_changed(br.browser_id, "active")
            return br

        prev = self.get_record_for_hud(originating_hud_id, research_session_id=sid)
        br = self.create_browser_for_hud(
            originating_hud_id,
            research_session_id=sid,
            hud_title=hud_title or (prev.originating_hud_title if prev else ""),
        )
        if prev is not None and prev.tabs:
            for tab in prev.tabs:
                url = tab.current_url or tab.source_url
                if url:
                    br.open_source_tab(
                        url,
                        title=tab.title,
                        source_id=tab.source_id,
                        focus=(tab.tab_id == prev.active_tab_id),
                    )
            self._sync_browser_record(br.browser_id)
        return br

    def open_source_for_hud(
        self,
        event: SourceClickEvent | dict[str, Any],
    ) -> dict[str, Any]:
        """Handle a SourceClickEvent using strict 1:1 HUD-to-Browser routing and multi-tab management."""
        parsed = event if isinstance(event, SourceClickEvent) else SourceClickEvent.model_validate(event)
        sid = self.resolve_session_for_hud(parsed.originating_hud_id, parsed.research_session_id)
        hid = parsed.originating_hud_id.strip()
        key = self.make_key(hid, sid)

        hud_title = self.resolve_hud_title(
            hid,
            research_session_id=sid,
            explicit_title=parsed.originating_hud_title,
        )
        resolved_source_id = self.associate_source_with_hud(
            hid,
            parsed.source_url,
            source_id=parsed.source_id,
            source_title=parsed.source_title,
            research_session_id=sid,
        )

        existing = self.get_browser_for_hud(hid, research_session_id=sid, create=False)
        reused_browser = existing is not None
        browser = existing or self.create_browser_for_hud(
            hid,
            research_session_id=sid,
            hud_title=hud_title,
        )

        if hasattr(browser, "is_collapsed") and browser.is_collapsed:
            browser.set_collapsed(False)

        tab_res = browser.open_source_tab(
            parsed.source_url,
            title=parsed.source_title,
            source_id=resolved_source_id,
            focus=True,
        )
        if hasattr(browser, "set_source_context"):
            browser.set_source_context(parsed.source_title or hud_title, origin_viz_id=hid)

        browser.showNormal()
        browser.raise_()
        browser.activateWindow()

        self._sync_browser_record(browser.browser_id)
        rec = self._records.get(key)
        tab_info = tab_res.get("tab") or {}

        return {
            "ok": True,
            "url": parsed.source_url,
            "source_id": resolved_source_id,
            "originating_hud_id": hid,
            "originating_hud_title": hud_title,
            "research_session_id": sid,
            "browser_id": browser.browser_id,
            "viz_id": browser.viz_id or browser.browser_id,
            "tab_id": tab_info.get("tab_id", ""),
            "reused": reused_browser,
            "reused_tab": bool(tab_res.get("reused_tab", False)),
            "tab_count": browser.get_tab_count(),
            "registry_record": rec.model_dump() if rec is not None else {},
            "browser": browser.get_snapshot() if hasattr(browser, "get_snapshot") else {},
        }

    def on_browser_closed(self, browser_id: str) -> None:
        """Mark the browser association closed/unavailable WITHOUT destroying the originating HUD or its sources."""
        bid = (browser_id or "").strip()
        if not bid:
            return
        with self._lock:
            key = self._browser_id_index.get(bid)
            if key is None:
                return
            self._browsers.pop(key, None)
            rec = self._records.get(key)
            if rec is not None and rec.browser_id == bid:
                rec.instance_state = "closed"
                rec.last_used_at = utc_now_iso()
                self.store.save_hud_browser_association(rec)
        self.registry_changed.emit()

    def on_hud_destroyed(
        self,
        originating_hud_id: str,
        *,
        research_session_id: str | None = None,
        close_browser: bool = False,
    ) -> None:
        """Clean up a permanently closed HUD's browser association without touching unrelated HUD browsers."""
        hid = (originating_hud_id or "").strip()
        if not hid:
            return
        with self._lock:
            if research_session_id is not None and research_session_id.strip():
                keys = [(self.normalize_session_id(research_session_id), hid)]
            else:
                keys = [k for k in list(self._records.keys()) if k[1] == hid]
                if not keys:
                    keys = [(self.resolve_session_for_hud(hid, None), hid)]

            for key in keys:
                rec = self._records.pop(key, None)
                br = self._browsers.pop(key, None)
                self._hud_sources.pop(key, None)
                self._hud_titles.pop(key, None)
                if rec is not None:
                    self._browser_id_index.pop(rec.browser_id, None)
                self.store.delete_hud_browser_association(key[0], key[1])

                if br is not None and _is_qt_object_valid(br):
                    if close_browser:
                        try:
                            br.close()
                        except RuntimeError:
                            pass
                    else:
                        # Detach cleanly so this browser is never mistaken for an active HUD association
                        try:
                            br.originating_hud_id = ""
                        except Exception:
                            pass
        self.registry_changed.emit()

    def _on_browser_state_changed(self, browser_id: str, state: str) -> None:
        with self._lock:
            key = self._browser_id_index.get(browser_id)
            if key is None:
                return
            rec = self._records.get(key)
            if rec is None or rec.browser_id != browser_id:
                return
            if state in {"active", "hidden", "closed", "unavailable"}:
                rec.instance_state = state  # type: ignore[assignment]
                rec.last_used_at = utc_now_iso()
                self.store.save_hud_browser_association(rec)

    def _sync_browser_record(self, browser_id: str) -> None:
        with self._lock:
            key = self._browser_id_index.get(browser_id)
            if key is None:
                return
            rec = self._records.get(key)
            br = self._browsers.get(key)
            if rec is None or br is None or not _is_qt_object_valid(br):
                return
            tab_records: list[BrowserTabRecord] = br.get_tab_records()
            rec.tabs = tab_records
            rec.tab_ids = [t.tab_id for t in tab_records]
            active_tab = next((t for t in tab_records if t.is_active), None)
            rec.active_tab_id = active_tab.tab_id if active_tab else ""
            for t in tab_records:
                if t.source_id and t.source_id not in rec.source_ids:
                    rec.source_ids.append(t.source_id)
            rec.last_used_at = utc_now_iso()
            rec.instance_state = getattr(br, "instance_state", "active")
            self.store.save_hud_browser_association(rec)
        self.registry_changed.emit()

    def list_registry(
        self,
        *,
        research_session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return a serializable snapshot of all registered HUD-to-Browser associations."""
        sid_filter = self.normalize_session_id(research_session_id) if research_session_id else None
        out: list[dict[str, Any]] = []
        with self._lock:
            for (sid, hid), rec in self._records.items():
                if sid_filter and sid != sid_filter:
                    continue
                br = self._browsers.get((sid, hid))
                live = _is_qt_object_valid(br)
                if not live and rec.instance_state == "active":
                    rec.instance_state = "unavailable"
                entry = rec.model_dump()
                entry["is_live"] = live
                out.append(entry)
        return out
