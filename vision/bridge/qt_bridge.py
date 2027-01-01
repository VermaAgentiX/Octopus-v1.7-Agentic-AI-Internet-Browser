"""Thread-safe Qt Signal/Slot bridge for executing MCP & worker commands on the GUI thread."""

from __future__ import annotations

import asyncio
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import datetime, timezone
import threading
import time
from typing import Any, Callable

from PySide6.QtCore import QCoreApplication, QObject, QThread, Qt, Signal, Slot


@dataclass
class CommandRequest:
    """Encapsulates a cross-thread command dispatched to the Qt main thread."""

    action: str
    payload: dict[str, Any]
    future: Future[Any]


_TRACKED_ACTION_PREFIXES = (
    "viz.",
    "app.",
    "browser.",
    "knowledge.",
    "intel.",
    "voice.",
    "visual.",
    "agent.",
)


class GuiCommandBridge(QObject):
    """Receives commands from background threads and executes them on the Qt GUI thread."""

    _command_signal = Signal(object)
    voice_text_ready = Signal(str)
    explore_urls_ready = Signal(list)
    mcp_status_changed = Signal(bool, str)
    mcp_call_recorded = Signal(str, str, int)
    log_event = Signal(str, str)
    theme_changed = Signal(str)
    notification_requested = Signal(str, str, str, int)
    settings_changed = Signal(dict)
    tool_error_recorded = Signal(str, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.RLock()
        self._handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._recent_logs: list[tuple[str, str]] = []
        self._action_stats: dict[str, dict[str, Any]] = {}
        self._command_signal.connect(self._on_command, Qt.ConnectionType.QueuedConnection)
        self.log_event.connect(self._record_log)
        self.total_mcp_calls = 0
        self.total_mcp_errors = 0
        self.last_mcp_tool = "NONE"
        self.last_mcp_at: str | None = None
        self.mcp_connected_ever = False

    @Slot(str, str)
    def _record_log(self, tag: str, message: str) -> None:
        self._recent_logs.append((tag, message))
        if len(self._recent_logs) > 250:
            self._recent_logs = self._recent_logs[-250:]

    def recent_logs(self) -> list[tuple[str, str]]:
        return list(self._recent_logs)

    def register_handler(self, action: str, handler: Callable[[dict[str, Any]], Any]) -> None:
        """Register a main-thread handler for an action name."""
        with self._lock:
            self._handlers[action] = handler

    def has_handler(self, action: str) -> bool:
        """Return True if a main-thread handler is registered for ``action``."""
        with self._lock:
            return action in self._handlers

    def _record_action_metric(self, action: str, duration_ms: float, *, ok: bool) -> None:
        with self._lock:
            st = self._action_stats.setdefault(
                action,
                {"count": 0, "errors": 0, "total_ms": 0.0, "last_ms": 0.0, "max_ms": 0.0},
            )
            st["count"] += 1
            if not ok:
                st["errors"] += 1
            st["total_ms"] += duration_ms
            st["last_ms"] = round(duration_ms, 2)
            if duration_ms > st["max_ms"]:
                st["max_ms"] = round(duration_ms, 2)

    def metrics_snapshot(self) -> dict[str, Any]:
        with self._lock:
            per_action = {
                k: {
                    "count": v["count"],
                    "errors": v["errors"],
                    "avg_ms": round(v["total_ms"] / v["count"], 2) if v["count"] else 0.0,
                    "last_ms": v["last_ms"],
                    "max_ms": v["max_ms"],
                }
                for k, v in self._action_stats.items()
            }
            return {
                "total_mcp_calls": self.total_mcp_calls,
                "total_mcp_errors": self.total_mcp_errors,
                "last_mcp_tool": self.last_mcp_tool,
                "last_mcp_at": self.last_mcp_at,
                "actions": per_action,
            }

    def _execute_handler(self, action: str, payload: dict[str, Any]) -> Any:
        with self._lock:
            handler = self._handlers.get(action)
        if handler is None:
            raise KeyError(f"Unknown GUI command action: {action}")
        t0 = time.perf_counter()
        try:
            result = handler(payload)
            dur_ms = (time.perf_counter() - t0) * 1000.0
            self._record_action_metric(action, dur_ms, ok=True)
            if action.startswith(_TRACKED_ACTION_PREFIXES):
                self.total_mcp_calls += 1
                self.mcp_connected_ever = True
                self.last_mcp_at = datetime.now(timezone.utc).isoformat()
                summary = ""
                if isinstance(result, dict):
                    summary = result.get("viz_id") or result.get("message") or ""
                self.last_mcp_tool = action
                self.mcp_call_recorded.emit(action, str(summary), self.total_mcp_calls)
                self.log_event.emit("MCP", f"{action} -> {summary}" if summary else action)
            return result
        except Exception as exc:
            dur_ms = (time.perf_counter() - t0) * 1000.0
            self._record_action_metric(action, dur_ms, ok=False)
            self.total_mcp_errors += 1
            self.log_event.emit("ERR", f"{action}: {exc}")
            self.tool_error_recorded.emit(action, str(exc))
            raise

    @Slot(object)
    def _on_command(self, request: CommandRequest) -> None:
        if request.future.cancelled():
            return
        try:
            result = self._execute_handler(request.action, request.payload)
            if not request.future.done():
                request.future.set_result(result)
        except Exception as exc:
            if not request.future.done():
                request.future.set_exception(exc)

    @staticmethod
    def _is_on_gui_thread() -> bool:
        app = QCoreApplication.instance()
        if app is None:
            return False
        return QThread.currentThread() == app.thread()

    def dispatch_sync(
        self,
        action: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 15.0,
    ) -> Any:
        """Synchronously dispatch an action from any thread (direct call if already on GUI thread)."""
        if self._is_on_gui_thread():
            return self._execute_handler(action, payload or {})
        req = CommandRequest(action=action, payload=payload or {}, future=Future())
        self._command_signal.emit(req)
        return req.future.result(timeout=timeout)

    async def dispatch_async(
        self,
        action: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 15.0,
    ) -> Any:
        """Asynchronously dispatch an action from an asyncio event loop to the GUI thread."""
        if self._is_on_gui_thread():
            return self._execute_handler(action, payload or {})
        req = CommandRequest(action=action, payload=payload or {}, future=Future())
        self._command_signal.emit(req)
        wrapped = asyncio.wrap_future(req.future)
        return await asyncio.wait_for(wrapped, timeout=timeout)
