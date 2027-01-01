"""Real-time Agent Intelligence Engine, event envelopes, and isolated task state manager."""

from __future__ import annotations

import re
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from PySide6.QtCore import QCoreApplication, QMetaMethod, QObject, Qt, QThread, QTimer, Signal, Slot
from pydantic import BaseModel, ConfigDict, Field

from vision.core.event_bus import BusEvent, EventBus
from vision.core.performance_manager import PerformanceManager

FindingVerificationState = Literal[
    "VERIFIED",
    "PRELIMINARY",
    "UNVERIFIED",
    "DISPUTED",
    "FAILED_TO_VERIFY",
]
PlanStepStatus = Literal["pending", "active", "completed", "failed", "skipped"]
ToolCallStatus = Literal["running", "completed", "failed", "retrying"]
TaskStatus = Literal["idle", "running", "completed", "partial", "failed", "cancelled"]


_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(sk-[A-Za-z0-9_\-]{12,})\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b(AIza[0-9A-Za-z\-_]{20,})\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"\b(Bearer\s+[A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (
        re.compile(
            r"(?i)(api[_-]?key|secret|password|passwd|token|authorization)\s*[:=]\s*['\"]?([^\s'\",;]{6,})['\"]?"
        ),
        r"\1=[REDACTED]",
    ),
)


def sanitize_text(value: Any, *, max_len: int = 2000) -> str:
    """Redact credentials/tokens and bound string length before UI rendering or logging."""
    text = str(value or "")
    for pat, repl in _SECRET_PATTERNS:
        text = pat.sub(repl, text)
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentEventEnvelope(BaseModel):
    """Structured event envelope for all real-time agent intelligence reports."""

    model_config = ConfigDict(extra="allow")
    event_id: str = Field(default_factory=lambda: f"evt-{uuid.uuid4().hex[:10]}")
    task_id: str
    session_id: str = "default"
    event_type: str
    timestamp: str = Field(default_factory=utc_iso)
    sequence_number: int = Field(default=0, ge=0)
    source: str = "agent"
    payload: dict[str, Any] = Field(default_factory=dict)


class AgentIntentRecord(BaseModel):
    """Observable understanding of the user's request."""

    model_config = ConfigDict(extra="allow")
    task_id: str
    session_id: str = "default"
    user_request: str
    interpreted_intent: str
    main_objective: str = ""
    expected_deliverables: list[str] = Field(default_factory=list)
    category: str = "research"
    execution_mode: str = "parallel_search_and_llm"
    required_capabilities: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    info_needed: list[str] = Field(default_factory=list)
    recommended_huds: list[str] = Field(default_factory=list)
    revision: int = 1
    updated_at: str = Field(default_factory=utc_iso)


class ExecutionPlanStep(BaseModel):
    """Single user-facing step in the agent's current execution plan."""

    model_config = ConfigDict(extra="allow")
    step_id: str
    title: str
    status: PlanStepStatus = "pending"
    depends_on: list[str] = Field(default_factory=list)
    detail: str = ""
    started_at: str = ""
    finished_at: str = ""
    duration_ms: Optional[float] = None


class ContextItemRecord(BaseModel):
    """Context item inspected, selected, retrieved, or removed by the agent."""

    model_config = ConfigDict(extra="allow")
    context_id: str
    task_id: str
    source_name: str
    source_type: str = "document"
    relevance: str = ""
    active: bool = True
    timestamp: str = Field(default_factory=utc_iso)
    verification_status: Optional[str] = None
    content_preview: str = ""
    source_ref: str = ""


class ToolActivityRecord(BaseModel):
    """Live MCP / local tool invocation correlated in place by call_id."""

    model_config = ConfigDict(extra="allow")
    call_id: str
    task_id: str
    tool_name: str
    mcp_server: str = "vision"
    purpose: str = ""
    input_summary: str = ""
    output_summary: str = ""
    status: ToolCallStatus = "running"
    start_time: str = Field(default_factory=utc_iso)
    started_monotonic: float = Field(default_factory=time.perf_counter)
    duration_ms: Optional[float] = None
    error: str = ""
    retry_count: int = 0


class AgentFindingRecord(BaseModel):
    """Evidence-backed finding discovered during task execution."""

    model_config = ConfigDict(extra="allow")
    finding_id: str
    task_id: str
    title: str
    summary: str = ""
    source: str = ""
    source_url: str = ""
    evidence: str = ""
    timestamp: str = Field(default_factory=utc_iso)
    verification_status: FindingVerificationState = "PRELIMINARY"
    confidence: Optional[float] = None


class TerminalLogEntry(BaseModel):
    """Single real execution event line for the Live Agent Terminal."""

    event_id: str
    task_id: str
    timestamp: str
    level: str
    message: str
    detail: dict[str, Any] = Field(default_factory=dict)


class AgentTaskState(BaseModel):
    """Isolated per-task agent intelligence state."""

    task_id: str
    session_id: str = "default"
    agent_name: str = "J.A.R.V.I.S."
    status: TaskStatus = "running"
    stage: str = "initialized"
    user_request: str = ""
    created_at: str = Field(default_factory=utc_iso)
    updated_at: str = Field(default_factory=utc_iso)
    started_monotonic: float = Field(default_factory=time.perf_counter)
    duration_ms: Optional[float] = None

    intent: Optional[AgentIntentRecord] = None
    plan_steps: list[ExecutionPlanStep] = Field(default_factory=list)
    plan_notes: list[str] = Field(default_factory=list)
    context_items: list[ContextItemRecord] = Field(default_factory=list)
    tool_calls: list[ToolActivityRecord] = Field(default_factory=list)
    findings: list[AgentFindingRecord] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    connected_servers: list[str] = Field(default_factory=lambda: ["vision"])

    final_summary: str = ""
    completed_objectives: list[str] = Field(default_factory=list)
    incomplete_objectives: list[str] = Field(default_factory=list)
    sources: list[dict[str, str]] = Field(default_factory=list)
    token_usage: dict[str, int] = Field(default_factory=dict)

    last_seq: int = 0
    tool_call_count: int = 0
    tool_success_count: int = 0
    tool_failure_count: int = 0
    retry_count: int = 0
    cache_hits: int = 0


class AgentIntelligenceEngine(QObject):
    """Converts real MCP and local orchestrator events into live, isolated HUD intelligence."""

    _gui_notify = Signal(str, object)

    task_state_updated = Signal(str, dict)
    terminal_entry_added = Signal(str, dict)
    terminal_entries_batched = Signal(str, list)
    neural_graph_updated = Signal(str, dict)
    active_task_changed = Signal(str)

    def __init__(
        self,
        *,
        event_bus: Optional[EventBus] = None,
        performance_manager: Optional[PerformanceManager] = None,
        max_tasks: int = 30,
        max_events_per_task: int = 300,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._lock = threading.RLock()
        self.event_bus = event_bus
        self.perf = performance_manager
        self._max_tasks = max(5, int(max_tasks))
        self._max_events_per_task = max(50, int(max_events_per_task))

        self._tasks: dict[str, AgentTaskState] = {}
        self._task_order: deque[str] = deque()
        self._seen_event_ids: deque[str] = deque(maxlen=2000)
        self._seen_event_set: set[str] = set()
        self._terminal_logs: dict[str, deque[TerminalLogEntry]] = {}
        self._active_task_id: str = ""
        self._paused: bool = False
        self._bus_unsubs: list[Any] = []
        self._dirty_tasks: dict[str, bool] = {}
        self._pending_terminal: dict[str, list[dict[str, Any]]] = {}
        self._term_burst_start: dict[str, float] = {}
        self._term_burst_count: dict[str, int] = {}
        self._last_emit_mono: dict[str, float] = {}
        self._burst_window_start: dict[str, float] = {}
        self._burst_count: dict[str, int] = {}
        self._coalesce_interval_sec: float = 0.025
        self._coalesce_window_sec: float = 0.05
        self._coalesce_burst_limit: int = 3
        self._flush_scheduled: bool = False
        self._flush_timer: Optional[QTimer] = None

        self._gui_notify.connect(self._deliver_gui, Qt.ConnectionType.QueuedConnection)
        if self.event_bus is not None:
            self.bind_event_bus(self.event_bus)

    @property
    def active_task_id(self) -> str:
        with self._lock:
            return self._active_task_id

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = bool(paused)
            tid = self._active_task_id
        if not paused and tid:
            self._emit_snapshot(tid, immediate=True)

    def bind_event_bus(self, bus: EventBus) -> None:
        self.unbind_event_bus()
        self.event_bus = bus
        self._bus_unsubs = [
            bus.subscribe("query.submitted", self._on_bus_query_submitted, on_gui_thread=False),
            bus.subscribe("query.intent", self._on_bus_query_intent, on_gui_thread=False),
            bus.subscribe("agent.status", self._on_bus_agent_status, on_gui_thread=False),
            bus.subscribe("agent.sources", self._on_bus_sources, on_gui_thread=False),
            bus.subscribe("agent.tool", self._on_bus_tool, on_gui_thread=False),
            bus.subscribe("agent.final", self._on_bus_final, on_gui_thread=False),
            bus.subscribe("agent.error", self._on_bus_error, on_gui_thread=False),
            bus.subscribe("agent.cancelled", self._on_bus_cancelled, on_gui_thread=False),
        ]

    def unbind_event_bus(self) -> None:
        for unsub in self._bus_unsubs:
            try:
                unsub()
            except Exception:
                pass
        self._bus_unsubs.clear()

    def shutdown(self) -> None:
        self.unbind_event_bus()
        if self._flush_timer is not None:
            try:
                self._flush_timer.stop()
            except Exception:
                pass
        with self._lock:
            self._tasks.clear()
            self._task_order.clear()
            self._terminal_logs.clear()
            self._seen_event_ids.clear()
            self._seen_event_set.clear()
            self._dirty_tasks.clear()
            self._pending_terminal.clear()
            self._term_burst_start.clear()
            self._term_burst_count.clear()
            self._last_emit_mono.clear()
            self._burst_window_start.clear()
            self._burst_count.clear()
            self._flush_scheduled = False

    def _on_gui_thread(self) -> bool:
        app = QCoreApplication.instance()
        return app is None or QThread.currentThread() == app.thread()

    def _ensure_and_start_flush_timer(self) -> None:
        if self._flush_timer is None:
            self._flush_timer = QTimer(self)
            self._flush_timer.setSingleShot(True)
            self._flush_timer.timeout.connect(self.flush_pending)
        if not self._flush_timer.isActive():
            self._flush_timer.start(int(self._coalesce_interval_sec * 1000))

    @Slot(str, object)
    def _deliver_gui(self, kind: str, data: object) -> None:
        if kind == "schedule_flush":
            self._ensure_and_start_flush_timer()
            return
        with self._lock:
            paused = self._paused
        if kind == "active_task" and isinstance(data, str):
            self.active_task_changed.emit(data)
            return
        if paused:
            return
        if kind == "snapshot" and isinstance(data, tuple) and len(data) == 2:
            tid, snap = data
            self.task_state_updated.emit(tid, snap)
        elif kind == "terminal" and isinstance(data, tuple) and len(data) == 2:
            tid, entry = data
            self.terminal_entry_added.emit(tid, entry)
        elif kind == "terminal_batch" and isinstance(data, tuple) and len(data) == 2:
            tid, batch = data
            self.terminal_entries_batched.emit(tid, batch)
        elif kind == "graph" and isinstance(data, tuple) and len(data) == 2:
            tid, graph = data
            self.neural_graph_updated.emit(tid, graph)

    @Slot()
    def flush_pending(self) -> None:
        """Coalesced flush of buffered terminal batches, task snapshots, and neural-graph updates."""
        with self._lock:
            dirty = dict(self._dirty_tasks)
            term_batches = {k: list(v) for k, v in self._pending_terminal.items() if v}
            self._dirty_tasks.clear()
            self._pending_terminal.clear()
            self._flush_scheduled = False
            paused = self._paused
            now = time.monotonic()
            if paused:
                for tid, inc in dirty.items():
                    self._dirty_tasks[tid] = self._dirty_tasks.get(tid, False) or inc
                for tid, entries in term_batches.items():
                    self._pending_terminal.setdefault(tid, []).extend(entries)
                return
            for tid in dirty:
                self._last_emit_mono[tid] = now
                self._burst_window_start[tid] = now
                self._burst_count[tid] = 0
            for tid in term_batches:
                self._term_burst_start[tid] = now
                self._term_burst_count[tid] = 0

        on_gui = self._on_gui_thread()
        has_batch_listeners = self.isSignalConnected(QMetaMethod.fromSignal(self.terminal_entries_batched))
        for tid, entries in term_batches.items():
            if has_batch_listeners:
                if on_gui:
                    self.terminal_entries_batched.emit(tid, entries)
                else:
                    self._gui_notify.emit("terminal_batch", (tid, entries))
            else:
                for e in entries:
                    if on_gui:
                        self.terminal_entry_added.emit(tid, e)
                    else:
                        self._gui_notify.emit("terminal", (tid, e))

        for tid, include_graph in dirty.items():
            snap = self.get_task_snapshot(tid)
            if snap is not None:
                if on_gui:
                    self.task_state_updated.emit(tid, snap)
                else:
                    self._gui_notify.emit("snapshot", (tid, snap))
            if include_graph:
                graph = self.build_neural_graph(tid)
                if graph is not None:
                    if on_gui:
                        self.neural_graph_updated.emit(tid, graph)
                    else:
                        self._gui_notify.emit("graph", (tid, graph))

    def _get_or_create_task(
        self,
        task_id: str,
        *,
        session_id: str = "default",
        agent_name: str = "J.A.R.V.I.S.",
        user_request: str = "",
    ) -> AgentTaskState:
        tid = (task_id or "").strip() or f"task-{uuid.uuid4().hex[:8]}"
        task = self._tasks.get(tid)
        if task is None:
            task = AgentTaskState(
                task_id=tid,
                session_id=(session_id or "default").strip() or "default",
                agent_name=sanitize_text(agent_name or "J.A.R.V.I.S.", max_len=64),
                user_request=sanitize_text(user_request, max_len=500),
            )
            self._tasks[tid] = task
            self._task_order.append(tid)
            self._terminal_logs[tid] = deque(maxlen=self._max_events_per_task)
            while len(self._task_order) > self._max_tasks:
                old_tid = self._task_order.popleft()
                if old_tid != tid:
                    self._tasks.pop(old_tid, None)
                    self._terminal_logs.pop(old_tid, None)
            self._active_task_id = tid
            self._gui_notify.emit("active_task", tid)
        else:
            if session_id and task.session_id == "default":
                task.session_id = session_id
            if user_request and not task.user_request:
                task.user_request = sanitize_text(user_request, max_len=500)
        return task

    def _accept_envelope(self, env: AgentEventEnvelope) -> tuple[bool, bool]:
        """Register event_id for duplicate protection; return (accepted, is_in_order)."""
        with self._lock:
            if env.event_id in self._seen_event_set:
                return (False, False)
            if len(self._seen_event_ids) == self._seen_event_ids.maxlen:
                dropped = self._seen_event_ids.popleft()
                self._seen_event_set.discard(dropped)
            self._seen_event_ids.append(env.event_id)
            self._seen_event_set.add(env.event_id)

            task = self._tasks.get(env.task_id)
            if task is not None and env.sequence_number > 0:
                if env.sequence_number < task.last_seq:
                    return (True, False)
                task.last_seq = env.sequence_number
        return (True, True)

    def _log_terminal(
        self,
        task_id: str,
        level: str,
        message: str,
        *,
        event_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        entry = TerminalLogEntry(
            event_id=event_id or f"log-{uuid.uuid4().hex[:8]}",
            task_id=task_id,
            timestamp=datetime.now().strftime("%H:%M:%S"),
            level=level.upper(),
            message=sanitize_text(message, max_len=360),
            detail={k: sanitize_text(v, max_len=400) for k, v in (detail or {}).items()},
        )
        dumped = entry.model_dump()
        now = time.monotonic()
        should_batch = False
        should_schedule = False
        with self._lock:
            buf = self._terminal_logs.setdefault(task_id, deque(maxlen=self._max_events_per_task))
            buf.append(entry)
            w_start = self._term_burst_start.get(task_id, 0.0)
            if (now - w_start) >= self._coalesce_window_sec:
                self._term_burst_start[task_id] = now
                self._term_burst_count[task_id] = 1
            else:
                cnt = self._term_burst_count.get(task_id, 0) + 1
                self._term_burst_count[task_id] = cnt
                if cnt > self._coalesce_burst_limit:
                    should_batch = True
                    q_list = self._pending_terminal.setdefault(task_id, [])
                    q_list.append(dumped)
                    if len(q_list) > self._max_events_per_task:
                        del q_list[:-self._max_events_per_task]
                    if not self._flush_scheduled:
                        self._flush_scheduled = True
                        should_schedule = True

        if should_batch:
            if should_schedule:
                if self._on_gui_thread():
                    self._ensure_and_start_flush_timer()
                else:
                    self._gui_notify.emit("schedule_flush", None)
            return
        self._gui_notify.emit("terminal", (task_id, dumped))

    def _emit_snapshot(
        self,
        task_id: str,
        *,
        include_graph: bool = True,
        immediate: bool = False,
    ) -> None:
        now = time.monotonic()
        should_schedule = False
        with self._lock:
            if self._paused:
                self._dirty_tasks[task_id] = self._dirty_tasks.get(task_id, False) or include_graph
                return
            if not immediate:
                win_start = self._burst_window_start.get(task_id, 0.0)
                if (now - win_start) >= self._coalesce_window_sec:
                    self._burst_window_start[task_id] = now
                    self._burst_count[task_id] = 1
                else:
                    cnt = self._burst_count.get(task_id, 0) + 1
                    self._burst_count[task_id] = cnt
                    if cnt > self._coalesce_burst_limit:
                        self._dirty_tasks[task_id] = self._dirty_tasks.get(task_id, False) or include_graph
                        if not self._flush_scheduled:
                            self._flush_scheduled = True
                            should_schedule = True
                        if should_schedule:
                            if self._on_gui_thread():
                                self._ensure_and_start_flush_timer()
                            else:
                                self._gui_notify.emit("schedule_flush", None)
                        return
            else:
                self._burst_window_start[task_id] = now
                self._burst_count[task_id] = 0
            self._last_emit_mono[task_id] = now
            self._dirty_tasks.pop(task_id, None)

        snap = self.get_task_snapshot(task_id)
        if snap is not None:
            self._gui_notify.emit("snapshot", (task_id, snap))
        if include_graph:
            graph = self.build_neural_graph(task_id)
            if graph is not None:
                self._gui_notify.emit("graph", (task_id, graph))

    def process_envelope(self, raw_envelope: dict[str, Any] | AgentEventEnvelope) -> dict[str, Any]:
        env = raw_envelope if isinstance(raw_envelope, AgentEventEnvelope) else AgentEventEnvelope.model_validate(raw_envelope)
        accepted, in_order = self._accept_envelope(env)
        if not accepted:
            return {"ok": True, "duplicate": True, "event_id": env.event_id, "task_id": env.task_id}

        et = env.event_type
        p = dict(env.payload or {})
        if et == "intent":
            return self.publish_intent(
                task_id=env.task_id,
                session_id=env.session_id,
                agent_name=env.source,
                in_order=in_order,
                event_id=env.event_id,
                **p,
            )
        if et == "plan":
            return self.publish_execution_plan(
                task_id=env.task_id,
                session_id=env.session_id,
                in_order=in_order,
                event_id=env.event_id,
                **p,
            )
        if et in {"context_selected", "context_updated"}:
            return self.publish_context(
                task_id=env.task_id,
                session_id=env.session_id,
                event_id=env.event_id,
                **p,
            )
        if et == "tool_activity":
            return self.publish_tool_activity(
                task_id=env.task_id,
                session_id=env.session_id,
                event_id=env.event_id,
                **p,
            )
        if et == "finding":
            return self.publish_finding(
                task_id=env.task_id,
                session_id=env.session_id,
                event_id=env.event_id,
                **p,
            )
        if et == "progress":
            return self.publish_progress(
                task_id=env.task_id,
                session_id=env.session_id,
                in_order=in_order,
                event_id=env.event_id,
                **p,
            )
        if et == "error":
            return self.publish_error(
                task_id=env.task_id,
                session_id=env.session_id,
                event_id=env.event_id,
                **p,
            )
        if et == "completion":
            return self.publish_completion(
                task_id=env.task_id,
                session_id=env.session_id,
                in_order=in_order,
                event_id=env.event_id,
                **p,
            )
        return {"ok": True, "event_id": env.event_id, "task_id": env.task_id}

    def publish_intent(
        self,
        *,
        task_id: str,
        user_request: str,
        interpreted_intent: str,
        session_id: str = "default",
        agent_name: str = "J.A.R.V.I.S.",
        main_objective: str = "",
        expected_deliverables: list[str] | None = None,
        category: str = "research",
        execution_mode: str = "parallel_search_and_llm",
        required_capabilities: list[str] | None = None,
        constraints: list[str] | None = None,
        info_needed: list[str] | None = None,
        recommended_huds: list[str] | None = None,
        in_order: bool = True,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            task = self._get_or_create_task(
                task_id, session_id=session_id, agent_name=agent_name, user_request=user_request
            )
            rev = (task.intent.revision + 1) if task.intent is not None else 1
            intent = AgentIntentRecord(
                task_id=task.task_id,
                session_id=task.session_id,
                user_request=sanitize_text(user_request, max_len=500),
                interpreted_intent=sanitize_text(interpreted_intent, max_len=500),
                main_objective=sanitize_text(main_objective or interpreted_intent, max_len=400),
                expected_deliverables=[sanitize_text(x, max_len=140) for x in (expected_deliverables or [])],
                category=sanitize_text(category, max_len=60),
                execution_mode=sanitize_text(execution_mode, max_len=60),
                required_capabilities=[sanitize_text(x, max_len=80) for x in (required_capabilities or [])],
                constraints=[sanitize_text(x, max_len=160) for x in (constraints or [])],
                info_needed=[sanitize_text(x, max_len=160) for x in (info_needed or [])],
                recommended_huds=[sanitize_text(x, max_len=60) for x in (recommended_huds or [])],
                revision=rev,
            )
            task.intent = intent
            if in_order and task.status == "idle":
                task.status = "running"
            if in_order:
                task.stage = "intent_identified"
            task.updated_at = utc_iso()

        self._log_terminal(
            task.task_id,
            "INTENT",
            f"[{intent.category}] {intent.interpreted_intent}",
            event_id=event_id,
            detail=intent.model_dump(),
        )
        self._emit_snapshot(task.task_id, immediate=True)
        return {"ok": True, "task_id": task.task_id, "revision": rev, "intent": intent.model_dump()}

    def publish_execution_plan(
        self,
        *,
        task_id: str,
        steps: list[dict[str, Any]],
        session_id: str = "default",
        plan_note: str = "",
        in_order: bool = True,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            task = self._get_or_create_task(task_id, session_id=session_id)
            parsed_steps: list[ExecutionPlanStep] = []
            existing_by_id = {s.step_id: s for s in task.plan_steps}
            for idx, raw in enumerate(steps or []):
                sid = str(raw.get("step_id") or raw.get("id") or f"step-{idx + 1}")
                prev = existing_by_id.get(sid)
                st = str(raw.get("status") or (prev.status if prev else "pending"))
                if st not in {"pending", "active", "completed", "failed", "skipped"}:
                    st = "pending"
                started = str(raw.get("started_at") or (prev.started_at if prev else ""))
                finished = str(raw.get("finished_at") or (prev.finished_at if prev else ""))
                if st == "active" and not started:
                    started = utc_iso()
                if st in {"completed", "failed"} and not finished:
                    finished = utc_iso()
                parsed_steps.append(
                    ExecutionPlanStep(
                        step_id=sid,
                        title=sanitize_text(raw.get("title") or f"Step {idx + 1}", max_len=200),
                        status=st,  # type: ignore[arg-type]
                        depends_on=[str(d) for d in (raw.get("depends_on") or [])],
                        detail=sanitize_text(raw.get("detail") or "", max_len=300),
                        started_at=started,
                        finished_at=finished,
                        duration_ms=raw.get("duration_ms"),
                    )
                )
            task.plan_steps = parsed_steps
            if plan_note:
                task.plan_notes.append(sanitize_text(plan_note, max_len=240))
                task.plan_notes = task.plan_notes[-10:]
            if in_order:
                task.stage = "executing_plan"
            task.updated_at = utc_iso()

        active_titles = [s.title for s in parsed_steps if s.status == "active"]
        msg = (
            f"Active: {active_titles[0]}"
            if active_titles
            else f"Execution plan updated ({len(parsed_steps)} steps)"
        )
        self._log_terminal(task.task_id, "PLAN", msg, event_id=event_id, detail={"steps": len(parsed_steps), "note": plan_note})
        self._emit_snapshot(task.task_id, immediate=True)
        return {"ok": True, "task_id": task.task_id, "step_count": len(parsed_steps)}

    def publish_context(
        self,
        *,
        task_id: str,
        items: list[dict[str, Any]] | None = None,
        remove_ids: list[str] | None = None,
        session_id: str = "default",
        event_id: str | None = None,
        **single_item: Any,
    ) -> dict[str, Any]:
        raw_items = list(items or [])
        if not raw_items and (single_item.get("source_name") or single_item.get("context_id")):
            raw_items = [single_item]

        added_or_updated: list[str] = []
        removed: list[str] = list(remove_ids or [])

        with self._lock:
            task = self._get_or_create_task(task_id, session_id=session_id)
            by_id = {c.context_id: idx for idx, c in enumerate(task.context_items)}
            for r_id in removed:
                if r_id in by_id:
                    task.context_items[by_id[r_id]].active = False
                    task.context_items[by_id[r_id]].timestamp = utc_iso()

            for raw in raw_items:
                cid = str(raw.get("context_id") or raw.get("id") or f"ctx-{uuid.uuid4().hex[:8]}")
                rec = ContextItemRecord(
                    context_id=cid,
                    task_id=task.task_id,
                    source_name=sanitize_text(raw.get("source_name") or cid, max_len=140),
                    source_type=sanitize_text(raw.get("source_type") or "document", max_len=40),
                    relevance=sanitize_text(raw.get("relevance") or "", max_len=240),
                    active=bool(raw.get("active", True)),
                    verification_status=(
                        sanitize_text(raw["verification_status"], max_len=32)
                        if raw.get("verification_status")
                        else None
                    ),
                    content_preview=sanitize_text(raw.get("content_preview") or raw.get("content") or "", max_len=1600),
                    source_ref=sanitize_text(raw.get("source_ref") or raw.get("url") or "", max_len=400),
                )
                if cid in by_id:
                    task.context_items[by_id[cid]] = rec
                else:
                    by_id[cid] = len(task.context_items)
                    task.context_items.append(rec)
                added_or_updated.append(rec.source_name)
            task.context_items = task.context_items[-60:]
            task.updated_at = utc_iso()

        if added_or_updated:
            self._log_terminal(
                task.task_id,
                "CONTEXT",
                f"Context selected: {', '.join(added_or_updated[:4])}",
                event_id=event_id,
                detail={"sources": added_or_updated},
            )
        if removed:
            self._log_terminal(
                task.task_id,
                "CONTEXT",
                f"Deactivated context: {', '.join(removed[:4])}",
                event_id=event_id,
            )
        self._emit_snapshot(task.task_id)
        return {"ok": True, "task_id": task.task_id, "context_count": len(task.context_items)}

    def publish_tool_activity(
        self,
        *,
        task_id: str,
        tool_name: str,
        call_id: str | None = None,
        mcp_server: str = "vision",
        purpose: str = "",
        input_summary: str = "",
        output_summary: str = "",
        status: ToolCallStatus = "running",
        duration_ms: Optional[float] = None,
        error: str = "",
        retry_count: int = 0,
        session_id: str = "default",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        cid = (call_id or "").strip() or f"call-{tool_name}-{task_id}"
        with self._lock:
            task = self._get_or_create_task(task_id, session_id=session_id)
            srv = sanitize_text(mcp_server or "vision", max_len=60)
            if srv and srv not in task.connected_servers:
                task.connected_servers.append(srv)

            existing = next((t for t in task.tool_calls if t.call_id == cid), None)
            if existing is None:
                rec = ToolActivityRecord(
                    call_id=cid,
                    task_id=task.task_id,
                    tool_name=sanitize_text(tool_name, max_len=80),
                    mcp_server=srv,
                    purpose=sanitize_text(purpose, max_len=240),
                    input_summary=sanitize_text(input_summary, max_len=400),
                    output_summary=sanitize_text(output_summary, max_len=500),
                    status=status,
                    duration_ms=duration_ms,
                    error=sanitize_text(error, max_len=300),
                    retry_count=max(0, int(retry_count)),
                )
                task.tool_calls.append(rec)
                task.tool_call_count += 1
            else:
                prev_status = existing.status
                existing.status = status
                if purpose:
                    existing.purpose = sanitize_text(purpose, max_len=240)
                if input_summary:
                    existing.input_summary = sanitize_text(input_summary, max_len=400)
                if output_summary:
                    existing.output_summary = sanitize_text(output_summary, max_len=500)
                if error:
                    existing.error = sanitize_text(error, max_len=300)
                if retry_count:
                    existing.retry_count = max(existing.retry_count, int(retry_count))
                if duration_ms is not None:
                    existing.duration_ms = round(float(duration_ms), 2)
                elif status in {"completed", "failed"} and existing.duration_ms is None:
                    existing.duration_ms = round((time.perf_counter() - existing.started_monotonic) * 1000.0, 2)
                rec = existing
                if prev_status == "running" and status == "retrying":
                    task.retry_count += 1

            task.tool_success_count = sum(1 for t in task.tool_calls if t.status == "completed")
            task.tool_failure_count = sum(1 for t in task.tool_calls if t.status == "failed")
            if status == "retrying" and existing is None:
                task.retry_count += max(1, int(retry_count))
            task.tool_calls = task.tool_calls[-80:]
            task.updated_at = utc_iso()

        lvl = "TOOL" if status in {"running", "retrying"} else ("SUCCESS" if status == "completed" else "ERROR")
        msg = f"{rec.tool_name} ({rec.mcp_server}) -> {status.upper()}"
        if rec.duration_ms is not None and status in {"completed", "failed"}:
            msg += f" [{rec.duration_ms:.0f}ms]"
        if rec.error:
            msg += f" — {rec.error[:120]}"
        self._log_terminal(task.task_id, lvl, msg, event_id=event_id, detail=rec.model_dump())
        self._emit_snapshot(task.task_id)
        return {"ok": True, "task_id": task.task_id, "call_id": rec.call_id, "status": rec.status}

    def publish_finding(
        self,
        *,
        task_id: str,
        title: str,
        summary: str = "",
        source: str = "",
        source_name: str = "",
        source_url: str = "",
        evidence: str = "",
        verification_status: FindingVerificationState = "PRELIMINARY",
        confidence: Optional[float] = None,
        finding_id: str | None = None,
        session_id: str = "default",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        fid = (finding_id or "").strip() or f"find-{uuid.uuid4().hex[:8]}"
        src_val = (source or source_name).strip()
        eff_status = verification_status
        if eff_status == "VERIFIED" and not (src_val or source_url.strip() or evidence.strip()):
            eff_status = "UNVERIFIED"

        safe_url = source_url.strip()
        if safe_url and not safe_url.lower().startswith(("http://", "https://")):
            safe_url = ""

        with self._lock:
            task = self._get_or_create_task(task_id, session_id=session_id)
            rec = AgentFindingRecord(
                finding_id=fid,
                task_id=task.task_id,
                title=sanitize_text(title, max_len=200),
                summary=sanitize_text(summary, max_len=600),
                source=sanitize_text(src_val, max_len=140),
                source_url=safe_url[:400],
                evidence=sanitize_text(evidence, max_len=500),
                verification_status=eff_status,
                confidence=max(0.0, min(1.0, float(confidence))) if confidence is not None else None,
            )
            idx = next((i for i, f in enumerate(task.findings) if f.finding_id == fid), None)
            if idx is not None:
                task.findings[idx] = rec
            else:
                task.findings.append(rec)
            task.findings = task.findings[-60:]
            task.updated_at = utc_iso()

        self._log_terminal(
            task.task_id,
            "FINDING",
            f"[{rec.verification_status}] {rec.title}",
            event_id=event_id,
            detail=rec.model_dump(),
        )
        self._emit_snapshot(task.task_id)
        return {"ok": True, "task_id": task.task_id, "finding_id": fid, "verification_status": rec.verification_status}

    def publish_progress(
        self,
        *,
        task_id: str,
        stage: str,
        message: str,
        step_id: str | None = None,
        step_status: PlanStepStatus | None = None,
        token_usage: dict[str, int] | None = None,
        session_id: str = "default",
        in_order: bool = True,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            task = self._get_or_create_task(task_id, session_id=session_id)
            if in_order:
                task.stage = sanitize_text(stage or task.stage, max_len=60)
            if step_id and step_status:
                for st in task.plan_steps:
                    if st.step_id == step_id:
                        st.status = step_status
                        if step_status == "active" and not st.started_at:
                            st.started_at = utc_iso()
                        elif step_status in {"completed", "failed"}:
                            st.finished_at = utc_iso()
                        break
            if token_usage:
                for k, v in token_usage.items():
                    if isinstance(v, (int, float)) and v >= 0:
                        task.token_usage[str(k)] = int(v)
            task.updated_at = utc_iso()

        self._log_terminal(task.task_id, "INFO", f"[{stage}] {message}", event_id=event_id)
        self._emit_snapshot(task.task_id)
        return {"ok": True, "task_id": task.task_id, "stage": task.stage}

    def publish_error(
        self,
        *,
        task_id: str,
        error: str,
        recoverable: bool = True,
        recovery_action: str = "",
        session_id: str = "default",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            task = self._get_or_create_task(task_id, session_id=session_id)
            err_item = {
                "error": sanitize_text(error, max_len=400),
                "recoverable": bool(recoverable),
                "recovery_action": sanitize_text(recovery_action, max_len=240),
                "timestamp": utc_iso(),
            }
            task.errors.append(err_item)
            if not recoverable:
                task.status = "failed"
                task.stage = "failed"
            task.updated_at = utc_iso()

        self._log_terminal(
            task.task_id,
            "ERROR" if not recoverable else "WARN",
            err_item["error"],
            event_id=event_id,
            detail=err_item,
        )
        self._emit_snapshot(task.task_id, immediate=(not recoverable))
        return {"ok": True, "task_id": task.task_id, "recoverable": recoverable}

    def publish_completion(
        self,
        *,
        task_id: str,
        final_summary: str,
        status: Literal["completed", "partial", "failed"] = "completed",
        completed_objectives: list[str] | None = None,
        incomplete_objectives: list[str] | None = None,
        sources: list[dict[str, str]] | None = None,
        token_usage: dict[str, int] | None = None,
        session_id: str = "default",
        in_order: bool = True,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            task = self._get_or_create_task(task_id, session_id=session_id)
            if in_order:
                task.status = status
                task.stage = status
            task.final_summary = sanitize_text(final_summary, max_len=2000)
            if completed_objectives is not None:
                task.completed_objectives = [sanitize_text(x, max_len=200) for x in completed_objectives]
            if incomplete_objectives is not None:
                task.incomplete_objectives = [sanitize_text(x, max_len=200) for x in incomplete_objectives]
            if sources:
                task.sources = [
                    {
                        "title": sanitize_text(s.get("title") or "", max_len=140),
                        "url": str(s.get("url") or "")[:400],
                    }
                    for s in sources
                    if str(s.get("url") or "").lower().startswith(("http://", "https://"))
                ]
            if token_usage:
                for k, v in token_usage.items():
                    if isinstance(v, (int, float)) and v >= 0:
                        task.token_usage[str(k)] = int(v)
            task.duration_ms = round((time.perf_counter() - task.started_monotonic) * 1000.0, 2)
            if status == "completed":
                for st in task.plan_steps:
                    if st.status == "active":
                        st.status = "completed"
                        st.finished_at = utc_iso()
            task.updated_at = utc_iso()

        self._log_terminal(
            task.task_id,
            "SUCCESS" if status == "completed" else "WARN",
            f"Task {status}: {task.final_summary[:180]}",
            event_id=event_id,
        )
        self._emit_snapshot(task.task_id, immediate=True)
        return {"ok": True, "task_id": task.task_id, "status": task.status, "duration_ms": task.duration_ms}

    def get_task_snapshot(self, task_id: str | None = None) -> Optional[dict[str, Any]]:
        with self._lock:
            tid = task_id or self._active_task_id
            task = self._tasks.get(tid)
            if task is None:
                return None
            data = task.model_dump()
            if data["duration_ms"] is None:
                data["duration_ms"] = round((time.perf_counter() - task.started_monotonic) * 1000.0, 2)
            if self.perf is not None:
                tr = self.perf.get_trace(tid)
                if tr:
                    data["perf_trace"] = tr
                    data["cache_hits"] = max(data["cache_hits"], int(tr.get("cache_hits", 0)))
            return data

    def get_context_state(self, task_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            tid = task_id or self._active_task_id
            task = self._tasks.get(tid)
            if task is None:
                return {"ok": True, "task_id": tid, "items": []}
            return {
                "ok": True,
                "task_id": tid,
                "session_id": task.session_id,
                "items": [c.model_dump() for c in task.context_items],
            }

    def get_execution_plan(self, task_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            tid = task_id or self._active_task_id
            task = self._tasks.get(tid)
            if task is None:
                return {"ok": True, "task_id": tid, "steps": [], "notes": []}
            return {
                "ok": True,
                "task_id": tid,
                "status": task.status,
                "stage": task.stage,
                "steps": [s.model_dump() for s in task.plan_steps],
                "notes": list(task.plan_notes),
            }

    def get_terminal_entries(self, task_id: str | None = None, limit: int = 120) -> list[dict[str, Any]]:
        with self._lock:
            tid = task_id or self._active_task_id
            buf = self._terminal_logs.get(tid)
            if not buf:
                return []
            return [e.model_dump() for e in list(buf)[-max(1, limit) :]]

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "task_id": t.task_id,
                    "session_id": t.session_id,
                    "status": t.status,
                    "stage": t.stage,
                    "user_request": t.user_request,
                    "updated_at": t.updated_at,
                }
                for t in self._tasks.values()
            ]

    def build_neural_graph(self, task_id: str | None = None) -> Optional[dict[str, Any]]:
        """Build directional orchestration graph nodes & edges from actual task state."""
        with self._lock:
            tid = task_id or self._active_task_id
            task = self._tasks.get(tid)
            if task is None:
                return None

            nodes: list[dict[str, Any]] = []
            edges: list[dict[str, Any]] = []

            nodes.append(
                {
                    "id": "req",
                    "label": "USER REQUEST",
                    "kind": "request",
                    "status": "completed",
                    "detail": task.user_request or "Awaiting request",
                }
            )
            intent_status = "completed" if task.intent else ("running" if task.status == "running" else "pending")
            nodes.append(
                {
                    "id": "intent",
                    "label": f"INTENT: {task.intent.category.upper()}" if task.intent else "AGENT INTENT",
                    "kind": "intent",
                    "status": intent_status,
                    "detail": task.intent.interpreted_intent if task.intent else "Classifying intent...",
                }
            )
            edges.append({"source": "req", "target": "intent", "label": "parses"})

            plan_status = "pending"
            if task.plan_steps:
                if any(s.status == "failed" for s in task.plan_steps):
                    plan_status = "failed"
                elif any(s.status == "active" for s in task.plan_steps):
                    plan_status = "running"
                elif all(s.status in {"completed", "skipped"} for s in task.plan_steps):
                    plan_status = "completed"
                else:
                    plan_status = "running"
            elif task.status == "completed":
                plan_status = "completed"

            nodes.append(
                {
                    "id": "plan",
                    "label": f"PLAN ({len(task.plan_steps)} steps)" if task.plan_steps else "EXECUTION PLAN",
                    "kind": "plan",
                    "status": plan_status,
                    "detail": "\n".join(f"[{s.status}] {s.title}" for s in task.plan_steps[:6]) or task.stage,
                }
            )
            edges.append({"source": "intent", "target": "plan", "label": "plans"})

            active_ctx = [c for c in task.context_items if c.active]
            ctx_id = "ctx_hub"
            nodes.append(
                {
                    "id": ctx_id,
                    "label": f"CONTEXT ({len(active_ctx)} active)",
                    "kind": "context",
                    "status": "completed" if active_ctx else "pending",
                    "detail": "\n".join(f"• {c.source_name} ({c.source_type})" for c in active_ctx[:6]) or "No context selected yet",
                }
            )
            edges.append({"source": "plan", "target": ctx_id, "label": "selects"})

            for c in active_ctx[:4]:
                nid = f"ctx_{c.context_id}"
                nodes.append(
                    {
                        "id": nid,
                        "label": c.source_name[:22],
                        "kind": "context_item",
                        "status": "completed",
                        "detail": f"[{c.source_type}] {c.relevance}\n{c.content_preview[:240]}",
                    }
                )
                edges.append({"source": ctx_id, "target": nid, "label": c.source_type})

            tool_hub = "tools_hub"
            tool_status = (
                "running"
                if any(t.status in {"running", "retrying"} for t in task.tool_calls)
                else ("failed" if any(t.status == "failed" for t in task.tool_calls) else ("completed" if task.tool_calls else "pending"))
            )
            nodes.append(
                {
                    "id": tool_hub,
                    "label": f"MCP TOOLS ({len(task.tool_calls)})",
                    "kind": "tools",
                    "status": tool_status,
                    "detail": "\n".join(f"• {t.tool_name}: {t.status}" for t in task.tool_calls[:6]) or "No tools invoked",
                }
            )
            edges.append({"source": "plan", "target": tool_hub, "label": "invokes"})

            for t in task.tool_calls[-4:]:
                tid_node = f"tool_{t.call_id}"
                nodes.append(
                    {
                        "id": tid_node,
                        "label": t.tool_name[:22],
                        "kind": "tool_item",
                        "status": "running" if t.status == "retrying" else t.status,
                        "detail": f"Server: {t.mcp_server}\nStatus: {t.status}\nPurpose: {t.purpose}\nOutput: {t.output_summary[:220]}",
                    }
                )
                edges.append({"source": tool_hub, "target": tid_node, "label": t.status})

            find_status = "completed" if task.findings else ("running" if task.status == "running" else "pending")
            nodes.append(
                {
                    "id": "findings",
                    "label": f"FINDINGS ({len(task.findings)})",
                    "kind": "findings",
                    "status": find_status,
                    "detail": "\n".join(f"[{f.verification_status}] {f.title}" for f in task.findings[:6]) or "Awaiting findings",
                }
            )
            edges.append({"source": ctx_id, "target": "findings", "label": "informs"})
            edges.append({"source": tool_hub, "target": "findings", "label": "produces"})

            out_status = (
                "completed"
                if task.status == "completed"
                else ("failed" if task.status in {"failed", "cancelled"} else "pending")
            )
            nodes.append(
                {
                    "id": "output",
                    "label": "FINAL OUTPUT",
                    "kind": "output",
                    "status": out_status,
                    "detail": task.final_summary[:300] if task.final_summary else f"Stage: {task.stage}",
                }
            )
            edges.append({"source": "findings", "target": "output", "label": "synthesizes"})

            return {"task_id": tid, "nodes": nodes, "edges": edges}

    def _on_bus_query_submitted(self, evt: BusEvent) -> None:
        tid = evt.request_id or f"ask-{uuid.uuid4().hex[:8]}"
        q = str(evt.payload.get("query") or "")
        sid = str(evt.payload.get("session_id") or "default")
        with self._lock:
            self._get_or_create_task(tid, session_id=sid, user_request=q)
        self._log_terminal(tid, "INFO", f"User request received: {q}")
        self.publish_context(
            task_id=tid,
            session_id=sid,
            context_id="user_request",
            source_name="User Prompt",
            source_type="user_request",
            relevance="Primary user request",
            content_preview=q,
        )

    def _on_bus_query_intent(self, evt: BusEvent) -> None:
        tid = evt.request_id
        if not tid:
            return
        cat = str(evt.payload.get("category") or "factual")
        mode = str(evt.payload.get("execution_mode") or "direct_answer")
        huds = list(evt.payload.get("recommended_huds") or ["command"])
        with self._lock:
            task = self._tasks.get(tid)
            q = task.user_request if task else ""
            sid = task.session_id if task else "default"
        caps = ["Intent routing"]
        if evt.payload.get("needs_web_search"):
            caps.append("Web search")
        if evt.payload.get("needs_images"):
            caps.append("Visual retrieval")
        self.publish_intent(
            task_id=tid,
            session_id=sid,
            user_request=q,
            interpreted_intent=f"Handle {cat} request via {mode}",
            main_objective=f"Deliver accurate {cat} intelligence for '{q[:80]}'",
            expected_deliverables=[f"{h.replace('_', ' ').title()} HUD" for h in huds],
            category=cat,
            execution_mode=mode,
            required_capabilities=caps,
            recommended_huds=huds,
        )

    def _on_bus_agent_status(self, evt: BusEvent) -> None:
        tid = evt.request_id
        if not tid:
            return
        stage = str(evt.payload.get("stage") or "running")
        msg = str(evt.payload.get("message") or "")
        self.publish_progress(task_id=tid, stage=stage, message=msg)

    def _on_bus_sources(self, evt: BusEvent) -> None:
        tid = evt.request_id
        if not tid:
            return
        sources = list(evt.payload.get("sources") or [])
        if not sources:
            return
        ctx_items = [
            {
                "context_id": f"src-{idx}",
                "source_name": str(s.get("title") or s.get("source") or f"Source {idx + 1}"),
                "source_type": "search_result",
                "relevance": "Retrieved web search source",
                "verification_status": "VERIFIED" if s.get("verified") else "PRELIMINARY",
                "content_preview": str(s.get("snippet") or ""),
                "source_ref": str(s.get("url") or ""),
            }
            for idx, s in enumerate(sources[:6])
        ]
        self.publish_context(task_id=tid, items=ctx_items)

    def _on_bus_tool(self, evt: BusEvent) -> None:
        tid = evt.request_id
        if not tid:
            return
        p = evt.payload
        self.publish_tool_activity(
            task_id=tid,
            call_id=p.get("call_id"),
            tool_name=str(p.get("tool") or p.get("tool_name") or "tool"),
            mcp_server=str(p.get("mcp_server") or "agent"),
            purpose=str(p.get("purpose") or ""),
            input_summary=str(p.get("input") or ""),
            output_summary=str(p.get("detail") or p.get("output") or ""),
            status=str(p.get("status") or "running"),  # type: ignore[arg-type]
        )

    def _on_bus_final(self, evt: BusEvent) -> None:
        tid = evt.request_id
        if not tid:
            return
        summary = str(evt.payload.get("summary") or "Completed.")
        sources = list(evt.payload.get("sources") or [])
        self.publish_completion(
            task_id=tid,
            final_summary=summary,
            status="completed",
            sources=[{"title": str(s.get("title") or ""), "url": str(s.get("url") or "")} for s in sources],
        )

    def _on_bus_error(self, evt: BusEvent) -> None:
        tid = evt.request_id
        if not tid:
            return
        self.publish_error(task_id=tid, error=str(evt.payload.get("error") or "Error"), recoverable=False)

    def _on_bus_cancelled(self, evt: BusEvent) -> None:
        tid = evt.request_id
        if not tid:
            return
        with self._lock:
            task = self._tasks.get(tid)
            if task is not None:
                task.status = "cancelled"
                task.stage = "cancelled"
                task.duration_ms = round((time.perf_counter() - task.started_monotonic) * 1000.0, 2)
                task.updated_at = utc_iso()
        self._log_terminal(tid, "WARN", "Task cancelled by user.")
        self._emit_snapshot(tid, immediate=True)
