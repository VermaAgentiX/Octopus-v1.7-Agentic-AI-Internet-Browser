"""Multi-agent MCP session & telemetry registry for external AI clients."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
import time
from typing import Any, Optional

from vision.core.event_bus import EventBus


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class AgentSessionInfo:
    """Live telemetry record for a connected external AI agent or MCP client."""

    agent_id: str
    client_label: str = "external-mcp-client"
    transport: str = "streamable-http"
    connected_at: str = field(default_factory=_utc_iso)
    last_seen_at: str = field(default_factory=_utc_iso)
    last_seen_mono: float = field(default_factory=time.monotonic)
    request_count: int = 0
    error_count: int = 0
    total_latency_ms: float = 0.0
    last_action: str = ""
    active: bool = True

    def to_dict(self) -> dict[str, Any]:
        avg_ms = round(self.total_latency_ms / self.request_count, 2) if self.request_count else 0.0
        return {
            "agent_id": self.agent_id,
            "client_label": self.client_label,
            "transport": self.transport,
            "connected_at": self.connected_at,
            "last_seen_at": self.last_seen_at,
            "request_count": self.request_count,
            "error_count": self.error_count,
            "avg_latency_ms": avg_ms,
            "last_action": self.last_action,
            "active": self.active,
        }


class AgentSessionRegistry:
    """Tracks multiple external MCP agents concurrently and emits EventBus lifecycle events."""

    def __init__(
        self,
        event_bus: Optional[EventBus] = None,
        *,
        idle_timeout_sec: float = 300.0,
    ) -> None:
        self._lock = threading.RLock()
        self._event_bus = event_bus
        self._idle_timeout_sec = max(30.0, float(idle_timeout_sec))
        self._sessions: dict[str, AgentSessionInfo] = {}

    def set_event_bus(self, event_bus: Optional[EventBus]) -> None:
        with self._lock:
            self._event_bus = event_bus

    def register_activity(
        self,
        agent_id: str,
        *,
        client_label: str = "",
        transport: str = "streamable-http",
        action: str = "",
        latency_ms: float | None = None,
        is_error: bool = False,
    ) -> AgentSessionInfo:
        aid = (agent_id or "").strip() or "anonymous-mcp"
        is_new = False
        with self._lock:
            sess = self._sessions.get(aid)
            if sess is None or not sess.active:
                is_new = True
                sess = AgentSessionInfo(
                    agent_id=aid,
                    client_label=client_label or aid,
                    transport=transport,
                )
                self._sessions[aid] = sess
            if client_label and sess.client_label == aid:
                sess.client_label = client_label
            sess.last_seen_at = _utc_iso()
            sess.last_seen_mono = time.monotonic()
            sess.request_count += 1
            if is_error:
                sess.error_count += 1
            if latency_ms is not None:
                sess.total_latency_ms += max(0.0, float(latency_ms))
            if action:
                sess.last_action = action
            snap = sess.to_dict()
            bus = self._event_bus

        if is_new and bus is not None:
            bus.publish("agent.connected", snap, request_id=aid)
        return sess

    def disconnect(self, agent_id: str, *, reason: str = "session_closed") -> bool:
        aid = (agent_id or "").strip()
        if not aid:
            return False
        with self._lock:
            sess = self._sessions.get(aid)
            if sess is None or not sess.active:
                return False
            sess.active = False
            sess.last_seen_at = _utc_iso()
            snap = {**sess.to_dict(), "reason": reason}
            bus = self._event_bus
        if bus is not None:
            bus.publish("agent.disconnected", snap, request_id=aid)
        return True

    def expire_idle(self) -> list[str]:
        now = time.monotonic()
        expired: list[dict[str, Any]] = []
        with self._lock:
            for aid, sess in self._sessions.items():
                if sess.active and (now - sess.last_seen_mono) > self._idle_timeout_sec:
                    sess.active = False
                    expired.append({**sess.to_dict(), "reason": "idle_timeout"})
            bus = self._event_bus
        if bus is not None:
            for snap in expired:
                bus.publish("agent.disconnected", snap, request_id=snap["agent_id"])
        return [s["agent_id"] for s in expired]

    def disconnect_all(self) -> None:
        with self._lock:
            active_ids = [aid for aid, s in self._sessions.items() if s.active]
        for aid in active_ids:
            self.disconnect(aid, reason="server_shutdown")

    def list_sessions(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        self.expire_idle()
        with self._lock:
            return [
                s.to_dict()
                for s in self._sessions.values()
                if (not active_only or s.active)
            ]
