"""Antigravity CLI agent controller handling streaming execution, MCP tool telemetry, and conversation continuity."""

from __future__ import annotations

import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, Signal

from octopus.config import ROOT_DIR
from octopus.core.async_manager import AsyncManager
from octopus.providers.antigravity.auth_manager import AntigravityAuthManager
from octopus.providers.antigravity.cli_manager import AntigravityCliManager
from octopus.providers.antigravity.model_manager import (
    AntigravityModelManager,
    is_valid_model_id,
    resolve_model_selection,
)
from octopus.providers.antigravity.streaming import (
    format_permission_guidance,
    is_permission_error_text,
    parse_ndjson_line,
)

_OCTOPUS_VIZ_TOOLS = frozenset(
    {
        "present_visualization",
        "show_information",
        "show_circular_scanner",
        "show_dashboard",
        "show_chart",
        "show_comparison",
        "show_diagram",
        "show_knowledge_graph",
        "show_timeline",
        "show_code",
        "show_image_gallery",
        "show_webpage",
        "show_webpages",
        "show_research",
        "show_custom_hud",
        "update_visualization",
        "arrange_workspace",
        "close_visualization",
        "close_all_visualizations",
    }
)


@dataclass
class AntigravityExecutionResult:
    """Complete result from one Antigravity CLI turn."""

    ok: bool
    request_id: str
    model_id: str
    conversation_id: str = ""
    response_text: str = ""
    tool_events: list[dict[str, Any]] = field(default_factory=list)
    called_octopus_viz_tool: bool = False
    stderr: str = ""
    error: str = ""
    cancelled: bool = False
    duration_seconds: float = 0.0
    usage: dict[str, Any] = field(default_factory=dict)


def _summarize_tool_event(tool_name: str, params: dict[str, Any]) -> tuple[str, str]:
    """Return (display_label, detail_summary) for a CLI tool_info event."""
    if tool_name == "call_mcp_tool":
        srv = str(params.get("ServerName") or "").strip()
        tname = str(params.get("ToolName") or "").strip()
        if srv and tname:
            return f"{srv}.{tname}", tname
        if tname:
            return tname, tname
    return tool_name, ""


class AntigravityAgentController(QObject):
    """Coordinates non-blocking Antigravity CLI inference, streaming, session continuity, and cancellation."""

    execution_state_changed = Signal(str, str)  # req_id, Ready|Thinking|Executing Tools|Completed|Failed|Cancelled
    request_started = Signal(str, str, str)     # req_id, prompt, model_id
    conversation_updated = Signal(str)          # conversation_id
    text_delta = Signal(str, str, str)          # req_id, delta, accumulated
    tool_event = Signal(str, dict)              # req_id, tool_event dict
    stderr_received = Signal(str, str)          # req_id, stderr line
    request_completed = Signal(str, dict)       # req_id, result summary dict
    request_failed = Signal(str, str)           # req_id, error
    request_cancelled = Signal(str)             # req_id

    def __init__(
        self,
        cli_manager: AntigravityCliManager,
        auth_manager: AntigravityAuthManager,
        model_manager: AntigravityModelManager,
        *,
        async_manager: Optional[AsyncManager] = None,
        cwd: str | Path | None = None,
        default_timeout_sec: float = 300.0,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.cli = cli_manager
        self.auth = auth_manager
        self.models = model_manager
        self.async_mgr = async_manager or AsyncManager.global_instance()
        self.cwd = Path(cwd) if cwd else ROOT_DIR
        self.default_timeout_sec = max(10.0, float(default_timeout_sec))

        self._lock = threading.Lock()
        self._active_req_id: str | None = None
        self._active_proc: subprocess.Popen[str] | None = None
        self._cancel_events: dict[str, threading.Event] = {}
        self._conversation_id: str = ""
        self._selected_model: str = ""
        self._state: str = "Ready"

    @property
    def state(self) -> str:
        return self._state

    @property
    def conversation_id(self) -> str:
        return self._conversation_id

    def set_conversation_id(self, conversation_id: str) -> None:
        with self._lock:
            self._conversation_id = (conversation_id or "").strip()
        self.conversation_updated.emit(self._conversation_id)

    def reset_conversation(self) -> None:
        self.set_conversation_id("")

    def set_selected_model(self, model_id: str) -> None:
        cleaned = (model_id or "").strip()
        if cleaned and is_valid_model_id(cleaned):
            with self._lock:
                self._selected_model = cleaned

    def get_selected_model(self) -> str:
        with self._lock:
            pref = self._selected_model
        selected, _ = resolve_model_selection(self.models.models, pref)
        return selected

    def is_busy(self) -> bool:
        with self._lock:
            return self._active_req_id is not None

    def _set_state(self, req_id: str, state: str) -> None:
        self._state = state
        self.execution_state_changed.emit(req_id, state)

    @staticmethod
    def build_command(
        prompt: str,
        *,
        model_id: str,
        conversation_id: str = "",
    ) -> list[str]:
        """Construct safe argument list for `agy --output-format stream-json --print`."""
        cleaned_model = (model_id or "").strip()
        if not is_valid_model_id(cleaned_model):
            raise ValueError(f"Invalid Antigravity model ID: {model_id!r}")

        args = [
            "--model",
            cleaned_model,
            "--output-format",
            "stream-json",
        ]
        conv = (conversation_id or "").strip()
        if conv:
            args.extend(["--conversation", conv])
        args.extend(["--print", prompt])
        return args

    def cancel(self, req_id: str | None = None) -> bool:
        """Cancel the active Antigravity CLI request and terminate its subprocess cleanly."""
        with self._lock:
            target_id = req_id or self._active_req_id
            if not target_id:
                return False
            ev = self._cancel_events.get(target_id)
            proc = self._active_proc if self._active_req_id == target_id else None
        if ev is not None:
            ev.set()
        if proc is not None:
            self._terminate_process(proc)
        return True

    @staticmethod
    def _terminate_process(proc: subprocess.Popen[str]) -> None:
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
        except Exception:
            pass

    def run_prompt_async(
        self,
        prompt: str,
        *,
        model_id: str = "",
        timeout_sec: float | None = None,
        request_id: str | None = None,
        on_delta: Optional[Callable[[str, str], None]] = None,
        on_tool: Optional[Callable[[dict[str, Any]], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> str | None:
        """Start an asynchronous Antigravity CLI turn if not already busy; returns req_id or None."""
        cleaned = (prompt or "").strip()
        if not cleaned:
            return None

        req_id = request_id or f"agy-{uuid.uuid4().hex[:8]}"
        cancel_ev = threading.Event()
        with self._lock:
            if self._active_req_id is not None:
                return None
            self._active_req_id = req_id
            self._cancel_events[req_id] = cancel_ev

        def _worker() -> None:
            self.run_prompt_sync(
                cleaned,
                model_id=model_id,
                timeout_sec=timeout_sec,
                request_id=req_id,
                cancel_flag=cancel_ev,
                on_delta=on_delta,
                on_tool=on_tool,
                on_status=on_status,
                _already_claimed=True,
            )

        self.async_mgr.submit(_worker, task_id=req_id)
        return req_id

    def run_prompt_sync(
        self,
        prompt: str,
        *,
        model_id: str = "",
        timeout_sec: float | None = None,
        request_id: str | None = None,
        cancel_flag: Optional[threading.Event] = None,
        on_delta: Optional[Callable[[str, str], None]] = None,
        on_tool: Optional[Callable[[dict[str, Any]], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        _already_claimed: bool = False,
    ) -> AntigravityExecutionResult:
        """Execute a streaming Antigravity CLI turn off the GUI thread."""
        req_id = request_id or f"agy-{uuid.uuid4().hex[:8]}"
        cancel_ev = cancel_flag or threading.Event()
        t_start = time.monotonic()
        effective_timeout = float(timeout_sec or self.default_timeout_sec)

        if not _already_claimed:
            with self._lock:
                if self._active_req_id is not None:
                    err = "Another Antigravity request is already running."
                    self.request_failed.emit(req_id, err)
                    return AntigravityExecutionResult(ok=False, request_id=req_id, model_id=model_id, error=err)
                self._active_req_id = req_id
                self._cancel_events[req_id] = cancel_ev

        resolved_model = (model_id or "").strip() or self.get_selected_model()
        if not is_valid_model_id(resolved_model):
            resolved_model, _ = resolve_model_selection(self.models.models, "")

        try:
            self.request_started.emit(req_id, prompt, resolved_model)
            self._set_state(req_id, "Thinking")
            if on_status:
                on_status("Thinking")

            if not self.cli.is_installed():
                err = "Antigravity CLI (`agy`) is not installed or not found on PATH."
                self._set_state(req_id, "Failed")
                self.request_failed.emit(req_id, err)
                return AntigravityExecutionResult(ok=False, request_id=req_id, model_id=resolved_model, error=err)

            auth_status = self.auth.current_status
            if not auth_status.authenticated:
                auth_status = self.auth.check_status_sync()
                self.auth.auth_status_changed.emit(auth_status)
            if not auth_status.authenticated:
                err = auth_status.error or "Antigravity is not connected. Click 'Connect Antigravity' to sign in."
                self._set_state(req_id, "Failed")
                self.request_failed.emit(req_id, err)
                return AntigravityExecutionResult(ok=False, request_id=req_id, model_id=resolved_model, error=err)

            with self._lock:
                conv_id = self._conversation_id

            result = self._execute_cli_turn(
                req_id=req_id,
                prompt=prompt,
                model_id=resolved_model,
                conversation_id=conv_id,
                timeout_sec=effective_timeout,
                cancel_ev=cancel_ev,
                on_delta=on_delta,
                on_tool=on_tool,
                on_status=on_status,
            )

            # If a stored conversation ID no longer exists, reset and start a fresh session once
            if (
                not result.ok
                and not result.cancelled
                and conv_id
                and "not found" in (result.error + " " + result.stderr).lower()
                and "conversation" in (result.error + " " + result.stderr).lower()
            ):
                self.set_conversation_id("")
                result = self._execute_cli_turn(
                    req_id=req_id,
                    prompt=prompt,
                    model_id=resolved_model,
                    conversation_id="",
                    timeout_sec=effective_timeout,
                    cancel_ev=cancel_ev,
                    on_delta=on_delta,
                    on_tool=on_tool,
                    on_status=on_status,
                )

            result.duration_seconds = round(time.monotonic() - t_start, 3)

            if result.cancelled:
                self._set_state(req_id, "Cancelled")
                self.request_cancelled.emit(req_id)
                return result

            if not result.ok:
                self._set_state(req_id, "Failed")
                self.request_failed.emit(req_id, result.error or "Antigravity execution failed.")
                return result

            if result.conversation_id:
                self.set_conversation_id(result.conversation_id)

            self._set_state(req_id, "Completed")
            self.request_completed.emit(
                req_id,
                {
                    "ok": True,
                    "request_id": req_id,
                    "model_id": result.model_id,
                    "conversation_id": result.conversation_id,
                    "response_text": result.response_text,
                    "tool_events": list(result.tool_events),
                    "called_octopus_viz_tool": result.called_octopus_viz_tool,
                    "duration_seconds": result.duration_seconds,
                    "usage": result.usage,
                },
            )
            return result
        finally:
            with self._lock:
                self._active_proc = None
                self._cancel_events.pop(req_id, None)
                if self._active_req_id == req_id:
                    self._active_req_id = None

    def _execute_cli_turn(
        self,
        *,
        req_id: str,
        prompt: str,
        model_id: str,
        conversation_id: str,
        timeout_sec: float,
        cancel_ev: threading.Event,
        on_delta: Optional[Callable[[str, str], None]],
        on_tool: Optional[Callable[[dict[str, Any]], None]],
        on_status: Optional[Callable[[str], None]],
    ) -> AntigravityExecutionResult:
        args = self.build_command(prompt, model_id=model_id, conversation_id=conversation_id)
        try:
            proc = self.cli.popen_command(args, cwd=self.cwd)
        except Exception as exc:
            return AntigravityExecutionResult(
                ok=False,
                request_id=req_id,
                model_id=model_id,
                error=f"Failed to start Antigravity CLI: {exc}",
            )

        with self._lock:
            self._active_proc = proc

        stderr_lines: list[str] = []

        def _read_stderr() -> None:
            if proc.stderr is None:
                return
            try:
                for line in proc.stderr:
                    cleaned = line.rstrip("\r\n")
                    if cleaned:
                        stderr_lines.append(cleaned)
                        self.stderr_received.emit(req_id, cleaned)
            except Exception:
                pass

        stderr_thread = threading.Thread(target=_read_stderr, daemon=True)
        stderr_thread.start()

        timed_out = threading.Event()

        def _on_timeout() -> None:
            timed_out.set()
            self._terminate_process(proc)

        timer = threading.Timer(timeout_sec, _on_timeout)
        timer.daemon = True
        timer.start()

        chunks: list[str] = []
        final_response = ""
        discovered_conv_id = conversation_id
        tool_events: list[dict[str, Any]] = []
        called_viz_tool = False
        terminal_error = ""
        usage: dict[str, Any] = {}

        try:
            if proc.stdout is not None:
                for raw_line in proc.stdout:
                    if cancel_ev.is_set() or timed_out.is_set():
                        self._terminate_process(proc)
                        break

                    evt = parse_ndjson_line(raw_line)
                    if evt is None:
                        continue

                    if evt.conversation_id:
                        discovered_conv_id = evt.conversation_id

                    if evt.kind == "thinking":
                        self._set_state(req_id, "Thinking")
                        if on_status:
                            on_status("Thinking")
                    elif evt.kind == "text_delta":
                        chunks.append(evt.text)
                        acc = "".join(chunks)
                        self.text_delta.emit(req_id, evt.text, acc)
                        if on_delta:
                            on_delta(evt.text, acc)
                    elif evt.kind in {"tool_start", "tool_done", "tool_error"}:
                        display_name, inner_tool = _summarize_tool_event(evt.tool_name, evt.tool_parameters)
                        if inner_tool in _OCTOPUS_VIZ_TOOLS or evt.tool_name in _OCTOPUS_VIZ_TOOLS:
                            called_viz_tool = True

                        status_map = {
                            "tool_start": "running",
                            "tool_done": "completed",
                            "tool_error": "error",
                        }
                        ev_dict: dict[str, Any] = {
                            "tool": display_name,
                            "raw_tool": evt.tool_name,
                            "step_index": evt.step_index,
                            "status": status_map[evt.kind],
                            "parameters": evt.tool_parameters,
                            "output": evt.tool_output,
                            "error": evt.error_message,
                            "permission_denied": evt.permission_denied,
                            "duration_seconds": evt.duration_seconds,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                        tool_events.append(ev_dict)
                        self.tool_event.emit(req_id, ev_dict)
                        if on_tool:
                            on_tool(ev_dict)

                        if evt.kind == "tool_start":
                            self._set_state(req_id, "Executing Tools")
                            if on_status:
                                on_status(f"Executing Tools: {display_name}")
                        elif evt.kind == "tool_error" and evt.permission_denied:
                            terminal_error = format_permission_guidance(display_name, evt.error_message)
                    elif evt.kind == "result":
                        if evt.text:
                            final_response = evt.text
                        if evt.usage:
                            usage = evt.usage
                    elif evt.kind == "error":
                        if evt.permission_denied:
                            terminal_error = format_permission_guidance("", evt.error_message)
                        else:
                            terminal_error = evt.error_message
                        if evt.usage:
                            usage = evt.usage

            returncode = proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            self._terminate_process(proc)
            returncode = -1
        finally:
            timer.cancel()
            stderr_thread.join(timeout=1.0)

        stderr_text = "\n".join(stderr_lines).strip()
        accumulated_text = "".join(chunks)
        response_text = (accumulated_text or final_response).strip()

        if cancel_ev.is_set():
            return AntigravityExecutionResult(
                ok=False,
                request_id=req_id,
                model_id=model_id,
                conversation_id=discovered_conv_id,
                response_text=response_text,
                tool_events=tool_events,
                called_octopus_viz_tool=called_viz_tool,
                stderr=stderr_text,
                cancelled=True,
            )

        if timed_out.is_set():
            return AntigravityExecutionResult(
                ok=False,
                request_id=req_id,
                model_id=model_id,
                conversation_id=discovered_conv_id,
                response_text=response_text,
                tool_events=tool_events,
                called_octopus_viz_tool=called_viz_tool,
                stderr=stderr_text,
                error=f"Antigravity agent timed out after {int(timeout_sec)}s.",
            )

        if terminal_error:
            return AntigravityExecutionResult(
                ok=False,
                request_id=req_id,
                model_id=model_id,
                conversation_id=discovered_conv_id,
                response_text=response_text,
                tool_events=tool_events,
                called_octopus_viz_tool=called_viz_tool,
                stderr=stderr_text,
                error=terminal_error,
                usage=usage,
            )

        if returncode != 0:
            raw_err = stderr_text or f"Antigravity CLI exited with code {returncode}."
            if is_permission_error_text(raw_err):
                raw_err = format_permission_guidance("", raw_err)
            elif "not signed in" in raw_err.lower() or "unauthorized" in raw_err.lower() or "login" in raw_err.lower():
                raw_err = f"Antigravity authentication required: {raw_err}"
            return AntigravityExecutionResult(
                ok=False,
                request_id=req_id,
                model_id=model_id,
                conversation_id=discovered_conv_id,
                response_text=response_text,
                tool_events=tool_events,
                called_octopus_viz_tool=called_viz_tool,
                stderr=stderr_text,
                error=raw_err,
                usage=usage,
            )

        return AntigravityExecutionResult(
            ok=True,
            request_id=req_id,
            model_id=model_id,
            conversation_id=discovered_conv_id,
            response_text=response_text,
            tool_events=tool_events,
            called_octopus_viz_tool=called_viz_tool,
            stderr=stderr_text,
            usage=usage,
        )
