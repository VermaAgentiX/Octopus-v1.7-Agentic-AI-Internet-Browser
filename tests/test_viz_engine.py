"""Unit tests for schemas, StateStore, LayoutEngine, and VisualizationManager."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from octopus.config import OctopusConfig
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import (
    ChartPayload,
    CircularScannerPayload,
    ComparisonPayload,
    CustomHudPayload,
    GraphNode,
    HudSettings,
    InformationPayload,
    PresentVisualizationRequest,
    ResearchPayload,
    TimelineEvent,
    WebpagePayload,
    WindowGeometry,
    validate_viz_payload,
)
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager, _append_payload, _deep_merge
from octopus.core.workspace_manager import WorkspaceManager


@pytest.fixture(scope="session")
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


def test_url_validation_rejects_unsafe_schemes():
    with pytest.raises(ValueError):
        WebpagePayload(url="file:///C:/Windows/System32/calc.exe")
    with pytest.raises(ValueError):
        WebpagePayload(url="javascript:alert(1)")
    ok = WebpagePayload(url="https://example.com")
    assert ok.url == "https://example.com"


def test_payload_models_validation():
    info = InformationPayload(
        summary="LangGraph overview",
        facts=[{"label": "Author", "value": "LangChain"}],
        sources=[{"title": "Docs", "url": "https://langchain-ai.github.io/langgraph/"}],
    )
    assert info.facts[0].label == "Author"

    chart = ChartPayload(
        chart_type="bar",
        series=[{"name": "VRAM", "x": ["RTX 4050", "RTX 4060"], "y": [6, 8]}],
    )
    assert chart.series[0].y == [6, 8]

    # Aliases & defaults
    aliased_info = InformationPayload(
        content={"overview": "Blackwell overview", "key_points": ["FP4", "NVLink 5"]}
    )
    assert aliased_info.summary == "Blackwell overview"
    assert aliased_info.sections[0].bullets == ["FP4", "NVLink 5"]

    node = GraphNode(id="n1", name="NVIDIA Blackwell")
    assert node.label == "NVIDIA Blackwell"

    ev = TimelineEvent(title="Launch", year="2024")
    assert ev.date == "2024" and ev.id.startswith("ev-")

    res = ResearchPayload(
        query="MCP",
        summary="Protocol summary",
        overall_confidence=0.91,
        findings=[{"claim": "FastMCP supports Streamable HTTP", "status": "verified"}],
        results=[{"title": "Docs", "url": "https://gofastmcp.com", "verified": True}],
    )
    assert res.overall_confidence == 0.91


def test_custom_hud_rejects_bridge_escapes():
    with pytest.raises(ValueError):
        CustomHudPayload(html="<div>bad</div>", js="window._octopusBridge.notifyReady('x')")
    with pytest.raises(ValueError):
        CustomHudPayload(html="<script>window.parent.alert(1)</script>")
    ok = CustomHudPayload(html="<div>Safe HUD</div>", css="div { color: #00E5FF; }")
    assert ok.sandboxed is True


def test_deep_merge_and_append_payloads():
    base = {
        "entities": [{"id": "nvidia", "name": "RTX 4060"}],
        "criteria": [{"key": "vram", "label": "VRAM"}],
        "values": {"nvidia": {"vram": 8}},
    }
    patch = {
        "entities": [{"id": "amd", "name": "RX 7600"}],
        "values": {"amd": {"vram": 8}},
    }
    merged = _deep_merge(base, patch)
    assert [e["id"] for e in merged["entities"]] == ["nvidia", "amd"]
    assert merged["values"]["amd"]["vram"] == 8

    appended = _append_payload({"events": [{"id": "1"}]}, {"events": [{"id": "2"}]})
    assert len(appended["events"]) == 2


def test_state_store_persistence(tmp_path: Path):
    db_path = tmp_path / "test_state.db"
    csv_path = tmp_path / "searches.csv"
    store = StateStore(db_path=db_path)

    store.add_search_query("nvidia rtx 4060", csv_path=csv_path)
    store.add_search_query("amd rx 7600", csv_path=csv_path)
    history = store.get_search_history(csv_path=csv_path)
    assert history == ["amd rx 7600", "nvidia rtx 4060"]

    bm_id = store.add_bookmark("Octopus Docs", "https://example.com", tags="ai")
    assert bm_id > 0
    assert store.list_bookmarks()[0]["title"] == "Octopus Docs"

    store.clear_search_history(csv_path=csv_path)
    assert store.get_search_history(csv_path=csv_path) == []

    settings = HudSettings(glass_opacity=0.78, low_gpu_mode=True)
    store.save_hud_settings(settings)
    loaded = store.load_hud_settings()
    assert loaded.glass_opacity == 0.78 and loaded.low_gpu_mode is True


def test_layout_engine_bounds(qt_app):
    cfg = OctopusConfig()
    engine = LayoutEngine(cfg)
    g0 = engine.resolve_geometry(None, active_count=0)
    g1 = engine.resolve_geometry(None, active_count=1)
    assert g0.x != g1.x
    assert g0.width >= 300 and g0.height >= 240

    explicit = engine.resolve_geometry(WindowGeometry(x=99999, y=99999, width=500, height=400), 0)
    bounds = engine.get_workspace_bounds()
    assert explicit.x + explicit.width <= bounds.x() + bounds.width()


def test_viz_manager_lifecycle_create_update_status_close(qt_app, tmp_path: Path):
    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "viz.db")
    ws = WorkspaceManager(cfg, store)
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url="http://127.0.0.1:8766")

    comp = ComparisonPayload(
        entities=[{"id": "4050", "name": "RTX 4050"}, {"id": "4060", "name": "RTX 4060"}],
        criteria=[{"key": "vram", "label": "VRAM", "unit": "GB", "higher_is_better": True}],
        values={"4050": {"vram": 6}, "4060": {"vram": 8}},
    )
    res1 = mgr.create_or_replace(
        viz_type="comparison",
        title="GPU Comparison",
        payload=comp.model_dump(),
        viz_id="gpu-cmp",
    )
    assert res1.ok and res1.viz_id == "gpu-cmp" and res1.version == 1

    res2 = mgr.update_visualization(
        viz_id="gpu-cmp",
        mode="merge",
        payload={
            "entities": [{"id": "7600", "name": "RX 7600"}],
            "values": {"7600": {"vram": 8}},
        },
        focus=False,
    )
    assert res2.version == 2

    status = mgr.get_status(include_payloads=True)
    assert len(status.visualizations) == 1
    assert len(status.visualizations[0]["payload"]["entities"]) == 3

    st = mgr.set_window_state("gpu-cmp", collapsed=True, pinned=True, click_through=True)
    assert st["collapsed"] is True and st["pinned"] is True and st["click_through"] is True
    assert len(mgr.list_visualizations()) == 1

    closed = mgr.close_visualization(viz_id="gpu-cmp")
    assert closed["closed_ids"] == ["gpu-cmp"]
    assert mgr.get_status().visualizations == []
    qt_app.processEvents()


def test_present_visualization_multi_panel_and_validation(qt_app, tmp_path: Path):
    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "present.db")
    ws = WorkspaceManager(cfg, store)
    layout = LayoutEngine(cfg)
    mgr = VisualizationManager(ws, layout, store, web_base_url="http://127.0.0.1:8766")

    # Validate status & progress components merge cleanly
    validated_info = validate_viz_payload(
        "information",
        {"summary": "MCP coordination overview"},
        extra_components=[
            {"kind": "status", "label": "FastMCP", "state": "online", "detail": "Port 8765"},
            {"kind": "progress", "label": "Context Sync", "value": 85, "status": "Active"},
        ],
        interactions={"pinned": True},
    )
    assert validated_info["pinned"] is True
    assert validated_info["status_indicators"][0]["label"] == "FastMCP"
    assert validated_info["progress_indicators"][0]["value"] == 85

    req = PresentVisualizationRequest.model_validate(
        {
            "title": "AI Agent MCP Coordination",
            "plan_summary": "Combine primary overview, architecture diagram, and topology graph.",
            "layout": "auto",
            "panels": [
                {
                    "viz_id": "mcp-info",
                    "viz_type": "information",
                    "title": "MCP Coordination Overview",
                    "emphasis": "primary",
                    "content": {"summary": "Agents discover tools over JSON-RPC."},
                },
                {
                    "viz_id": "mcp-diag",
                    "viz_type": "diagram",
                    "title": "Agent-MCP Sequence",
                    "emphasis": "secondary",
                    "content": {"mermaid_code": "sequenceDiagram\nAgent->>MCP: call_tool"},
                },
                {
                    "viz_id": "mcp-kg",
                    "viz_type": "knowledge_graph",
                    "title": "MCP Components",
                    "emphasis": "compact",
                    "content": {
                        "nodes": [{"id": "a", "name": "Agent"}, {"id": "m", "name": "MCP"}],
                        "edges": [{"source": "a", "target": "m", "label": "invokes"}],
                    },
                },
            ],
        }
    )
    out = mgr.present_visualization(req)
    assert out["ok"] is True
    assert out["layout"] == "spatial"
    assert out["panel_count"] == 3

    # Verify spatial projections don't collide and aren't forced into full-screen 1920px grid
    geos = [WindowGeometry.model_validate(p["geometry"]) for p in out["panels"]]
    assert layout._overlap_area(geos[0], geos[1]) == 0
    assert layout._overlap_area(geos[1], geos[2]) == 0
    assert layout._overlap_area(geos[0], geos[2]) == 0

    scanner = CircularScannerPayload(
        core_title="REACTOR",
        core_value="98%",
        metrics=[{"label": "TEMP", "value": "340K", "status": "nominal"}],
    )
    assert scanner.core_value == "98%"

    # Verify 9 simultaneous spatial HUDs fit without overlap
    nine_specs = [
        ("custom_hud", "center", "primary"),
        ("information", "top_left", "secondary"),
        ("custom_hud", "top_center", "secondary"),
        ("circular_scanner", "top_right", "secondary"),
        ("comparison", "left", "secondary"),
        ("knowledge_graph", "right", "secondary"),
        ("diagram", "bottom_left", "compact"),
        ("timeline", "bottom", "compact"),
        ("chart", "bottom_right", "compact"),
    ]
    nine_geos = layout.compute_spatial_rects(nine_specs)  # type: ignore[arg-type]
    assert len(nine_geos) == 9
    for i in range(len(nine_geos)):
        for j in range(i + 1, len(nine_geos)):
            assert layout._overlap_area(nine_geos[i], nine_geos[j]) == 0

    # Re-presenting with the same viz_id updates in place without creating duplicates
    req2 = PresentVisualizationRequest.model_validate(
        {
            "title": "AI Agent MCP Coordination",
            "viz_id": "mcp-info",
            "viz_type": "information",
            "content": {"summary": "Updated summary with streaming support."},
        }
    )
    out2 = mgr.present_visualization(req2)
    assert out2["panels"][0]["version"] == 2
    assert len(mgr.list_visualizations()) == 3

    mgr.close_visualization(close_all=True)
    qt_app.processEvents()
