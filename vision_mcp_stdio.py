"""Persistent stdio MCP proxy that forwards all tools, resources, and prompts to the VISION GUI HTTP server.

Usage:
    python vision_mcp_stdio.py

Configure VISION_MCP_URL (default: http://127.0.0.1:8765/mcp) and optional VISION_MCP_TOKEN if needed.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import os
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.providers.proxy import ProxyMetadataMiddleware

from vision.mcp_server.connection import McpConnectionManager, PooledProxyProvider


VISION_HTTP_URL = os.environ.get("VISION_MCP_URL", "http://127.0.0.1:8765/mcp")
VISION_MCP_TOKEN = os.environ.get("VISION_MCP_TOKEN") or None
VISION_PROXY_TIMEOUT = float(os.environ.get("VISION_MCP_PROXY_TIMEOUT", "30.0"))
VISION_PROXY_MAX_SESSIONS = int(os.environ.get("VISION_MCP_PROXY_POOL", "6"))

_INSTRUCTIONS = (
    "Forwards MCP tool, resource, and prompt calls to VISION J.A.R.V.I.S. Visual Intelligence. "
    "Independently decide when and how to visualize intelligence using `present_visualization`, "
    "`plan_contextual_knowledge`, `get_knowledge_briefing`, `batch_visualization_ops`, or specific `show_*` tools, "
    "and reuse `viz_id`s with `update_visualization` instead of creating duplicates."
)


class _ProxyManagerHolder:
    """Lazy-initialized persistent connection manager synced with VISION_HTTP_URL."""

    def __init__(self) -> None:
        self._mgr: McpConnectionManager | None = None
        self._mgr_url: str = ""
        self._mgr_token: str | None = None

    def get(self) -> McpConnectionManager:
        url = VISION_HTTP_URL
        token = os.environ.get("VISION_MCP_TOKEN") or VISION_MCP_TOKEN
        if self._mgr is None or self._mgr_url != url or self._mgr_token != token:
            self._mgr = McpConnectionManager(
                url,
                auth_token=token,
                max_sessions=VISION_PROXY_MAX_SESSIONS,
                request_timeout_sec=VISION_PROXY_TIMEOUT,
                client_name="VISION-StdioProxy",
            )
            self._mgr_url = url
            self._mgr_token = token
        return self._mgr


_holder = _ProxyManagerHolder()


def get_connection_manager() -> McpConnectionManager:
    """Return the active persistent McpConnectionManager instance."""
    return _holder.get()


@asynccontextmanager
async def _proxy_lifespan(_server: FastMCP):
    mgr = get_connection_manager()
    try:
        yield {"connection_manager": mgr}
    finally:
        await mgr.close_all()


def create_stdio_proxy(
    url: str | None = None,
    *,
    name: str = "VISION Visual Intelligence (Stdio Proxy)",
) -> FastMCP:
    """Create the FastMCP stdio proxy exposing all VISION HTTP tools, resources, and prompts."""
    global VISION_HTTP_URL
    if url:
        VISION_HTTP_URL = url
    mgr = get_connection_manager()
    provider = PooledProxyProvider(mgr, cache_ttl=30.0, identity="proxy")
    server = FastMCP(
        name=name,
        instructions=_INSTRUCTIONS,
        lifespan=_proxy_lifespan,
    )
    server.add_provider(provider)
    server.middleware.append(ProxyMetadataMiddleware(provider))
    return server


proxy = create_stdio_proxy()


async def _forward(tool_name: str, arguments: dict[str, Any] | None = None) -> Any:
    """Forward a single tool call through the persistent pooled connection manager."""
    return await get_connection_manager().call_tool_structured(tool_name, arguments or {})


if __name__ == "__main__":
    proxy.run(transport="stdio")
