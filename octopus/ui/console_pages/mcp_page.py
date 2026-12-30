"""Page 06 — MCP Connection Center, Capabilities & Diagnostics."""

from __future__ import annotations

import time
from datetime import datetime
from threading import Thread
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QPlainTextEdit,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from octopus.config import ROOT_DIR
from octopus.ui.console_components import (
    ConnectionCard,
    FilterBar,
    MetricCard,
    SearchField,
    SectionHeader,
    WorkspaceHeader,
    make_button,
    make_frame,
    make_label,
)

MCP_TOOL_CATALOG: tuple[tuple[str, str, str], ...] = (
    # Visualization (33)
    ("present_visualization", "Visualization", "Autonomous single- or multi-panel spatial HUD presentation"),
    ("show_information", "Visualization", "Floating translucent topic overview, specs, facts, and sources"),
    ("show_circular_scanner", "Visualization", "Frameless concentric rotating J.A.R.V.I.S. telemetry & classification ring"),
    ("show_dashboard", "Visualization", "Composable KPI grid, charts, tables, and markdown panels"),
    ("show_chart", "Visualization", "Interactive Plotly charts (bar, line, scatter, pie, area, radar, heatmap)"),
    ("show_comparison", "Visualization", "Side-by-side comparison matrix, performance bars, pros/cons & verdict"),
    ("show_diagram", "Visualization", "Mermaid flowcharts, sequence, class, state, and ER diagrams"),
    ("show_knowledge_graph", "Visualization", "Interactive Cytoscape node-edge explorer with semantic clustering"),
    ("show_timeline", "Visualization", "Filterable interactive vertical/horizontal chronological explorer"),
    ("show_research", "Visualization", "Search synthesis, verified findings, confidence meter, and sources"),
    ("show_code", "Visualization", "Multi-tab syntax-highlighted source code with highlighted lines"),
    ("show_image_gallery", "Visualization", "Responsive image grid with source attribution and lightbox navigation"),
    ("show_webpage", "Visualization", "Live webpage inside managed J.A.R.V.I.S. Web HUD window"),
    ("show_webpages", "Visualization", "Launch multiple tiled J.A.R.V.I.S. Browser HUDs simultaneously"),
    ("open_source_in_browser", "Visualization", "Open a verified source URL inside the Multi-Search Browser HUD"),
    ("control_browser_hud", "Visualization", "Navigate, search, zoom, pin, or control a floating Browser HUD"),
    ("launch_multi_search", "Visualization", "Execute synchronized multi-engine search across Browser HUDs"),
    ("get_browser_state", "Visualization", "Inspect Browser HUD URL, title, tabs, history, and page content"),
    ("get_hud_browser_registry", "Visualization", "Inspect centralized 1:1 HUD-to-Browser instance registry"),
    ("show_custom_hud", "Visualization", "Agent-generated HTML/CSS/JS inside isolated sandboxed iframe"),
    ("show_agent_intent", "Visualization", "Interpreted user intent, objectives, and deliverable tracker HUD"),
    ("show_execution_plan", "Visualization", "Step-by-step execution plan and dependency tracker HUD"),
    ("show_agent_activity", "Visualization", "Real-time agent tool activity and milestone feed HUD"),
    ("show_context_explorer", "Visualization", "Selected context files, rules, URLs, and relevance HUD"),
    ("show_agent_neural_graph", "Visualization", "Interactive agent orchestration topology and node status HUD"),
    ("show_terminal", "Visualization", "Structured execution terminal log viewer HUD"),
    ("show_agent_performance", "Visualization", "Task latency, tool throughput, and system impact HUD"),
    ("show_api_explorer", "Visualization", "REST/GraphQL endpoint explorer with redacted auth headers"),
    ("show_database_explorer", "Visualization", "Database schema, table preview, and query inspector HUD"),
    ("show_file_explorer", "Visualization", "Workspace directory tree and file status explorer HUD"),
    ("show_code_diff", "Visualization", "Side-by-side or unified code diff viewer HUD"),
    ("show_debugger", "Visualization", "Stack trace, locals, and error diagnostics inspector HUD"),
    ("show_architecture_map", "Visualization", "System component topology and dependency map HUD"),
    ("show_network_monitor", "Visualization", "HTTP request, latency, and status monitor HUD"),
    ("show_data_table", "Visualization", "Sortable, filterable structured tabular data explorer HUD"),
    ("show_geospatial_map", "Visualization", "Coordinate marker map and regional telemetry HUD"),
    ("show_workflow_simulator", "Visualization", "Interactive state machine and transition simulator HUD"),
    ("show_document_viewer", "Visualization", "Structured multi-section document and spec reader HUD"),
    ("show_media_inspector", "Visualization", "Visual media metadata, dimensions, and preview inspector HUD"),
    ("show_decision_matrix", "Visualization", "Weighted multi-criteria decision scoring matrix HUD"),
    # Lifecycle & Layout (12)
    ("expand_visualization", "Lifecycle & Layout", "Expand a HUD density state (compact, expanded, maximized)"),
    ("collapse_visualization", "Lifecycle & Layout", "Collapse a HUD down to compact title/summary mode"),
    ("pin_visualization", "Lifecycle & Layout", "Pin or unpin a floating HUD to stay above other windows"),
    ("switch_visualization_type", "Lifecycle & Layout", "Morph an existing HUD in-place into another VizType"),
    ("update_visualization_section", "Lifecycle & Layout", "Patch a single section or field of an active HUD"),
    ("filter_visualization", "Lifecycle & Layout", "Filter items, rows, or nodes inside an open visualization"),
    ("get_presentation_capabilities", "Lifecycle & Layout", "Query supported VizTypes, HUD categories, and presentation mode"),
    ("update_visualization", "Lifecycle & Layout", "Merge, append, or replace payload fields on an active viz_id"),
    ("close_visualization", "Lifecycle & Layout", "Close a specific visualization by viz_id or close all"),
    ("close_all_visualizations", "Lifecycle & Layout", "Close every open holographic visualization window"),
    ("list_visualizations", "Lifecycle & Layout", "List active visualization IDs, states, and geometries"),
    ("get_visualization_status", "Lifecycle & Layout", "Inspect detailed state and geometry for a single viz_id"),
    ("arrange_workspace", "Lifecycle & Layout", "Auto-tile or spatially arrange HUD and browser windows"),
    # Contextual Knowledge & Graph (11)
    ("plan_contextual_knowledge", "Contextual Knowledge", "Classify domain and plan multi-HUD knowledge coverage"),
    ("get_knowledge_briefing", "Contextual Knowledge", "Generate 6-layer progressive disclosure briefing + HUD plan"),
    ("expand_knowledge_dimension", "Contextual Knowledge", "Expand a specific knowledge dimension into deeper detail"),
    ("explore_related_concept", "Contextual Knowledge", "Pivot knowledge exploration to a connected concept"),
    ("get_knowledge_coverage", "Contextual Knowledge", "Inspect explored dimensions and remaining coverage gaps"),
    ("expand_knowledge_cluster", "Contextual Knowledge", "Expand a semantic cluster inside an active knowledge graph"),
    ("collapse_knowledge_cluster", "Contextual Knowledge", "Collapse a semantic cluster inside an active knowledge graph"),
    ("focus_knowledge_node", "Contextual Knowledge", "Focus and highlight a node and its neighbors in a graph"),
    ("search_knowledge_nodes", "Contextual Knowledge", "Search nodes in an active knowledge graph by query"),
    ("filter_knowledge_graph", "Contextual Knowledge", "Filter graph nodes/edges by relation type or importance"),
    ("get_knowledge_graph_state", "Contextual Knowledge", "Inspect active knowledge graph cluster and node state"),
    # Agent Intelligence (12)
    ("publish_agent_intent", "Agent Intelligence", "Publish or revise interpreted intent, objective, and deliverables"),
    ("publish_execution_plan", "Agent Intelligence", "Publish or update user-facing execution plan steps"),
    ("publish_context_selected", "Agent Intelligence", "Report context items selected for the active task"),
    ("publish_context_updated", "Agent Intelligence", "Add, update, or deactivate context items during execution"),
    ("publish_tool_activity", "Agent Intelligence", "Report MCP tool start, retry, completion, or failure by call_id"),
    ("publish_agent_finding", "Agent Intelligence", "Publish evidence-backed findings with verification status"),
    ("publish_agent_progress", "Agent Intelligence", "Report stage transitions, step progress, and token usage"),
    ("publish_agent_error", "Agent Intelligence", "Report execution errors and recovery actions"),
    ("publish_agent_completion", "Agent Intelligence", "Publish task completion, final summary, and objective status"),
    ("get_agent_activity_state", "Agent Intelligence", "Inspect live intent, plan, tools, findings, and task status"),
    ("get_agent_context_state", "Agent Intelligence", "Inspect selected active/inactive context items for a task"),
    ("get_agent_execution_plan", "Agent Intelligence", "Inspect current execution plan steps and notes for a task"),
    # Voice (6)
    ("report_task_start", "Voice", "Initialize voice task tracking and announce task start"),
    ("report_task_progress", "Voice", "Emit throttled context-aware progress narration"),
    ("announce_task_summary", "Voice", "Speak intelligent final task completion summary"),
    ("speak_update", "Voice", "Speak a custom status message via bilingual Edge TTS"),
    ("stop_voice", "Voice", "Interrupt active speech and clear pending speech queue"),
    ("get_voice_status", "Voice", "Inspect Edge TTS status, queue length, and voice preferences"),
    # Telemetry (6)
    ("get_application_status", "Telemetry", "Summary of running state, active visualizations, and workspace bounds"),
    ("get_octopus_status", "Telemetry", "Full Octopus status, active HUDs, screen bounds, and classic browsers"),
    ("get_active_windows", "Telemetry", "Return active floating/docked HUD and browser windows"),
    ("get_agent_connection_status", "Telemetry", "Inspect FastMCP server uptime, last tool call, and agent activity"),
    ("get_system_information", "Telemetry", "Host OS, CPU cores, memory load, display bounds, and HUD settings"),
    ("notify_user", "Telemetry", "Display an animated holographic J.A.R.V.I.S. toast notification"),
    # Visual & Search (4)
    ("evaluate_visual_context", "Visual & Search", "Decide and retrieve contextual visual references for a topic"),
    ("get_visual_status", "Visual & Search", "Inspect VisualEngine settings and image cache statistics"),
    ("get_pending_user_requests", "Visual & Search", "Fetch pending user queries submitted from the Commander bar"),
    ("ask_octopus_agent", "Visual & Search", "Submit a query directly to the J.A.R.V.I.S. AgentOrchestrator"),
)


class McpConnectionsPage(QWidget):
    """MCP Connection Center with overview cards, config actions, categorized capabilities, and diagnostics."""

    _ping_finished = Signal(bool, float, str)

    def __init__(
        self,
        *,
        mcp_url: str,
        web_assets_url: str,
        mcp_port: int,
        mcp_running: bool,
        on_copy_stdio: Callable[[], None],
        on_copy_http: Callable[[], None],
        on_run_demo: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._mcp_url = mcp_url
        self._web_assets_url = web_assets_url
        self._mcp_port = mcp_port
        self._mcp_running = mcp_running
        self._active_category = "ALL"
        self._error_count = 0
        self._ping_finished.connect(self._on_ping_result)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Header
        self.header = WorkspaceHeader(
            "MCP Connections",
            "Monitor FastMCP server health, copy client configurations, browse capabilities, and inspect request diagnostics.",
            badge="Online" if mcp_running else "Offline",
        )
        b_test = make_button("Test Connection", "primary", icon="refresh")
        b_test.clicked.connect(self._run_connection_test)
        b_stdio = make_button("Copy Stdio Config", "accent", icon="copy")
        b_stdio.clicked.connect(on_copy_stdio)
        b_http = make_button("Copy HTTP Config", "accent", icon="copy")
        b_http.clicked.connect(on_copy_http)
        b_demo = make_button("Run Demo Showcase", "success", icon="play", icon_color="#14E8C1")
        b_demo.clicked.connect(on_run_demo)
        for b in (b_test, b_stdio, b_http, b_demo):
            self.header.add_action(b)
        lay.addWidget(self.header)

        # Overview Cards
        cards_row = QHBoxLayout()
        cards_row.setSpacing(8)
        self.card_server = MetricCard(
            "Server State",
            "Online" if mcp_running else "Offline",
            f"Streamable HTTP :{mcp_port}",
            tone="online" if mcp_running else "danger",
        )
        self.card_client = MetricCard("Client Activity", "Standby", "No calls yet", tone="idle")
        self.card_requests = MetricCard("Requests / Errors", "0 / 0", "Total dispatched", tone="accent")
        self.card_latency = MetricCard("Endpoint Latency", "—", "Click Test Connection", tone="idle")
        for c in (self.card_server, self.card_client, self.card_requests, self.card_latency):
            cards_row.addWidget(c, 1)
        lay.addLayout(cards_row)

        # Configuration Info Card (secrets never exposed)
        cfg_row = QHBoxLayout()
        cfg_row.setSpacing(10)
        c_http = ConnectionCard(
            "Streamable HTTP Endpoint",
            f"Endpoint: {mcp_url}\nWeb HUD Assets: {web_assets_url}\nAuth Token: Configured via OCTOPUS_MCP_TOKEN (hidden)",
        )
        c_http.status.set_status("online" if mcp_running else "offline", "Listening" if mcp_running else "Stopped")

        stdio_path = ROOT_DIR / "octopus_mcp_stdio.py"
        c_stdio = ConnectionCard(
            "Stdio Proxy Bridge",
            f"Script: {stdio_path}\nEnv: OCTOPUS_MCP_URL={mcp_url}\nCompatible with Antigravity, Claude Desktop, and Cursor.",
        )
        c_stdio.status.set_status("online" if stdio_path.exists() else "warning", "Available" if stdio_path.exists() else "Missing")
        cfg_row.addWidget(c_http, 1)
        cfg_row.addWidget(c_stdio, 1)
        lay.addLayout(cfg_row)

        # Capabilities & Diagnostics Tabs
        self.tabs = QTabWidget()

        # Tab 1: Tools Catalog
        tools_tab = QWidget()
        tl = QVBoxLayout(tools_tab)
        tl.setContentsMargins(6, 6, 6, 6)
        tl.setSpacing(8)

        cat_bar = FilterBar(
            [
                ("ALL", f"All ({len(MCP_TOOL_CATALOG)})"),
                ("Visualization", "Visualization"),
                ("Lifecycle & Layout", "Lifecycle && Layout"),
                ("Agent Intelligence", "Agent Intelligence"),
                ("Contextual Knowledge", "Knowledge"),
                ("Voice", "Voice"),
                ("Telemetry", "Telemetry"),
                ("Visual & Search", "Visual && Search"),
            ]
        )
        cat_bar.filter_changed.connect(self._set_category_filter)
        tl.addWidget(cat_bar)

        self.mcp_filter_edit = SearchField("Filter MCP tools by name, category, or capability...").line_edit
        self.mcp_filter_edit.textChanged.connect(self.filter_tools)
        tl.addWidget(self.mcp_filter_edit)

        self.mcp_tools_table = QTableWidget(len(MCP_TOOL_CATALOG), 3)
        self.mcp_tools_table.setHorizontalHeaderLabels(["MCP TOOL", "CATEGORY", "CAPABILITY"])
        self.mcp_tools_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.mcp_tools_table.setAlternatingRowColors(True)
        self.mcp_tools_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.mcp_tools_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        for row_idx, (t_name, cat, desc) in enumerate(MCP_TOOL_CATALOG):
            self.mcp_tools_table.setItem(row_idx, 0, QTableWidgetItem(t_name))
            self.mcp_tools_table.setItem(row_idx, 1, QTableWidgetItem(cat))
            self.mcp_tools_table.setItem(row_idx, 2, QTableWidgetItem(desc))
        tl.addWidget(self.mcp_tools_table, 1)
        self.tabs.addTab(tools_tab, f"Tools ({len(MCP_TOOL_CATALOG)})")

        # Tab 2: Resources & Prompts
        rp_tab = QWidget()
        rpl = QVBoxLayout(rp_tab)
        rpl.setContentsMargins(8, 8, 8, 8)
        rpl.setSpacing(8)
        rpl.addWidget(SectionHeader("MCP Resources & Prompts", subtitle="Built-in capability schema and presentation guidance"))

        rp_table = QTableWidget(2, 3)
        rp_table.setHorizontalHeaderLabels(["KIND", "IDENTIFIER", "DESCRIPTION"])
        rp_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        rp_table.setAlternatingRowColors(True)
        rp_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        rp_table.setItem(0, 0, QTableWidgetItem("Resource"))
        rp_table.setItem(0, 1, QTableWidgetItem("octopus://presentation-capabilities"))
        rp_table.setItem(0, 2, QTableWidgetItem("JSON schema describing all 33 VizTypes, spatial layout zones, and density modes."))
        rp_table.setItem(1, 0, QTableWidgetItem("Prompt"))
        rp_table.setItem(1, 1, QTableWidgetItem("autonomous_presentation_guide"))
        rp_table.setItem(1, 2, QTableWidgetItem("Autonomous spatial presentation and multi-HUD orchestration prompt template."))
        rpl.addWidget(rp_table, 1)
        self.tabs.addTab(rp_tab, "Resources && Prompts")

        # Tab 3: Connection Diagnostics
        diag_tab = QWidget()
        dl = QVBoxLayout(diag_tab)
        dl.setContentsMargins(8, 8, 8, 8)
        dl.setSpacing(8)
        dl.addWidget(SectionHeader("Recent MCP Requests, Errors & Server Logs"))
        self.diag_log = QPlainTextEdit()
        self.diag_log.setProperty("nexusMono", "true")
        self.diag_log.setReadOnly(True)
        self.diag_log.setMaximumBlockCount(300)
        dl.addWidget(self.diag_log, 1)
        self.tabs.addTab(diag_tab, "Diagnostics")

        lay.addWidget(self.tabs, 1)

    def _set_category_filter(self, category: str) -> None:
        self._active_category = category
        self.filter_tools(self.mcp_filter_edit.text())

    def filter_tools(self, text: str) -> None:
        needle = text.strip().lower()
        for row in range(self.mcp_tools_table.rowCount()):
            cat_item = self.mcp_tools_table.item(row, 1)
            cat_ok = self._active_category == "ALL" or (cat_item and cat_item.text() == self._active_category)
            match = bool(cat_ok)
            if match and needle:
                match = any(
                    (it := self.mcp_tools_table.item(row, col)) is not None
                    and needle in it.text().lower()
                    for col in range(3)
                )
            self.mcp_tools_table.setRowHidden(row, not match)

    def record_mcp_call(self, action: str, summary: str, total: int) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.card_client.set_data("Connected", f"Last: {action}", tone="online")
        self.card_requests.set_data(f"{total} / {self._error_count}", f"Last at {ts}", tone="accent")
        self.diag_log.appendPlainText(f"[{ts}] OK     {action}" + (f" -> {summary}" if summary else ""))

    def record_mcp_error(self, action: str, error_msg: str, total: int) -> None:
        self._error_count += 1
        ts = datetime.now().strftime("%H:%M:%S")
        self.card_requests.set_data(f"{total} / {self._error_count}", f"Last error at {ts}", tone="danger")
        self.diag_log.appendPlainText(f"[{ts}] ERROR  {action}: {error_msg}")

    def set_mcp_status(self, running: bool, info: str, total_calls: int) -> None:
        self._mcp_running = running
        self.header.set_badge("Online" if running else "Offline")
        self.card_server.set_data(
            "Online" if running else "Offline",
            f"Streamable HTTP :{self._mcp_port}",
            tone="online" if running else "danger",
        )
        if not running:
            self.card_client.set_data("Offline", info or "Server stopped", tone="danger")

    def _run_connection_test(self) -> None:
        self.card_latency.set_data("Testing...", "Probing HTTP endpoint", tone="accent")

        def _worker() -> None:
            import socket
            from urllib.parse import urlparse

            parsed = urlparse(self._mcp_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or self._mcp_port
            t0 = time.perf_counter()
            try:
                with socket.create_connection((host, port), timeout=1.5):
                    ms = (time.perf_counter() - t0) * 1000.0
                self._ping_finished.emit(True, ms, f"TCP handshake OK on {host}:{port}")
            except Exception as exc:
                ms = (time.perf_counter() - t0) * 1000.0
                self._ping_finished.emit(False, ms, str(exc))

        Thread(target=_worker, daemon=True).start()

    def _on_ping_result(self, ok: bool, ms: float, note: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        if ok:
            self.card_latency.set_data(f"{ms:.1f} ms", "Endpoint reachable", tone="online")
            self.diag_log.appendPlainText(f"[{ts}] TEST   {note} ({ms:.1f} ms)")
        else:
            self.card_latency.set_data("Unreachable", note[:48], tone="danger")
            self.diag_log.appendPlainText(f"[{ts}] TEST   FAILED: {note}")
