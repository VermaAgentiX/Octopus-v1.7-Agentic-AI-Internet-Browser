"""Thread-safe progressive event bus delivering agent, tool, HUD, and telemetry events."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from PySide6.QtCore import QObject, Qt, Signal, Slot


@dataclass(frozen=True)
class BusEvent:
    """Immutable event dispatched through Octopus EventBus."""

    topic: str
    request_id: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.perf_counter)


SubscriberFn = Callable[[BusEvent], None]


class EventBus(QObject):
    """Cross-thread publish-subscribe bus routing worker events safely to the Qt GUI thread."""

    _gui_dispatch = Signal(object)
    event_published = Signal(object)  # BusEvent emitted strictly on GUI thread

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.RLock()
        self._gui_subscribers: dict[str, list[SubscriberFn]] = {}
        self._worker_subscribers: dict[str, list[SubscriberFn]] = {}
        self._recent_events: list[BusEvent] = []
        self._max_history = 200
        self._gui_dispatch.connect(self._deliver_on_gui, Qt.ConnectionType.QueuedConnection)

    def subscribe(
        self,
        topic: str,
        callback: SubscriberFn,
        *,
        on_gui_thread: bool = True,
    ) -> Callable[[], None]:
        """Register a callback for `topic` (or '*' wildcard). Returns an unsubscribe function."""
        target = self._gui_subscribers if on_gui_thread else self._worker_subscribers
        with self._lock:
            lst = target.setdefault(topic, [])
            if callback not in lst:
                lst.append(callback)

        def _unsubscribe() -> None:
            with self._lock:
                subs = target.get(topic)
                if subs and callback in subs:
                    subs.remove(callback)

        return _unsubscribe

    def publish(
        self,
        topic: str,
        payload: dict[str, Any] | None = None,
        *,
        request_id: str = "",
    ) -> BusEvent:
        """Publish an event from any thread; worker subscribers run immediately, GUI via QueuedConnection."""
        evt = BusEvent(topic=topic, request_id=request_id, payload=dict(payload or {}))
        with self._lock:
            self._recent_events.append(evt)
            if len(self._recent_events) > self._max_history:
                self._recent_events = self._recent_events[-self._max_history :]
            worker_cbs = list(self._worker_subscribers.get(topic, [])) + list(
                self._worker_subscribers.get("*", [])
            )

        for cb in worker_cbs:
            try:
                cb(evt)
            except Exception:
                pass

        self._gui_dispatch.emit(evt)
        return evt

    @Slot(object)
    def _deliver_on_gui(self, evt: BusEvent) -> None:
        with self._lock:
            cbs = list(self._gui_subscribers.get(evt.topic, [])) + list(
                self._gui_subscribers.get("*", [])
            )
        for cb in cbs:
            try:
                cb(evt)
            except Exception:
                pass
        self.event_published.emit(evt)

    def recent_events(self, topic_prefix: str | None = None, limit: int = 50) -> list[BusEvent]:
        with self._lock:
            items = list(self._recent_events)
        if topic_prefix:
            items = [e for e in items if e.topic.startswith(topic_prefix)]
        return items[-max(1, limit) :]
