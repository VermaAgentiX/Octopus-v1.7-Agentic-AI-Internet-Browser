"""Persistent, concurrency-safe FastMCP Client connection pool & proxy provider."""

from __future__ import annotations

import asyncio
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import time
from typing import Any, AsyncIterator, Callable, Optional, Sequence
import uuid

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_context
from fastmcp.server.providers.proxy import (
    FastMCPProxy,
    ProxyMetadataMiddleware,
    ProxyPrompt,
    ProxyProvider,
    ProxyResource,
    ProxyTemplate,
    ProxyTool,
    _forwardable_request_meta,
    _forwardable_server_meta,
    _proxy_upstream_error,
    _relay_modern_call,
    _session_request_meta,
    _stash_proxy_request_context,
    _PROXY_TRANSPORT_ERRORS,
)
from fastmcp.tools.base import ToolResult
from fastmcp.utilities.versions import VersionSpec
import mcp.types as mcp_types


_TRANSPORT_EXCEPTIONS = (
    httpx.HTTPError,
    OSError,
    ConnectionError,
    EOFError,
    RuntimeError,
    TimeoutError,
)


@dataclass
class ToolCallMetric:
    """Latency and reliability stats for a single proxied MCP tool."""

    tool_name: str
    call_count: int = 0
    error_count: int = 0
    total_duration_ms: float = 0.0
    last_duration_ms: float = 0.0
    max_duration_ms: float = 0.0

    @property
    def avg_duration_ms(self) -> float:
        return round(self.total_duration_ms / self.call_count, 2) if self.call_count else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "call_count": self.call_count,
            "error_count": self.error_count,
            "avg_duration_ms": self.avg_duration_ms,
            "last_duration_ms": round(self.last_duration_ms, 2),
            "max_duration_ms": round(self.max_duration_ms, 2),
        }


@dataclass
class _PooledSession:
    session_id: str
    client: Client
    created_at: float = field(default_factory=time.monotonic)
    last_used_at: float = field(default_factory=time.monotonic)
    use_count: int = 0


class McpConnectionManager:
    """Manages a pool of persistent FastMCP Client sessions for Streamable HTTP.

    - Reuses open MCP sessions across calls (avoiding per-call initialize handshakes).
    - Leases an exclusive connected Client per concurrent operation so session context
      never races across parallel tool invocations.
    - Recovers transparently from server restarts or broken HTTP streams.
    - Records per-tool execution durations and preserves structured MCP responses.
    """

    def __init__(
        self,
        url: str,
        *,
        auth_token: str | None = None,
        max_sessions: int = 6,
        request_timeout_sec: float = 30.0,
        init_timeout_sec: float = 10.0,
        client_name: str = "VISION-McpConnectionManager",
    ) -> None:
        self.url = url.strip()
        self.auth_token = (auth_token or "").strip() or None
        self.max_sessions = max(1, min(16, int(max_sessions)))
        self.request_timeout_sec = max(1.0, float(request_timeout_sec))
        self.init_timeout_sec = max(1.0, float(init_timeout_sec))
        self.client_name = client_name

        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._lock: Optional[asyncio.Lock] = None
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._idle: deque[_PooledSession] = deque()
        self._active: dict[str, _PooledSession] = {}
        self._closed = False

        self._total_calls = 0
        self._total_errors = 0
        self._total_reconnects = 0
        self._connections_created = 0
        self._tool_metrics: dict[str, ToolCallMetric] = {}

    def _ensure_async_primitives(self) -> tuple[asyncio.Lock, asyncio.Semaphore]:
        cur_loop = asyncio.get_running_loop()
        if self._loop is not cur_loop:
            # New event loop (e.g. across test runs): reset loop-bound primitives and drop stale sessions
            self._idle.clear()
            self._active.clear()
            self._loop = cur_loop
            self._lock = asyncio.Lock()
            self._semaphore = asyncio.Semaphore(self.max_sessions)
            self._closed = False
        assert self._lock is not None and self._semaphore is not None
        return self._lock, self._semaphore

    def _build_client(self, session_tag: str) -> Client:
        headers: dict[str, str] = {"X-Vision-Client": self.client_name}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        transport = StreamableHttpTransport(
            url=self.url,
            headers=headers,
        )
        return Client(
            transport,
            name=f"{self.client_name}:{session_tag}",
            timeout=self.request_timeout_sec,
            init_timeout=self.init_timeout_sec,
        )

    async def _open_session(self) -> _PooledSession:
        tag = uuid.uuid4().hex[:6]
        client = self._build_client(tag)
        try:
            await client.__aenter__()
        except Exception as exc:
            try:
                await client.close()
            except Exception:
                pass
            raise ConnectionError(
                f"Failed to connect to VISION MCP server at {self.url}: {exc}"
            ) from exc
        self._connections_created += 1
        return _PooledSession(session_id=tag, client=client)

    @staticmethod
    async def _close_session(entry: _PooledSession) -> None:
        try:
            await entry.client.__aexit__(None, None, None)
        except Exception:
            pass
        try:
            await entry.client.close()
        except Exception:
            pass

    async def _acquire_session(self) -> _PooledSession:
        lock, sem = self._ensure_async_primitives()
        await sem.acquire()
        try:
            async with lock:
                if self._closed:
                    raise RuntimeError("McpConnectionManager has been shut down.")
                while self._idle:
                    entry = self._idle.pop()
                    if entry.client.is_connected():
                        self._active[entry.session_id] = entry
                        return entry
                    await self._close_session(entry)

            entry = await self._open_session()
            async with lock:
                self._active[entry.session_id] = entry
            return entry
        except BaseException:
            sem.release()
            raise

    async def _release_session(self, entry: _PooledSession, *, healthy: bool) -> None:
        lock, sem = self._ensure_async_primitives()
        discard = False
        async with lock:
            self._active.pop(entry.session_id, None)
            if not healthy or self._closed or not entry.client.is_connected():
                discard = True
            else:
                entry.last_used_at = time.monotonic()
                entry.use_count += 1
                self._idle.append(entry)
        if discard:
            await self._close_session(entry)
        sem.release()

    @asynccontextmanager
    async def lease(self) -> AsyncIterator[Client]:
        """Lease a connected persistent Client exclusively for one concurrent operation."""
        entry = await self._acquire_session()
        healthy = True
        try:
            yield entry.client
        except _TRANSPORT_EXCEPTIONS:
            healthy = False
            raise
        finally:
            await self._release_session(entry, healthy=healthy)

    def record_tool_duration(self, tool_name: str, duration_ms: float, *, ok: bool) -> None:
        self._total_calls += 1
        if not ok:
            self._total_errors += 1
        m = self._tool_metrics.get(tool_name)
        if m is None:
            m = ToolCallMetric(tool_name=tool_name)
            self._tool_metrics[tool_name] = m
        m.call_count += 1
        if not ok:
            m.error_count += 1
        m.last_duration_ms = duration_ms
        m.total_duration_ms += duration_ms
        if duration_ms > m.max_duration_ms:
            m.max_duration_ms = duration_ms

    async def call_tool_mcp(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
        meta: dict[str, Any] | None = None,
        retry_on_disconnect: bool = True,
    ) -> mcp_types.CallToolResult:
        """Execute an MCP tool over a pooled persistent session with automatic transport recovery."""
        cleaned = {k: v for k, v in (arguments or {}).items() if v is not None}
        t0 = time.perf_counter()
        attempt = 0
        while True:
            attempt += 1
            entry = await self._acquire_session()
            healthy = True
            try:
                res = await entry.client.call_tool_mcp(
                    name=tool_name,
                    arguments=cleaned,
                    timeout=timeout or self.request_timeout_sec,
                    meta=meta,
                )
                dur_ms = (time.perf_counter() - t0) * 1000.0
                is_err = bool(res.is_error if hasattr(res, "is_error") else getattr(res, "isError", False))
                self.record_tool_duration(tool_name, dur_ms, ok=not is_err)
                return res
            except _TRANSPORT_EXCEPTIONS as exc:
                healthy = False
                if retry_on_disconnect and attempt == 1:
                    self._total_reconnects += 1
                    continue
                dur_ms = (time.perf_counter() - t0) * 1000.0
                self.record_tool_duration(tool_name, dur_ms, ok=False)
                raise ConnectionError(
                    f"MCP tool '{tool_name}' failed communicating with {self.url}: {exc}"
                ) from exc
            except BaseException:
                dur_ms = (time.perf_counter() - t0) * 1000.0
                self.record_tool_duration(tool_name, dur_ms, ok=False)
                raise
            finally:
                await self._release_session(entry, healthy=healthy)

    async def call_tool_structured(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        """Call a tool and return structured_content / data / content cleanly; raises ToolError on isError."""
        res = await self.call_tool_mcp(tool_name, arguments, timeout=timeout)
        is_err = bool(res.is_error if hasattr(res, "is_error") else getattr(res, "isError", False))
        if is_err:
            texts = [
                getattr(item, "text", str(item))
                for item in getattr(res, "content", []) or []
            ]
            err_detail = "\n".join(t for t in texts if t) or f"Tool '{tool_name}' returned an MCP error."
            raise ToolError(err_detail)
        sc = getattr(res, "structured_content", None)
        if sc is not None:
            return sc
        if hasattr(res, "structuredContent") and res.structuredContent is not None:
            return res.structuredContent
        content = getattr(res, "content", []) or []
        if len(content) == 1 and hasattr(content[0], "text"):
            return content[0].text
        return [
            item.model_dump() if hasattr(item, "model_dump") else str(item)
            for item in content
        ]

    async def list_tools(self) -> list[mcp_types.Tool]:
        async with self.lease() as client:
            return list(await client.list_tools())

    async def invalidate_idle(self) -> int:
        """Close all idle pooled sessions while keeping the manager open for fresh connections."""
        if self._loop is None or self._lock is None:
            return 0
        async with self._lock:
            sessions = list(self._idle)
            self._idle.clear()
        for entry in sessions:
            await self._close_session(entry)
        return len(sessions)

    async def close_all(self) -> None:
        """Gracefully close all idle and active pooled FastMCP Client sessions."""
        if self._loop is None or self._lock is None:
            self._closed = True
            return
        async with self._lock:
            self._closed = True
            sessions = list(self._idle) + list(self._active.values())
            self._idle.clear()
            self._active.clear()
        for entry in sessions:
            await self._close_session(entry)

    def metrics(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "max_sessions": self.max_sessions,
            "idle_sessions": len(self._idle),
            "active_sessions": len(self._active),
            "connections_created": self._connections_created,
            "total_calls": self._total_calls,
            "total_errors": self._total_errors,
            "total_reconnects": self._total_reconnects,
            "tools": {k: v.to_dict() for k, v in self._tool_metrics.items()},
        }


class PooledProxyTool(ProxyTool):
    """ProxyTool backed by McpConnectionManager so every tool call reuses persistent sessions."""

    def __init__(self, conn_mgr: McpConnectionManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._conn_mgr = conn_mgr

    @classmethod
    def from_mcp_tool_pooled(
        cls,
        conn_mgr: McpConnectionManager,
        client_factory: Callable[[], Client],
        mcp_tool: mcp_types.Tool,
        *,
        identity: str = "proxy",
    ) -> "PooledProxyTool":
        from fastmcp.server.providers.proxy import get_fastmcp_metadata

        meta_info = get_fastmcp_metadata(mcp_tool.meta) if mcp_tool.meta else {}
        return cls(
            conn_mgr=conn_mgr,
            client_factory=client_factory,
            identity=identity,  # type: ignore[arg-type]
            name=mcp_tool.name,
            title=mcp_tool.title,
            description=mcp_tool.description,
            parameters=mcp_tool.input_schema,
            annotations=mcp_tool.annotations,
            output_schema=mcp_tool.output_schema,
            icons=mcp_tool.icons,
            meta=mcp_tool.meta,
            version=meta_info.get("version"),
            tags=meta_info.get("tags", []),
            execution=mcp_tool.execution,
        )

    async def run(self, arguments: dict[str, Any], context: Any = None) -> ToolResult:
        backend_name = self._backend_name or self.name
        t0 = time.perf_counter()
        ctx = context or get_context()
        meta = _forwardable_request_meta(ctx, version=self.version)

        for attempt in (1, 2):
            try:
                async with self._conn_mgr.lease() as client:
                    _stash_proxy_request_context(client, ctx)
                    request_meta = _session_request_meta(meta)
                    if hasattr(client, "session") and client.session is not None:
                        result = await client.call_tool_mcp(
                            name=backend_name,
                            arguments=arguments,
                            meta=meta,
                        )
                    else:
                        result = await client.call_tool_mcp(
                            name=backend_name,
                            arguments=arguments,
                            meta=meta,
                        )
                    _ = request_meta
                dur_ms = (time.perf_counter() - t0) * 1000.0
                is_err = bool(result.is_error if hasattr(result, "is_error") else getattr(result, "isError", False))
                self._conn_mgr.record_tool_duration(backend_name, dur_ms, ok=not is_err)
                structured = result.structured_content if hasattr(result, "structured_content") else getattr(result, "structuredContent", None)
                res_meta = _forwardable_server_meta(getattr(result, "meta", None), self._identity) or None
                return ToolResult(
                    content=list(getattr(result, "content", []) or []),
                    structured_content=structured if isinstance(structured, dict) else None,
                    meta=res_meta,
                    is_error=is_err,
                )
            except _TRANSPORT_EXCEPTIONS as exc:
                if attempt == 1:
                    self._conn_mgr._total_reconnects += 1
                    continue
                dur_ms = (time.perf_counter() - t0) * 1000.0
                self._conn_mgr.record_tool_duration(backend_name, dur_ms, ok=False)
                return ToolResult(
                    content=[
                        mcp_types.TextContent(
                            type="text",
                            text=f"Upstream VISION MCP server error for '{backend_name}' ({self._conn_mgr.url}): {exc}",
                        )
                    ],
                    is_error=True,
                )
            except Exception as exc:
                dur_ms = (time.perf_counter() - t0) * 1000.0
                self._conn_mgr.record_tool_duration(backend_name, dur_ms, ok=False)
                return ToolResult(
                    content=[
                        mcp_types.TextContent(
                            type="text",
                            text=f"Tool '{backend_name}' failed: {exc}",
                        )
                    ],
                    is_error=True,
                )
        raise RuntimeError("Unreachable")


class PooledProxyProvider(ProxyProvider):
    """ProxyProvider using McpConnectionManager for pooled persistent session reuse."""

    def __init__(
        self,
        conn_mgr: McpConnectionManager,
        *,
        cache_ttl: float = 60.0,
        identity: str = "proxy",
    ) -> None:
        self.conn_mgr = conn_mgr
        super().__init__(
            client_factory=lambda: conn_mgr._build_client("adhoc"),
            cache_ttl=cache_ttl,
            identity=identity,  # type: ignore[arg-type]
        )

    async def _list_tools(self) -> Sequence[Any]:
        self._tools_generation += 1
        generation = self._tools_generation
        try:
            async with self.conn_mgr.lease() as client:
                mcp_tools = await client.list_tools()
                tools = [
                    PooledProxyTool.from_mcp_tool_pooled(
                        self.conn_mgr,
                        self.client_factory,
                        t,
                        identity=self.identity,
                    )
                    for t in mcp_tools
                ]
        except _PROXY_TRANSPORT_ERRORS as error:
            raise _proxy_upstream_error(error) from error
        except _TRANSPORT_EXCEPTIONS as error:
            raise _proxy_upstream_error(error) from error
        if generation == self._tools_generation:
            from fastmcp.server.providers.proxy import _CacheEntry

            self._tools_cache = _CacheEntry(tools, time.monotonic())
        return tools

    async def _list_resources(self) -> Sequence[Any]:
        self._resources_generation += 1
        generation = self._resources_generation
        try:
            async with self.conn_mgr.lease() as client:
                mcp_res = await client.list_resources()
                resources = [
                    ProxyResource.from_mcp_resource(
                        self.client_factory, r, identity=self.identity
                    )
                    for r in mcp_res
                ]
        except Exception:
            resources = []
        if generation == self._resources_generation:
            from fastmcp.server.providers.proxy import _CacheEntry

            self._resources_cache = _CacheEntry(resources, time.monotonic())
        return resources

    async def _list_prompts(self) -> Sequence[Any]:
        self._prompts_generation += 1
        generation = self._prompts_generation
        try:
            async with self.conn_mgr.lease() as client:
                mcp_prompts = await client.list_prompts()
                prompts = [
                    ProxyPrompt.from_mcp_prompt(
                        self.client_factory, p, identity=self.identity
                    )
                    for p in mcp_prompts
                ]
        except Exception:
            prompts = []
        if generation == self._prompts_generation:
            from fastmcp.server.providers.proxy import _CacheEntry

            self._prompts_cache = _CacheEntry(prompts, time.monotonic())
        return prompts
