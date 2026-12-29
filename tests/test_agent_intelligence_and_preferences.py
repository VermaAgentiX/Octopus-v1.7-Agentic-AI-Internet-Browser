"""Comprehensive tests for Real-Time Agent Intelligence, InformationPreferenceEngine, and FastMCP activity tools."""

from __future__ import annotations

import asyncio
import socket
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication
from fastmcp import Client

from octopus.animations.animation_manager import AnimationManager
from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.agent_intelligence import AgentEventEnvelope, AgentIntelligenceEngine
from octopus.core.agent_orchestrator import AgentOrchestrator
from octopus.core.event_bus import EventBus
from octopus.core.intent_router import IntentRouter
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import AgentSettings, InformationPreferences
from octopus.core.performance_manager import PerformanceManager
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.hud.agent_performance_hud import AgentPerformanceHud
from octopus.hud.context_hud import ContextExplorerHud
from octopus.hud.execution_hud import ExecutionPlanHud
from octopus.hud.hud_coordinator import HudCoordinator
from octopus.hud.intent_hud import AgentIntentHud
from octopus.hud.neural_graph_hud import AgentNeuralGraphHud
from octopus.hud.terminal_hud import LiveAgentTerminalHud
from octopus.mcp_server.server import McpServerRunner
from octopus.presentation.hud_router import HUDPresentationRouter
from octopus.presentation.preference_engine import InformationPreferenceEngine
from octopus.ui.nexus_console import NexusConsoleWindow


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pump(duration: float = 0.05) -> None:
    app = QApplication.instance()
    if app is None:
        return
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


def test_agent_intelligence_lifecycle_isolation_ordering_and_secrets() -> None:
    bus = EventBus()
    perf = PerformanceManager()
    ie = AgentIntelligenceEngine(event_bus=bus, performance_manager=perf, max_tasks=10)

    # 1. Intent + revision
    r1 = ie.publish_intent(
        task_id="task-a",
        session_id="sess-1",
        user_request="Research autonomous AI agents",
        interpreted_intent="Investigate leading agent frameworks",
        category="research",
        expected_deliverables=["Research HUD", "Comparison Matrix"],
        recommended_huds=["research", "comparison"],
    )
    assert r1["revision"] == 1
    r2 = ie.publish_intent(
        task_id="task-a",
        session_id="sess-1",
        user_request="Research autonomous AI agents",
        interpreted_intent="Compare LangGraph, CrewAI, and AutoGen",
        category="comparison",
    )
    assert r2["revision"] == 2

    # 2. Execution plan creation & step updates
    ie.publish_execution_plan(
        task_id="task-a",
        steps=[
            {"step_id": "s1", "title": "Understand objective", "status": "completed"},
            {"step_id": "s2", "title": "Search reliable sources", "status": "active", "depends_on": ["s1"]},
        ],
    )
    plan = ie.get_execution_plan("task-a")
    assert len(plan["steps"]) == 2
    assert plan["steps"][1]["depends_on"] == ["s1"]

    # 3. Context selection, removal, and secret redaction
    ie.publish_context(
        task_id="task-a",
        items=[
            {
                "context_id": "ctx-1",
                "source_name": "config.py",
                "source_type": "file",
                "relevance": "Config inspection",
                "content_preview": "api_key=sk-secret1234567890abcdef",
            },
            {
                "context_id": "ctx-2",
                "source_name": "old_note.md",
                "source_type": "document",
                "relevance": "Initial note",
            },
        ],
    )
    ie.publish_context(task_id="task-a", remove_ids=["ctx-2"])
    ctx_state = ie.get_context_state("task-a")
    assert "sk-secret1234567890abcdef" not in ctx_state["items"][0]["content_preview"]
    assert "[REDACTED" in ctx_state["items"][0]["content_preview"]
    assert ctx_state["items"][1]["active"] is False

    # 4. Tool lifecycle in-place correlation & failure/retry
    ie.publish_tool_activity(
        task_id="task-a",
        call_id="c-1",
        tool_name="web_search",
        mcp_server="search",
        purpose="Find frameworks",
        input_summary="autonomous agent frameworks",
        status="running",
    )
    ie.publish_tool_activity(
        task_id="task-a",
        call_id="c-1",
        tool_name="web_search",
        status="retrying",
        retry_count=1,
        error="Timeout",
    )
    ie.publish_tool_activity(
        task_id="task-a",
        call_id="c-1",
        tool_name="web_search",
        status="completed",
        output_summary="3 papers found",
        duration_ms=145.0,
    )
    snap_a = ie.get_task_snapshot("task-a")
    assert snap_a is not None
    assert len(snap_a["tool_calls"]) == 1  # updated in place, no duplicate!
    assert snap_a["tool_calls"][0]["status"] == "completed"
    assert snap_a["retry_count"] >= 1

    # 5. Findings verification enforcement (VERIFIED without evidence/source downgrades to UNVERIFIED)
    f_bad = ie.publish_finding(
        task_id="task-a",
        title="Claim without evidence",
        verification_status="VERIFIED",
    )
    assert f_bad["verification_status"] == "UNVERIFIED"
    f_ok = ie.publish_finding(
        task_id="task-a",
        title="LangGraph supports cyclic graphs",
        source_name="langchain-ai.github.io",
        source_url="https://langchain-ai.github.io/langgraph/",
        evidence="Official documentation",
        verification_status="VERIFIED",
        confidence=0.95,
    )
    assert f_ok["verification_status"] == "VERIFIED"

    # 6. Duplicate event_id protection & late sequence handling
    env = AgentEventEnvelope(
        event_id="dup-1",
        task_id="task-a",
        session_id="sess-1",
        event_type="progress",
        sequence_number=10,
        payload={"stage": "synthesizing", "message": "Step 10"},
    )
    assert ie.process_envelope(env).get("duplicate") is None
    assert ie.process_envelope(env).get("duplicate") is True

    late_env = AgentEventEnvelope(
        event_id="late-2",
        task_id="task-a",
        session_id="sess-1",
        event_type="progress",
        sequence_number=2,
        payload={"stage": "stale_stage", "message": "Late event"},
    )
    ie.process_envelope(late_env)
    assert ie.get_task_snapshot("task-a")["stage"] == "synthesizing"  # late event did not overwrite newer stage!

    # 7. Task & session isolation
    ie.publish_intent(
        task_id="task-b",
        session_id="sess-2",
        user_request="Check CPU usage",
        interpreted_intent="Monitor host CPU",
        category="system_monitoring",
    )
    assert ie.get_task_snapshot("task-a")["session_id"] == "sess-1"
    assert ie.get_task_snapshot("task-b")["session_id"] == "sess-2"
    assert len(ie.get_task_snapshot("task-b")["tool_calls"]) == 0

    # 8. Pause/resume + disconnect/reconnect + cleanup
    ie.set_paused(True)
    assert ie.is_paused is True
    ie.set_paused(False)
    ie.unbind_event_bus()
    ie.bind_event_bus(bus)
    ie.shutdown()
    assert ie.list_tasks() == []


def test_information_preference_engine_modes_and_selection(tmp_path: Path) -> None:
    ir = IntentRouter()
    pe = InformationPreferenceEngine()
    router = HUDPresentationRouter(preference_engine=pe)

    # Focus mode: technical question -> no extra intel HUDs, no large research dashboard
    focus_prefs = InformationPreferences.for_mode("focus")
    c_tech = ir.classify("Explain how FastMCP works")
    ev_focus = pe.evaluate(user_request="Explain how FastMCP works", intent=c_tech, preferences=focus_prefs)
    assert ev_focus.level_for("technical_diagram") == "ESSENTIAL"
    assert ev_focus.level_for("research_dashboard") == "OPTIONAL"
    assert "terminal" not in ev_focus.selected_intel_huds

    # User explicit request overrides Focus mode
    ev_override = pe.evaluate(
        user_request="Explain how FastMCP works and show terminal logs and neural graph",
        intent=c_tech,
        preferences=InformationPreferences.for_mode("focus", show_terminal_logs=True),
    )
    assert "terminal" in ev_override.selected_intel_huds
    assert "neural_graph" in ev_override.selected_intel_huds

    # Balanced vs Developer mode
    dev_prefs = InformationPreferences.for_mode("developer")
    c_res = ir.classify("Research the latest AI agent frameworks")
    dec_dev = router.route(
        user_request="Research the latest AI agent frameworks",
        intent=c_res,
        preferences=dev_prefs,
        has_sources=True,
        has_tool_activity=True,
        has_findings=True,
    )
    assert "neural_graph" in dec_dev.intel_huds
    assert "terminal" in dec_dev.intel_huds
    assert "agent_performance" in dec_dev.intel_huds

    # StateStore persistence of InformationPreferences
    store = StateStore(db_path=tmp_path / "prefs.db")
    store.save_info_preferences(dev_prefs)
    loaded = store.load_info_preferences()
    assert loaded.presentation_mode == "developer"
    assert loaded.show_tool_inputs is True
    assert loaded.show_terminal_logs is True


def test_real_time_huds_coordinator_and_console_agentops(tmp_path: Path) -> None:
    store = StateStore(db_path=tmp_path / "huds_ao.db")
    cfg = OctopusConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    bus = EventBus()
    perf = PerformanceManager()
    ie = AgentIntelligenceEngine(event_bus=bus, performance_manager=perf)
    ws.agent_intelligence = ie
    ao = AgentOrchestrator(store=store, bridge=bridge, event_bus=bus, performance_manager=perf)
    ws.agent_orchestrator = ao

    anim = AnimationManager(animations_enabled=False)
    coord = HudCoordinator(
        event_bus=bus,
        layout_engine=le,
        agent_orchestrator=ao,
        agent_intelligence=ie,
        info_preferences=InformationPreferences.for_mode("developer"),
        animation_manager=anim,
    )
    ws.hud_coordinator = coord

    console = NexusConsoleWindow(ws, vm, bridge)
    # Developer mode preset button + AgentOps tab exist
    console._apply_info_mode_preset("developer")
    assert ws.info_preferences.presentation_mode == "developer"
    assert console._nav_buttons[6][0].text() == "07 AgentOps Live"

    # Trigger real EventBus -> AgentIntelligenceEngine -> HudCoordinator + Console AgentOps updates
    ie.publish_intent(
        task_id="live-1",
        user_request="Analyze FastMCP architecture",
        interpreted_intent="Inspect FastMCP server & tools",
        category="agent_task",
        recommended_huds=["technical", "agent_activity"],
    )
    ie.publish_execution_plan(
        task_id="live-1",
        steps=[{"step_id": "1", "title": "Inspect server", "status": "active"}],
    )
    ie.publish_context(
        task_id="live-1",
        items=[{"context_id": "c1", "source_name": "tools.py", "source_type": "file", "relevance": "MCP tools"}],
    )
    ie.publish_tool_activity(
        task_id="live-1",
        call_id="t1",
        tool_name="read_file",
        status="completed",
        duration_ms=12.0,
    )
    ie.publish_finding(
        task_id="live-1",
        title="FastMCP exposes 36+ tools",
        source="tools.py",
        evidence="create_mcp_server",
        verification_status="VERIFIED",
    )
    ie.publish_completion(task_id="live-1", final_summary="Analysis complete.", status="completed")
    _pump(0.10)

    assert isinstance(coord.get_hud("intent", create=False), AgentIntentHud)
    assert isinstance(coord.get_hud("execution", create=False), ExecutionPlanHud)
    assert isinstance(coord.get_hud("context", create=False), ContextExplorerHud)
    assert isinstance(coord.get_hud("neural_graph", create=False), AgentNeuralGraphHud)
    assert isinstance(coord.get_hud("terminal", create=False), LiveAgentTerminalHud)
    assert isinstance(coord.get_hud("agent_performance", create=False), AgentPerformanceHud)
    assert "live-1" in console._ao_lbl_task.text()
    assert console._ao_findings_list.count() >= 2

    # Cancellation works cleanly
    store.save_agent_settings(AgentSettings(provider="gemini", api_key="k", auto_project_hud=False, auto_speak_reply=False))
    ao.apply_settings(store.load_agent_settings())
    ao.set_llm_caller(lambda _s, _q, _c: (time.sleep(0.25) or "ok"))
    req_id = ao.ask("Slow task")
    assert ao.cancel(req_id) is True
    _pump(0.08)
    assert ie.get_task_snapshot(req_id)["status"] == "cancelled"

    console.close()
    coord.shutdown()
    ie.shutdown()


def test_fastmcp_agent_intelligence_roundtrip(tmp_path: Path) -> None:
    port = _free_port()
    cfg = OctopusConfig(mcp_port=port)
    store = StateStore(db_path=tmp_path / "mcp_intel.db")
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    bus = EventBus()
    ie = AgentIntelligenceEngine(event_bus=bus)
    ws.agent_intelligence = ie
    _register_bridge_handlers(bridge, vm)

    runner = McpServerRunner(config=cfg, bridge=bridge)
    runner.start()
    assert runner.last_error is None

    async def _exercise() -> dict:
        async with Client(f"http://127.0.0.1:{port}/mcp") as client:
            await client.call_tool(
                "publish_agent_intent",
                {
                    "task_id": "mcp-t1",
                    "user_request": "Compare Redis and SQLite",
                    "interpreted_intent": "Compare caching vs embedded DB",
                    "category": "comparison",
                    "sequence_number": 1,
                },
            )
            await client.call_tool(
                "publish_execution_plan",
                {
                    "task_id": "mcp-t1",
                    "steps": [{"step_id": "s1", "title": "Gather specs", "status": "completed"}],
                    "sequence_number": 2,
                },
            )
            await client.call_tool(
                "publish_context_selected",
                {
                    "task_id": "mcp-t1",
                    "items": [{"context_id": "c1", "source_name": "redis.io", "source_type": "docs", "relevance": "Specs"}],
                    "sequence_number": 3,
                },
            )
            await client.call_tool(
                "publish_tool_activity",
                {
                    "task_id": "mcp-t1",
                    "call_id": "call-1",
                    "tool_name": "search_web",
                    "status": "completed",
                    "duration_ms": 88.0,
                    "sequence_number": 4,
                },
            )
            await client.call_tool(
                "publish_agent_finding",
                {
                    "task_id": "mcp-t1",
                    "title": "Redis is in-memory",
                    "source_name": "redis.io",
                    "evidence": "Official docs",
                    "verification_status": "VERIFIED",
                    "sequence_number": 5,
                },
            )
            await client.call_tool(
                "publish_agent_completion",
                {
                    "task_id": "mcp-t1",
                    "final_summary": "Comparison ready.",
                    "status": "completed",
                    "sequence_number": 6,
                },
            )
            state_res = await client.call_tool("get_agent_activity_state", {"task_id": "mcp-t1"})
            ctx_res = await client.call_tool("get_agent_context_state", {"task_id": "mcp-t1"})
            plan_res = await client.call_tool("get_agent_execution_plan", {"task_id": "mcp-t1"})
            return {"state": state_res, "ctx": ctx_res, "plan": plan_res}

    async def _run_pump_and_client() -> dict:
        task = asyncio.create_task(_exercise())
        while not task.done():
            _pump(0.02)
            await asyncio.sleep(0.01)
        return await task

    try:
        out = asyncio.run(_run_pump_and_client())
        assert out["state"].data["task"]["status"] == "completed"
        assert len(out["ctx"].data["items"]) == 1
        assert len(out["plan"].data["steps"]) == 1
    finally:
        runner.stop()
        ie.shutdown()
