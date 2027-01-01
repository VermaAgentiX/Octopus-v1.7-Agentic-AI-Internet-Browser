"""Thread-safe memory + disk LRU image cache with content-hash deduplication."""

from __future__ import annotations

import hashlib
import os
import tempfile
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtGui import QImage

from vision.visual.image_search import ImageMetadata, canonical_image_key


@dataclass
class CachedImageEntry:
    """In-memory cached thumbnail entry."""

    url: str
    canonical_key: str
    content_hash: str
    image: QImage
    metadata: ImageMetadata
    byte_size: int


class ImageCache:
    """Bounded LRU image cache backed by memory and temporary disk storage."""

    def __init__(
        self,
        *,
        max_size_mb: int = 64,
        max_memory_items: int = 64,
        cache_dir: Path | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._max_bytes = max(4, int(max_size_mb)) * 1024 * 1024
        self._max_memory_items = max(8, int(max_memory_items))
        self._cache_dir = Path(cache_dir) if cache_dir else (Path(tempfile.gettempdir()) / "vision_image_cache")
        self._cache_dir.mkdir(parents=True, exist_ok=True)

        self._mem: OrderedDict[str, CachedImageEntry] = OrderedDict()
        self._hashes_to_key: dict[str, str] = {}
        self._key_aliases: dict[str, str] = {}
        self._current_mem_bytes = 0

    def set_max_size_mb(self, max_size_mb: int) -> None:
        with self._lock:
            self._max_bytes = max(4, int(max_size_mb)) * 1024 * 1024
            self._evict_if_needed()

    def get(self, url: str) -> Optional[CachedImageEntry]:
        """Return cached QImage entry from memory or disk if present."""
        key = canonical_image_key(url)
        with self._lock:
            aliased_key = self._key_aliases.get(key, key)
            entry = self._mem.get(aliased_key) or self._mem.get(key)
            if entry is not None:
                self._mem.move_to_end(entry.canonical_key)
                return entry

            disk_path = self._disk_path(key)
            if disk_path.is_file():
                data = disk_path.read_bytes()
                qimg = QImage.fromData(data)
                if not qimg.isNull():
                    digest = hashlib.sha256(data).hexdigest()
                    meta = ImageMetadata(url=url)
                    restored = CachedImageEntry(
                        url=url,
                        canonical_key=key,
                        content_hash=digest,
                        image=qimg,
                        metadata=meta,
                        byte_size=len(data),
                    )
                    self._insert_mem(key, restored)
                    return restored
                disk_path.unlink(missing_ok=True)
            return None

    def put(
        self,
        url: str,
        image: QImage,
        raw_bytes: bytes,
        metadata: ImageMetadata,
    ) -> tuple[CachedImageEntry, bool]:
        """Store decoded thumbnail and raw bytes; returns (entry, is_duplicate_content)."""
        key = canonical_image_key(url)
        digest = hashlib.sha256(raw_bytes).hexdigest()

        with self._lock:
            existing_key = self._hashes_to_key.get(digest)
            if existing_key and existing_key != key and existing_key in self._mem:
                self._key_aliases[key] = existing_key
                return self._mem[existing_key], True

            entry = CachedImageEntry(
                url=url,
                canonical_key=key,
                content_hash=digest,
                image=image,
                metadata=metadata,
                byte_size=len(raw_bytes),
            )
            self._insert_mem(key, entry)
            self._write_disk(key, raw_bytes)
            return entry, False

    def _insert_mem(self, key: str, entry: CachedImageEntry) -> None:
        old = self._mem.pop(key, None)
        if old is not None:
            self._current_mem_bytes -= old.byte_size
            self._hashes_to_key.pop(old.content_hash, None)

        self._mem[key] = entry
        self._hashes_to_key[entry.content_hash] = key
        self._current_mem_bytes += entry.byte_size
        self._evict_if_needed()

    def _evict_if_needed(self) -> None:
        while self._mem and (
            len(self._mem) > self._max_memory_items or self._current_mem_bytes > self._max_bytes
        ):
            old_key, old_entry = self._mem.popitem(last=False)
            self._current_mem_bytes = max(0, self._current_mem_bytes - old_entry.byte_size)
            if self._hashes_to_key.get(old_entry.content_hash) == old_key:
                self._hashes_to_key.pop(old_entry.content_hash, None)
            stale_aliases = [ak for ak, target in self._key_aliases.items() if target == old_key]
            for ak in stale_aliases:
                self._key_aliases.pop(ak, None)

    def _disk_path(self, canonical_key: str) -> Path:
        name = hashlib.sha256(canonical_key.encode("utf-8")).hexdigest() + ".img"
        return self._cache_dir / name

    def _write_disk(self, canonical_key: str, raw_bytes: bytes) -> None:
        target = self._disk_path(canonical_key)
        tmp_path: Optional[Path] = None
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix="tmp_", suffix=".part", dir=str(self._cache_dir))
            os.close(fd)
            tmp_path = Path(tmp_name)
            tmp_path.write_bytes(raw_bytes)
            os.replace(tmp_path, target)
        except OSError:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)

    def clear(self) -> None:
        """Clear both memory and disk cache entries."""
        with self._lock:
            self._mem.clear()
            self._hashes_to_key.clear()
            self._key_aliases.clear()
            self._current_mem_bytes = 0
            if self._cache_dir.exists():
                for p in self._cache_dir.iterdir():
                    if p.is_file():
                        try:
                            p.unlink(missing_ok=True)
                        except OSError:
                            pass

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "memory_items": len(self._mem),
                "memory_bytes": self._current_mem_bytes,
                "max_bytes": self._max_bytes,
            }
