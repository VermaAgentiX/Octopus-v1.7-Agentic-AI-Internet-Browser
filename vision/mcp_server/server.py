"""Background FastMCP server runner with auth, payload guards, session tracking, and clean Qt shutdown."""

from __future__ import annotations

import asyncio
import json
import secrets
import threading
from typing import Any, Optional

import uvicorn

from vision.bridge.qt_bridge import GuiCommandBridge
from vision.config import VisionConfig
from vision.core.event_bus import EventBus
from vision.mcp_server.session_registry import AgentSessionRegistry
from vision.mcp_server.tools import create_mcp_server


class _VisionMcpAsgiGuard:
    """Lightweight ASGI middleware enforcing optional bearer auth, payload limits, and agent session tracking."""

    def __init__(
        self,
        app: Any,
        *,
        auth_token: str | None = None,
        max_body_bytes: int = 8 * 1024 * 1024,
        session_registry: Optional[AgentSessionRegistry] = None,
    ) -> None:
        self.app = app
        self.auth_token = (auth_token or "").strip() or None
        self.max_body_bytes = max(64 * 1024, int(max_body_bytes))
        self.sessions = session_registry

    @staticmethod
    async def _send_json_error(send: Any, status: int, message: str) -> None:
        body = json.dumps({"ok": False, "error": message}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in (scope.get("headers") or [])
        }

        if self.auth_token is not None:
            auth_hdr = headers.get("authorization", "")
            expected = f"Bearer {self.auth_token}"
            if not secrets.compare_digest(auth_hdr, expected):
                await self._send_json_error(send, 401, "Unauthorized: invalid or missing Bearer token.")
                return

        content_len_raw = headers.get("content-length")
        if content_len_raw:
            try:
                if int(content_len_raw) > self.max_body_bytes:
                    await self._send_json_error(send, 413, "Payload too large.")
                    return
            except ValueError:
                pass

        method = str(scope.get("method") or "GET").upper()
        agent_id = (
            headers.get("mcp-session-id")
            or headers.get("x-vision-agent-id")
            or headers.get("x-vision-client")
            or "http-mcp-client"
        )
        client_label = headers.get("x-vision-client") or headers.get("user-agent") or agent_id

        if self.sessions is not None and method == "DELETE":
            self.sessions.disconnect(agent_id, reason="client_disconnect")
            await self.app(scope, receive, send)
            return

        received_bytes = 0

        async def _guarded_receive() -> dict[str, Any]:
            nonlocal received_bytes
            msg = await receive()
            if msg.get("type") == "http.request":
                chunk = msg.get("body") or b""
                received_bytes += len(chunk)
                if received_bytes > self.max_body_bytes:
                    raise ValueError("Request body exceeds maximum allowed size")
            return msg

        status_code = 200

        async def _tracking_send(msg: dict[str, Any]) -> None:
            nonlocal status_code
            if msg.get("type") == "http.response.start":
                status_code = int(msg.get("status", 200))
                if self.sessions is not None and method == "POST":
                    resp_headers = {
                        k.decode("latin-1").lower(): v.decode("latin-1")
                        for k, v in (msg.get("headers") or [])
                    }
                    sid = resp_headers.get("mcp-session-id") or agent_id
                    self.sessions.register_activity(
                        sid,
                        client_label=client_label[:80],
                        action="mcp.http",
                        is_error=(status_code >= 400),
                    )
            await send(msg)

        try:
            await self.app(scope, _guarded_receive, _tracking_send)
        except ValueError as exc:
            await self._send_json_error(send, 413, str(exc))


class McpServerRunner:
    """Runs FastMCP (Streamable HTTP) in a dedicated daemon thread with uvicorn."""

    def __init__(
        self,
        config: VisionConfig,
        bridge: GuiCommandBridge,
        *,
        event_bus: Optional[EventBus] = None,
        session_registry: Optional[AgentSessionRegistry] = None,
    ) -> None:
        self.config = config
        self.bridge = bridge
        self.session_registry = session_registry or AgentSessionRegistry(event_bus=event_bus)
        self.mcp = create_mcp_server(
            bridge,
            command_timeout=config.command_timeout_sec,
            session_registry=self.session_registry,
        )
        # Pre-build ASGI app on the caller thread to avoid concurrent Python import-lock deadlocks
        # when client code imports `fastmcp.Client` while the uvicorn thread starts up.
        self._asgi_app = self._build_asgi_app()
        self._thread: Optional[threading.Thread] = None
        self._server: Optional[uvicorn.Server] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._started_event = threading.Event()
        self.last_error: Optional[str] = None

    def start(self, *, wait: bool = True) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._started_event.clear()
        self._thread = threading.Thread(
            target=self._run_thread,
            name="VisionFastMCPThread",
            daemon=True,
        )
        self._thread.start()
        if wait:
            self._started_event.wait(timeout=3.0)

    def _run_thread(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            uvi_config = uvicorn.Config(
                app=self._asgi_app,
                host=self.config.mcp_host,
                port=self.config.mcp_port,
                log_level="warning",
                access_log=False,
            )
            self._server = uvicorn.Server(uvi_config)
            self.bridge.mcp_status_changed.emit(
                True, f"http://{self.config.mcp_host}:{self.config.mcp_port}/mcp"
            )
            self._started_event.set()
            self._loop.run_until_complete(self._server.serve())
        except Exception as exc:
            self.last_error = str(exc)
            self.bridge.mcp_status_changed.emit(False, str(exc))
            self._started_event.set()
        finally:
            try:
                self._loop.close()
            except Exception:
                pass

    def _build_asgi_app(self):
        """Build FastMCP HTTP ASGI app across FastMCP 2.x/3.x/4.x APIs and wrap with security guard."""
        if hasattr(self.mcp, "http_app"):
            base_app = self.mcp.http_app(path="/mcp")
        elif hasattr(self.mcp, "streamable_http_app"):
            base_app = self.mcp.streamable_http_app()
        else:
            base_app = self.mcp.sse_app()
        return _VisionMcpAsgiGuard(
            base_app,
            auth_token=self.config.mcp_auth_token,
            session_registry=self.session_registry,
        )

    def stop(self) -> None:
        self.session_registry.disconnect_all()
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self.bridge.mcp_status_changed.emit(False, "stopped")
