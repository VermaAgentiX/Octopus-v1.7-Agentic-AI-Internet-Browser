"""Background FastMCP server runner with clean Qt shutdown integration."""

from __future__ import annotations

import asyncio
import threading
from typing import Optional

import uvicorn

from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.mcp_server.tools import create_mcp_server


class McpServerRunner:
    """Runs FastMCP (Streamable HTTP) in a dedicated daemon thread with uvicorn."""

    def __init__(self, config: OctopusConfig, bridge: GuiCommandBridge) -> None:
        self.config = config
        self.bridge = bridge
        self.mcp = create_mcp_server(bridge, command_timeout=config.command_timeout_sec)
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
            name="OctopusFastMCPThread",
            daemon=True,
        )
        self._thread.start()
        if wait:
            self._started_event.wait(timeout=3.0)

    def _run_thread(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            asgi_app = self._build_asgi_app()
            uvi_config = uvicorn.Config(
                app=asgi_app,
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
        """Build FastMCP HTTP ASGI app across FastMCP 2.x/3.x/4.x APIs."""
        if hasattr(self.mcp, "http_app"):
            return self.mcp.http_app(path="/mcp")
        if hasattr(self.mcp, "streamable_http_app"):
            return self.mcp.streamable_http_app()
        return self.mcp.sse_app()

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self.bridge.mcp_status_changed.emit(False, "stopped")
