"""End-to-end tests for source-aware HUD attribution and first-class Browser HUD orchestration."""

from __future__ import annotations

import asyncio
import os
import socket
import threading
import time
import webbrowser
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastmcp import Client
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication

from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.components.source_card import SourceCardWidget
from octopus.config import OctopusConfig
from octopus.core.agent_orchestrator import AgentOrchestrator
from octopus.core.contextual_knowledge import ContextualKnowledgeEngine
from octopus.core.event_bus import EventBus
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import (
    InformationPreferences,
    PresentVisualizationRequest,
    validate_viz_payload,
)
from octopus.core.search_service import SearchService, SearchSourceItem
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.hud.command_hud import CommandHud
from octopus.hud.hud_coordinator import HudCoordinator
from octopus.hud.navigation_hud import NavigationHud
from octopus.hud.research_hud import ResearchHud
from octopus.mcp_server.server import McpServerRunner
from octopus.presentation.information_engine import InformationPresentationEngine
from octopus.ui.browser_window import BrowserWindow
from octopus.visual.widgets.source_attribution import SourceAttributionWidget
from octopus.viz.web_server import LocalWebAssetServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_source_attribution_schemas_and_propagation_across_viz_types(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])

    sample_sources = [
        {
            "title": "IEEE DC Motor Guide",
            "url": "https://example.org/dc-motor",
            "snippet": "Armature torque is proportional to flux and current.",
            "credibility": "official",
            "verified": True,
        }
    ]
    viz_payloads = {
        "information": {
            "summary": "Overview",
            "facts": [{"label": "Torque", "value": "T = k * I", "source_url": "https://example.org/dc-motor"}],
            "sections": [{"heading": "Working", "body_markdown": "Lorentz force", "source_url": "https://example.org/dc-motor"}],
        },
        "research": {
            "query": "DC motor",
            "summary": "Findings",
            "findings": [{"claim": "Back EMF opposes supply", "status": "verified", "source_url": "https://example.org/dc-motor"}],
        },
        "comparison": {
            "entities": [{"id": "dc", "name": "DC Motor", "source_url": "https://example.org/dc-motor"}],
            "criteria": [{"key": "ctrl", "label": "Control"}],
            "values": {"dc": {"ctrl": "Simple"}},
        },
        "chart": {"series": [{"name": "Torque", "x": ["1A", "2A"], "y": [10, 20]}]},
        "dashboard": {"kpis": [{"label": "Efficiency", "value": "88%"}]},
        "knowledge_graph": {"nodes": [{"id": "n1", "label": "Rotor", "source_url": "https://example.org/dc-motor"}], "edges": []},
        "timeline": {"events": [{"id": "e1", "date": "1832", "title": "Commutator", "source_url": "https://example.org/dc-motor"}]},
        "diagram": {"mermaid_code": "flowchart LR\n  A-->B"},
        "decision_matrix": {
            "alternatives": [{"id": "a", "name": "BLDC"}],
            "criteria": [{"key": "eff", "label": "Efficiency"}],
            "scores": {"a": {"eff": 9}},
        },
        "data_table": {"columns": [{"key": "type", "label": "Type"}], "rows": [{"type": "Shunt"}]},
        "document_viewer": {"document_title": "Motor Spec", "sections": [{"heading": "Intro", "content": "Details"}]},
        "code": {"files": [{"filename": "motor.py", "language": "python", "code": "print('ok')"}]},
    }

    req = PresentVisualizationRequest.model_validate(
        {
            "title": "Source-Aware Constellation",
            "sources": sample_sources,
            "panels": [
                {"viz_type": vt, "title": f"Panel {vt}", "content": content}
                for vt, content in viz_payloads.items()
            ],
        }
    )

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "sources.db")
    ws = WorkspaceManager(cfg, store)
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, "http://127.0.0.1:8766")

    out = vm.present_visualization(req)
    assert out["ok"] is True
    assert out["panel_count"] == len(viz_payloads)

    for idx, panel_res in enumerate(out["panels"]):
        vid = panel_res["viz_id"]
        status = vm.get_visualization_status(vid, include_payload=True)
        payload = status["payload"]
        if idx == 0:
            # request-level sources are merged onto primary panel and preserved on payload
            assert len(payload["sources"]) == 1
            assert payload["sources"][0]["url"] == "https://example.org/dc-motor"
            assert payload["sources"][0]["source"] == "example.org"
            assert payload["sources"][0]["verified"] is True

    # Direct validate_viz_payload preserves sources for every supported VizType
    from octopus.core.models import SourceLink

    sl = [SourceLink(title="Primary Spec", url="https://example.com/spec")]
    for vt, content in viz_payloads.items():
        validated = validate_viz_payload(vt, content, extra_sources=sl)  # type: ignore[arg-type]
        assert validated["sources"][0]["url"] == "https://example.com/spec"

    vm.close_visualization(close_all=True)


def test_clicking_source_in_webengine_hud_opens_existing_multisearch_browser(
    tmp_path: Path, monkeypatch
) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])

    opened_externally: list[str] = []
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda u: opened_externally.append(u) or True)

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "web_source_click.db")
    ws = WorkspaceManager(cfg, store)
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, "http://127.0.0.1:8766")

    # Existing Multi-Search Browser HUD instance
    ms_browser = BrowserWindow(ws)
    ms_browser.configure_runtime_mode(allow_close=True)
    ms_browser.navigate_to("https://duckduckgo.com/?q=initial")
    ws.primary_browsers.append(ms_browser)

    res = vm.create_or_replace(
        "information",
        "Info With Sources",
        {
            "summary": "Summary",
            "sources": [{"title": "Spec", "url": "https://example.com/spec-1"}],
        },
        viz_id="info-src-1",
    )
    win = vm._windows[res.viz_id]

    # 1. JS ui_event open_url opens inside a dedicated browser scoped strictly to info-src-1 (leaves unrelated ms_browser untouched)
    win._on_js_ui_event(
        {"event": "open_url", "data": {"url": "https://example.com/spec-1", "title": "Spec 1"}}
    )
    assert opened_externally == []
    assert ms_browser.current_url() == "https://duckduckgo.com/?q=initial"
    hud_browser = vm.browser_instance_manager.get_browser_for_hud("info-src-1")
    assert hud_browser is not None
    assert hud_browser is not ms_browser
    assert hud_browser.current_url() == "https://example.com/spec-1"
    assert hud_browser.get_tab_count() == 1
    assert hud_browser.originating_hud_id == "info-src-1"
    assert hud_browser.windowTitle() == "OCTOPUS BROWSER // Info With Sources"

    # 2. Direct page navigation request (e.g. markdown link click) opens a 2nd tab in the SAME dedicated browser
    win._page.external_url_requested.emit("https://example.org/evidence-2")
    assert opened_externally == []
    assert vm.browser_instance_manager.get_browser_for_hud("info-src-1") is hud_browser
    assert hud_browser.get_tab_count() == 2
    assert hud_browser.current_url() == "https://example.org/evidence-2"

    # 3. Clicking a 3rd source opens a 3rd tab in that same dedicated browser instance
    win._on_js_ui_event(
        {"event": "open_url", "data": {"url": "https://example.net/follow-up", "title": "Follow"}}
    )
    assert vm.browser_instance_manager.get_browser_for_hud("info-src-1") is hud_browser
    assert hud_browser.get_tab_count() == 3
    assert hud_browser.current_url() == "https://example.net/follow-up"
    assert ms_browser.current_url() == "https://duckduckgo.com/?q=initial"
    assert opened_externally == []

    ms_browser.close()
    vm.close_visualization(close_all=True)


def test_clicking_source_in_native_huds_and_components_opens_browser_hud(
    tmp_path: Path, monkeypatch
) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])

    opened_externally: list[str] = []
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda u: opened_externally.append(u) or True)

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "native_source_click.db")
    ws = WorkspaceManager(cfg, store)
    le = LayoutEngine(cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")

    ms_browser = BrowserWindow(ws)
    ms_browser.configure_runtime_mode(allow_close=True)
    ws.primary_browsers.append(ms_browser)

    bus = EventBus()
    coord = HudCoordinator(
        event_bus=bus,
        layout_engine=le,
        source_opener=vm.open_source_in_browser,
    )

    # 1. ResearchHud SourceCardWidget click -> dedicated browser for rhud.hud_id ("native-research")
    rhud = coord.get_hud("research", create=True)
    assert isinstance(rhud, ResearchHud)
    rhud.set_sources(
        [{"title": "Paper", "url": "https://arxiv.org/abs/2401.00001", "verified": True}]
    )
    rhud._source_cards[0][1].open_source()
    br_research = vm.browser_instance_manager.get_browser_for_hud(rhud.hud_id)
    assert br_research is not None
    assert br_research.current_url() == "https://arxiv.org/abs/2401.00001"

    # 2. CommandHud source chip + anchorClicked -> dedicated browser for chud.hud_id ("native-command")
    chud = coord.get_hud("command", create=True)
    assert isinstance(chud, CommandHud)
    chud.set_sources([{"title": "Docs", "url": "https://docs.python.org/3/"}])
    assert chud._sources_strip.isHidden() is False
    chud._response_view.anchorClicked.emit(QUrl("https://docs.python.org/3/library/asyncio.html"))
    br_command = vm.browser_instance_manager.get_browser_for_hud(chud.hud_id)
    assert br_command is not None
    assert br_command is not br_research
    assert br_command.current_url() == "https://docs.python.org/3/library/asyncio.html"

    # 3. NavigationHud map/source click -> dedicated browser for nhud.hud_id ("native-navigation")
    nhud = coord.get_hud("navigation", create=True)
    assert isinstance(nhud, NavigationHud)
    nhud.set_navigation_data(destination="Bhopal", summary_markdown="Route")
    nhud._open_map()
    br_nav = vm.browser_instance_manager.get_browser_for_hud(nhud.hud_id)
    assert br_nav is not None
    assert br_nav not in {br_research, br_command}
    assert "openstreetmap.org" in br_nav.current_url()

    # 4. Standalone SourceCardWidget and SourceAttributionWidget dispatch through active WorkspaceManager
    card = SourceCardWidget("Standalone", "https://example.com/card")
    card.open_source()
    br_standalone = vm.browser_instance_manager.get_browser_for_hud("__standalone__")
    assert br_standalone is not None
    assert br_standalone.current_url() == "https://example.com/card"

    attr = SourceAttributionWidget("Wikipedia", "https://en.wikipedia.org/wiki/Electric_motor")
    attr.open_source()
    assert vm.browser_instance_manager.get_browser_for_hud("__standalone__") is br_standalone
    assert br_standalone.get_tab_count() == 2
    assert br_standalone.current_url() == "https://en.wikipedia.org/wiki/Electric_motor"
    assert ms_browser.current_url() == ""
    assert opened_externally == []

    coord.shutdown()
    ms_browser.close()
    vm.close_visualization(close_all=True)


def test_web_assets_include_source_attribution_and_browser_click_hooks() -> None:
    server = LocalWebAssetServer(host="127.0.0.1", port=0)
    base = server.start()
    try:
        with httpx.Client(timeout=5.0) as client:
            core_js = client.get(f"{base}/renderers/core.js").text
            hud_css = client.get(f"{base}/styles/hud.css").text
            info_js = client.get(f"{base}/renderers/information.js").text
            res_js = client.get(f"{base}/renderers/research.js").text
            kg_js = client.get(f"{base}/renderers/knowledge_graph.js").text
            tl_js = client.get(f"{base}/renderers/timeline.js").text
            doc_js = client.get(f"{base}/renderers/document_viewer.js").text
            cmp_js = client.get(f"{base}/renderers/comparison.js").text
            chart_js = client.get(f"{base}/renderers/chart.js").text
            diag_js = client.get(f"{base}/renderers/diagram.js").text

        assert "renderSourcesBar" in core_js
        assert "openSourceUrl" in core_js
        assert "hud-auto-sources" in core_js
        assert ".hud-sources-bar" in hud_css
        assert ".hud-source-chip" in hud_css
        for js in (info_js, res_js, tl_js, chart_js, diag_js):
            assert "renderSourcesBar" in js
        assert "data-source-url" in doc_js
        assert "data-source-url" in cmp_js
        assert "kg-open-source" in kg_js
    finally:
        server.stop()


def test_fastmcp_browser_hud_first_class_control_and_multisearch(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])

    port = _free_port()
    cfg = OctopusConfig(mcp_port=port)
    store = StateStore(db_path=tmp_path / "mcp_browser.db")
    ws = WorkspaceManager(cfg, store)
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, vm)

    runner = McpServerRunner(cfg, bridge)
    runner.start()

    out: dict = {}
    errors: list[BaseException] = []

    async def _run() -> None:
        async with Client(f"http://127.0.0.1:{port}/mcp") as client:
            caps = (await client.call_tool("get_presentation_capabilities", {})).data
            # 1. Agent searches inside an independent floating Browser HUD
            s1 = (
                await client.call_tool(
                    "control_browser_hud",
                    {
                        "action": "search",
                        "query": "DC motor",
                        "engine": "wikipedia",
                        "viz_id": "agent-browser",
                    },
                )
            ).data
            # 2. Agent navigates, zooms, pins, collapses, expands
            nav = (
                await client.call_tool(
                    "control_browser_hud",
                    {
                        "action": "navigate",
                        "viz_id": "agent-browser",
                        "url": "https://example.com/dc-motor",
                        "zoom": 1.15,
                        "pinned": True,
                    },
                )
            ).data
            col = (
                await client.call_tool(
                    "control_browser_hud",
                    {"action": "collapse", "viz_id": "agent-browser"},
                )
            ).data
            st = (
                await client.call_tool(
                    "get_browser_state",
                    {"viz_id": "agent-browser"},
                )
            ).data
            # 3. Agent launches coordinated Multi-Search across floating Browser HUDs
            ms = (
                await client.call_tool(
                    "launch_multi_search",
                    {
                        "query": "Transformer architecture",
                        "engines": ["duckduckgo", "wikipedia"],
                        "layout": "columns",
                    },
                )
            ).data
            # 4. Agent opens a specific source URL inside the Browser HUD
            src_open = (
                await client.call_tool(
                    "open_source_in_browser",
                    {"url": "https://example.org/transformer-paper", "title": "Attention Paper"},
                )
            ).data
            # 5. Coordinated present_visualization combining research HUD + webpage Browser HUD
            pres = (
                await client.call_tool(
                    "present_visualization",
                    {
                        "title": "Research + Live Source",
                        "sources": [{"title": "Paper", "url": "https://example.org/transformer-paper"}],
                        "panels": [
                            {
                                "viz_type": "research",
                                "title": "Synthesis",
                                "zone": "left",
                                "content": {"summary": "Verified synthesis", "findings": [{"claim": "Self-attention scales", "status": "verified"}]},
                            },
                            {
                                "viz_type": "webpage",
                                "title": "Live Paper",
                                "zone": "right",
                                "content": {"url": "https://example.org/transformer-paper"},
                            },
                        ],
                    },
                )
            ).data
            out.update({"caps": caps, "s1": s1, "nav": nav, "col": col, "st": st, "ms": ms, "src_open": src_open, "pres": pres})

    def _worker() -> None:
        try:
            asyncio.run(_run())
        except BaseException as exc:
            errors.append(exc)
        finally:
            QTimer.singleShot(0, app.quit)

    t = threading.Thread(target=_worker, daemon=True)
    timeout_timer = QTimer()
    timeout_timer.setSingleShot(True)
    timeout_timer.timeout.connect(app.quit)
    timeout_timer.start(20000)
    QTimer.singleShot(80, t.start)
    app.exec()
    timeout_timer.stop()

    runner.stop()
    assert not errors, f"MCP errors: {errors}"
    assert "wikipedia.org" in out["s1"]["browser"]["url"]
    assert out["nav"]["browser"]["url"] == "https://example.com/dc-motor"
    assert abs(out["nav"]["browser"]["zoom"] - 1.15) < 0.02
    assert out["nav"]["browser"]["pinned"] is True
    assert out["col"]["browser"]["collapsed"] is True
    assert out["st"]["browser"]["viz_id"] == "agent-browser"
    assert out["ms"]["ok"] is True
    assert out["ms"]["count"] == 2
    assert out["src_open"]["ok"] is True
    assert out["src_open"]["url"] == "https://example.org/transformer-paper"
    assert out["pres"]["panel_count"] == 2
    assert {p["viz_type"] for p in out["pres"]["panels"]} == {"research", "webpage"}

    vm.close_visualization(close_all=True)


def test_orchestrator_and_contextual_knowledge_propagate_sources(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])

    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / "orch_sources.db")
    ws = WorkspaceManager(cfg, store)
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, vm)

    stub_search = SearchService(
        provider_fn=lambda q, cap, _t: [
            SearchSourceItem(
                title=f"Reference for {q}",
                url="https://en.wikipedia.org/wiki/DC_motor",
                snippet="A DC motor converts direct current electrical energy into mechanical energy.",
                source="en.wikipedia.org",
                credibility="encyclopedia",
                verified=True,
            )
        ]
    )

    ke = ContextualKnowledgeEngine(search_service=stub_search)
    plan = ke.plan_knowledge("What is a DC motor?", gather_evidence=True)
    assert plan.hud_plan["sources"][0]["url"] == "https://en.wikipedia.org/wiki/DC_motor"
    for panel in plan.hud_plan["panels"]:
        assert panel["content"].get("sources"), f"Panel {panel['viz_type']} missing sources"

    dim_res = ke.expand_dimension(plan.plan_id, "definition", level=2)
    assert dim_res["hud"]["content"]["sources"][0]["url"] == "https://en.wikipedia.org/wiki/DC_motor"

    dispatched: list[tuple[str, dict]] = []
    bridge.register_handler("viz.present", lambda d: dispatched.append(("viz.present", d)) or {"ok": True, "panels": []})
    bridge.register_handler("voice.task_complete", lambda d: {"ok": True})
    bridge.register_handler("app.notify", lambda d: {"ok": True})

    orch = AgentOrchestrator(
        store,
        bridge,
        search_service=stub_search,
        llm_caller=lambda _sys, _prompt, _s: '{"title":"Motor Summary","spoken_summary":"Done.","panels":[{"viz_type":"information","title":"Summary","content":{"summary":"A DC motor uses Lorentz force."}}]}',
    )
    app = QApplication.instance()
    src_dicts = [s.to_dict() for s in stub_search.search("DC motor").results]
    done = threading.Event()
    t = threading.Thread(
        target=lambda: (
            orch._handle_llm_reply(
                "req-1",
                "What is a DC motor?",
                "custom",
                '{"title":"Motor Summary","spoken_summary":"Done.","panels":[{"viz_type":"information","title":"Summary","content":{"summary":"A DC motor uses Lorentz force."}}]}',
                sources=src_dicts,
            ),
            done.set(),
        ),
        daemon=True,
    )
    t.start()
    deadline = time.monotonic() + 5.0
    while not done.is_set() and time.monotonic() < deadline:
        if app is not None:
            app.processEvents()
        time.sleep(0.01)
    assert done.is_set()
    assert dispatched
    req_data = dispatched[-1][1]
    assert req_data["sources"][0]["url"] == "https://en.wikipedia.org/wiki/DC_motor"
    assert req_data["panels"][0]["content"]["sources"][0]["url"] == "https://en.wikipedia.org/wiki/DC_motor"

    vm.close_visualization(close_all=True)
