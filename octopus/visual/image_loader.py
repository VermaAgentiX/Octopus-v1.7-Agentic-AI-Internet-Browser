"""Non-blocking background image downloader, validator, and thumbnail resizer."""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage

from octopus.core.async_manager import AsyncManager
from octopus.visual.image_cache import ImageCache
from octopus.visual.image_search import (
    ImageMetadata,
    is_supported_image_content_type,
    validate_image_url,
)

DownloaderFn = Callable[[str, float], Tuple[bytes, str]]

MAX_DOWNLOAD_BYTES = 8 * 1024 * 1024  # 8 MB safety limit
_USER_AGENT = "OctopusVisualHUD/1.71 (Desktop Assistant; +https://github.com/vermaagentix)"


def _default_download(url: str, timeout_sec: float) -> tuple[bytes, str]:
    client = AsyncManager.global_instance().http_client(timeout_sec=timeout_sec)
    with client.stream(
        "GET",
        url,
        timeout=timeout_sec,
        headers={"User-Agent": _USER_AGENT, "Accept": "image/*,*/*;q=0.8"},
    ) as resp:
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        ctype = resp.headers.get("content-type", "")
        if ctype and not is_supported_image_content_type(ctype):
            raise ValueError(f"Unsupported content type: {ctype}")
        buf = bytearray()
        for chunk in resp.iter_bytes(65536):
            buf.extend(chunk)
            if len(buf) > MAX_DOWNLOAD_BYTES:
                raise ValueError("Image exceeds 8 MB download limit")
        return bytes(buf), ctype or "image/jpeg"


class _LoaderSignals(QObject):
    loaded = Signal(int, str, object, object)   # request_id, url, QImage, ImageMetadata
    failed = Signal(int, str, str)              # request_id, url, reason
    duplicate = Signal(int, str, str)           # request_id, url, canonical_url


class _ImageLoadRunnable(QRunnable):
    """Worker runnable executing download, MIME validation, decoding, and thumbnail scaling."""

    def __init__(
        self,
        request_id: int,
        metadata: ImageMetadata,
        *,
        cache: ImageCache,
        timeout_sec: float,
        thumb_max_w: int,
        thumb_max_h: int,
        is_cancelled: Callable[[int], bool],
        downloader_fn: DownloaderFn,
        signals: _LoaderSignals,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self.request_id = request_id
        self.metadata = metadata
        self.cache = cache
        self.timeout_sec = timeout_sec
        self.thumb_max_w = thumb_max_w
        self.thumb_max_h = thumb_max_h
        self.is_cancelled = is_cancelled
        self.downloader_fn = downloader_fn
        self.signals = signals

    def run(self) -> None:
        url = self.metadata.url
        if self.is_cancelled(self.request_id):
            return

        try:
            clean_url = validate_image_url(url)
        except ValueError as exc:
            self.signals.failed.emit(self.request_id, url, str(exc))
            return

        try:
            raw_bytes, ctype = self.downloader_fn(clean_url, self.timeout_sec)
            if self.is_cancelled(self.request_id):
                return
            if not raw_bytes:
                raise ValueError("Empty image response")
            if ctype and not is_supported_image_content_type(ctype):
                raise ValueError(f"Unsupported image format: {ctype}")

            qimg = QImage.fromData(raw_bytes)
            if qimg.isNull():
                raise ValueError("Failed to decode image data")

            if qimg.width() > self.thumb_max_w or qimg.height() > self.thumb_max_h:
                qimg = qimg.scaled(
                    self.thumb_max_w,
                    self.thumb_max_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )

            updated_meta = self.metadata.model_copy(
                update={
                    "url": clean_url,
                    "content_type": (ctype.split(";")[0].strip().lower() or self.metadata.content_type),
                    "width": qimg.width(),
                    "height": qimg.height(),
                }
            )
            entry, is_dup = self.cache.put(clean_url, qimg, raw_bytes, updated_meta)
            if self.is_cancelled(self.request_id):
                return
            if is_dup:
                self.signals.duplicate.emit(self.request_id, clean_url, entry.url)
                return
            self.signals.loaded.emit(self.request_id, clean_url, entry.image, updated_meta)
        except Exception as exc:
            if not self.is_cancelled(self.request_id):
                self.signals.failed.emit(self.request_id, clean_url, str(exc))


class ImageLoader(QObject):
    """Concurrent QThreadPool-backed image loader with cache hit fast-path."""

    image_loaded = Signal(int, str, object, object)
    image_failed = Signal(int, str, str)
    image_duplicate = Signal(int, str, str)

    def __init__(
        self,
        cache: ImageCache,
        *,
        max_concurrent: int = 3,
        timeout_sec: float = 8.0,
        downloader_fn: Optional[DownloaderFn] = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.cache = cache
        self._timeout_sec = max(1.0, float(timeout_sec))
        self._downloader_fn = downloader_fn or _default_download

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(max(1, min(6, int(max_concurrent))))

        self._signals = _LoaderSignals()
        self._signals.loaded.connect(self._on_loaded)
        self._signals.failed.connect(self._on_failed)
        self._signals.duplicate.connect(self._on_duplicate)

        self._cancelled_ids: set[int] = set()
        self._next_request_id = 0
        self._shutting_down = False

    def set_timeout_sec(self, timeout_sec: float) -> None:
        self._timeout_sec = max(1.0, float(timeout_sec))

    def allocate_request_id(self) -> int:
        self._next_request_id += 1
        return self._next_request_id

    def cancel_request(self, request_id: int) -> None:
        self._cancelled_ids.add(request_id)

    def cancel_all(self) -> None:
        for rid in range(1, self._next_request_id + 1):
            self._cancelled_ids.add(rid)
        self._pool.clear()

    def _is_cancelled(self, request_id: int) -> bool:
        return self._shutting_down or (request_id in self._cancelled_ids)

    def load_images(
        self,
        items: list[ImageMetadata],
        *,
        request_id: Optional[int] = None,
        thumb_max_w: int = 480,
        thumb_max_h: int = 320,
    ) -> int:
        """Queue background loads (or serve from cache) for a batch of ImageMetadata items."""
        rid = request_id if request_id is not None else self.allocate_request_id()
        if self._shutting_down:
            return rid

        for meta in items:
            try:
                clean_url = validate_image_url(meta.url)
            except ValueError as exc:
                QTimer.singleShot(
                    0,
                    lambda r=rid, u=meta.url, msg=str(exc): (
                        None if self._is_cancelled(r) else self.image_failed.emit(r, u, msg)
                    ),
                )
                continue

            cached = self.cache.get(clean_url)
            if cached is not None:
                merged_meta = meta.model_copy(
                    update={
                        "url": clean_url,
                        "width": cached.image.width(),
                        "height": cached.image.height(),
                    }
                )
                QTimer.singleShot(
                    0,
                    lambda r=rid, u=clean_url, img=cached.image, m=merged_meta: (
                        None
                        if self._is_cancelled(r)
                        else self.image_loaded.emit(r, u, img, m)
                    ),
                )
                continue

            task = _ImageLoadRunnable(
                request_id=rid,
                metadata=meta.model_copy(update={"url": clean_url}),
                cache=self.cache,
                timeout_sec=self._timeout_sec,
                thumb_max_w=thumb_max_w,
                thumb_max_h=thumb_max_h,
                is_cancelled=self._is_cancelled,
                downloader_fn=self._downloader_fn,
                signals=self._signals,
            )
            self._pool.start(task)

        return rid

    def _on_loaded(self, request_id: int, url: str, qimg: object, meta: object) -> None:
        if not self._is_cancelled(request_id):
            self.image_loaded.emit(request_id, url, qimg, meta)

    def _on_failed(self, request_id: int, url: str, reason: str) -> None:
        if not self._is_cancelled(request_id):
            self.image_failed.emit(request_id, url, reason)

    def _on_duplicate(self, request_id: int, url: str, canonical_url: str) -> None:
        if not self._is_cancelled(request_id):
            self.image_duplicate.emit(request_id, url, canonical_url)

    def shutdown(self) -> None:
        """Cancel queued downloads and wait briefly for worker pool shutdown."""
        if self._shutting_down:
            return
        self._shutting_down = True
        self.cancel_all()
        self._pool.waitForDone(1500)
