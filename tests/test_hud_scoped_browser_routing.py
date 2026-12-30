"""Comprehensive tests for strict 1:1 HUD-Scoped Browser Instance Routing & Tab Management."""

from __future__ import annotations

import asyncio
import os
import socket
import threading
from pathlib import Path

from fastmcp import Client
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from octopus.app import _register_bridge_handlers
from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.layout_engine import LayoutEngine
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.mcp_server.server import McpServerRunner


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _setup_managers(tmp_path: Path, db_name: str = "hud_browser_routing.db"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])
    cfg = OctopusConfig()
    store = StateStore(db_path=tmp_path / db_name)
    ws = WorkspaceManager(cfg, store)
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, "http://127.0.0.1:8766")
    return cfg, store, ws, vm


def test_required_13_step_hud_scoped_browser_sequence(tmp_path: Path) -> None:
    """Exact verification of the 13-step sequence in Section 9."""
    _cfg, store, _ws, vm = _setup_managers(tmp_path, "seq13.db")
    bim = vm.browser_instance_manager

    # 1. Create HUD A and HUD B
    res_a = vm.create_or_replace(
        "information",
        "DC Motor Fundamentals",
        {"summary": "Fundamentals overview"},
        viz_id="hud_A",
        research_session_id="session_001",
    )
    res_b = vm.create_or_replace(
        "information",
        "DC Motor Construction",
        {"summary": "Construction overview"},
        viz_id="hud_B",
        research_session_id="session_001",
    )
    win_a = vm._windows[res_a.viz_id]
    win_b = vm._windows[res_b.viz_id]

    # 2. Click three different source links from HUD A
    win_a._on_js_ui_event(
        {
            "event": "open_url",
            "data": {
                "source_id": "src_a1",
                "originating_hud_id": "hud_A",
                "research_session_id": "session_001",
                "source_url": "https://example.org/dc-motor-1",
                "source_title": "Motor Source 1",
            },
        }
    )
    browser_a = bim.get_browser_for_hud("hud_A", research_session_id="session_001")
    assert browser_a is not None
    browser_a_id = browser_a.browser_id
    assert browser_a.windowTitle() == "OCTOPUS BROWSER // DC Motor Fundamentals"

    win_a._on_js_ui_event(
        {
            "event": "open_url",
            "data": {
                "source_id": "src_a2",
                "originating_hud_id": "hud_A",
                "research_session_id": "session_001",
                "source_url": "https://example.org/dc-motor-2",
                "source_title": "Motor Source 2",
            },
        }
    )
    win_a._on_js_ui_event(
        {
            "event": "open_url",
            "data": {
                "source_id": "src_a3",
                "originating_hud_id": "hud_A",
                "research_session_id": "session_001",
                "source_url": "https://example.org/dc-motor-3",
                "source_title": "Motor Source 3",
            },
        }
    )

    # 3 & 4. Verify only Browser A is used and sources appear in 3 separate tabs
    assert bim.get_browser_for_hud("hud_A", research_session_id="session_001") is browser_a
    assert browser_a.get_tab_count() == 3
    tabs_a = browser_a.get_tab_records()
    assert [t.source_url for t in tabs_a] == [
        "https://example.org/dc-motor-1",
        "https://example.org/dc-motor-2",
        "https://example.org/dc-motor-3",
    ]
    assert [t.source_id for t in tabs_a] == ["src_a1", "src_a2", "src_a3"]
    assert tabs_a[2].is_active is True

    # 5. Click two source links from HUD B
    win_b._on_js_ui_event(
        {
            "event": "open_url",
            "data": {
                "source_id": "src_b1",
                "originating_hud_id": "hud_B",
                "research_session_id": "session_001",
                "source_url": "https://example.org/armature-1",
                "source_title": "Armature Source 1",
            },
        }
    )
    browser_b = bim.get_browser_for_hud("hud_B", research_session_id="session_001")
    assert browser_b is not None
    assert browser_b is not browser_a
    assert browser_b.browser_id != browser_a_id
    assert browser_b.windowTitle() == "OCTOPUS BROWSER // DC Motor Construction"

    win_b._on_js_ui_event(
        {
            "event": "open_url",
            "data": {
                "source_id": "src_b2",
                "originating_hud_id": "hud_B",
                "research_session_id": "session_001",
                "source_url": "https://example.org/commutator-2",
                "source_title": "Commutator Source 2",
            },
        }
    )

    # 6. Verify different Browser B is created and reused
    assert bim.get_browser_for_hud("hud_B", research_session_id="session_001") is browser_b
    assert browser_b.get_tab_count() == 2
    assert browser_a.get_tab_count() == 3

    # 7 & 8. Return to HUD A and click a fourth source
    win_a._on_js_ui_event(
        {
            "event": "open_url",
            "data": {
                "source_id": "src_a4",
                "originating_hud_id": "hud_A",
                "research_session_id": "session_001",
                "source_url": "https://example.org/dc-motor-4",
                "source_title": "Motor Source 4",
            },
        }
    )

    # 9. Verify original Browser A is reused
    assert bim.get_browser_for_hud("hud_A", research_session_id="session_001") is browser_a
    assert browser_a.browser_id == browser_a_id
    assert browser_a.get_tab_count() == 4
    assert browser_b.get_tab_count() == 2

    # 10. Close Browser A (originating HUD A and its sources must survive)
    browser_a.close()
    assert "hud_A" in vm._windows
    assert len(bim.get_hud_sources("hud_A", research_session_id="session_001")) == 4
    closed_rec = bim.get_record_for_hud("hud_A", research_session_id="session_001")
    assert closed_rec is not None
    assert closed_rec.instance_state == "closed"
    assert bim.get_browser_for_hud("hud_A", research_session_id="session_001") is None

    # 11. Click another source in HUD A
    win_a._on_js_ui_event(
        {
            "event": "open_url",
            "data": {
                "source_id": "src_a5",
                "originating_hud_id": "hud_A",
                "research_session_id": "session_001",
                "source_url": "https://example.org/dc-motor-5",
                "source_title": "Motor Source 5",
            },
        }
    )

    # 12. Verify a replacement Browser A is created and registry updated
    replacement_a = bim.get_browser_for_hud("hud_A", research_session_id="session_001")
    assert replacement_a is not None
    assert replacement_a is not browser_a
    assert replacement_a.browser_id != browser_a_id
    assert replacement_a.current_url() == "https://example.org/dc-motor-5"
    new_rec = bim.get_record_for_hud("hud_A", research_session_id="session_001")
    assert new_rec is not None
    assert new_rec.browser_id == replacement_a.browser_id
    assert new_rec.instance_state == "active"

    # SQLite persistence also reflects replacement browser ID
    persisted = store.get_hud_browser_association("session_001", "hud_A")
    assert persisted is not None
    assert persisted.browser_id == replacement_a.browser_id

    # 13. Verify Browser B remains completely untouched
    assert bim.get_browser_for_hud("hud_B", research_session_id="session_001") is browser_b
    assert browser_b.get_tab_count() == 2
    assert [t.source_url for t in browser_b.get_tab_records()] == [
        "https://example.org/armature-1",
        "https://example.org/commutator-2",
    ]

    vm.close_visualization(close_all=True)


def test_duplicate_urls_duplicate_clicks_and_session_isolation(tmp_path: Path) -> None:
    """Test duplicate URLs across HUDs, duplicate clicks within a HUD, and research session isolation."""
    _cfg, _store, _ws, vm = _setup_managers(tmp_path, "duplicates_sessions.db")
    bim = vm.browser_instance_manager

    vm.create_or_replace(
        "information", "HUD A", {"summary": "A"}, viz_id="hud_A", research_session_id="session_1"
    )
    vm.create_or_replace(
        "information", "HUD B", {"summary": "B"}, viz_id="hud_B", research_session_id="session_1"
    )

    shared_url = "https://example.org/shared-paper"

    # Same URL in HUD A and HUD B MUST open in two separate dedicated browsers
    r_a1 = vm.open_source_in_browser(
        shared_url,
        title="Shared Paper",
        originating_hud_id="hud_A",
        research_session_id="session_1",
        source_id="s_shared",
    )
    r_b1 = vm.open_source_in_browser(
        shared_url,
        title="Shared Paper",
        originating_hud_id="hud_B",
        research_session_id="session_1",
        source_id="s_shared",
    )
    assert r_a1["browser_id"] != r_b1["browser_id"]
    br_a = bim.get_browser_for_hud("hud_A", research_session_id="session_1")
    br_b = bim.get_browser_for_hud("hud_B", research_session_id="session_1")
    assert br_a is not None and br_b is not None and br_a is not br_b

    # Open second source in HUD A (Tab 2 active), then re-click Source 1 in HUD A -> focuses Tab 1, no duplicate tab
    vm.open_source_in_browser(
        "https://example.org/second-paper",
        title="Second Paper",
        originating_hud_id="hud_A",
        research_session_id="session_1",
        source_id="s_second",
    )
    assert br_a.get_tab_count() == 2
    assert br_a.get_tab_records()[1].is_active is True

    dup_click = vm.open_source_in_browser(
        shared_url,
        title="Shared Paper",
        originating_hud_id="hud_A",
        research_session_id="session_1",
        source_id="s_shared",
    )
    assert dup_click["reused"] is True
    assert dup_click["reused_tab"] is True
    assert br_a.get_tab_count() == 2
    assert br_a.get_tab_records()[0].is_active is True

    # Different research_session_id with same hud_A ID stays strictly isolated
    r_s2 = vm.open_source_in_browser(
        "https://example.org/session2-doc",
        title="Session 2 Doc",
        originating_hud_id="hud_A",
        research_session_id="session_2",
        source_id="s_s2",
    )
    assert r_s2["browser_id"] != r_a1["browser_id"]
    br_a_s2 = bim.get_browser_for_hud("hud_A", research_session_id="session_2")
    assert br_a_s2 is not None and br_a_s2 is not br_a

    # Prevent duplicate browser instances for the same HUD
    br_a_again = bim.create_browser_for_hud("hud_A", research_session_id="session_1")
    assert br_a_again is br_a

    vm.close_visualization(close_all=True)


def test_hidden_collapsed_minimized_closed_huds_and_invalid_browser_refs(tmp_path: Path) -> None:
    """Test HUD hide/collapse/minimize preservation, permanent close cleanup, and invalid refs."""
    _cfg, store, _ws, vm = _setup_managers(tmp_path, "lifecycle_edges.db")
    bim = vm.browser_instance_manager

    vm.create_or_replace(
        "information", "HUD A", {"summary": "A"}, viz_id="hud_A", research_session_id="s1"
    )
    vm.create_or_replace(
        "information", "HUD B", {"summary": "B"}, viz_id="hud_B", research_session_id="s1"
    )

    vm.open_source_in_browser(
        "https://example.org/a1", originating_hud_id="hud_A", research_session_id="s1"
    )
    vm.open_source_in_browser(
        "https://example.org/b1", originating_hud_id="hud_B", research_session_id="s1"
    )
    br_a = bim.get_browser_for_hud("hud_A", research_session_id="s1")
    br_b = bim.get_browser_for_hud("hud_B", research_session_id="s1")
    assert br_a is not None and br_b is not None

    # Temporarily hiding, collapsing, or minimizing HUD A preserves its browser association
    vm.set_window_state("hud_A", collapsed=True)
    assert bim.get_browser_for_hud("hud_A", research_session_id="s1") is br_a
    vm.set_window_state("hud_A", visible=False)
    assert bim.get_browser_for_hud("hud_A", research_session_id="s1") is br_a
    vm.set_window_state("hud_A", visible=True, collapsed=False)
    vm.set_window_state("hud_A", minimized=True)
    assert bim.get_browser_for_hud("hud_A", research_session_id="s1") is br_a
    vm.set_window_state("hud_A", minimized=False)

    # Returning to HUD A reuses Browser A
    res_a2 = vm.open_source_in_browser(
        "https://example.org/a2", originating_hud_id="hud_A", research_session_id="s1"
    )
    assert res_a2["browser_id"] == br_a.browser_id
    assert br_a.get_tab_count() == 2

    # Invalid/stale browser reference on HUD A (e.g. marked unavailable) creates replacement cleanly
    br_a._is_closed = True
    br_a.instance_state = "unavailable"
    assert bim.get_browser_for_hud("hud_A", research_session_id="s1") is None
    res_a3 = vm.open_source_in_browser(
        "https://example.org/a3", originating_hud_id="hud_A", research_session_id="s1"
    )
    br_a_new = bim.get_browser_for_hud("hud_A", research_session_id="s1")
    assert br_a_new is not None and br_a_new is not br_a
    assert res_a3["browser_id"] == br_a_new.browser_id
    # Clean up unclosed stale widget manually since we simulated an invalid reference
    br_a.close()

    # Permanently closing HUD A removes HUD A's association without closing Browser B
    vm.close_visualization(viz_id="hud_A")
    assert bim.get_browser_for_hud("hud_A", research_session_id="s1") is None
    assert bim.get_record_for_hud("hud_A", research_session_id="s1") is None
    assert store.get_hud_browser_association("s1", "hud_A") is None
    assert bim.get_browser_for_hud("hud_B", research_session_id="s1") is br_b
    assert br_b.isVisible()

    vm.close_visualization(close_all=True)


def test_mcp_agent_hud_scoped_browser_routing_and_isolation(tmp_path: Path) -> None:
    """Verify FastMCP tools follow strict 1:1 HUD-scoped routing and cannot overwrite other HUDs."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])

    port = _free_port()
    cfg = OctopusConfig(mcp_port=port)
    store = StateStore(db_path=tmp_path / "mcp_hud_routing.db")
    ws = WorkspaceManager(cfg, store)
    vm = VisualizationManager(ws, LayoutEngine(cfg), store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    _register_bridge_handlers(bridge, vm)

    vm.create_or_replace(
        "information",
        "DC Motor Fundamentals",
        {"summary": "Overview"},
        viz_id="hud_A",
        research_session_id="sess_mcp",
    )
    vm.create_or_replace(
        "information",
        "DC Motor Applications",
        {"summary": "Apps"},
        viz_id="hud_C",
        research_session_id="sess_mcp",
    )

    runner = McpServerRunner(cfg, bridge)
    runner.start()

    out: dict = {}
    errors: list[BaseException] = []

    async def _run() -> None:
        async with Client(f"http://127.0.0.1:{port}/mcp") as client:
            a1 = (
                await client.call_tool(
                    "open_source_in_browser",
                    {
                        "url": "https://example.org/a-1",
                        "title": "A1",
                        "originating_hud_id": "hud_A",
                        "research_session_id": "sess_mcp",
                        "source_id": "src_a1",
                    },
                )
            ).data
            a2 = (
                await client.call_tool(
                    "open_source_in_browser",
                    {
                        "url": "https://example.org/a-2",
                        "title": "A2",
                        "originating_hud_id": "hud_A",
                        "research_session_id": "sess_mcp",
                        "source_id": "src_a2",
                    },
                )
            ).data
            c1 = (
                await client.call_tool(
                    "control_browser_hud",
                    {
                        "action": "open",
                        "originating_hud_id": "hud_C",
                        "research_session_id": "sess_mcp",
                        "url": "https://example.org/c-1",
                        "title": "C1",
                        "source_id": "src_c1",
                    },
                )
            ).data
            # Standalone browser operation without originating_hud_id must NOT overwrite hud_A or hud_C
            standalone = (
                await client.call_tool(
                    "control_browser_hud",
                    {
                        "action": "navigate",
                        "viz_id": "agent-standalone",
                        "url": "https://example.org/standalone",
                    },
                )
            ).data
            state_a = (
                await client.call_tool(
                    "get_browser_state",
                    {"originating_hud_id": "hud_A", "research_session_id": "sess_mcp"},
                )
            ).data
            reg = (
                await client.call_tool(
                    "get_hud_browser_registry",
                    {"research_session_id": "sess_mcp"},
                )
            ).data
            out.update({"a1": a1, "a2": a2, "c1": c1, "standalone": standalone, "state_a": state_a, "reg": reg})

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
    assert out["a1"]["browser_id"] == out["a2"]["browser_id"]
    assert out["a2"]["tab_count"] == 2
    assert out["c1"]["browser_id"] != out["a1"]["browser_id"]
    assert out["standalone"]["viz_id"] == "agent-standalone"
    assert out["state_a"]["browser"]["browser_id"] == out["a1"]["browser_id"]
    assert out["state_a"]["browser"]["tab_count"] == 2
    assert out["state_a"]["browser"]["title"] == "OCTOPUS BROWSER // DC Motor Fundamentals"
    reg_huds = {e["originating_hud_id"]: e["browser_id"] for e in out["reg"]["registry"]}
    assert reg_huds["hud_A"] == out["a1"]["browser_id"]
    assert reg_huds["hud_C"] == out["c1"]["browser_id"]

    vm.close_visualization(close_all=True)
