"""Comprehensive test suite for Octopus v1.72 Developer-First & Spatial HUD Overhaul."""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import threading
import time
from pathlib import Path

import httpx
from fastmcp import Client
from PySide6.QtCore import QRect, QTimer
from PySide6.QtWidgets import QApplication

from octopus.animations.animation_manager import AnimationManager
from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.event_bus import EventBus
from octopus.core.intent_router import IntentRouter
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import (
    ALL_VIZ_TYPES,
    HudSettings,
    InformationPreferences,
    validate_viz_payload,
)
from octopus.core.performance_manager import PerformanceManager
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.hud.base_hud import BaseHoloHud
from octopus.hud.hud_coordinator import HudCoordinator
from octopus.hud.research_hud import ResearchHud
from octopus.mcp_server.server import McpServerRunner
from octopus.presentation.data_validator import DataValidator
from octopus.presentation.hud_router import HUDPresentationRouter
from octopus.presentation.information_engine import InformationPresentationEngine
from octopus.presentation.preference_engine import InformationPreferenceEngine
from octopus.presentation.visualization_registry import VisualizationRegistry
from octopus.ui.nexus_console import NexusConsoleWindow
from octopus.viz.viz_window import VisualizationWindow
from octopus.viz.web_server import LocalWebAssetServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_developer_mode_default_and_console_selection(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    store = StateStore(db_path=tmp_path / "fresh.db")
    prefs = store.load_info_preferences()
    assert prefs.presentation_mode == "developer"
    assert prefs.show_intent is True
    assert prefs.show_execution_plan is True
    assert prefs.show_tool_inputs is True
    assert prefs.show_tool_outputs is True
    assert prefs.show_terminal_logs is True
    assert prefs.show_performance_metrics is True

    cfg = OctopusConfig()
    ws = WorkspaceManager(cfg, store)
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, "http://127.0.0.1:8766")
    console = NexusConsoleWindow(ws, vm, GuiCommandBridge())
    assert console._pref_mode_btns["developer"].isChecked() is True
    assert console._pref_mode_btns["balanced"].isChecked() is False
    assert console._pref_mode_btns["focus"].isChecked() is False
    assert "DEVELOPER" in console._ao_lbl_stage.text()
    console.close()
    app.processEvents()


def test_existing_settings_migration_and_user_override(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy_v171.db"
    store = StateStore(db_path=db_path)
    # Simulate a pre-v1.72 installation with balanced mode and unrelated settings
    store.set_setting(
        "info_preferences_v1",
        InformationPreferences.for_mode("balanced", animations_enabled=False).model_dump(),
    )
    store.set_setting("info_preferences_migration_version", 0)
    store.save_hud_settings(HudSettings(glass_opacity=0.72, low_gpu_mode=True))

    migrated = store.load_info_preferences()
    assert migrated.presentation_mode == "developer"
    assert migrated.animations_enabled is False  # preserved user toggle
    assert store.load_hud_settings().glass_opacity == 0.72  # unrelated settings intact
    assert store.load_hud_settings().low_gpu_mode is True

    # Subsequent user switch to Focus mode must persist across reloads
    focus_prefs = InformationPreferences.for_mode("focus")
    store.save_info_preferences(focus_prefs)
    reloaded = store.load_info_preferences()
    assert reloaded.presentation_mode == "focus"


def test_all_33_visualization_schemas_registry_and_validator() -> None:
    assert len(ALL_VIZ_TYPES) >= 33
    reg = VisualizationRegistry()
    assert len(reg.list_viz_types()) == len(ALL_VIZ_TYPES)

    sample_payloads: dict[str, dict] = {
        "information": {"summary": "Overview", "facts": [{"label": "K", "value": "V"}]},
        "circular_scanner": {"core_title": "CORE", "core_value": "OK"},
        "dashboard": {"kpis": [{"label": "CPU", "value": "12%"}]},
        "chart": {"series": [{"name": "S", "x": ["A"], "y": [1]}]},
        "comparison": {"entities": [{"id": "a", "name": "A"}], "criteria": [{"key": "k", "label": "K"}], "values": {"a": {"k": 1}}},
        "diagram": {"mermaid_code": "flowchart LR\n  A-->B"},
        "knowledge_graph": {"nodes": [{"id": "1", "label": "N1"}], "edges": []},
        "timeline": {"events": [{"title": "Start", "date": "2026"}]},
        "research": {"summary": "Findings", "findings": [{"claim": "True", "status": "verified"}]},
        "code": {"files": [{"filename": "a.py", "language": "python", "code": "print(1)"}]},
        "image_gallery": {"images": [{"url": "https://example.com/a.png", "title": "A"}]},
        "webpage": {"url": "https://example.com"},
        "custom_hud": {"html": "<div>Holo</div>"},
        "agent_intent": {"interpreted_intent": "Inspect architecture", "category": "technical"},
        "execution_plan": {"steps": [{"step_id": "s1", "title": "Scan files", "status": "completed"}]},
        "agent_activity": {"activities": [{"tool_name": "read_file", "status": "completed", "duration_ms": 12.4}]},
        "context_explorer": {"items": [{"source_name": "models.py", "reason": "Schema check", "content_preview": "api_key=sk-secretkey1234567890"}]},
        "agent_neural_graph": {"nodes": [{"id": "n1", "label": "Router", "status": "active"}], "edges": []},
        "terminal": {"entries": [{"level": "INFO", "message": "Token Bearer abcdefghij123456"}]},
        "agent_performance": {"task_duration_ms": 120.5, "model": "gemini-2.5", "token_usage": {"total_tokens": 512}},
        "api_explorer": {"base_url": "http://127.0.0.1:8765", "endpoints": [{"method": "GET", "path": "/mcp", "headers": {"Authorization": "Bearer secret12345"}}]},
        "database_explorer": {
            "engine": "sqlite",
            "tables": [{"name": "users", "columns": [{"name": "id", "type": "INTEGER", "primary_key": True}]}],
            "query_columns": ["id", "password_hash"],
            "query_rows": [{"id": 1, "password_hash": "supersecret999"}],
        },
        "file_explorer": {"root_path": ".", "files": [{"path": "octopus/app.py", "status": "modified"}]},
        "code_diff": {"files": [{"filename": "models.py", "old_code": "a = 1", "new_code": "a = 2", "added_lines": 1, "removed_lines": 1}]},
        "debugger": {"error_type": "ValueError", "message": "Bad input", "frames": [{"file": "app.py", "line": 42, "function": "run", "locals": {"api_key": "secret123"}}]},
        "architecture_map": {"nodes": [{"id": "core", "label": "Core", "layer": "core"}], "edges": []},
        "network_monitor": {"requests": [{"method": "POST", "endpoint": "/mcp", "status_code": 200, "latency_ms": 14.2}]},
        "data_table": {"columns": [{"key": "name", "label": "Name"}], "rows": [{"name": "Octopus"}]},
        "geospatial_map": {"markers": [{"label": "Bhopal", "lat": 23.2599, "lon": 77.4126}]},
        "workflow_simulator": {"states": [{"id": "s1", "label": "Start", "kind": "start"}], "transitions": []},
        "document_viewer": {"document_title": "Spec", "sections": [{"heading": "Intro", "content": "Details"}]},
        "media_inspector": {"items": [{"title": "Icon", "url": "https://example.com/icon.png", "width": 128, "height": 128}]},
        "decision_matrix": {
            "alternatives": [{"id": "a", "name": "Option A"}],
            "criteria": [{"key": "speed", "label": "Speed", "weight": 2.0}],
            "scores": {"a": {"speed": {"value": 9.0, "source_type": "measured"}}},
            "measured_fields": ["speed"],
        },
    }

    dv = DataValidator()
    eng = InformationPresentationEngine(dv)
    for vt in ALL_VIZ_TYPES:
        out = validate_viz_payload(vt, sample_payloads[vt])  # type: ignore[arg-type]
        assert isinstance(out, dict)
        res = dv.validate_block({"type": vt, "title": vt, **sample_payloads[vt]})
        assert res.valid is True, f"Validator failed for {vt}: {res.errors}"
        bundle = eng.build_bundle(
            title=vt,
            structured_payload={"panels": [{"viz_type": vt, "title": vt, "content": sample_payloads[vt]}]},
        )
        if vt not in {"image_gallery", "webpage", "custom_hud", "circular_scanner"}:
            assert len(bundle.blocks) >= 1, f"InformationPresentationEngine dropped {vt}"

    # Verify secret redaction in DB, context, terminal, API, debugger
    db_out = validate_viz_payload("database_explorer", sample_payloads["database_explorer"])
    assert db_out["query_rows"][0]["password_hash"] == "[REDACTED]"
    api_out = validate_viz_payload("api_explorer", sample_payloads["api_explorer"])
    assert "secret12345" not in api_out["endpoints"][0]["headers"]["Authorization"]
    assert "[REDACTED]" in api_out["endpoints"][0]["headers"]["Authorization"]
    dbg_out = validate_viz_payload("debugger", sample_payloads["debugger"])
    assert dbg_out["frames"][0]["locals"]["api_key"] == "[REDACTED]"


def test_web_asset_server_serves_all_new_renderers() -> None:
    server = LocalWebAssetServer(host="127.0.0.1", port=0)
    base_url = server.start()
    new_renderers = [
        "agent_intent", "execution_plan", "agent_activity", "context_explorer",
        "agent_neural_graph", "terminal", "agent_performance",
        "api_explorer", "database_explorer", "file_explorer", "code_diff",
        "debugger", "architecture_map", "network_monitor",
        "data_table", "geospatial_map", "workflow_simulator", "document_viewer",
        "media_inspector", "decision_matrix",
    ]
    try:
        with httpx.Client(timeout=5.0) as client:
            for r in new_renderers:
                resp = client.get(f"{base_url}/renderers/{r}.js")
                assert resp.status_code == 200, f"Missing renderer {r}.js"
                assert f'register("{r}"' in resp.text
    finally:
        server.stop()


def test_priority_classification_and_hud_routing() -> None:
    ir = IntentRouter()
    pe = InformationPreferenceEngine()
    hr = HUDPresentationRouter(preference_engine=pe)

    dev_prefs = InformationPreferences.for_mode("developer")
    c_code = ir.classify("Debug this python stack trace and code diff")
    ev = pe.evaluate(user_request="Debug this python stack trace", intent=c_code, preferences=dev_prefs, has_errors=True)
    assert ev.level_for("errors_and_recovery") == "ESSENTIAL"
    assert ev.level_for("code_panel") == "ESSENTIAL"

    eng = InformationPresentationEngine()
    bundle = eng.build_bundle(
        title="Debug Trace",
        structured_payload={
            "panels": [
                {"viz_type": "debugger", "title": "Traceback", "content": {"message": "Boom", "error_type": "RuntimeError"}},
                {"viz_type": "code_diff", "title": "Patch", "content": {"files": [{"filename": "x.py", "old_code": "1", "new_code": "2"}]}},
            ]
        },
    )
    decision = hr.route(user_request="Debug trace", intent=c_code, bundle=bundle, preferences=dev_prefs, has_errors=True)
    assert "technical" in decision.all_huds()


def test_hover_expansion_delay_interaction_lock_collision_and_low_gpu(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)

    # 1. Spatial collision avoidance keeps pinned neighbor untouched
    screen = QRect(0, 0, 1920, 1000)
    base = QRect(40, 40, 420, 320)
    pinned_right = (QRect(470, 40, 420, 320), True)
    pinned_below = (QRect(40, 370, 420, 320), True)
    expanded = LayoutEngine.compute_hover_expansion_rect(
        base, screen_bounds=screen, neighbor_rects=[pinned_right, pinned_below]
    )
    assert expanded.width() > base.width() and expanded.height() > base.height()
    assert screen.contains(expanded)

    # 2. Native BaseHoloHud hover expansion, delay, interaction lock, and ResearchHud density
    anim = AnimationManager(low_gpu_mode=True, animations_enabled=True)
    assert anim._should_skip() is True
    rhud = ResearchHud(hud_id="res-1", animation_manager=anim)
    rhud.setGeometry(100, 100, 440, 320)
    rhud.set_sources([
        {"title": f"Src {i}", "url": f"https://example.com/{i}", "verified": True}
        for i in range(5)
    ])
    rhud.set_findings("Summary", findings=[{"claim": "F1", "status": "verified"}])
    rhud.set_density_state("compact")
    assert rhud._source_cards[3][1].isHidden() is True
    assert rhud._timeline.isHidden() is True

    # Hover expands geometry & switches density to expanded
    rhud._expand_hover()
    assert rhud._is_hover_expanded is True
    assert rhud._density_state == "expanded"
    assert rhud.width() > 440
    assert rhud._source_cards[3][1].isHidden() is False
    assert rhud._timeline.isHidden() is False

    # Interaction lock prevents collapse while filter input has focus
    rhud.show()
    app.processEvents()
    rhud._filter_bar.show()
    rhud._filter_edit.setFocus()
    app.processEvents()
    rhud._collapse_hover()
    assert rhud._is_hover_expanded is True  # locked!

    # Clear focus -> leaveEvent schedules 280ms timer -> collapses cleanly back to base geometry
    rhud._filter_edit.clearFocus()
    rhud._hover_hide_timer.start(20)
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline and rhud._is_hover_expanded:
        app.processEvents()
        time.sleep(0.01)
    assert rhud._is_hover_expanded is False
    assert rhud.geometry() == QRect(100, 100, 440, 320)
    rhud.close()

    # 3. VisualizationWindow hover + density + low_gpu_mode + cleanup
    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()
    try:
        vw = VisualizationWindow(
            viz_id="hover-viz",
            viz_type="research",
            title="Hover Test",
            web_base_url=web_url,
            initial_payload={"summary": "Test", "findings": [{"claim": "C1", "status": "verified"}]},
        )
        vw.apply_hud_settings(HudSettings(low_gpu_mode=True, animations_enabled=True))
        vw.setGeometry(120, 120, 460, 340)
        vw._show_hover_controls()
        assert vw._is_hover_expanded is True
        assert vw._density_state == "expanded"
        assert vw.width() > 460
        vw._hide_hover_controls()
        assert vw._is_hover_expanded is False
        assert vw._density_state == "compact"
        assert vw.geometry() == QRect(120, 120, 460, 340)
        vw.close()
        app.processEvents()
    finally:
        web_server.stop()


def test_fastmcp_roundtrip_all_new_visualizations_and_benchmarks(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    t_boot_start = time.perf_counter()
    app = QApplication.instance() or QApplication(sys.argv)

    web_server = LocalWebAssetServer(host="127.0.0.1", port=0)
    web_url = web_server.start()
    mcp_port = _free_port()
    cfg = OctopusConfig(mcp_host="127.0.0.1", mcp_port=mcp_port)
    store = StateStore(db_path=tmp_path / "v172_mcp.db")
    ws = WorkspaceManager(cfg, store)
    ws.web_assets_url = web_url
    layout = LayoutEngine(cfg)
    vm = VisualizationManager(ws, layout, store, web_base_url=web_url)
    bridge = GuiCommandBridge()
    bus = EventBus()
    perf = PerformanceManager()
    coord = HudCoordinator(event_bus=bus, layout_engine=layout, info_preferences=ws.info_preferences)
    _register_bridge_handlers(bridge, vm)

    runner = McpServerRunner(cfg, bridge)
    runner.start()
    startup_ms = (time.perf_counter() - t_boot_start) * 1000.0

    errors: list[BaseException] = []
    results: dict = {}

    async def _run() -> None:
        async with Client(f"http://127.0.0.1:{mcp_port}/mcp") as client:
            caps = (await client.call_tool("get_presentation_capabilities", {})).data
            results["caps"] = caps

            t_hud0 = time.perf_counter()
            await client.call_tool("show_agent_intent", {"title": "Intent", "interpreted_intent": "Verify MCP", "viz_id": "v-intent"})
            await client.call_tool("show_execution_plan", {"title": "Plan", "steps": [{"title": "Run", "status": "active"}], "viz_id": "v-plan"})
            await client.call_tool("show_agent_activity", {"title": "Activity", "activities": [{"tool_name": "pytest", "status": "completed"}], "viz_id": "v-act"})
            await client.call_tool("show_context_explorer", {"title": "Context", "items": [{"source_name": "models.py", "reason": "Schema"}], "viz_id": "v-ctx"})
            await client.call_tool("show_agent_neural_graph", {"title": "Graph", "nodes": [{"id": "a", "label": "A"}], "edges": [], "viz_id": "v-ng"})
            await client.call_tool("show_terminal", {"title": "Term", "entries": [{"level": "INFO", "message": "OK"}], "viz_id": "v-term"})
            await client.call_tool("show_agent_performance", {"title": "Perf", "task_duration_ms": 50.0, "viz_id": "v-perf"})
            await client.call_tool("show_api_explorer", {"title": "API", "endpoints": [{"method": "GET", "path": "/health"}], "viz_id": "v-api"})
            await client.call_tool("show_database_explorer", {"title": "DB", "tables": [{"name": "items", "columns": [{"name": "id", "type": "INT"}]}], "viz_id": "v-db"})
            await client.call_tool("show_file_explorer", {"title": "Files", "files": [{"path": "main.py", "status": "unchanged"}], "viz_id": "v-files"})
            await client.call_tool("show_code_diff", {"title": "Diff", "files": [{"filename": "a.py", "old_code": "1", "new_code": "2"}], "viz_id": "v-diff"})
            await client.call_tool("show_debugger", {"title": "Debug", "message": "Err", "viz_id": "v-dbg"})
            await client.call_tool("show_architecture_map", {"title": "Arch", "nodes": [{"id": "c", "label": "Core"}], "edges": [], "viz_id": "v-arch"})
            await client.call_tool("show_network_monitor", {"title": "Net", "requests": [{"method": "GET", "endpoint": "/mcp", "status_code": 200}], "viz_id": "v-net"})
            await client.call_tool("show_data_table", {"title": "Table", "columns": [{"key": "k", "label": "K"}], "rows": [{"k": "v"}], "viz_id": "v-tbl"})
            await client.call_tool("show_geospatial_map", {"title": "Geo", "markers": [{"label": "HQ", "lat": 23.25, "lon": 77.41}], "viz_id": "v-geo"})
            await client.call_tool("show_workflow_simulator", {"title": "WF", "states": [{"id": "s1", "label": "S1"}], "transitions": [], "viz_id": "v-wf"})
            await client.call_tool("show_document_viewer", {"title": "Doc", "sections": [{"heading": "H1", "content": "Text"}], "viz_id": "v-doc"})
            await client.call_tool("show_media_inspector", {"title": "Media", "items": [{"title": "Pic", "url": "https://example.com/p.png"}], "viz_id": "v-med"})
            await client.call_tool("show_decision_matrix", {"title": "Matrix", "alternatives": [{"id": "a", "name": "A"}], "criteria": [{"key": "c", "label": "C"}], "scores": {"a": {"c": 10}}, "viz_id": "v-mat"})
            results["batch_20_ms"] = (time.perf_counter() - t_hud0) * 1000.0

            # Test Phase 6 control tools
            exp = (await client.call_tool("expand_visualization", {"viz_id": "v-doc", "state": "expanded"})).data
            flt = (await client.call_tool("filter_visualization", {"viz_id": "v-tbl", "query": "v"})).data
            sec = (await client.call_tool("update_visualization_section", {"viz_id": "v-doc", "section_key": "summary", "content": "Updated summary"})).data
            pin = (await client.call_tool("pin_visualization", {"viz_id": "v-doc", "pinned": False})).data
            col = (await client.call_tool("collapse_visualization", {"viz_id": "v-doc"})).data
            sw = (await client.call_tool("switch_visualization_type", {"viz_id": "v-wf", "new_viz_type": "information", "payload": {"summary": "Switched"}})).data
            lst = (await client.call_tool("list_visualizations", {})).data
            cls = (await client.call_tool("close_all_visualizations", {})).data

            results.update({"exp": exp, "flt": flt, "sec": sec, "pin": pin, "col": col, "sw": sw, "lst": lst, "cls": cls})

    def _thread() -> None:
        try:
            asyncio.run(_run())
        except BaseException as exc:
            errors.append(exc)
        finally:
            QTimer.singleShot(0, app.quit)

    t = threading.Thread(target=_thread, daemon=True)
    QTimer.singleShot(100, t.start)
    QTimer.singleShot(30000, app.quit)
    app.exec()

    coord.shutdown()
    runner.stop()
    web_server.stop()

    assert not errors, f"MCP errors: {errors}"
    assert len(results["caps"]["viz_types"]) >= 33
    assert results["caps"]["presentation_mode"] == "developer"
    assert results["lst"]["count"] == 20
    assert results["exp"]["density_state"] == "expanded"
    assert results["flt"]["ok"] is True
    assert results["sec"]["version"] >= 2
    assert results["pin"]["pinned"] is False
    assert results["col"]["collapsed"] is True
    assert results["sw"]["viz_type"] == "information"
    assert results["cls"]["remaining_count"] == 0
    assert startup_ms < 10000.0
    assert perf.snapshot()["process_rss_mb"] >= 0
