"""Priority-based, deduplicating speech queue for JARVIS voice responses."""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional


class SpeechPriority(IntEnum):
    """Speech announcement priority levels (higher value = higher priority)."""

    LOW = 1       # Routine progress updates
    MEDIUM = 2    # Task initialization / acknowledgments
    HIGH = 3      # Important task updates / warnings / failures
    FINAL = 4     # Final task summary (highest)


def normalize_speech_key(text: str) -> str:
    """Normalize text (including Unicode/Devanagari) for duplicate detection."""
    lowered = text.lower().strip()
    return re.sub(r"[^\w]+", " ", lowered, flags=re.UNICODE).strip()


@dataclass
class SpeechItem:
    """Represents a single queued or active speech utterance."""

    text: str
    priority: SpeechPriority = SpeechPriority.MEDIUM
    category: str = "update"
    task_id: Optional[str] = None
    dedup_key: Optional[str] = None
    allow_duplicate: bool = False
    language: str = "auto"
    voice_override: Optional[str] = None
    created_at: float = field(default_factory=time.monotonic)
    seq: int = 0

    def resolved_key(self) -> str:
        return self.dedup_key or normalize_speech_key(self.text)


@dataclass(frozen=True)
class EnqueueOutcome:
    """Outcome of attempting to enqueue a SpeechItem."""

    accepted: bool
    reason: str
    preempt_current: bool = False
    dropped_count: int = 0


class SpeechQueue:
    """Thread-safe priority queue preventing duplicates, overlap, and stale progress spam."""

    def __init__(
        self,
        dedup_window_sec: float = 18.0,
        low_ttl_sec: float = 12.0,
        max_low_queued: int = 1,
    ) -> None:
        self._lock = threading.RLock()
        self._items: list[SpeechItem] = []
        self._seq = 0
        self._dedup_window_sec = dedup_window_sec
        self._low_ttl_sec = low_ttl_sec
        self._max_low_queued = max(1, max_low_queued)
        self._recent_keys: dict[str, float] = {}

    def _prune_recent(self, now: float) -> None:
        cutoff = now - self._dedup_window_sec
        expired = [k for k, ts in self._recent_keys.items() if ts < cutoff]
        for k in expired:
            del self._recent_keys[k]

    def _prune_expired_low(self, now: float) -> int:
        before = len(self._items)
        self._items = [
            it
            for it in self._items
            if not (it.priority == SpeechPriority.LOW and (now - it.created_at) > self._low_ttl_sec)
        ]
        return before - len(self._items)

    def enqueue(
        self,
        item: SpeechItem,
        *,
        current_item: SpeechItem | None = None,
    ) -> EnqueueOutcome:
        """Insert a speech request according to priority, deduplication, and staleness rules."""
        cleaned = " ".join((item.text or "").split())
        if not cleaned:
            return EnqueueOutcome(accepted=False, reason="empty")

        now = time.monotonic()
        with self._lock:
            self._prune_recent(now)
            dropped = self._prune_expired_low(now)

            item.text = cleaned
            key = item.resolved_key()

            # Prevent exact duplicate of currently playing or queued utterance
            if not item.allow_duplicate:
                if current_item is not None and current_item.resolved_key() == key:
                    return EnqueueOutcome(False, "duplicate_active", dropped_count=dropped)
                if any(q.resolved_key() == key for q in self._items):
                    return EnqueueOutcome(False, "duplicate_queued", dropped_count=dropped)
                if item.priority < SpeechPriority.FINAL and key in self._recent_keys:
                    return EnqueueOutcome(False, "duplicate_recent", dropped_count=dropped)

            # Discard incoming low-priority updates if a FINAL summary is already pending or playing
            if item.priority == SpeechPriority.LOW:
                if current_item is not None and current_item.priority == SpeechPriority.FINAL:
                    return EnqueueOutcome(False, "discarded_during_final", dropped_count=dropped)
                if any(q.priority == SpeechPriority.FINAL for q in self._items):
                    return EnqueueOutcome(False, "discarded_final_queued", dropped_count=dropped)

            # Prune outdated lower-priority items when higher-priority or newer LOW updates arrive
            if item.priority == SpeechPriority.FINAL:
                before = len(self._items)
                self._items = [
                    q
                    for q in self._items
                    if q.priority > SpeechPriority.LOW
                    and not (
                        item.task_id
                        and q.task_id == item.task_id
                        and q.priority <= SpeechPriority.MEDIUM
                    )
                ]
                dropped += before - len(self._items)
            elif item.priority == SpeechPriority.HIGH:
                before = len(self._items)
                self._items = [q for q in self._items if q.priority != SpeechPriority.LOW]
                dropped += before - len(self._items)
            elif item.priority == SpeechPriority.LOW:
                lows = [q for q in self._items if q.priority == SpeechPriority.LOW]
                keep_cap = self._max_low_queued - 1
                if len(lows) > keep_cap:
                    to_remove = set(id(x) for x in lows[: len(lows) - keep_cap])
                    before = len(self._items)
                    self._items = [q for q in self._items if id(q) not in to_remove]
                    dropped += before - len(self._items)

            self._seq += 1
            item.seq = self._seq
            item.created_at = now
            self._items.append(item)

            # Preempt ONLY if a FINAL summary arrives while a routine LOW progress update is playing.
            # Important sentences (MEDIUM/HIGH/FINAL) are never interrupted by queueing.
            preempt = bool(
                item.priority == SpeechPriority.FINAL
                and current_item is not None
                and current_item.priority == SpeechPriority.LOW
            )
            return EnqueueOutcome(
                accepted=True,
                reason="queued",
                preempt_current=preempt,
                dropped_count=dropped,
            )

    def pop_next(self) -> Optional[SpeechItem]:
        """Pop the highest-priority, oldest item from the queue."""
        now = time.monotonic()
        with self._lock:
            self._prune_expired_low(now)
            if not self._items:
                return None
            self._items.sort(key=lambda it: (-int(it.priority), it.seq))
            chosen = self._items.pop(0)
            self._recent_keys[chosen.resolved_key()] = now
            return chosen

    def mark_spoken(self, item: SpeechItem) -> None:
        """Record an item as recently spoken (e.g. if started directly)."""
        with self._lock:
            self._recent_keys[item.resolved_key()] = time.monotonic()

    def clear(self, task_id: str | None = None) -> int:
        """Clear all queued items, or only items belonging to `task_id`."""
        with self._lock:
            before = len(self._items)
            if task_id is None:
                self._items.clear()
            else:
                self._items = [q for q in self._items if q.task_id != task_id]
            return before - len(self._items)

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def snapshot(self) -> list[SpeechItem]:
        with self._lock:
            return list(sorted(self._items, key=lambda it: (-int(it.priority), it.seq)))
