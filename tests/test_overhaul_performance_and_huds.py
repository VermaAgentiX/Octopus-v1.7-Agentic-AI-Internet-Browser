"""Comprehensive tests for Octopus v1.71 performance, streaming, smart context, 9 HUDs, and voice sync."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

from octopus.animations.animation_manager import AnimationManager
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.components.architecture_view import parse_mermaid_graph
from octopus.components.diff_panel import DiffPanelWidget
from octopus.config import OctopusConfig
from octopus.core.agent_orchestrator import AgentOrchestrator, _strip_private_thoughts
from octopus.core.async_manager import AsyncManager
from octopus.core.context_manager import ContextManager
from octopus.core.event_bus import EventBus
from octopus.core.intent_router import IntentRouter
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import AgentSettings
from octopus.core.performance_manager import PerformanceManager
from octopus.core.search_service import SearchService, SearchSourceItem
from octopus.core.storage import StateStore
from octopus.hud.agent_activity_hud import AgentActivityHud
from octopus.hud.analytics_hud import AnalyticsHud
from octopus.hud.command_hud import CommandHud
from octopus.hud.hud_coordinator import HudCoordinator
from octopus.hud.image_hud import ImageHud
from octopus.hud.monitoring_hud import MonitoringHud
from octopus.hud.navigation_hud import NavigationHud
from octopus.hud.research_hud import ResearchHud
from octopus.hud.technical_hud import TechnicalHud
from octopus.hud.voice_hud import VoiceHud
from octopus.monitoring.performance_profiler import PerformanceProfilerHud
from octopus.monitoring.system_monitor import SystemMonitor
from octopus.presentation.data_validator import DataValidator
from octopus.presentation.hud_router import HUDPresentationRouter
from octopus.presentation.information_engine import InformationPresentationEngine
from octopus.voice.voice_controller import VoiceController


def _pump_until(predicate, timeout_sec: float = 4.0) -> bool:
    app = QApplication.instance()
    if app is None:
        return bool(predicate())
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate())


def test_intent_router_and_hud_router_scenarios() -> None:
    ir = IntentRouter()
    hr = HUDPresentationRouter()

    # 1. Greeting / Simple factual -> compact text Command HUD
    c_hi = ir.classify("hello")
    assert c_hi.category == "greeting" and c_hi.compact_only is True
    r_hi = hr.route(user_request="hello", intent=c_hi)
    assert r_hi.primary_hud == "command" and r_hi.compact_text_only is True

    # 2. Product comparison -> multi-HUD (research + analytics + image)
    c_cmp = ir.classify("Compare NVIDIA RTX 4050 and RTX 4060")
    assert c_cmp.category == "comparison"
    assert c_cmp.needs_web_search is True
    assert c_cmp.entities == ["NVIDIA RTX 4050", "RTX 4060"]
    r_cmp = hr.route(user_request="Compare NVIDIA RTX 4050 and RTX 4060", intent=c_cmp, has_sources=True, has_images=True)
    assert "research" in r_cmp.all_huds()
    assert "analytics" in r_cmp.all_huds()
    assert "image" in r_cmp.all_huds()

    # 3. Technical / Architecture
    c_tech = ir.classify("Explain how MCP architecture works in Python")
    assert c_tech.category == "technical"
    assert "technical" in c_tech.recommended_huds

    # 4. System monitoring
    c_mon = ir.classify("Show CPU, RAM and GPU VRAM usage")
    assert c_mon.category == "system_monitoring"
    assert c_mon.recommended_huds == ["monitoring"]

    # 5. Navigation
    c_nav = ir.classify("Find route and travel directions to Bhopal")
    assert c_nav.category == "navigation"
    assert "navigation" in c_nav.recommended_huds


def test_data_validator_and_presentation_engine() -> None:
    dv = DataValidator()
    # Valid chart
    ok = dv.validate_block({
        "type": "chart",
        "chart_type": "bar",
        "title": "CPU Performance",
        "data": {"labels": ["Model A", "Model B"], "values": [82, 91]},
    })
    assert ok.valid is True
    assert ok.normalized["series"][0]["y"] == [82.0, 91.0]

    # Invalid NaN / mismatched chart rejected
    bad = dv.validate_block({
        "type": "chart",
        "data": {"labels": ["A", "B"], "values": [float("nan")]},
    })
    assert bad.valid is False

    # Private reasoning stripped cleanly
    cleaned = _strip_private_thoughts("<think>hidden secret</think>Visible answer.")
    assert "hidden secret" not in cleaned and "Visible answer." in cleaned

    # InformationPresentationEngine extracts code + mermaid + sources
    eng = InformationPresentationEngine(dv)
    bundle = eng.build_bundle(
        title="MCP Demo",
        raw_text="Overview.\n```mermaid\nflowchart LR\n  Agent-->MCP\n```\n```python\nprint('ok')\n```",
        sources=[{"title": "FastMCP", "url": "https://gofastmcp.com", "snippet": "Docs", "verified": True}],
    )
    types = {b.block_type for b in bundle.blocks}
    assert {"diagram", "code", "sources"}.issubset(types)


def test_smart_context_manager_isolation_and_compaction(tmp_path: Path) -> None:
    cm = ContextManager(max_recent_turns=2, max_context_tokens=160, workspace_root=Path("."))
    cm.set_active_session("sess-a")
    for i in range(7):
        cm.add_turn("user", f"Question {i} about GPU RTX 4050 memory bandwidth and CUDA cores " * 2)
        cm.add_turn("assistant", f"Answer {i} detailing 6GB GDDR6 and 2560 CUDA cores " * 2)

    stats_a = cm.session_stats("sess-a")
    assert stats_a["has_summary"] is True
    assert stats_a["turns"] <= 4

    # Isolated session B has zero leakage from session A
    cm.set_active_session("sess-b")
    assert cm.session_stats("sess-b")["turns"] == 0
    ctx_b = cm.build_prompt_context("Hello", session_id="sess-b")
    assert "RTX 4050" not in ctx_b["context_text"]

    # Cached project summary works quickly
    s1 = cm.get_compact_project_summary()
    s2 = cm.get_compact_project_summary()
    assert "octopus" in s1.lower() and s1 == s2


def test_search_service_caching_and_deduplication() -> None:
    calls = {"count": 0}

    def fake_provider(query: str, cap: int, _timeout: float) -> list[SearchSourceItem]:
        calls["count"] += 1
        return [
            SearchSourceItem(
                title=f"Result for {query}",
                url="https://en.wikipedia.org/wiki/Autonomous_agent",
                snippet="Verified agent research.",
                source="en.wikipedia.org",
                credibility="encyclopedia",
                verified=True,
            )
        ]

    svc = SearchService(provider_fn=fake_provider, cache_ttl_sec=60.0)
    r1 = svc.search("Research autonomous AI agents")
    r2 = svc.search("  research   autonomous   AI agents ")
    assert calls["count"] == 1
    assert r1.from_cache is False
    assert r2.from_cache is True
    assert len(r2.results) == 1


def test_progressive_streaming_orchestrator_cancellation_and_no_ollama_fallback(tmp_path: Path) -> None:
    store = StateStore(db_path=tmp_path / "prog.db")
    bridge = GuiCommandBridge()
    bus = EventBus()
    perf = PerformanceManager()
    async_mgr = AsyncManager()

    bridge.register_handler("viz.present", lambda d: {"ok": True, "panel_count": len(d.get("panels", []))})
    bridge.register_handler("voice.task_complete", lambda d: {"ok": True})
    bridge.register_handler("voice.speak", lambda d: {"ok": True})
    bridge.register_handler("app.notify", lambda d: {"ok": True})

    # Verify auto provider does NOT probe/fallback to Ollama when keys are missing
    store.save_agent_settings(AgentSettings(provider="auto", auto_project_hud=False, auto_speak_reply=False))
    ao = AgentOrchestrator(
        store=store,
        bridge=bridge,
        event_bus=bus,
        performance_manager=perf,
        async_manager=async_mgr,
    )
    t0 = time.perf_counter()
    prov = ao.resolve_provider()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert prov[0] == "mcp_only"
    assert elapsed_ms < 50.0  # No 1000ms Ollama probe!

    # Progressive streaming + HudCoordinator rendering + FUI tracking
    le = LayoutEngine(OctopusConfig())
    coord = HudCoordinator(event_bus=bus, layout_engine=le, agent_orchestrator=ao)
    events_seen: list[str] = []
    bus.subscribe("*", lambda e: events_seen.append(e.topic))

    def fake_llm(_sys: str, q: str, _cfg: AgentSettings) -> str:
        return json.dumps({
            "title": "Autonomous Agents Overview",
            "plan_summary": "Research + Architecture",
            "spoken_summary": "Autonomous AI agents combine planning, memory, and tool use.",
            "panels": [
                {
                    "viz_type": "research",
                    "title": "Agent Findings",
                    "content": {
                        "summary": "Agents use tool loops and reflection.",
                        "findings": [{"claim": "Tool calling is standard", "status": "verified"}],
                        "results": [{"title": "Agent Paper", "url": "https://arxiv.org/abs/2308.11432", "verified": True}],
                    },
                }
            ],
        })

    ao.apply_settings(AgentSettings(provider="gemini", api_key="test-key", auto_project_hud=True, auto_speak_reply=False))
    ao.set_llm_caller(fake_llm)
    done: list[dict] = []
    ao.query_finished.connect(lambda _rid, res: done.append(res))

    ticks = {"n": 0}
    tick_timer = QTimer()
    tick_timer.timeout.connect(lambda: ticks.__setitem__("n", ticks["n"] + 1))
    tick_timer.start(10)

    rid = ao.ask("Research the latest developments in autonomous AI agents")
    assert _pump_until(lambda: len(done) == 1, timeout_sec=3.0)
    tick_timer.stop()

    assert "query.submitted" in events_seen
    assert "query.intent" in events_seen
    assert "agent.final" in events_seen
    trace = perf.get_trace(rid)
    assert trace is not None
    assert trace["submission_feedback_ms"] < 50.0
    assert trace["first_useful_info_ms"] is not None
    assert ticks["n"] >= 1

    # Test cancellation on slow task
    def slow_llm(_sys: str, _q: str, _cfg: AgentSettings) -> str:
        time.sleep(0.35)
        return "Too late"

    ao.set_llm_caller(slow_llm)
    cancelled: list[str] = []
    ao.query_cancelled.connect(cancelled.append)
    rid_cancel = ao.ask("Long running analysis")
    assert ao.cancel(rid_cancel) is True
    assert _pump_until(lambda: rid_cancel in cancelled, timeout_sec=2.0)

    coord.shutdown()
    async_mgr.shutdown()


def test_all_9_specialized_huds_interactive_controls_and_profiler(tmp_path: Path) -> None:
    anim = AnimationManager(animations_enabled=False)
    perf = PerformanceManager()
    mon = SystemMonitor()

    # 1. Command HUD
    cmd_hud = CommandHud(animation_manager=anim)
    cmd_hud.set_query_context("What is quantum computing?", "factual", "direct_answer")
    cmd_hud.set_streaming_text("Quantum computing uses **qubits**.", is_final=True)
    cmd_hud.copy_response()
    cmd_hud.toggle_collapsed()
    assert cmd_hud._collapsed is True
    cmd_hud.toggle_collapsed()
    assert cmd_hud._collapsed is False
    cmd_hud.set_pinned(False)
    assert cmd_hud._pinned is False

    # Follow-up signal works
    followups: list[tuple[str, str]] = []
    cmd_hud.followup_submitted.connect(lambda r, t: followups.append((r, t)))
    cmd_hud._followup_edit.setText("Explain superposition")
    cmd_hud._submit_followup()
    assert followups == [("", "Explain superposition")]

    # 2. Research HUD + search-within-results filter
    res_hud = ResearchHud(animation_manager=anim)
    res_hud.set_topic("Autonomous AI Agents")
    res_hud.set_sources([
        {"title": "LangGraph Docs", "url": "https://langchain-ai.github.io/langgraph/", "snippet": "Stateful graphs", "verified": True},
        {"title": "AutoGen Paper", "url": "https://arxiv.org/abs/2308.08155", "snippet": "Multi-agent chat", "verified": True},
    ])
    res_hud.apply_search_filter("LangGraph")
    assert res_hud._source_cards[0][1].isHidden() is False
    assert res_hud._source_cards[1][1].isHidden() is True

    # 3. Analytics HUD (KPIs + Bar/Line/Pie + Comparison table)
    ana_hud = AnalyticsHud(animation_manager=anim)
    ana_hud.set_kpis([{"label": "VRAM", "value": "8 GB", "delta": "+33%", "trend": "up"}])
    ana_hud.set_chart(
        chart_type="bar",
        series=[{"name": "Score", "x": ["RTX 4050", "RTX 4060"], "y": [78, 95]}],
        title="GPU Benchmark",
    )
    ana_hud._switch_chart("pie")
    ana_hud.set_comparison_table(
        [{"id": "4050", "name": "RTX 4050"}, {"id": "4060", "name": "RTX 4060"}],
        [{"key": "vram", "label": "VRAM"}],
        {"4050": {"vram": "6 GB"}, "4060": {"vram": "8 GB"}},
    )
    assert ana_hud._table.rowCount() == 1

    # 4. Technical HUD (Code + Architecture + Diff approval)
    tech_hud = TechnicalHud(animation_manager=anim)
    tech_hud.set_code([{"filename": "main.py", "language": "python", "code": "def hello():\n    return 42"}])
    nodes, edges = parse_mermaid_graph("flowchart LR\n  A[Client]-->|HTTP|B[Server]")
    assert len(nodes) == 2 and len(edges) == 1
    tech_hud.set_architecture(mermaid_code="flowchart LR\n  A[Client]-->B[Server]")
    approvals: list[str] = []
    tech_hud._diff_panel.approved.connect(approvals.append)
    tech_hud.set_diff("--- a.py\n+++ a.py\n+print('hi')", require_approval=True, action_id="act-1")
    tech_hud._diff_panel._on_approve()
    assert approvals == ["act-1"]

    # 5. Monitoring HUD
    mon_hud = MonitoringHud(monitor=mon, perf=perf, animation_manager=anim)
    mon_hud.refresh_metrics(include_gpu=False)
    assert "%" in mon_hud._card_cpu._lbl_val.text()

    # 6. Image HUD
    img_hud = ImageHud(animation_manager=anim)
    assert img_hud.gallery is not None

    # 7. Agent Activity HUD
    act_hud = AgentActivityHud(animation_manager=anim)
    act_hud.set_active_task("Antigravity", "Analyze project")
    act_hud.add_tool_event({"tool": "search_web", "status": "completed"})
    assert len(act_hud._events) == 1

    # 8. Navigation HUD
    nav_hud = NavigationHud(animation_manager=anim)
    nav_hud.set_navigation_data(origin="Indore", destination="Bhopal", summary_markdown="Approx 195 km via NH52.")
    assert "openstreetmap.org" in nav_hud._map_url

    # 9. Voice HUD + Performance Profiler HUD
    vhud = VoiceHud()
    vhud.set_voice_state("SPEAKING", "Analysis complete")
    assert vhud.state == "SPEAKING"

    phud = PerformanceProfilerHud(perf, mon)
    phud.refresh()
    assert "Process RSS" in phud._lbl_summary.text()

    for w in (cmd_hud, res_hud, ana_hud, tech_hud, mon_hud, img_hud, act_hud, nav_hud, vhud, phud):
        w.close()


def test_voice_controller_event_bus_state_machine(tmp_path: Path) -> None:
    store = StateStore(db_path=tmp_path / "voice_sync.db")
    bus = EventBus()

    async def fake_synth(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
        await asyncio.sleep(0.01)
        out_path.write_bytes((b"\xff\xfb\x90\x00" + (b"\x00" * 413)) * 4)

    vc = VoiceController(store=store, synthesizer_fn=fake_synth, final_settle_ms=50, progress_throttle_sec=0.0)
    vc.engine._temp_dir = tmp_path / "vtmp"
    vc.bind_event_bus(bus)
    vc.engine.speech_started.connect(
        lambda _r, _t: QTimer.singleShot(15, lambda: vc.engine._on_media_status_changed(QMediaPlayer.MediaStatus.EndOfMedia))
    )

    states: list[str] = []
    vc.voice_state_changed.connect(lambda st, _c: states.append(st))

    bus.publish("query.submitted", {"query": "test"}, request_id="r1")
    bus.publish("query.intent", {"category": "research"}, request_id="r1")
    bus.publish("agent.tool", {"tool": "search"}, request_id="r1")
    bus.publish("agent.final", {"summary": "done"}, request_id="r1")

    assert _pump_until(lambda: "RESULT_AVAILABLE" in states, timeout_sec=2.0)
    assert "PROCESSING" in states
    assert "AGENT_ACTIVE" in states
    assert "TOOL_EXECUTION" in states
    vc.shutdown()
