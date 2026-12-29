"""Central VisualEngine orchestrating decision, async retrieval, caching, HUDs, and voice."""

from __future__ import annotations

from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtGui import QImage

from octopus.core.models import VisualSettings
from octopus.core.storage import StateStore
from octopus.visual.image_cache import ImageCache
from octopus.visual.image_loader import DownloaderFn, ImageLoader
from octopus.visual.image_search import ImageMetadata, ImageSearchClient
from octopus.visual.visual_decision import VisualContext, VisualDecisionEngine
from octopus.voice.speech_queue import SpeechPriority


class _SearchSignals(QObject):
    finished = Signal(int, str, object, object)  # req_id, target_id, VisualContext, list[ImageMetadata]
    failed = Signal(int, str, str)                # req_id, target_id, err


class _VisualSearchRunnable(QRunnable):
    """Background worker executing image metadata discovery off the Qt GUI thread."""

    def __init__(
        self,
        req_id: int,
        target_id: str,
        decision: VisualContext,
        search_client: ImageSearchClient,
        existing_results: list[dict[str, Any]],
        page_urls: list[str],
        is_cancelled: Callable[[int], bool],
        signals: _SearchSignals,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self.req_id = req_id
        self.target_id = target_id
        self.decision = decision
        self.search_client = search_client
        self.existing_results = existing_results
        self.page_urls = page_urls
        self.is_cancelled = is_cancelled
        self.signals = signals

    def run(self) -> None:
        if self.is_cancelled(self.req_id):
            return
        try:
            items = self.search_client.search_images(
                self.decision.search_queries,
                max_images=self.decision.max_images,
                existing_results=self.existing_results,
                page_urls=self.page_urls,
            )
            if not self.is_cancelled(self.req_id):
                self.signals.finished.emit(self.req_id, self.target_id, self.decision, items)
        except Exception as exc:
            if not self.is_cancelled(self.req_id):
                self.signals.failed.emit(self.req_id, self.target_id, str(exc))


class VisualEngine(QObject):
    """Coordinates VisualDecisionEngine, ImageSearchClient, ImageLoader, HUD galleries, and Voice."""

    visual_decision_ready = Signal(str, object)           # target_id, VisualContext
    placeholders_ready = Signal(str, object)              # target_id, list[ImageMetadata]
    image_ready = Signal(str, str, object, object)        # target_id, url, QImage, ImageMetadata
    image_failed = Signal(str, str, str)                  # target_id, url, reason
    visual_batch_completed = Signal(str, int)             # target_id, loaded_count
    visual_settings_changed = Signal(object)              # VisualSettings
    visual_log = Signal(str, str)                         # tag, message

    def __init__(
        self,
        store: StateStore,
        *,
        search_client: Optional[ImageSearchClient] = None,
        downloader_fn: Optional[DownloaderFn] = None,
        cache: Optional[ImageCache] = None,
        voice_controller: Any = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.settings: VisualSettings = store.load_visual_settings()
        self.voice_controller = voice_controller

        self.decision_engine = VisualDecisionEngine()
        self.search_client = search_client or ImageSearchClient(
            timeout_sec=self.settings.timeout_sec
        )
        self.cache = cache or ImageCache(max_size_mb=self.settings.cache_size_mb)
        self.loader = ImageLoader(
            cache=self.cache,
            max_concurrent=3,
            timeout_sec=self.settings.timeout_sec,
            downloader_fn=downloader_fn,
            parent=self,
        )

        self._search_pool = QThreadPool(self)
        self._search_pool.setMaxThreadCount(2)
        self._search_signals = _SearchSignals()
        self._search_signals.finished.connect(self._on_search_finished)
        self._search_signals.failed.connect(self._on_search_failed)

        self.loader.image_loaded.connect(self._on_loader_image_loaded)
        self.loader.image_failed.connect(self._on_loader_image_failed)
        self.loader.image_duplicate.connect(self._on_loader_image_duplicate)

        self._next_req_id = 0
        self._cancelled_reqs: set[int] = set()
        self._shutting_down = False

        # Tracking per-request batch state
        self._req_to_target: dict[int, str] = {}
        self._target_active_req: dict[str, int] = {}
        self._req_expected_count: dict[int, int] = {}
        self._req_done_count: dict[int, int] = {}
        self._req_loaded_count: dict[int, int] = {}
        self._req_voice_announced: set[int] = set()

        # Registered ImageGalleryWidget targets (target_id -> list[ImageGalleryWidget])
        self._galleries: dict[str, list[Any]] = {}

    def attach_voice_controller(self, voice_controller: Any) -> None:
        self.voice_controller = voice_controller

    def set_llm_decider(self, fn: Optional[Callable[[dict[str, Any]], Any]]) -> None:
        self.decision_engine.set_llm_decider(fn)

    def apply_settings(self, settings: VisualSettings, *, persist: bool = True) -> None:
        self.settings = settings
        self.cache.set_max_size_mb(settings.cache_size_mb)
        self.loader.set_timeout_sec(settings.timeout_sec)
        if persist:
            self.store.save_visual_settings(settings)

        for galleries in self._galleries.values():
            for gal in galleries:
                try:
                    gal.set_layout_mode(settings.gallery_layout)
                    gal.set_show_attribution(settings.show_attribution)
                    if not settings.enabled:
                        gal.clear_cards()
                        gal.hide()
                except RuntimeError:
                    pass

        self.visual_settings_changed.emit(settings)
        self.visual_log.emit(
            "VISUAL",
            f"Visual settings updated (enabled={settings.enabled}, max={settings.max_images}, layout={settings.gallery_layout})",
        )

    def register_gallery(self, target_id: str, gallery: Any) -> None:
        """Attach an ImageGalleryWidget for progressive updates on `target_id` (or '*')."""
        lst = self._galleries.setdefault(target_id, [])
        if gallery not in lst:
            lst.append(gallery)
        gallery.set_layout_mode(self.settings.gallery_layout)
        gallery.set_show_attribution(self.settings.show_attribution)

    def unregister_gallery(self, target_id: str, gallery: Any) -> None:
        lst = self._galleries.get(target_id)
        if lst and gallery in lst:
            lst.remove(gallery)
            if not lst:
                self._galleries.pop(target_id, None)

    def clear_cache(self) -> None:
        self.cache.clear()
        self.visual_log.emit("VISUAL", "Image cache cleared")

    def process_request(
        self,
        *,
        target_id: str,
        user_request: str,
        task_context: dict[str, Any] | None = None,
        entities: list[str] | None = None,
        search_results: list[dict[str, Any]] | None = None,
        page_urls: list[str] | None = None,
        web_content: str = "",
        final_response: str = "",
    ) -> VisualContext:
        """Evaluate visual relevance and asynchronously retrieve + render relevant images."""
        if self._shutting_down or not self.settings.enabled:
            disabled_ctx = VisualContext(
                should_show_images=False,
                visual_type="none",
                reason="Intelligent visuals are disabled.",
                max_images=0,
            )
            self.visual_decision_ready.emit(target_id, disabled_ctx)
            self._clear_target_galleries(target_id, hide=True)
            return disabled_ctx

        decision = self.decision_engine.decide(
            user_request,
            task_context=task_context,
            entities=entities,
            search_results=search_results,
            web_content=web_content,
            final_response=final_response,
            max_images=self.settings.max_images,
        )
        self.visual_decision_ready.emit(target_id, decision)

        # Cancel any prior in-flight visual request for the same target
        old_req = self._target_active_req.get(target_id)
        if old_req is not None:
            self._cancelled_reqs.add(old_req)
            self.loader.cancel_request(old_req)

        if not decision.should_show_images or decision.max_images <= 0:
            self._clear_target_galleries(target_id, hide=True)
            self.visual_log.emit("VISUAL", f"Skipped visuals ({target_id}): {decision.reason}")
            return decision

        self._next_req_id += 1
        req_id = self._next_req_id
        self._target_active_req[target_id] = req_id
        self._req_to_target[req_id] = target_id

        self.visual_log.emit(
            "VISUAL",
            f"Searching {decision.visual_type} visuals for '{', '.join(decision.search_queries)}'",
        )
        self._announce_visual_search(decision)

        runnable = _VisualSearchRunnable(
            req_id=req_id,
            target_id=target_id,
            decision=decision,
            search_client=self.search_client,
            existing_results=list(search_results or []),
            page_urls=list(page_urls or []),
            is_cancelled=self._is_req_cancelled,
            signals=self._search_signals,
        )
        self._search_pool.start(runnable)
        return decision

    def _is_req_cancelled(self, req_id: int) -> bool:
        return self._shutting_down or (req_id in self._cancelled_reqs)

    @Slot(int, str, object, object)
    def _on_search_finished(
        self,
        req_id: int,
        target_id: str,
        decision: VisualContext,
        items: list[ImageMetadata],
    ) -> None:
        if self._is_req_cancelled(req_id):
            return

        if not items:
            self._clear_target_galleries(target_id, hide=True)
            self.visual_log.emit("VISUAL", f"No verified images found for {target_id}")
            self.visual_batch_completed.emit(target_id, 0)
            return

        self._req_expected_count[req_id] = len(items)
        self._req_done_count[req_id] = 0
        self._req_loaded_count[req_id] = 0

        for gal in self._matching_galleries(target_id):
            try:
                gal.set_loading_placeholders(items)
                gal.show()
            except RuntimeError:
                pass
        self.placeholders_ready.emit(target_id, items)

        if self.settings.auto_load:
            self.loader.load_images(items, request_id=req_id)

    @Slot(int, str, str)
    def _on_search_failed(self, req_id: int, target_id: str, err: str) -> None:
        if self._is_req_cancelled(req_id):
            return
        self.visual_log.emit("VISUAL_ERR", f"Image search failed ({target_id}): {err}")
        self._clear_target_galleries(target_id, hide=True)
        self.visual_batch_completed.emit(target_id, 0)

    @Slot(int, str, object, object)
    def _on_loader_image_loaded(
        self,
        req_id: int,
        url: str,
        qimg: QImage,
        meta: ImageMetadata,
    ) -> None:
        if self._is_req_cancelled(req_id):
            return
        target_id = self._req_to_target.get(req_id, "*")
        for gal in self._matching_galleries(target_id):
            try:
                gal.update_image(url, qimg, meta)
                gal.show()
            except RuntimeError:
                pass
        self.image_ready.emit(target_id, url, qimg, meta)

        self._req_loaded_count[req_id] = self._req_loaded_count.get(req_id, 0) + 1
        self._advance_batch(req_id, target_id)

    @Slot(int, str, str)
    def _on_loader_image_failed(self, req_id: int, url: str, reason: str) -> None:
        if self._is_req_cancelled(req_id):
            return
        target_id = self._req_to_target.get(req_id, "*")
        for gal in self._matching_galleries(target_id):
            try:
                gal.mark_failed(url, reason)
            except RuntimeError:
                pass
        self.image_failed.emit(target_id, url, reason)
        self._advance_batch(req_id, target_id)

    @Slot(int, str, str)
    def _on_loader_image_duplicate(self, req_id: int, url: str, _canonical_url: str) -> None:
        if self._is_req_cancelled(req_id):
            return
        target_id = self._req_to_target.get(req_id, "*")
        for gal in self._matching_galleries(target_id):
            try:
                gal.remove_duplicate(url)
            except RuntimeError:
                pass
        self._advance_batch(req_id, target_id)

    def _advance_batch(self, req_id: int, target_id: str) -> None:
        done = self._req_done_count.get(req_id, 0) + 1
        self._req_done_count[req_id] = done
        expected = self._req_expected_count.get(req_id, 0)
        if expected > 0 and done >= expected and req_id not in self._req_voice_announced:
            self._req_voice_announced.add(req_id)
            loaded = self._req_loaded_count.get(req_id, 0)
            self.visual_batch_completed.emit(target_id, loaded)
            self._announce_visual_loaded(loaded)

    def _matching_galleries(self, target_id: str) -> list[Any]:
        result: list[Any] = []
        for tid in (target_id, "*"):
            for gal in self._galleries.get(tid, []):
                if gal not in result:
                    result.append(gal)
        return result

    def _clear_target_galleries(self, target_id: str, *, hide: bool = True) -> None:
        for gal in self._matching_galleries(target_id):
            try:
                gal.clear_cards()
                if hide:
                    gal.hide()
            except RuntimeError:
                pass

    def _announce_visual_search(self, decision: VisualContext) -> None:
        vc = self.voice_controller
        if vc is None or not vc.settings.enabled:
            return
        active = vc.tracker.active_context
        lang = active.language if active is not None else "en"
        msg = (
            "मैं इस विषय को स्पष्ट करने के लिए कुछ दृश्य संदर्भ खोज रहा हूँ।"
            if lang == "hi"
            else "I'm finding some visual references to make this explanation clearer."
        )
        vc.speak_text(msg, priority=SpeechPriority.LOW, category="progress")

    def _announce_visual_loaded(self, loaded_count: int) -> None:
        if loaded_count <= 0:
            return
        vc = self.voice_controller
        if vc is None or not vc.settings.enabled:
            return
        active = vc.tracker.active_context
        lang = active.language if active is not None else "en"
        if active is not None:
            vc.tracker.record_action(
                f"added {loaded_count} relevant images to the visual panel",
                result=(
                    f"मैंने विज़ुअल पैनल में {loaded_count} संबंधित चित्र जोड़ दिए हैं।"
                    if lang == "hi"
                    else f"I've added {loaded_count} relevant images to the visual panel."
                ),
            )
        # Only speak progress announcement when not interrupting higher-priority speech
        if vc.settings.announce_progress and not vc.engine.is_busy():
            msg = (
                f"मैंने विज़ुअल पैनल में {loaded_count} संबंधित चित्र जोड़ दिए हैं।"
                if lang == "hi"
                else f"I've added {loaded_count} relevant images to the visual panel."
            )
            vc.speak_text(msg, priority=SpeechPriority.LOW, category="progress")

    def shutdown(self) -> None:
        """Cancel pending visual searches/downloads and wait for background pools cleanly."""
        if self._shutting_down:
            return
        self._shutting_down = True
        for rid in range(1, self._next_req_id + 1):
            self._cancelled_reqs.add(rid)
        self._search_pool.clear()
        self._search_pool.waitForDone(1200)
        self.loader.shutdown()
