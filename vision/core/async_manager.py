"""Shared background thread pool and connection-pooled HTTP client manager."""

from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import Future
from typing import Any, Callable, Optional

import httpx
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


_USER_AGENT = "VisionVisualHUD/1.71 (Desktop Assistant; +https://github.com/vermaagentix)"


class _TaskSignals(QObject):
    completed = Signal(str, object)
    failed = Signal(str, str)


class _ManagedRunnable(QRunnable):
    """QRunnable executing non-blocking work in a shared QThreadPool with cancellation checks."""

    def __init__(
        self,
        task_id: str,
        fn: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        cancel_flag: threading.Event,
        future: Future[Any],
        signals: _TaskSignals,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self.task_id = task_id
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.cancel_flag = cancel_flag
        self.future = future
        self.signals = signals

    def run(self) -> None:
        if self.cancel_flag.is_set() or self.future.cancelled():
            return
        try:
            res = self.fn(*self.args, **self.kwargs)
            if not self.future.done():
                self.future.set_result(res)
            if not self.cancel_flag.is_set():
                try:
                    self.signals.completed.emit(self.task_id, res)
                except RuntimeError:
                    pass
        except Exception as exc:
            if not self.future.done():
                self.future.set_exception(exc)
            if not self.cancel_flag.is_set():
                try:
                    self.signals.failed.emit(self.task_id, str(exc))
                except RuntimeError:
                    pass


class AsyncManager(QObject):
    """Centralized worker pool + persistent HTTP client connection pooling for VISION."""

    _instance: Optional["AsyncManager"] = None
    _instance_lock = threading.Lock()

    task_completed = Signal(str, object)
    task_failed = Signal(str, str)

    def __init__(self, max_workers: int | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        cpu = os.cpu_count() or 4
        workers = max_workers or min(10, max(4, cpu))
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(workers)
        self._signals = _TaskSignals()
        self._signals.completed.connect(self._on_completed)
        self._signals.failed.connect(self._on_failed)

        self._lock = threading.RLock()
        self._cancel_flags: dict[str, threading.Event] = {}
        self._http_client: Optional[httpx.Client] = None
        self._shutting_down = False

    @classmethod
    def global_instance(cls) -> "AsyncManager":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def http_client(self, timeout_sec: float = 15.0) -> httpx.Client:
        """Return a shared, thread-safe, connection-pooled httpx.Client."""
        with self._lock:
            if self._http_client is None or self._http_client.is_closed:
                limits = httpx.Limits(
                    max_keepalive_connections=20,
                    max_connections=40,
                    keepalive_expiry=45.0,
                )
                self._http_client = httpx.Client(
                    timeout=timeout_sec,
                    follow_redirects=True,
                    limits=limits,
                    headers={"User-Agent": _USER_AGENT},
                )
            return self._http_client

    def submit(
        self,
        fn: Callable[..., Any],
        *args: Any,
        task_id: str | None = None,
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        **kwargs: Any,
    ) -> tuple[str, Future[Any], threading.Event]:
        """Submit blocking/CPU/network work onto the shared QThreadPool."""
        tid = task_id or f"job-{uuid.uuid4().hex[:8]}"
        fut: Future[Any] = Future()
        cancel_flag = threading.Event()
        if self._shutting_down:
            cancel_flag.set()
            fut.cancel()
            return tid, fut, cancel_flag

        with self._lock:
            self._cancel_flags[tid] = cancel_flag

        if on_done is not None:
            def _handle_ok(done_id: str, res: Any) -> None:
                if done_id == tid:
                    try:
                        on_done(res)
                    finally:
                        self.task_completed.disconnect(_handle_ok)
            self.task_completed.connect(_handle_ok)

        if on_error is not None:
            def _handle_err(err_id: str, msg: str) -> None:
                if err_id == tid:
                    try:
                        on_error(msg)
                    finally:
                        self.task_failed.disconnect(_handle_err)
            self.task_failed.connect(_handle_err)

        runnable = _ManagedRunnable(
            task_id=tid,
            fn=fn,
            args=args,
            kwargs=kwargs,
            cancel_flag=cancel_flag,
            future=fut,
            signals=self._signals,
        )
        self._pool.start(runnable)
        return tid, fut, cancel_flag

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            ev = self._cancel_flags.get(task_id)
            if ev is not None:
                ev.set()
                return True
        return False

    @Slot(str, object)
    def _on_completed(self, task_id: str, result: Any) -> None:
        with self._lock:
            self._cancel_flags.pop(task_id, None)
        self.task_completed.emit(task_id, result)

    @Slot(str, str)
    def _on_failed(self, task_id: str, error: str) -> None:
        with self._lock:
            self._cancel_flags.pop(task_id, None)
        self.task_failed.emit(task_id, error)

    def active_thread_count(self) -> int:
        return self._pool.activeThreadCount()

    def shutdown(self, wait_ms: int = 1500) -> None:
        self._shutting_down = True
        with self._lock:
            for ev in self._cancel_flags.values():
                ev.set()
            self._cancel_flags.clear()
        self._pool.clear()
        self._pool.waitForDone(wait_ms)
        with self._lock:
            if self._http_client is not None and not self._http_client.is_closed:
                try:
                    self._http_client.close()
                except Exception:
                    pass
                self._http_client = None
