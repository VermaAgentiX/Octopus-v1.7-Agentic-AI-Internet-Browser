"""Thread-safe Qt Signal/Slot bridge for executing MCP & worker commands on the GUI thread."""

from __future__ import annotations

import asyncio
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from PySide6.QtCore import QObject, Qt, Signal, Slot


@dataclass
class CommandRequest:
    """Encapsulates a cross-thread command dispatched to the Qt main thread."""

    action: str
    payload: dict[str, Any]
    future: Future[Any]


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
        self._handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._recent_logs: list[tuple[str, str]] = []
        self._command_signal.connect(self._on_command, Qt.ConnectionType.QueuedConnection)
        self.log_event.connect(self._record_log)
        self.total_mcp_calls = 0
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
        self._handlers[action] = handler

    def has_handler(self, action: str) -> bool:
        """Return True if a main-thread handler is registered for ``action``."""
        return action in self._handlers

    @Slot(object)
    def _on_command(self, request: CommandRequest) -> None:
        if request.future.cancelled():
            return
        handler = self._handlers.get(request.action)
        if handler is None:
            request.future.set_exception(KeyError(f"Unknown GUI command action: {request.action}"))
            return
        try:
            result = handler(request.payload)
            if not request.future.done():
                request.future.set_result(result)
            if request.action.startswith(("viz.", "app.")):
                self.total_mcp_calls += 1
                self.mcp_connected_ever = True
                self.last_mcp_at = datetime.now(timezone.utc).isoformat()
                summary = ""
                if isinstance(result, dict):
                    summary = result.get("viz_id") or result.get("message") or ""
                self.last_mcp_tool = request.action
                self.mcp_call_recorded.emit(request.action, str(summary), self.total_mcp_calls)
                self.log_event.emit("MCP", f"{request.action} -> {summary}" if summary else request.action)
        except Exception as exc:
            self.log_event.emit("ERR", f"{request.action}: {exc}")
            self.tool_error_recorded.emit(request.action, str(exc))
            if not request.future.done():
                request.future.set_exception(exc)

    def dispatch_sync(
        self,
        action: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 15.0,
    ) -> Any:
        """Synchronously dispatch an action from any thread and wait for the GUI result."""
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
        req = CommandRequest(action=action, payload=payload or {}, future=Future())
        self._command_signal.emit(req)
        wrapped = asyncio.wrap_future(req.future)
        return await asyncio.wait_for(wrapped, timeout=timeout)
