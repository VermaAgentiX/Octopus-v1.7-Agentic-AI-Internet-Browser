"""End-to-end tests for Contextual Intelligence & Autonomous Knowledge Exploration Engine."""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import threading
import time
from pathlib import Path

from fastmcp import Client
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.agent_intelligence import AgentIntelligenceEngine
from octopus.core.agent_orchestrator import AgentOrchestrator
from octopus.core.contextual_knowledge import (
    ContextualKnowledgeEngine,
    KnowledgeCoveragePlanner,
    KnowledgeDomainClassifier,
)
from octopus.core.event_bus import EventBus
from octopus.core.intent_router import IntentRouter
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import AgentSettings, InformationPreferences
from octopus.core.performance_manager import PerformanceManager
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.mcp_server.server import McpServerRunner
from octopus.viz.web_server import LocalWebAssetServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_phase10_intent_classification_broad_vs_focused() -> None:
    ir = IntentRouter()

    broad_queries = [
        ("What is a DC motor?", "exploratory_briefing", "DC motor"),
        ("What is a tree?", "exploratory_briefing", "tree"),
        ("What is an operating system?", "exploratory_briefing", "operating system"),
        ("What is a transformer model?", "exploratory_briefing", "transformer model"),
        ("Teach me electromagnetic induction", "structured_learning", "electromagnetic induction"),
    ]
    for q, expected_li, expected_subj in broad_queries:
        res = ir.classify(q)
        assert res.needs_knowledge_briefing is True, f"Expected briefing for {q!r}"
        assert res.learning_intent == expected_li, f"Unexpected learning_intent for {q!r}: {res.learning_intent}"
        assert expected_subj.lower() in res.subject.lower(), f"Expected subject {expected_subj!r} in {res.subject!r}"
        assert res.compact_only is False

    # Focused queries must NOT trigger full multi-HUD knowledge briefing
    assert ir.classify("Explain how a DC motor works").needs_knowledge_briefing is False
    assert ir.classify("Explain how a DC motor works").learning_intent == "functional_deep_dive"

    vis = ir.classify("Show me an image of a DC motor")
    assert vis.category == "visual"
    assert vis.needs_knowledge_briefing is False
    assert vis.learning_intent == "visual_retrieval"

    cmp_res = ir.classify("Compare DC and AC motors")
    assert cmp_res.category == "comparison"
    assert cmp_res.needs_knowledge_briefing is False

    calc = ir.classify("Calculate the motor speed")
    assert calc.needs_knowledge_briefing is False
    assert calc.learning_intent == "calculation"
    assert calc.compact_only is True

    torque = ir.classify("What is the formula for torque?")
    assert torque.needs_knowledge_briefing is False
    assert torque.compact_only is True

    code = ir.classify("Write Python code for motor control")
    assert code.category == "technical"
    assert code.needs_knowledge_briefing is False
    assert code.learning_intent == "code_generation"

    latest = ir.classify("What is the latest motor technology?")
    assert latest.category == "research"
    assert latest.needs_knowledge_briefing is False
    assert latest.learning_intent == "current_research"


def test_domain_classifier_and_subject_blueprints() -> None:
    dc = KnowledgeDomainClassifier()
    assert dc.classify("What is a tree?")[0] == "Biology"
    assert dc.classify("What is a DC motor?")[0] == "Engineering"
    assert dc.classify("What is an operating system?")[0] == "Computer Science"
    assert dc.classify("What is a transformer model?")[0] == "Artificial Intelligence"
    assert dc.classify("What was the Industrial Revolution?")[0] == "History"

    eng = ContextualKnowledgeEngine()

    # Test 1: Tree (Biology)
    tree_plan = eng.plan_knowledge("What is a tree?")
    tree_dims = {d.dimension_id for d in tree_plan.dimensions}
    assert tree_plan.domain == "Biology"
    assert {"definition", "appearance_structure", "biological_processes", "growth_reproduction", "types", "ecology_relationships", "benefits_uses"}.issubset(tree_dims)
    assert "equations" not in tree_dims  # Do not force irrelevant electrical equations
    assert len(tree_plan.relationship_graph["nodes"]) >= 6
    assert any(p["viz_type"] == "knowledge_graph" for p in tree_plan.hud_plan["panels"])
    assert any(p["viz_type"] == "diagram" for p in tree_plan.hud_plan["panels"])

    # Test 2: DC Motor (Engineering)
    motor_plan = eng.plan_knowledge("What is a DC motor?")
    motor_dims = {d.dimension_id for d in motor_plan.dimensions}
    assert motor_plan.domain == "Engineering"
    assert {"definition", "electromagnetic_principle", "construction", "components", "working_principle", "types", "characteristics", "equations", "applications", "advantages_limitations", "comparison", "practical_example", "further_learning"}.issubset(motor_dims)
    # Dependency order places definition before principle -> construction -> components -> working
    order = motor_plan.dependency_order
    assert order.index("definition") < order.index("electromagnetic_principle") < order.index("construction") < order.index("components") < order.index("working_principle")
    motor_viz = {p["viz_type"] for p in motor_plan.hud_plan["panels"]}
    assert {"information", "diagram", "knowledge_graph", "comparison"}.issubset(motor_viz)

    # Test 3: Operating System (Computer Science)
    os_plan = eng.plan_knowledge("What is an operating system?")
    os_dims = {d.dimension_id for d in os_plan.dimensions}
    assert os_plan.domain == "Computer Science"
    assert {"definition", "architecture", "kernel", "process_management", "scheduling", "memory_management", "file_systems", "types", "security", "related_concepts"}.issubset(os_dims)
    os_viz = {p["viz_type"] for p in os_plan.hud_plan["panels"]}
    assert {"information", "architecture_map", "knowledge_graph"}.issubset(os_viz)

    # Test 4: Transformer Model (Artificial Intelligence)
    tf_plan = eng.plan_knowledge("What is a transformer model?")
    tf_dims = {d.dimension_id for d in tf_plan.dimensions}
    assert tf_plan.domain == "Artificial Intelligence"
    assert {"definition", "tokenization_embeddings", "positional_encoding", "architecture", "attention_self_attention", "training_inference", "applications", "limitations", "related_architectures"}.issubset(tf_dims)

    # Test 5: Focused Question (Formula for torque) -> no multi-HUD briefing
    torque_plan = eng.plan_knowledge("What is the formula for torque?")
    assert torque_plan.should_open_briefing is False
    assert len(torque_plan.hud_plan["panels"]) == 1


def test_verification_integrity_and_preference_modes() -> None:
    planner = KnowledgeCoveragePlanner()
    dims = planner.plan_dimensions(
        subject="Custom Topic",
        domain="Science",
        overrides=[
            {
                "dimension_id": "custom_claim",
                "title": "Unverified Claim",
                "summary": "Claim without any supporting evidence",
                "verification_status": "VERIFIED",
            }
        ],
    )
    claim_dim = next(d for d in dims if d.dimension_id == "custom_claim")
    assert claim_dim.verification_status == "UNVERIFIED"  # Downgraded automatically!

    eng = ContextualKnowledgeEngine()
    focus_plan = eng.plan_knowledge("What is a DC motor?", preferences=InformationPreferences.for_mode("focus"))
    dev_plan = eng.plan_knowledge("What is a DC motor?", preferences=InformationPreferences.for_mode("developer"))
    assert len(focus_plan.hud_plan["panels"]) <= 3
    assert len(dev_plan.hud_plan["panels"]) >= len(focus_plan.hud_plan["panels"])


def test_fastmcp_end_to_end_contextual_knowledge_and_ui_events(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()
    mcp_port = _free_port()
    cfg = OctopusConfig(mcp_host="127.0.0.1", mcp_port=mcp_port)
    store = StateStore(db_path=tmp_path / "ck_mcp.db")
    ws = WorkspaceManager(cfg, store)
    ws.web_assets_url = web_url
    layout = LayoutEngine(cfg)
    vm = VisualizationManager(ws, layout, store, web_base_url=web_url)
    bridge = GuiCommandBridge()
    ie = AgentIntelligenceEngine()
    ws.agent_intelligence = ie
    _register_bridge_handlers(bridge, vm)

    runner = McpServerRunner(cfg, bridge)
    runner.start()

    errors: list[BaseException] = []
    out: dict = {}

    async def _run() -> None:
        async with Client(f"http://127.0.0.1:{mcp_port}/mcp") as client:
            tools = {t.name for t in await client.list_tools()}
            out["tools"] = tools

            caps = await client.read_resource("octopus://presentation-capabilities")
            out["caps"] = str(caps)
            guide = await client.get_prompt("autonomous_presentation_guide", {"user_query": "What is a DC motor?"})
            out["guide"] = guide.messages[0].content.text

            # 1. Plan contextual knowledge for DC motor
            plan_res = (
                await client.call_tool(
                    "plan_contextual_knowledge",
                    {"query": "What is a DC motor?", "task_id": "task-dc"},
                )
            ).data
            out["plan"] = plan_res
            pid = plan_res["plan_id"]

            # 2. Project multi-HUD spatial briefing
            brief_res = (
                await client.call_tool(
                    "get_knowledge_briefing",
                    {
                        "query_or_plan_id": pid,
                        "sources": [
                            {
                                "title": "DC Motor Principles",
                                "url": "https://en.wikipedia.org/wiki/DC_motor",
                                "snippet": "A DC motor converts direct current electrical energy into mechanical energy.",
                                "verified": True,
                            }
                        ],
                        "project_huds": True,
                    },
                )
            ).data
            out["briefing"] = brief_res

            # 3. Expand an individual dimension to Level 3
            exp_res = (
                await client.call_tool(
                    "expand_knowledge_dimension",
                    {
                        "plan_id": pid,
                        "dimension_id": "equations",
                        "level": 3,
                        "open_hud": True,
                    },
                )
            ).data
            out["expand"] = exp_res

            # 4. Explore a related concept preserving subject context & updating graph
            rel_res = (
                await client.call_tool(
                    "explore_related_concept",
                    {
                        "plan_id": pid,
                        "concept": "PWM Speed Control",
                        "open_hud": True,
                        "update_graph": True,
                    },
                )
            ).data
            out["related"] = rel_res

            # 5. Check coverage
            cov_res = (await client.call_tool("get_knowledge_coverage", {"plan_id": pid})).data
            out["coverage"] = cov_res

            # 6. Focused question stays single-panel (no multi-HUD briefing)
            foc_res = (
                await client.call_tool(
                    "get_knowledge_briefing",
                    {"query_or_plan_id": "What is the formula for torque?", "project_huds": True},
                )
            ).data
            out["focused"] = foc_res

            # Close HUDs cleanly
            await client.call_tool("close_all_visualizations", {})

    def _thread() -> None:
        try:
            asyncio.run(_run())
        except BaseException as exc:
            errors.append(exc)
        finally:
            QTimer.singleShot(0, app.quit)

    t = threading.Thread(target=_thread, daemon=True)
    QTimer.singleShot(80, t.start)
    QTimer.singleShot(25000, app.quit)
    app.exec()

    runner.stop()
    web_server.stop()

    assert not errors, f"MCP errors: {errors}"
    assert {
        "plan_contextual_knowledge",
        "get_knowledge_briefing",
        "expand_knowledge_dimension",
        "explore_related_concept",
        "get_knowledge_coverage",
    }.issubset(out["tools"])
    assert "plan_contextual_knowledge" in out["caps"]
    assert "plan_contextual_knowledge" in out["guide"]

    assert out["plan"]["domain"] == "Engineering"
    assert out["plan"]["should_open_briefing"] is True
    assert out["briefing"]["presentation"]["panel_count"] >= 4
    assert len(out["briefing"]["projected_viz_ids"]) >= 4
    assert out["briefing"]["briefing"]["layer_1_overview"]["subject"] == "DC motor"
    assert len(out["briefing"]["briefing"]["layer_6_continuation"]["next_questions"]) >= 1

    assert out["expand"]["ok"] is True
    assert out["expand"]["dimension"]["expanded_level"] == 3
    assert out["expand"]["hud_result"]["ok"] is True

    assert out["related"]["ok"] is True
    assert out["related"]["subject"] == "DC motor"
    assert any(n["label"] == "PWM Speed Control" for n in out["related"]["updated_graph"]["nodes"])
    assert out["related"]["hud_result"]["ok"] is True

    assert out["coverage"]["ok"] is True
    assert out["coverage"]["coverage"]["essential_completed"] >= 1

    assert out["focused"]["should_open_briefing"] is False
    assert out["focused"]["presentation"]["panel_count"] == 1


def test_ui_event_exploration_and_orchestrator_mcp_queue(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()
    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "orch.db")
    ws = WorkspaceManager(cfg, store)
    ws.web_assets_url = web_url
    layout = LayoutEngine(cfg)
    vm = VisualizationManager(ws, layout, store, web_base_url=web_url)
    bridge = GuiCommandBridge()
    bus = EventBus()
    perf = PerformanceManager()
    _register_bridge_handlers(bridge, vm)

    # Test interactive UI event handling in VisualizationManager
    ke = ws.contextual_knowledge
    assert ke is not None
    plan = ke.plan_knowledge("What is a tree?")
    vm._on_viz_ui_event(
        f"{plan.plan_id}-overview",
        {"event": "explore_dimension", "data": {"plan_id": plan.plan_id, "dimension_id": "biological_processes", "level": 3}},
    )
    assert f"{plan.plan_id}-dim-biological_processes" in vm._windows

    vm._on_viz_ui_event(
        f"{plan.plan_id}-graph",
        {"event": "open_node_hud", "data": {"plan_id": plan.plan_id, "node_id": "concept_photosynthesis", "label": "Photosynthesis", "concept": "Photosynthesis"}},
    )
    assert f"{plan.plan_id}-concept-photosynthesis" in vm._windows

    vm._on_viz_ui_event(
        f"{plan.plan_id}-graph",
        {"event": "expand_graph_node", "data": {"plan_id": plan.plan_id, "node_id": "dim_ecology_relationships", "label": "Mycorrhizal Networks", "concept": "Mycorrhizal Networks"}},
    )
    updated_plan = ke.get_plan(plan.plan_id)
    assert any(n["label"] == "Mycorrhizal Networks" for n in updated_plan.relationship_graph["nodes"])

    # Test AgentOrchestrator in mcp_only mode auto-projects multi-HUD briefing for broad learning queries
    store.save_agent_settings(AgentSettings(provider="mcp_only", auto_project_hud=True, auto_speak_reply=False))
    presented: list[dict] = []
    bridge.register_handler("viz.present", lambda d: (presented.append(d), {"ok": True, "panel_count": len(d.get("panels", []))})[1])
    ao = AgentOrchestrator(store=store, bridge=bridge, event_bus=bus, performance_manager=perf)
    ao.ask("What is an operating system?", source="commander_no_web")
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and not presented:
        app.processEvents()
        time.sleep(0.01)

    assert len(presented) == 1
    assert len(presented[0]["panels"]) >= 3
    viz_types = {p["viz_type"] for p in presented[0]["panels"]}
    assert "information" in viz_types
    assert "knowledge_graph" in viz_types

    vm.close_visualization(close_all=True)
    web_server.stop()
    app.processEvents()
